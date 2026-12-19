"""Versions, pictures and PDFs of the company resume. The ONLY writer of ResumeVersion / ResumeImage."""

import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from pathlib import Path

import pypdfium2 as pdfium
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.resume import kit
from apps.resume.models import ResumeImage, ResumeSettings, ResumeVersion
from apps.workflows import runner, skill_runtime
from apps.workflows.assets import AssetError, process_image
from apps.workflows.models import Asset, Run, RunMessage

V = ResumeVersion.Status
FILE = "resume/resume.md"  # the working copy inside every resume chat's workspace
RASTER = ("image/jpeg", "image/png")
ID_RE = re.compile(r"img_[0-9a-f]{8}")
PDF_KEEP_DAYS = 30


class ResumeError(Exception):
    """The message is Persian and is shown to the user and to the agent."""


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"


def published() -> ResumeVersion | None:
    return ResumeVersion.objects.filter(status=V.PUBLISHED).first()


def draft() -> ResumeVersion | None:
    return ResumeVersion.objects.filter(status=V.DRAFT).first()


def latest() -> ResumeVersion | None:
    """The version the next change starts from: the waiting draft, else the published one, else the newest
    version that was not rejected, else the newest of all. None only when no version exists."""
    return (
        draft()
        or published()
        or ResumeVersion.objects.exclude(status=V.REJECTED).first()
        or ResumeVersion.objects.first()
    )


def starter() -> str:
    """The text a resume starts from when no version exists (every one was deleted)."""
    co = kit.company()
    cover = ResumeImage.objects.first()
    head = [
        "---",
        f"title: {json.dumps(co['document_type'] + ' ' + co['name'], ensure_ascii=False)}",
        f"subtitle: {json.dumps(co['tagline'], ensure_ascii=False)}",
    ]
    if cover:
        head.append(f"cover_image: {cover.asset_id}")
    body = ["---", "", "## معرفی شرکت", "", f"{co['legal_name']}؛ {co['tagline']}.", ""]
    return "\n".join([*head, *body])


# ------------------------------------------------------------------ pictures
def image_path(im: ResumeImage) -> Path:
    return Path(settings.MEDIA_ROOT) / im.file


