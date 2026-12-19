"""Versions, pictures and PDFs of the company resume. The ONLY writer of ResumeVersion / ResumeImage."""

import hashlib
import os
import re
import shutil
import time
from pathlib import Path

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
    """The version the next change starts from: the draft waiting for the user, else the published one."""
    return draft() or published()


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
    for run in Run.objects.filter(workflow="resume", busy=True):
        runner.heal_busy(run)  # a chat thread that died with the server must not lock the page
    return Run.objects.filter(workflow="resume", busy=True).exists()


def ensure_idle() -> None:
    if chat_busy():
        raise ResumeError("یک گفتگوی رزومه در حال کار است؛ بعد از پایانش دوباره تلاش کن")


# ------------------------------------------------------------------ versions
def _next_number() -> int:
    return (ResumeVersion.objects.aggregate(m=Max("number"))["m"] or 0) + 1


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


def ensure_seed() -> None:
    """First time: the sample profile.md of MD2PDF becomes DRAFT v1 and its pictures become the library."""
    if ResumeVersion.objects.exists():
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


def prepare(run_id) -> ResumeVersion:
    """Start of a chat turn: library pictures visible, working copy = the newest version."""
    ensure_seed()
    sync_run(run_id)
    cur = latest()
    f = runner.workspace_root(run_id) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(cur.body, encoding="utf-8")
    return cur


def finish(run_id, base: ResumeVersion, summary: str) -> str:
    """End of a turn that ended normally. Returns one Persian line for the reply ('' = nothing changed)."""
    f = runner.workspace_root(run_id) / FILE
    text = normalize(f.read_text(encoding="utf-8")) if f.is_file() else base.body
    if sha(text) == base.sha256:
        return ""
    import_used(run_id, text)
    try:
        v = create_draft(
            text,
            source=SRC.AGENT,
            note=" ".join(summary.split())[:300],
            run_id=run_id,
            base_number=base.number,
        )
    except LintError as exc:
        return "پیش‌نویس ساخته نشد؛ رزومه هنوز این مشکل‌ها را دارد: " + "؛ ".join(exc.problems[:3])
    except ResumeError as exc:
        return f"تغییر ذخیره نشد: {exc}"
    return f"پیش‌نویس نسخه‌ی {v.number} ساخته شد؛ در صفحه‌ی رزومه پیش‌نمایشش را ببین و تایید یا رد کن."


# ------------------------------------------------------------------ PDF
def prune_pdfs() -> None:
    cutoff = time.time() - PDF_KEEP_DAYS * 86400
    for p in kit.pdf_dir().glob("*.pdf"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)


def pdf_for(version: ResumeVersion, theme: str) -> Path:
    """The PDF of one version in one theme; cached on disk by (text, theme, look of the kit)."""
    if theme not in kit.THEMES:
        raise ResumeError("قالب ناشناخته است")
    key = hashlib.sha256(f"{version.sha256}:{theme}:{kit.digest()}".encode()).hexdigest()[:24]
    out = kit.pdf_dir() / f"{key}.pdf"
    if out.is_file():
        return out
    data = kit.render_pdf(version.body, theme, image_map())
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(out)
    prune_pdfs()
    return out
