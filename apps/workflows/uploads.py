"""Safe storage for user-uploaded files. The single entry point for user bytes."""

import hashlib
import mimetypes
import re
import uuid
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.workflows.assets import AssetError, process_image
from apps.workflows.models import Upload
from apps.workflows.skills import SkillError, sanitize_svg
from apps.workflows.transcript import FORMATS, MAX_INLINE_BYTES

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def run_upload_ids(run) -> list[str]:
    """همه‌ی آپلودهای یک پروژه: ورودی اولیه + پیوست‌های چت (به ترتیب، بدون تکرار)."""
    ids: list[str] = []
    for key in ("files", "refs"):
        ids += [str(i["upload"]) for i in (run.input or {}).get(key, []) if i.get("upload")]
    for att in run.messages.values_list("attachments", flat=True):
        ids += [str(x) for x in (att or []) if UUID_RE.match(str(x))]
    return list(dict.fromkeys(ids))


IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
DOC_EXT = {".txt", ".md", ".pdf", ".docx"}
VIDEO_EXT = {".mp4": "video/mp4", ".webm": "video/webm"}
MAX_IMAGE, MAX_SVG, MAX_DOC = 15 * 1024 * 1024, 5 * 1024 * 1024, 10 * 1024 * 1024
MAX_VIDEO = 300 * 1024 * 1024


class UploadError(Exception):
    """Message is shown directly to the user."""


def decode_text(raw: bytes) -> str:
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1256"):  # فایل‌های فارسی ویندوز اغلب cp1256‌اند
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UploadError("رمزگذاری متن پشتیبانی نمی‌شود")


def check_document(ext: str, raw: bytes) -> bytes:
    if ext == ".pdf":
        if not raw.startswith(b"%PDF"):
            raise UploadError("فایل PDF معتبر نیست")
        return raw
    if ext == ".docx":
        if not raw.startswith(b"PK"):
            raise UploadError("فایل docx معتبر نیست")
        return raw
    return decode_text(raw).encode("utf-8")  # txt/md همیشه UTF-8 ذخیره می‌شود


def _video_head_ok(ext: str, head: bytes) -> bool:
    if ext == ".webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    return head[4:8] == b"ftyp"


def _store_video(f, name: str, ext: str) -> Upload:
    """Videos are streamed to disk (never read whole into memory) and only sniffed, not decoded."""
    uid = uuid.uuid4()
    rel = f"uploads/{timezone.now():%Y%m}/{uid}{ext}"
    target = Path(settings.MEDIA_ROOT) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    digest, size, first = hashlib.sha256(), 0, True
    try:
        with open(target, "wb") as out:
            for chunk in f.chunks():
                if first and not _video_head_ok(ext, chunk[:16]):
                    raise UploadError("فایل ویدیو معتبر نیست")
                first = False
                size += len(chunk)
                if size > MAX_VIDEO:
                    raise UploadError("ویدیو بزرگ‌تر از ۳۰۰ مگابایت است")
                digest.update(chunk)
                out.write(chunk)
        if not size:
            raise UploadError("فایل ویدیو خالی است")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return Upload.objects.create(
        id=uid,
        kind=Upload.Kind.VIDEO,
        original_name=name,
        path=rel,
        size_bytes=size,
        sha256=digest.hexdigest(),
        mime=VIDEO_EXT[ext],
    )


def store_upload(f) -> Upload:
    name = Path(f.name).name[:120] or "file"
    ext = Path(name).suffix.lower()
    if ext == ".mov":
        raise UploadError("ویدیوی MOV پشتیبانی نمی‌شود؛ آن را به MP4 تبدیل کن و دوباره بارگذاری کن")
    if ext in VIDEO_EXT:
        return _store_video(f, name, ext)
    raw = f.read()
    w = h = None
    if ext in FORMATS:
        if len(raw) > MAX_INLINE_BYTES:
            raise UploadError("فایل صوتی بیش از ۱۸ مگابایت است؛ آن را کوتاه یا فشرده کن")
        kind, data, out_ext = "audio", raw, ext
    elif ext == ".svg":
        if len(raw) > MAX_SVG:
            raise UploadError("لوگوی SVG بزرگ‌تر از ۵ مگابایت است")
        try:
            kind, data, out_ext = "logo", sanitize_svg(raw), ".svg"
        except (SkillError, UnicodeDecodeError) as exc:
            raise UploadError(f"SVG معتبر نیست: {exc}") from exc
    elif ext in IMAGE_EXT:
        if len(raw) > MAX_IMAGE:
            raise UploadError("تصویر بزرگ‌تر از ۱۵ مگابایت است")
        try:
            data, e, w, h, _ = process_image(raw)  # verify + re-encode + EXIF rotate
        except AssetError as exc:
            raise UploadError(str(exc)) from exc
        kind, out_ext = "image", "." + e
    elif ext in DOC_EXT:
        if len(raw) > MAX_DOC:
            raise UploadError("سند بزرگ‌تر از ۱۰ مگابایت است")
        kind, data, out_ext = "document", check_document(ext, raw), ext
    else:
        raise UploadError(
            f"پسوند {ext or '؟'} پشتیبانی نمی‌شود (تصویر، SVG، صوت، ویدیو یا سند txt/md/pdf/docx)"
        )
    uid = uuid.uuid4()
    rel = f"uploads/{timezone.now():%Y%m}/{uid}{out_ext}"
    target = Path(settings.MEDIA_ROOT) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Upload.objects.create(
        id=uid,
        kind=kind,
        original_name=name,
        path=rel,
        size_bytes=len(data),
        width=w,
        height=h,
        sha256=hashlib.sha256(data).hexdigest(),
        mime=mimetypes.guess_type(rel)[0] or "application/octet-stream",
    )