def store_image(
    asset_id, data: bytes, *, ext, mime, width, height, meta, caption=""
) -> ResumeImage:
    """Store bytes AS THEY ARE under a given id (the id is the hash of exactly these bytes)."""
    existing = ResumeImage.objects.filter(asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"resume/images/{asset_id}.{ext}"
    target = Path(settings.MEDIA_ROOT) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return ResumeImage.objects.create(
        asset_id=asset_id,
        file=rel,
        sha256=hashlib.sha256(data).hexdigest(),
        mime=mime,
        width=width,
        height=height,
        size_bytes=len(data),
        caption=caption[:300],
        meta=meta,
    )


SRC = ResumeVersion.Source
GREETING = (
    "رزومه‌ی شرکت آماده‌ی ویرایش است. بنویس چه چیزی عوض شود؛ می‌توانی سند، PDF، صوت یا تصویر هم پیوست کنی. "
    "هر تغییر یک پیش‌نویس تازه می‌شود و تا وقتی در صفحه‌ی رزومه تایید نکنی منتشر نمی‌شود."
)


class LintError(ResumeError):
    def __init__(self, problems: list[str]):
        super().__init__("؛ ".join(problems[:3]))
        self.problems = problems


# ------------------------------------------------------------------ settings and pictures
def default_theme() -> str:
    row = ResumeSettings.objects.filter(pk=1).first()
    return row.default_theme if row and row.default_theme in kit.THEMES else kit.DEFAULT_THEME


def set_default_theme(theme: str) -> None:
    if theme not in kit.THEMES:
        raise ResumeError("قالب ناشناخته است")
    ResumeSettings.objects.update_or_create(pk=1, defaults={"default_theme": theme})


def add_image(raw: bytes, caption: str = "") -> ResumeImage:
    """A picture from the user (panel upload, seed): verified and re-encoded; id = img_<sha8> of the stored bytes."""
    try:
        data, ext, w, h, meta = process_image(raw)
    except AssetError as exc:
        raise ResumeError("فایل تصویر معتبر نیست (png، jpg، webp یا gif)") from exc
    asset_id = f"img_{hashlib.sha256(data).hexdigest()[:8]}"
    mime = "image/png" if ext == "png" else "image/jpeg"
    return store_image(
        asset_id, data, ext=ext, mime=mime, width=w, height=h, meta=meta, caption=caption
    )


def library_ids() -> set[str]:
    return set(ResumeImage.objects.values_list("asset_id", flat=True))


def image_map() -> dict[str, Path]:
    return {im.asset_id: image_path(im) for im in ResumeImage.objects.all()}


def known_for_run(run_id) -> set[str]:
    """Picture ids a chat may write: the library plus the raster pictures this chat received or found."""
    mine = Asset.objects.filter(run_id=run_id, mime__in=RASTER).values_list("asset_id", flat=True)
    return library_ids() | set(mine)


# ------------------------------------------------------------------ the lock
def chat_busy() -> bool:
    for run in Run.objects.filter(workflow__in=("resume", "landing"), busy=True):
        runner.heal_busy(run)  # a chat thread that died with the server must not lock the page
    return Run.objects.filter(workflow__in=("resume", "landing"), busy=True).exists()


def ensure_idle() -> None:
    if chat_busy():
        raise ResumeError("یک گفتگوی رزومه یا لندینگ در حال کار است؛ بعد از پایانش دوباره تلاش کن")


# ------------------------------------------------------------------ versions
def _next_number() -> int:
    """Numbers are never reused, even after the newest version was deleted."""
    row, _ = ResumeSettings.objects.get_or_create(pk=1)
    top = ResumeVersion.objects.aggregate(m=Max("number"))["m"] or 0
    n = max(row.last_number, top) + 1
    ResumeSettings.objects.filter(pk=1).update(last_number=n)
    return n


@transaction.atomic
def create_draft(
    text: str,
    *,
    source: str,
    note: str = "",
    run_id=None,
    base_number: int | None = None,
    known: set[str] | None = None,
) -> ResumeVersion:
    """A NEW draft. A waiting draft only becomes `superseded`; no version is ever edited or deleted."""
    text = normalize(text)
    if problems := kit.lint(text, library_ids() if known is None else known):
        raise LintError(problems)
    cur = latest()
    if base_number is not None and (cur.number if cur else None) != base_number:
        raise ResumeError("رزومه در این فاصله عوض شد؛ از نسخه‌ی تازه دوباره شروع کن")
    if cur and cur.sha256 == sha(text):
        raise ResumeError("متن با نسخه‌ی فعلی یکی است؛ چیزی تغییر نکرده")
    ResumeVersion.objects.filter(status=V.DRAFT).update(
        status=V.SUPERSEDED, decided_at=timezone.now()
    )
    return ResumeVersion.objects.create(
        number=_next_number(),
        body=text,
        sha256=sha(text),
        status=V.DRAFT,
        source=source,
        note=note[:300],
        base=cur,
        run_id=run_id,
    )


def save_manual(text: str, base_number: int | None, note: str = "") -> ResumeVersion:
    ensure_idle()
    return create_draft(text, source=SRC.USER, note=note or "ویرایش دستی", base_number=base_number)


@transaction.atomic
def publish(number: int) -> ResumeVersion:
    ensure_idle()
    v = ResumeVersion.objects.filter(number=number, status=V.DRAFT).first()
    if v is None:
        raise ResumeError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    now = timezone.now()
    ResumeVersion.objects.filter(status=V.PUBLISHED).update(status=V.SUPERSEDED, decided_at=now)
    ResumeVersion.objects.filter(pk=v.pk).update(status=V.PUBLISHED, decided_at=now)
    v.refresh_from_db()
    return v


def reject(number: int, feedback: str = "") -> ResumeVersion:
    ensure_idle()
    n = ResumeVersion.objects.filter(number=number, status=V.DRAFT).update(
        status=V.REJECTED, feedback=feedback.strip()[:500], decided_at=timezone.now()
    )
    if not n:
        raise ResumeError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    return ResumeVersion.objects.get(number=number)


def restore(number: int) -> ResumeVersion:
    """An old version comes back as a NEW draft (the old one is untouched)."""
    ensure_idle()
    old = ResumeVersion.objects.filter(number=number).first()
    if old is None:
        raise ResumeError("این نسخه وجود ندارد")
    return create_draft(old.body, source=SRC.RESTORE, note=f"بازگردانی نسخه‌ی {old.number}")


def delete_version(number: int) -> None:
    """A published version is never deleted: publish another one first. Its number is never reused."""
    ensure_idle()
    v = ResumeVersion.objects.filter(number=number).first()
    if v is None:
        raise ResumeError("این نسخه وجود ندارد")
    if v.status == V.PUBLISHED:
        raise ResumeError("نسخه‌ی منتشرشده حذف نمی‌شود؛ اول نسخه‌ی دیگری را منتشر کن")
    row, _ = ResumeSettings.objects.get_or_create(pk=1)
    if v.number > row.last_number:
        ResumeSettings.objects.filter(pk=1).update(last_number=v.number)
    v.delete()


def image_usage() -> dict[str, list[str]]:
    """asset_id -> labels of resume and landing versions (any status) whose text uses it."""
    out: dict[str, list[str]] = {}
    for number, body in ResumeVersion.objects.values_list("number", "body"):
        for asset_id in set(ID_RE.findall(body)):
            out.setdefault(asset_id, []).append(f"رزومه {number}")
    try:
        from apps.landing.models import LandingVersion

        for number, body in LandingVersion.objects.values_list("number", "body"):
            for asset_id in set(ID_RE.findall(body)):
                out.setdefault(asset_id, []).append(f"لندینگ {number}")
    except ImportError:
        pass
    return out


def image_rows() -> list[dict]:
    usage = image_usage()
    return [
        {"im": im, "used": sorted(usage.get(im.asset_id, []))} for im in ResumeImage.objects.all()
    ]


def _drop_image(im: ResumeImage) -> None:
    # the chats' own copies (made by sync_run) go too, so that no old chat can bring the picture back
    copies = Asset.objects.filter(
        run__workflow__in=("resume", "landing"), found_by="resume", asset_id=im.asset_id
    )
    for a in copies:
        (runner.workspace_root(a.run_id) / a.path).unlink(missing_ok=True)
    copies.delete()
    image_path(im).unlink(missing_ok=True)
    im.delete()


def delete_image(asset_id: str) -> None:
    ensure_idle()
    im = ResumeImage.objects.filter(asset_id=asset_id).first()
    if im is None:
        raise ResumeError("این تصویر وجود ندارد")
    if used := image_usage().get(asset_id):
        labels = "، ".join(sorted(used))
        raise ResumeError(f"این تصویر استفاده شده ({labels})؛ اول آن نسخه‌ها را حذف کن")
    _drop_image(im)


def delete_unused_images() -> int:
    ensure_idle()
    used = image_usage()
    gone = [im for im in ResumeImage.objects.all() if im.asset_id not in used]
    for im in gone:
        _drop_image(im)
    return len(gone)


def delete_chat(run_id) -> None:
    run = Run.objects.filter(pk=run_id, workflow="resume").first()
    if run is None:
        raise ResumeError("این گفتگو وجود ندارد")
    runner.heal_busy(run)
    if run.busy:
        raise ResumeError("این گفتگو در حال کار است؛ بعد از پایانش حذفش کن")
    root = runner.workspace_root(run.pk)
    run.delete()  # events, messages, assets and agent threads go with it; resume versions do not
    shutil.rmtree(root, ignore_errors=True)


def ensure_seed() -> None:
    """First time only: the sample profile.md of MD2PDF becomes DRAFT v1 and its pictures become the library.
    ResumeSettings.seeded makes it once for good: deleting every version never brings the sample back."""
    row, _ = ResumeSettings.objects.get_or_create(pk=1)
    if row.seeded:
        return
    if ResumeVersion.objects.exists():
        ResumeSettings.objects.filter(pk=1).update(seeded=True)
        return
    try:
        with transaction.atomic():
            ids: dict[str, str] = {}
            for p in sorted((kit.KIT / "images").glob("*.jpg")):
                im = add_image(p.read_bytes(), caption=p.stem.replace("-", " "))
                ids[f"assets/images/{p.name}"] = im.asset_id
            text = (kit.KIT / "profile.md").read_text(encoding="utf-8")
            for path, asset_id in ids.items():
                text = text.replace(path, asset_id)
            create_draft(
                text,
                source=SRC.IMPORT,
                note="نمونه‌ی اولیه‌ی MD2PDF؛ پیش از تایید، متن و آمار را بازبینی کن",
            )
            ResumeSettings.objects.filter(pk=1).update(seeded=True)
    except IntegrityError:
        return  # another request seeded at the same moment


# ------------------------------------------------------------------ resume chats
def new_chat() -> Run:
    ensure_seed()
    run = Run.objects.create(
        workflow="resume",
        title=f"رزومه {timezone.localtime():%m/%d %H:%M}",
        status=Run.Status.DONE,
        skills=skill_runtime.snapshot(),
    )
    RunMessage.objects.create(run=run, role="assistant", content=GREETING)
    return run


def sync_run(run_id) -> None:
    """Every library picture becomes an Asset of this chat, so look / view_image / list_assets work."""
    root = runner.workspace_root(run_id)
    (root / "assets").mkdir(parents=True, exist_ok=True)
    have = set(Asset.objects.filter(run_id=run_id).values_list("asset_id", flat=True))
    for im in ResumeImage.objects.exclude(asset_id__in=have):
        rel = f"assets/{im.asset_id}{Path(im.file).suffix}"
        dst = root / rel
        if not dst.exists():
            try:
                os.link(image_path(im), dst)
            except OSError:
                shutil.copyfile(image_path(im), dst)
        Asset.objects.create(
            run_id=run_id,
            asset_id=im.asset_id,
            path=rel,
            sha256=im.sha256,
            mime=im.mime,
            width=im.width,
            height=im.height,
            size_bytes=im.size_bytes,
            source_url=f"https://resume.local/{im.asset_id}",
            caption=im.caption,
            meta=im.meta,
            found_by="resume",
        )


def import_used(run_id, text: str) -> None:
    """Pictures this chat received or found and the resume now uses go to the library (same id, same bytes)."""
    root = runner.workspace_root(run_id)
    used = set(ID_RE.findall(text)) - library_ids()
    for a in Asset.objects.filter(run_id=run_id, asset_id__in=used, mime__in=RASTER):
        data = (root / a.path).read_bytes()
        if hashlib.sha256(data).hexdigest()[:8] != a.asset_id.removeprefix("img_"):
            continue  # not the processed bytes: never invent an id
        store_image(
            a.asset_id,
            data,
            ext=Path(a.path).suffix.lstrip("."),
            mime=a.mime,
            width=a.width,
            height=a.height,
            meta=a.meta,
            caption=a.caption,
        )


def prepare(run_id) -> tuple[ResumeVersion | None, str]:
    """Start of a chat turn: library pictures visible, working copy = the newest version (or the starter)."""
    ensure_seed()
    sync_run(run_id)
    base = latest()
    written = normalize(base.body if base else starter())
    f = runner.workspace_root(run_id) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(written, encoding="utf-8")
    return base, written


def finish(run_id, base: ResumeVersion | None, written: str, summary: str) -> str:
    """End of a turn that ended normally. Returns one Persian line for the reply ('' = nothing changed)."""
    f = runner.workspace_root(run_id) / FILE
    text = normalize(f.read_text(encoding="utf-8")) if f.is_file() else written
    if text == written:
        return ""
    import_used(run_id, text)
    try:
        v = create_draft(
            text,
            source=SRC.AGENT,
            note=" ".join(summary.split())[:300],
            run_id=run_id,
            base_number=base.number if base else None,
        )
    except LintError as exc:
        return "پیش‌نویس ساخته نشد؛ رزومه هنوز این مشکل‌ها را دارد: " + "؛ ".join(exc.problems[:3])
    except ResumeError as exc:
        return f"تغییر ذخیره نشد: {exc}"
    return f"پیش‌نویس نسخه‌ی {v.number} ساخته شد؛ در صفحه‌ی رزومه پیش‌نمایشش را ببین و تایید یا رد کن."


# ------------------------------------------------------------------ PDF and page pictures
PAGE_SCALE, THUMB_W, JPEG_Q = (
    1.6,
    420,
    88,
)  # 1.0 = 72 dpi; changing them means deleting media/resume/pages
PUBLIC_SCALE, PUBLIC_Q, PUBLIC_THUMB_W = (
    2.0,
    80,
    420,
)  # changing them means deleting media/resume/public
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def prune_cache() -> None:
    cutoff = time.time() - PDF_KEEP_DAYS * 86400
    for p in kit.pdf_dir().glob("*.pdf"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
    for base_dir in (kit.pages_dir(), kit.public_dir()):
        for d in base_dir.glob("*"):
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)


def cache_key(version: ResumeVersion, theme: str) -> str:
    """One key for the PDF and its page pictures: (text, theme, look of the kit)."""
    if theme not in kit.THEMES:
        raise ResumeError("قالب ناشناخته است")
    return hashlib.sha256(f"{version.sha256}:{theme}:{kit.digest()}".encode()).hexdigest()[:24]


def _lock(key: str) -> threading.Lock:
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _pdf(version: ResumeVersion, theme: str, key: str) -> Path:
    """The caller holds the lock of `key`."""
    out = kit.pdf_dir() / f"{key}.pdf"
    if not out.is_file():
        data = kit.render_pdf(version.body, theme, image_map())
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(f"{out.name}.{uuid.uuid4().hex[:8]}.tmp")
        tmp.write_bytes(data)
        tmp.replace(out)
        prune_cache()
    return out


def pdf_for(version: ResumeVersion, theme: str) -> Path:
    """The PDF of one version in one theme (a download); cached on disk."""
    key = cache_key(version, theme)
    with _lock(key):
        return _pdf(version, theme, key)


def _rasterize(pdf: Path, out: Path) -> None:
    """pages/<n>.jpg for every page, thumb.jpg for page 1; pages.json is written LAST (= done)."""
    tmp = out.with_name(f"{out.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf))
    try:
        count = len(doc)
        for i in range(count):
            page = doc[i]
            im = page.render(scale=PAGE_SCALE).to_pil().convert("RGB")
            page.close()
            im.save(tmp / f"{i + 1}.jpg", "JPEG", quality=JPEG_Q)
            if i == 0:
                small = im.copy()
                small.thumbnail((THUMB_W, THUMB_W * 2))
                small.save(tmp / "thumb.jpg", "JPEG", quality=82)
    finally:
        doc.close()
    (tmp / "pages.json").write_text(json.dumps({"pages": count}), encoding="utf-8")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.replace(out)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)


def build(version: ResumeVersion, theme: str) -> tuple[str, int]:
    """-> (key, page count). The PDF and its page pictures are built once per key, however many requests ask."""
    key = cache_key(version, theme)
    out = kit.pages_dir() / key
    with _lock(key):
        if not (out / "pages.json").is_file():
            _rasterize(_pdf(version, theme, key), out)
        return key, json.loads((out / "pages.json").read_text(encoding="utf-8"))["pages"]


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _rasterize_public(pdf: Path, out: Path) -> None:
    """Build WebP pages + thumb + bundle.json (written last) for FaraBakhsh public resume."""
    tmp = out.with_name(f"{out.name}.{uuid.uuid4().hex[:8]}.tmp")
    tmp.mkdir(parents=True, exist_ok=True)
    pages_meta = []
    thumb_meta = None
    doc = pdfium.PdfDocument(str(pdf))
    try:
        for i in range(len(doc)):
            page = doc[i]
            im = page.render(scale=PUBLIC_SCALE).to_pil().convert("RGB")
            page.close()
            pfile = tmp / f"{i + 1}.webp"
            im.save(pfile, "WEBP", quality=PUBLIC_Q, method=6)
            pages_meta.append(
                {
                    "name": pfile.name,
                    "sha256": _file_sha256(pfile),
                    "size": pfile.stat().st_size,
                    "w": im.size[0],
                    "h": im.size[1],
                }
            )
            if i == 0:
                small = im.copy()
                small.thumbnail((PUBLIC_THUMB_W, PUBLIC_THUMB_W * 2))
                tfile = tmp / "thumb.webp"
                small.save(tfile, "WEBP", quality=PUBLIC_Q, method=6)
                thumb_meta = {
                    "name": tfile.name,
                    "sha256": _file_sha256(tfile),
                    "size": tfile.stat().st_size,
                    "w": small.size[0],
                    "h": small.size[1],
                }
    finally:
        doc.close()
    (tmp / "bundle.json").write_text(
        json.dumps({"thumb": thumb_meta, "pages": pages_meta}), encoding="utf-8"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.replace(out)
    except OSError:
        shutil.rmtree(tmp, ignore_errors=True)


def _read_bundle(out: Path, *, pdf: Path) -> dict:
    meta = json.loads((out / "bundle.json").read_text(encoding="utf-8"))
    thumb = {**meta["thumb"], "path": out / meta["thumb"]["name"]}
    pages = [{**p, "path": out / p["name"]} for p in meta["pages"]]
    return {
        "pdf": {"path": pdf, "sha256": _file_sha256(pdf), "size": pdf.stat().st_size},
        "thumb": thumb,
        "pages": pages,
    }


def public_bundle(version: ResumeVersion, theme: str) -> dict:
    """{pdf:{path,sha256,size}, thumb:{...,w,h}, pages:[{path,sha256,size,w,h}]}; cached on disk."""
    key = cache_key(version, theme)
    out = kit.public_dir() / key
    with _lock(key):
        pdf = _pdf(version, theme, key)
        if not (out / "bundle.json").is_file():
            _rasterize_public(pdf, out)
        return _read_bundle(out, pdf=pdf)
