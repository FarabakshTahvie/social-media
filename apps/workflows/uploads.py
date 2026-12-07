"""Safe storage for user-uploaded files. The single entry point for user bytes."""

import hashlib
import mimetypes
import uuid
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from apps.workflows.assets import AssetError, process_image
from apps.workflows.models import Upload
from apps.workflows.skills import SkillError, sanitize_svg
from apps.workflows.transcript import FORMATS, MAX_INLINE_BYTES

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_IMAGE, MAX_SVG = 15 * 1024 * 1024, 5 * 1024 * 1024


class UploadError(Exception):
    """Message is shown directly to the user."""


def store_upload(f) -> Upload:
    name = Path(f.name).name[:120] or "file"
    ext = Path(name).suffix.lower()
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
    else:
        raise UploadError(f"پسوند {ext or '؟'} پشتیبانی نمی‌شود (تصویر، SVG یا صوت)")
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
