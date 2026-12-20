# فاز ۳۸: بریف اصلاحی رزومه (حذف، پیش‌نمایش صفحه‌ای و قالب‌ها)

متن این بریف را عیناً در `docs/phases/phase-38-resume-fixes.md` بگذار.

## ریشه‌ی مشکل‌ها

| مشکل | ریشه |
| --- | --- |
| حذف گفتگو، نسخه و تصویر ممکن نیست | هیچ‌جا حذف نوشته نشده است. تصویرها به نسخه‌ها وصل‌اند و `ensure_seed` هر بار که نسخه‌ای نباشد نمونه را دوباره می‌سازد، پس حذف همه‌چیز هم بی‌اثر می‌شد. |
| ویرایشگر در اسکرین‌شات خالی است | `latest()` بعد از ردکردن تنها نسخه `None` می‌دهد. اگر در آن حالت گفتگو شروع شود، `prepare` روی `cur.body` با `AttributeError` می‌ترکد. این یک باگ واقعی است. |
| دانلود خودکار PDF هنگام ورود یا رفرش | سرور باگ ندارد (هدر `inline` است). IDM هر پاسخ `application/pdf` را حتی داخل `<iframe>` می‌گیرد و کادر خالی می‌ماند. باکس خالی بزرگ در اسکرین‌شات همین است. وابستگی پیش‌نمایش به نمایشگر PDF مرورگر یک ضعف طراحی بود. |
| پیش‌نمایش قالب‌ها و رزومه نیست | دکمه‌های قالب فقط متن‌اند و پیش‌نمایش همان iframe خالی است. |

راه‌حل: پیش‌نمایش با **عکس صفحه‌ها** (JPEG). PDF را `pypdfium2` به صفحه‌ها تبدیل می‌کند و روی دیسک کش می‌شود. PDF فقط با کلیک «دانلود» می‌آید. قالب‌ها هم کارت با جلد واقعی همین رزومه می‌شوند.

## قوانین سخت (ضد اضافه‌کاری، فقط برای همین فاز)

1. فقط چیزی بساز که این سند می‌گوید. مدل، فیلد، endpoint، صفحه، ابزار، کتابخانه و تست خارج از سند ممنوع است. تنها وابستگی تازه `pypdfium2` است و تنها migration یک migration از `apps/resume` (دو فیلد `ResumeSettings`).
2. به `apps/resume/md2pdf/` (قالب‌ها، CSS، فونت‌ها، `document.html`) و به `panel.js` دست نزن. کتابخانه‌ی JS تازه ممنوع است.
3. مسیر عمومی تازه ممنوع است (قاعده‌ی ۵۴). همه‌ی مسیرهای تازه پشت ورود پنل‌اند.
4. ایجنت ابزار حذف نمی‌گیرد. حذف فقط view پنل است.
5. فقط تست‌های گام ۹. هر `read_text`/`write_text`/`open` متنی `encoding="utf-8"` صریح دارد.
6. هیچ بخشی به بعد موکول نمی‌شود. اگر امضای کدی با کد واقعی نخواند، کد واقعی را بخوان و کوچک‌ترین سازگاری را بده.
7. آخر کار: `make lint && make test && uv run python manage.py doctor`، سپس STATUS.md و commit با پیام `phase-38: resume fixes`.

## تصمیم‌های قطعی

- **حذف نسخه:** هر نسخه به‌جز `published` قابل حذف است، از جمله draft و rejected. برای حذف نسخه‌ی منتشرشده باید اول نسخه‌ی دیگری را منتشر کرد.
- **شماره‌ی نسخه هرگز دوباره استفاده نمی‌شود.** `ResumeSettings.last_number` بیشینه‌ی شماره‌ی استفاده‌شده را نگه می‌دارد.
- **نمونه‌ی اولیه فقط یک‌بار seed می‌شود.** `ResumeSettings.seeded` این را تضمین می‌کند و حذف همه‌چیز آن را برنمی‌گرداند.
- **وقتی هیچ نسخه‌ای نیست**، رزومه از یک `starter()` شروع می‌شود (ویرایشگر و گفتگو). وقتی همه‌ی نسخه‌ها ردشده‌اند، `latest()` جدیدترین نسخه‌ی ردنشده و در نبودش جدیدترین نسخه است.
- **تصویر «استفاده‌شده»** یعنی شناسه‌اش در متن هر نسخه‌ای با هر وضعیتی هست. تصویر استفاده‌شده حذف نمی‌شود و دلیلش (شماره‌ی نسخه‌ها) زیرش نوشته می‌شود. با حذف آن نسخه‌ها آزاد می‌شود. یک دکمه هم همه‌ی بی‌استفاده‌ها را یک‌جا پاک می‌کند.
- **حذف تصویر** نسخه‌های هم‌شناسه‌ی `found_by="resume"` را از گفتگوهای رزومه هم پاک می‌کند تا گفتگوی قدیمی آن را برنگرداند.
- **حذف گفتگو:** `Run` (با رویدادها، پیام‌ها و رشته‌ها به‌صورت cascade) و پوشه‌ی workspace پاک می‌شود. نسخه‌های رزومه دست‌نخورده می‌مانند.
- **قفل:** حذف نسخه، حذف تصویر و حذف گفتگو مثل تایید و رد، وقتی گفتگوی رزومه `busy` است رد می‌شوند. حذف گفتگو فقط خودِ همان گفتگو را می‌سنجد.
- **پیش‌نمایش:** برای هر (نسخه، قالب) یک بار PDF و عکس صفحه‌ها با یک قفل ساخته می‌شود. صفحه‌ها عکس‌های ثابت و کش‌پذیرند. کارت‌های قالب، جلد (صفحه‌ی ۱) همین رزومه در آن قالب‌اند.
- **PDF** همیشه `attachment` است. `<iframe>` و `<embed>` ممنوع است.

## گام ۱ — وابستگی

```bash
uv add "pypdfium2>=4.30"
```

`uv.lock` را commit کن. در `apps/core/management/commands/doctor.py` به `PACKAGES` اضافه کن: `"pypdfium2"`.

## گام ۲ — مدل و migration

در `apps/resume/models.py` کلاس `ResumeSettings` را جایگزین کن:

```python
class ResumeSettings(models.Model):  # singleton: pk=1
    default_theme = models.CharField(max_length=30, default="architectural-navy")
    seeded = models.BooleanField(
        default=False
    )  # the sample was offered once; deleting everything never brings it back
    last_number = models.PositiveIntegerField(
        default=0
    )  # highest version number ever used: numbers are never reused
```

```bash
uv run python manage.py makemigrations resume
uv run python manage.py migrate
```

migration را commit کن. روی دیتابیس فعلی تو، `seeded` در اولین `ensure_seed` خودش `True` می‌شود چون نسخه وجود دارد. `last_number` با اولین حذف نسخه پر می‌شود.

## گام ۳ — `apps/resume/kit.py`

بعد از تابع `work_dir()` اضافه کن:

```python
def pages_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "pages"
```

## گام ۴ — `apps/resume/service.py`

**۱) importها.** `import json` و `import threading` را به بلوک stdlib اضافه کن (به ترتیب الفبا). بعد از `from django.utils import timezone` این را اضافه کن:

```python
import pypdfium2 as pdfium
```

**۲) `latest()` را جایگزین کن و بعدش `starter()` را اضافه کن:**

```python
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
```

**۳) `_next_number()` را جایگزین کن:**

```python
def _next_number() -> int:
    """Numbers are never reused, even after the newest version was deleted."""
    row, _ = ResumeSettings.objects.get_or_create(pk=1)
    top = ResumeVersion.objects.aggregate(m=Max("number"))["m"] or 0
    n = max(row.last_number, top) + 1
    ResumeSettings.objects.filter(pk=1).update(last_number=n)
    return n
```

**۴) `ensure_seed()` را جایگزین کن:**

```python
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
```

**۵) بعد از `restore()` این بلوک را اضافه کن (حذف نسخه، تصویر و گفتگو):**

```python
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


def image_usage() -> dict[str, list[int]]:
    """asset_id -> numbers of the versions (any status) whose text uses it."""
    out: dict[str, list[int]] = {}
    for number, body in ResumeVersion.objects.values_list("number", "body"):
        for asset_id in set(ID_RE.findall(body)):
            out.setdefault(asset_id, []).append(number)
    return out


def image_rows() -> list[dict]:
    usage = image_usage()
    return [
        {"im": im, "used": sorted(usage.get(im.asset_id, []))} for im in ResumeImage.objects.all()
    ]


def _drop_image(im: ResumeImage) -> None:
    # the chats' own copies (made by sync_run) go too, so that no old chat can bring the picture back
    copies = Asset.objects.filter(run__workflow="resume", found_by="resume", asset_id=im.asset_id)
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
        nums = "، ".join(str(n) for n in sorted(used))
        raise ResumeError(f"این تصویر در نسخه‌ی {nums} استفاده شده؛ اول آن نسخه‌ها را حذف کن")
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
```

**۶) `prepare` و `finish` را جایگزین کن** (حالت بدون نسخه را هم پوشش می‌دهند):

```python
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
```

**۷) بخش `# PDF` را کامل جایگزین کن** (از `def prune_pdfs` تا آخر فایل):

```python
# ------------------------------------------------------------------ PDF and page pictures
PAGE_SCALE, THUMB_W, JPEG_Q = (
    1.6,
    420,
    88,
)  # 1.0 = 72 dpi; changing them means deleting media/resume/pages
_LOCKS: dict[str, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def prune_cache() -> None:
    cutoff = time.time() - PDF_KEEP_DAYS * 86400
    for p in kit.pdf_dir().glob("*.pdf"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)
    for d in kit.pages_dir().glob("*"):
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
        tmp = out.with_suffix(".tmp")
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
    tmp = out.with_name(out.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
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
    shutil.rmtree(out, ignore_errors=True)
    tmp.replace(out)


def build(version: ResumeVersion, theme: str) -> tuple[str, int]:
    """-> (key, page count). The PDF and its page pictures are built once per key, however many requests ask."""
    key = cache_key(version, theme)
    out = kit.pages_dir() / key
    with _lock(key):
        if not (out / "pages.json").is_file():
            _rasterize(_pdf(version, theme, key), out)
        return key, json.loads((out / "pages.json").read_text(encoding="utf-8"))["pages"]
```

## گام ۵ — `apps/resume/agent.py`

۱) در `GUIDE` زیر «HOW YOUR WORK IS KEPT SAFE»، جمله‌ی اول بولت اول را عوض کن:

- قبل: `At the start of every task the file resume/resume.md is rewritten from the newest version.`
- بعد: `At the start of every task the file resume/resume.md is rewritten from the newest version (or from a short STARTER when the user deleted every version: then write the whole resume from the inputs).`

۲) تابع `turn` را جایگزین کن:

```python
def turn(run: Run, task: str, *, generate=None) -> AgentResult:
    """One chat turn. The caller (orchestrator_chat.run_turn) owns busy, errors and the RunMessages."""
    base, written = service.prepare(run.pk)
    bundle = skill_runtime.for_run(run.pk, "resume")
    ctx = Ctx(
        run.pk,
        AGENT,
        Workspace(
            runner.workspace_root(run.pk), SCOPES["resume"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate, "skills": bundle.allowed, "inputs": run_inputs(run.pk)},
    )
    where = (
        f"version {base.number} ({base.status})"
        if base
        else "a STARTER skeleton (no version exists: the user deleted them all); write the whole resume"
    )
    header = (
        f"WORKING COPY: {service.FILE} = {where}, rewritten just now.\n"
        f"VERSIONS (newest first):\n{versions_text() or '(none)'}\n\n"
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=system_prompt() + bundle.system,
        task=header + task,
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=FINALIZE,
        images=IMAGES_ORCHESTRATOR,
    )
    if line := service.finish(run.pk, base, written, res.text):
        res.text = f"{res.text.strip()}\n\n{line}".strip()
    return res
```

## گام ۶ — `apps/panel/views_resume.py` (کل فایل را جایگزین کن)

```python
"""Company resume (rules 56-58 of CLAUDE.md): the page, versions, manual edit, picture library, previews, PDF, chats."""

import re
from pathlib import Path

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.llm.models import Profile
from apps.panel import setup
from apps.panel.htmx import toast
from apps.panel.views import staff
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.workflows import uploads
from apps.workflows.guards import failure_text
from apps.workflows.models import Run

KEY = re.compile(r"[0-9a-f]{24}")
PAGE_NAME = re.compile(r"(?:\d{1,3}|thumb)\.jpg")


def _num(value) -> int | None:
    return int(value) if value and str(value).isdigit() else None


def _refuse(text: str, kind: str = "warning"):
    resp = toast(HttpResponse(status=409), text, kind)
    resp["HX-Reswap"] = "none"  # a 409 body would otherwise replace the swap target
    return resp


def _version(number) -> ResumeVersion | None:
    if (n := _num(number)) is not None and (v := ResumeVersion.objects.filter(number=n).first()):
        return v
    return service.published() or service.latest()


def _main_ctx(*, show=None, theme=None) -> dict:
    theme = theme if theme in kit.THEMES else service.default_theme()
    return {
        "published": service.published(),
        "draft": service.draft(),
        "shown": _version(show),
        "theme": theme,
        "default_theme": service.default_theme(),
        "themes": kit.THEMES,
        "versions": list(ResumeVersion.objects.all()[:50]),
        "busy": service.chat_busy(),
    }


def _editor_ctx(text=None, base=None) -> dict:
    cur = service.latest()
    return {
        "editor_text": text if text is not None else (cur.body if cur else service.starter()),
        "base": base if base is not None else (cur.number if cur else ""),
    }


def _readiness() -> dict:
    p = Profile.objects.filter(slug="resume", is_active=True).first()
    return {"ready": bool(p) and setup.profile_ready(p)[0]}


def _chats_ctx() -> dict:
    return {"chats": list(Run.objects.filter(workflow="resume")[:20]), **_readiness()}


def _images_ctx() -> dict:
    return {"rows": service.image_rows()}


def _reply(request, text: str = "", kind: str = "success", *, show=None, theme=None, images=False):
    """The main block. images=True also refreshes the picture library (what is 'used' just changed)."""
    ctx = _main_ctx(show=show, theme=theme)
    if images:
        ctx.update(_images_ctx())
    template = "panel/_resume_oob.html" if images else "panel/_resume_main.html"
    resp = render(request, template, ctx)
    return toast(resp, text, kind) if text else resp


@staff
def resume(request):
    service.ensure_seed()
    ctx = _main_ctx(show=request.GET.get("v"), theme=request.GET.get("theme"))
    ctx.update(page="resume", **_chats_ctx(), **_images_ctx(), **_editor_ctx())
    return render(request, "panel/resume.html", ctx)


@staff
def resume_main(request):
    service.ensure_seed()
    return _reply(request, show=request.GET.get("v"), theme=request.GET.get("theme"))


def _target(request) -> tuple[ResumeVersion, str]:
    version = _version(request.GET.get("v"))
    theme = request.GET.get("theme") or service.default_theme()
    if version is None or theme not in kit.THEMES:
        raise Http404
    return version, theme


@staff
def resume_preview(request):
    """The resume as page pictures (the real PDF layout). The block shows the reason when the build fails."""
    version, theme = _target(request)
    try:
        key, pages = service.build(version, theme)
    except Exception as exc:  # noqa: BLE001  (the block must show the reason, not stay empty)
        ctx = {"error": failure_text(exc, "resume preview"), "v": version.number, "theme": theme}
        return render(request, "panel/_resume_preview.html", ctx)
    names = [f"{n}.jpg" for n in range(1, pages + 1)]
    return render(request, "panel/_resume_preview.html", {"key": key, "names": names})


@staff
def resume_thumb(request):
    """Cover of the resume in one theme (card of the theme picker)."""
    version, theme = _target(request)
    try:
        key, _ = service.build(version, theme)
    except Exception as exc:  # noqa: BLE001
        failure_text(exc, "resume thumb")
        return HttpResponse(status=502)
    resp = FileResponse(open(kit.pages_dir() / key / "thumb.jpg", "rb"), content_type="image/jpeg")
    resp["Cache-Control"] = "private, max-age=600"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
def resume_page(request, key, name):
    if not (KEY.fullmatch(key) and PAGE_NAME.fullmatch(name)):
        raise Http404
    path = kit.pages_dir() / key / name
    if not path.is_file():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type="image/jpeg")
    resp["Cache-Control"] = (
        "private, max-age=31536000, immutable"  # the key is the hash of what it shows
    )
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
def resume_pdf(request):
    """Only a download. The preview is page pictures: a PDF in an <iframe> is grabbed by download managers."""
    service.ensure_seed()
    version, theme = _target(request)
    try:
        path = service.pdf_for(version, theme)
    except Exception as exc:  # noqa: BLE001
        return HttpResponse(
            f"ساخت PDF ناموفق بود:\n{failure_text(exc, 'resume pdf')}",
            status=502,
            content_type="text/plain; charset=utf-8",
        )
    resp = FileResponse(
        open(path, "rb"),
        content_type="application/pdf",
        as_attachment=True,
        filename=f"farabakhsh-resume-v{version.number}-{theme}.pdf",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_theme(request):
    try:
        service.set_default_theme(request.POST.get("theme", ""))
    except service.ResumeError as exc:
        return _refuse(str(exc), "error")
    return _reply(
        request,
        "قالب پیش‌فرض عوض شد",
        show=request.POST.get("v"),
        theme=request.POST.get("theme"),
    )


@staff
@require_POST
def resume_version_action(request, number, action):
    try:
        if action == "approve":
            v = service.publish(number)
            return _reply(request, f"نسخه‌ی {v.number} منتشر شد", show=v.number)
        if action == "reject":
            service.reject(number, request.POST.get("feedback", ""))
            return _reply(request, "پیش‌نویس رد شد", "info")
        if action == "restore":
            v = service.restore(number)
            msg = f"نسخه‌ی {number} به‌عنوان پیش‌نویس تازه (نسخه‌ی {v.number}) برگشت"
            return _reply(request, msg, show=v.number, images=True)
        if action == "delete":
            service.delete_version(number)
            return _reply(request, f"نسخه‌ی {number} حذف شد", "info", images=True)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    raise Http404


@staff
@require_POST
def resume_save(request):
    text, base = request.POST.get("body", ""), request.POST.get("base", "")
    note = request.POST.get("note", "").strip()[:200]
    try:
        v = service.save_manual(text, _num(base), note)
    except service.LintError as exc:
        ctx = {**_editor_ctx(text, base), "problems": exc.problems}
        return render(request, "panel/_resume_editor.html", ctx)
    except service.ResumeError as exc:
        return render(
            request, "panel/_resume_editor.html", {**_editor_ctx(text, base), "error": str(exc)}
        )
    ctx = {**_editor_ctx(), **_main_ctx(show=v.number), **_images_ctx(), "oob": True}
    resp = render(request, "panel/_resume_editor.html", ctx)
    return toast(resp, f"پیش‌نویس نسخه‌ی {v.number} ساخته شد", "success")


@staff
@require_POST
def resume_image_upload(request):
    added, errors = 0, []
    for f in request.FILES.getlist("file")[:10]:
        if f.size > uploads.MAX_IMAGE:
            errors.append(f"{f.name}: بزرگ‌تر از ۱۵ مگابایت")
            continue
        try:
            service.add_image(f.read(), caption=Path(f.name).stem)
        except service.ResumeError as exc:
            errors.append(f"{f.name}: {exc}")
        else:
            added += 1
    resp = render(request, "panel/_resume_images.html", _images_ctx())
    text = f"{added} تصویر اضافه شد" + (("؛ ردشد: " + "؛ ".join(errors[:2])) if errors else "")
    kind = "error" if not added else ("warning" if errors else "success")
    return toast(resp, text, kind)


@staff
@require_POST
def resume_image_delete(request, asset_id):
    try:
        service.delete_image(asset_id)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    return toast(
        render(request, "panel/_resume_images.html", _images_ctx()), "تصویر حذف شد", "info"
    )


@staff
@require_POST
def resume_images_prune(request):
    try:
        n = service.delete_unused_images()
    except service.ResumeError as exc:
        return _refuse(str(exc))
    text = f"{n} تصویر بی‌استفاده حذف شد" if n else "تصویر بی‌استفاده‌ای نبود"
    return toast(render(request, "panel/_resume_images.html", _images_ctx()), text, "info")


@staff
def resume_image(request, asset_id):
    im = get_object_or_404(ResumeImage, asset_id=asset_id)
    path = service.image_path(im)
    if not path.is_file():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type=im.mime)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_chat_new(request):
    if not _readiness()["ready"]:
        return _refuse(
            "پروفایل «رزومه‌ساز» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار", "error"
        )
    run = service.new_chat()
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
@require_POST
def resume_chat_delete(request, pk):
    try:
        service.delete_chat(pk)
    except service.ResumeError as exc:
        return _refuse(str(exc))
    return toast(render(request, "panel/_resume_chats.html", _chats_ctx()), "گفتگو حذف شد", "info")
```

در `apps/panel/urls.py` مسیرهای رزومه را با این مجموعه‌ی کامل جایگزین کن (همان بلوک بعد از مسیرهای `leads/`):

```python
(path("resume/", views_resume.resume, name="panel-resume"),)
(path("resume/main/", views_resume.resume_main, name="panel-resume-main"),)
(path("resume/preview/", views_resume.resume_preview, name="panel-resume-preview"),)
(path("resume/thumb/", views_resume.resume_thumb, name="panel-resume-thumb"),)
(path("resume/page/<slug:key>/<str:name>", views_resume.resume_page, name="panel-resume-page"),)
(path("resume/pdf/", views_resume.resume_pdf, name="panel-resume-pdf"),)
(path("resume/theme/", views_resume.resume_theme, name="panel-resume-theme"),)
(path("resume/save/", views_resume.resume_save, name="panel-resume-save"),)
(
    path(
        "resume/versions/<int:number>/<str:action>/",
        views_resume.resume_version_action,
        name="panel-resume-version",
    ),
)
(path("resume/images/", views_resume.resume_image_upload, name="panel-resume-images"),)
(path("resume/images/prune/", views_resume.resume_images_prune, name="panel-resume-images-prune"),)
(path("resume/image/<str:asset_id>/", views_resume.resume_image, name="panel-resume-image"),)
(
    path(
        "resume/image/<str:asset_id>/delete/",
        views_resume.resume_image_delete,
        name="panel-resume-image-delete",
    ),
)
(path("resume/chat/", views_resume.resume_chat_new, name="panel-resume-chat-new"),)
(
    path(
        "resume/chat/<uuid:pk>/delete/",
        views_resume.resume_chat_delete,
        name="panel-resume-chat-delete",
    ),
)
```

## گام ۷ — قالب‌ها

**`panel/_resume_main.html`** (کل فایل را جایگزین کن):

```html
{% load panel_extras %}
<div id="resume-main" class="space-y-4"{% if oob %} hx-swap-oob="true"{% endif %}>
  {% if busy %}
  <div class="surface flex items-center gap-2 border-s-4 border-s-[var(--color-warning)] px-4 py-2.5 text-xs text-2">
    {% icon "loader" "size-4" %}یک گفتگوی رزومه در حال کار است؛ تایید، رد، بازگردانی، حذف و ذخیره‌ی دستی تا پایانش بسته‌اند.
  </div>
  {% endif %}

  {% if draft %}
  <div class="surface space-y-3 border-s-4 border-s-[var(--color-warning)] p-4">
    <div class="flex flex-wrap items-center gap-2">
      {% icon "pause" "size-4 text-warning" %}
      <h2 class="text-base font-semibold">پیش‌نویس نسخه‌ی <span class="num">{{ draft.number }}</span> منتظر تایید توست</h2>
      <span class="chip" data-s="waiting_input">{{ draft.get_source_display }}</span>
      <span class="flex-1"></span>
      <button type="button" class="btn btn-sm" hx-get="{% url 'panel-resume-main' %}?v={{ draft.number }}&amp;theme={{ theme }}" hx-target="#resume-main" hx-swap="outerHTML">{% icon "eye" %}پیش‌نمایش پیش‌نویس</button>
    </div>
    {% if draft.note %}<p class="text-sm text-2">{{ draft.note }}</p>{% endif %}
    <form class="space-y-3">
      <textarea name="feedback" rows="2" class="textarea textarea-bordered w-full text-sm" placeholder="اگر رد می‌کنی، چه چیزی عوض شود؟ (اختیاری)"></textarea>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" hx-post="{% url 'panel-resume-version' draft.number 'approve' %}" hx-target="#resume-main" hx-swap="outerHTML" hx-confirm="این نسخه به‌عنوان رزومه‌ی رسمی منتشر شود؟" hx-disabled-elt="closest form button"{% if busy %} disabled{% endif %}>{% icon "check" %}تایید و انتشار</button>
        <button type="button" class="btn btn-outline" hx-post="{% url 'panel-resume-version' draft.number 'reject' %}" hx-include="closest form" hx-target="#resume-main" hx-swap="outerHTML" hx-disabled-elt="closest form button"{% if busy %} disabled{% endif %}>{% icon "x" %}رد</button>
      </div>
    </form>
  </div>
  {% elif not published %}
  <div class="surface px-4 py-3 text-sm text-2">هنوز نسخه‌ی منتشرشده‌ای نیست.</div>
  {% endif %}

  {% if shown %}
  <div class="surface space-y-3 p-4">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h2 class="text-base font-semibold">قالب</h2>
      <div class="flex flex-wrap items-center gap-2">
        {% if theme != default_theme %}
        <button type="button" class="btn btn-sm" hx-post="{% url 'panel-resume-theme' %}" hx-vals='{"theme": "{{ theme }}", "v": "{{ shown.number }}"}' hx-target="#resume-main" hx-swap="outerHTML">پیش‌فرض کن</button>
        {% endif %}
        <a class="btn btn-sm" href="{% url 'panel-resume-pdf' %}?v={{ shown.number }}&amp;theme={{ theme }}">{% icon "download" %}دانلود PDF</a>
      </div>
    </div>
    <div class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      {% for tid, t in themes.items %}
      <button type="button" class="surface block min-w-0 p-2 text-start transition-colors hover:bg-[var(--raised)]{% if tid == theme %} ring-2 ring-[var(--color-accent)]{% endif %}" hx-get="{% url 'panel-resume-main' %}?v={{ shown.number }}&amp;theme={{ tid }}" hx-target="#resume-main" hx-swap="outerHTML">
        <img src="{% url 'panel-resume-thumb' %}?v={{ shown.number }}&amp;theme={{ tid }}" alt="{{ t.name }}" loading="lazy" class="aspect-[210/297] w-full rounded-[6px] border border-base-300 bg-[var(--raised)] object-cover">
        <div class="mt-2 flex items-center justify-between gap-1 text-xs">
          <span class="truncate">{{ t.name }}</span>
          {% if tid == default_theme %}<span class="chip" data-s="done">پیش‌فرض</span>{% endif %}
        </div>
      </button>
      {% endfor %}
    </div>
    <p class="text-xs text-3">جلد هر کارت از همین رزومه ساخته می‌شود؛ بار اول چند ثانیه طول می‌کشد و بعدش از کش می‌آید.</p>
  </div>

  <div class="text-xs text-2">در حال نمایش: نسخه‌ی <span class="num">{{ shown.number }}</span> · {{ shown.get_status_display }}</div>
  <div id="resume-preview" class="surface p-4" hx-get="{% url 'panel-resume-preview' %}?v={{ shown.number }}&amp;theme={{ theme }}" hx-trigger="load" hx-swap="innerHTML">
    <div class="flex items-center justify-center gap-2 py-16 text-sm text-2"><span class="loading loading-spinner loading-sm"></span>در حال ساخت پیش‌نمایش؛ بار اول برای هر نسخه و قالب چند ثانیه طول می‌کشد</div>
  </div>
  {% else %}
  <div class="surface px-4 py-6 text-center text-sm text-2">هیچ نسخه‌ای نیست. از «ویرایش دستی» یا یک گفتگوی رزومه شروع کن.</div>
  {% endif %}

  <div class="surface overflow-x-auto p-4">
    <h2 class="mb-3 text-base font-semibold">نسخه‌ها</h2>
    <table class="table table-sm">
      <thead><tr><th>نسخه</th><th>وضعیت</th><th>منبع</th><th>توضیح</th><th>زمان</th><th></th></tr></thead>
      <tbody>
        {% for v in versions %}
        <tr class="hover{% if shown and v.pk == shown.pk %} bg-[var(--raised)]{% endif %}">
          <td class="num mono">{{ v.number }}</td>
          <td><span class="chip" data-s="{{ v.chip }}">{{ v.get_status_display }}</span></td>
          <td class="text-xs text-2">{{ v.get_source_display }}</td>
          <td class="max-w-72 text-xs text-2">{{ v.note|truncatechars:70 }}{% if v.feedback %}<div class="text-3">بازخورد: {{ v.feedback|truncatechars:70 }}</div>{% endif %}</td>
          <td class="num text-xs text-3">{{ v.created_at|date:"m/d H:i" }}</td>
          <td class="whitespace-nowrap text-end">
            <button type="button" class="btn btn-xs" hx-get="{% url 'panel-resume-main' %}?v={{ v.number }}&amp;theme={{ theme }}" hx-target="#resume-main" hx-swap="outerHTML">نمایش</button>
            {% if v.status != "draft" %}
            <button type="button" class="btn btn-xs" hx-post="{% url 'panel-resume-version' v.number 'restore' %}" hx-target="#resume-main" hx-swap="outerHTML" hx-confirm="این نسخه به‌عنوان پیش‌نویس تازه برگردد؟"{% if busy %} disabled{% endif %}>بازگردانی</button>
            {% endif %}
            {% if v.status != "published" %}
            <button type="button" class="btn btn-xs btn-ghost text-error" hx-post="{% url 'panel-resume-version' v.number 'delete' %}" hx-target="#resume-main" hx-swap="outerHTML" hx-confirm="نسخه‌ی {{ v.number }} برای همیشه حذف شود؟"{% if busy %} disabled{% endif %}>حذف</button>
            {% endif %}
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
    <p class="mt-2 text-xs text-3">نسخه‌ی منتشرشده حذف نمی‌شود؛ برای حذفش اول نسخه‌ی دیگری را منتشر کن.</p>
  </div>
</div>
```

**`panel/_resume_oob.html`** (تازه): بلوک اصلی به‌علاوه‌ی کتابخانه‌ی تصویر به‌صورت OOB:

```html
{% include "panel/_resume_main.html" %}
{% include "panel/_resume_images.html" with images_oob=True %}
```

**`panel/_resume_preview.html`** (تازه):

```html
{% load panel_extras %}
{% if error %}
<div class="space-y-3">
  <div class="alert alert-error text-sm">{% icon "triangle-alert" "size-4" %}<span>ساخت پیش‌نمایش ناموفق بود</span></div>
  <pre class="ltr max-h-64 overflow-auto whitespace-pre-wrap text-xs">{{ error }}</pre>
  <button type="button" class="btn btn-sm" hx-get="{% url 'panel-resume-preview' %}?v={{ v }}&amp;theme={{ theme }}" hx-target="#resume-preview" hx-swap="innerHTML">{% icon "rotate-ccw" %}دوباره تلاش کن</button>
</div>
{% else %}
<div class="mx-auto flex max-w-[860px] flex-col gap-5">
  {% for name in names %}
  <figure>
    <img src="{% url 'panel-resume-page' key name %}" alt="صفحه‌ی {{ forloop.counter }}" loading="lazy" class="aspect-[210/297] w-full rounded-[6px] border border-base-300 bg-white">
    <figcaption class="num mt-1 text-center text-xs text-3">صفحه‌ی {{ forloop.counter }} از {{ names|length }}</figcaption>
  </figure>
  {% endfor %}
</div>
{% endif %}
```

**`panel/_resume_images.html`** (کل فایل را جایگزین کن):

```html
{% load panel_extras %}
<div id="resume-images" class="surface p-4"{% if images_oob or oob %} hx-swap-oob="true"{% endif %}>
  <div class="mb-3 flex items-center justify-between gap-2">
    <h2 class="text-base font-semibold">تصویرهای رزومه</h2>
    <div class="flex items-center gap-2">
      <span class="num text-xs text-3">{{ rows|length }}</span>
      <button type="button" class="btn btn-ghost btn-xs text-error" hx-post="{% url 'panel-resume-images-prune' %}" hx-target="#resume-images" hx-swap="outerHTML" hx-confirm="همه‌ی تصویرهایی که در هیچ نسخه‌ای استفاده نشده‌اند برای همیشه حذف شوند؟">{% icon "trash-2" "size-3" %}حذف بی‌استفاده‌ها</button>
    </div>
  </div>
  <form class="mb-3 flex items-center gap-2" hx-post="{% url 'panel-resume-images' %}" hx-target="#resume-images" hx-swap="outerHTML" hx-encoding="multipart/form-data" hx-disabled-elt="find button">
    <input type="file" name="file" accept=".png,.jpg,.jpeg,.webp,.gif" multiple required class="file-input file-input-bordered file-input-sm min-w-0 flex-1">
    <button class="btn btn-sm btn-primary">{% icon "upload" %}افزودن</button>
  </form>
  <p class="mb-3 text-xs text-3">شناسه‌ی زیر هر تصویر را در Markdown بنویس؛ ایجنت هم همین‌ها را می‌بیند. تصویری که در هیچ نسخه‌ای نیست حذف‌شدنی است؛ تصویر استفاده‌شده تا وقتی نسخه‌هایش هستند حذف نمی‌شود.</p>
  <div class="grid grid-cols-3 gap-2">
    {% for r in rows %}
    <div class="min-w-0">
      <img src="{% url 'panel-resume-image' r.im.asset_id %}" alt="{{ r.im.caption }}" loading="lazy" class="aspect-[4/3] w-full rounded-[6px] border border-base-300 object-cover">
      <div class="ltr mono truncate text-[11px] text-3" title="{{ r.im.caption }}">{{ r.im.asset_id }}</div>
      {% if r.used %}
      <div class="text-[11px] text-3">در نسخه‌ی <span class="num">{{ r.used|join:"، " }}</span></div>
      {% else %}
      <button type="button" class="btn btn-ghost btn-xs text-error" hx-post="{% url 'panel-resume-image-delete' r.im.asset_id %}" hx-target="#resume-images" hx-swap="outerHTML" hx-confirm="این تصویر برای همیشه حذف شود؟">{% icon "trash-2" "size-3" %}حذف</button>
      {% endif %}
    </div>
    {% empty %}
    <p class="col-span-3 text-xs text-3">تصویری نیست.</p>
    {% endfor %}
  </div>
</div>
```

**`panel/_resume_chats.html`** (تازه):

```html
{% load panel_extras %}
<div id="resume-chats" class="surface p-4">
  <div class="mb-3 flex items-center justify-between gap-2">
    <h2 class="text-base font-semibold">گفتگوهای رزومه</h2>
    <button type="button" class="btn btn-sm btn-primary" hx-post="{% url 'panel-resume-chat-new' %}" hx-swap="none" hx-disabled-elt="this"{% if not ready %} disabled{% endif %}>{% icon "plus" %}گفتگوی تازه</button>
  </div>
  {% if not ready %}<p class="mb-3 text-xs text-warning">پروفایل «رزومه‌ساز» آماده نیست: <span class="ltr mono">seed_models</span> را اجرا کن و در صفحه‌ی کلیدها برای مدلش کلید بگذار.</p>{% endif %}
  {% for r in chats %}
  <div class="flex items-center gap-1 rounded-[6px] px-2 py-1 hover:bg-[var(--raised)]">
    <a href="{% url 'panel-run' r.pk %}" class="min-w-0 flex-1 truncate text-sm">{{ r.title }}</a>
    {% if r.busy %}<span class="chip" data-s="running">در حال کار</span>{% endif %}
    <button type="button" class="btn btn-ghost btn-xs btn-square text-error" aria-label="حذف گفتگو" hx-post="{% url 'panel-resume-chat-delete' r.pk %}" hx-target="#resume-chats" hx-swap="outerHTML" hx-confirm="این گفتگو و فایل‌های کاری‌اش حذف شود؟ نسخه‌های رزومه دست نمی‌خورند.">{% icon "trash-2" "size-4" %}</button>
  </div>
  {% empty %}
  <p class="text-xs text-3">هنوز گفتگویی نداری. یک گفتگو شروع کن، سند یا صوت یا تصویر پیوست کن و بنویس چه چیزی عوض شود.</p>
  {% endfor %}
</div>
```

**ویرایش دو قالب موجود:**

- `panel/resume.html`: کل بلوک `<div class="surface p-4">…</div>` گفتگوها (از `<div class="mb-3 flex items-center justify-between gap-2">` تا بسته‌شدن آن `div` بعد از `{% endfor %}`) را با `{% include "panel/_resume_chats.html" %}` جایگزین کن. خط `{% include "panel/_resume_images.html" %}` همان می‌ماند.
- `panel/_resume_editor.html`: خط `{% if oob %}{% include "panel/_resume_main.html" %}{% endif %}` را با این عوض کن:

```html
{% if oob %}{% include "panel/_resume_main.html" %}{% include "panel/_resume_images.html" %}{% endif %}
```

## گام ۸ — مستندات

متن این بریف را در `docs/phases/phase-38-resume-fixes.md` بگذار.

**`CLAUDE.md`:**

- به انتهای قاعده‌ی ۵۶ اضافه کن: «حذف فقط view پنل است و فقط وقتی هیچ گفتگوی رزومه `busy` نیست. نسخه‌ی `published` حذف نمی‌شود. شماره‌ی نسخه هرگز دوباره استفاده نمی‌شود (`ResumeSettings.last_number`). نمونه‌ی اولیه فقط یک‌بار seed می‌شود (`ResumeSettings.seeded`). تصویر فقط وقتی حذف می‌شود که شناسه‌اش در متن هیچ نسخه‌ای (با هر وضعیت) نباشد. بدون نسخه، شروع کار `service.starter()` است.»
- قاعده‌ی ۵۸ را با این جایگزین کن: «پیش‌نمایش رزومه عکس صفحه‌ها (JPEG) است: PDF با `kit.render_pdf` روی `render-worker` ساخته، با `pypdfium2` به صفحه‌ها تبدیل و در `media/resume/pages/<key>/` کش می‌شود (`service.build`؛ یک ساخت برای هر کلید با قفل). PDF هرگز در `<iframe>` یا `<embed>` نمی‌آید و `/panel/resume/pdf/` همیشه `attachment` است. «آدرس رزومه» `/panel/resume/` است و مسیر عمومی تازه ممنوع است (قاعده‌ی ۵۴). هر گفتگوی رزومه یک `Run(workflow="resume")` است و فقط از `run_chat` می‌رود.»
- در «دام‌های شناخته‌شده» دام `<iframe>`/`X-Frame-Options` فاز ۳۷ را حذف کن و این را بگذار: «افزونه‌هایی مثل IDM هر پاسخ `application/pdf` را حتی داخل `<iframe>` و با `Content-Disposition: inline` می‌گیرند و کادر را خالی می‌گذارند؛ برای همین پیش‌نمایش رزومه عکس صفحه‌هاست و PDF فقط با کلیک «دانلود» می‌آید. اگر `PAGE_SCALE` یا `THUMB_W` در `service.py` عوض شد، پوشه‌ی `media/resume/pages` را پاک کن (کلید کش آن‌ها را نمی‌شمارد).»

**`docs/README.md`:** ردیف جدول فازها:

```markdown
| ۳۸ | بریف اصلاحی رزومه | حذف گفتگو، نسخه و تصویر بی‌استفاده؛ پیش‌نمایش رزومه با عکس صفحه‌ها (`pypdfium2`) به‌جای iframe؛ کارت‌های قالب با جلد واقعی؛ شروع از `starter` وقتی نسخه‌ای نیست | [phase-38](phases/phase-38-resume-fixes.md) |
```

**`docs/architecture-agents.md`:** در بخش ۱۱.۱۵ جمله‌ی «کاربر… پیش‌نمایش PDF را… می‌بیند» را با این عوض کن: «کاربر در `/panel/resume/` رزومه را به‌صورت عکس صفحه‌ها (همان چیدمان PDF) با هر یک از ۵ قالب می‌بیند، و PDF فقط دانلود است. نسخه، تصویر و گفتگو را می‌تواند حذف کند (نسخه‌ی منتشرشده و تصویر استفاده‌شده نه).»

## گام ۹ — تست‌ها

در `tests/test_resume.py` فقط این تغییرها را بده. تست دیگری ننویس.

۱) importهای بالای فایل: `from PIL import Image` و `Asset` را اضافه کن (`from apps.workflows.models import Asset, Run`).

۲) تست `test_page_pdf_and_approve_views` را **حذف** کن (دقیقاً فرض iframe را می‌سنجید) و این سه را بنویس:

```python
def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (700, 500), "#336699").save(buf, "PNG")
    return buf.getvalue()


def test_delete_version_rules(cover):
    service.create_draft(doc("یک"), source="import")
    service.publish(1)
    service.create_draft(doc("دو"), source="agent")
    with pytest.raises(service.ResumeError):  # the published version is never deleted
        service.delete_version(1)
    service.delete_version(2)  # a draft is
    v3 = service.create_draft(doc("سه"), source="user")
    assert v3.number == 3  # numbers are never reused
    service.publish(3)
    service.delete_version(1)  # superseded now
    assert [v.number for v in ResumeVersion.objects.all()] == [3]
    assert kit.lint(service.starter(), service.library_ids()) == []


def test_unused_images_and_chats_can_be_deleted_and_nothing_is_reseeded():
    service.ensure_seed()
    extra = service.add_image(png_bytes(), "extra")
    run = service.new_chat()
    service.prepare(run.pk)
    root = runner.workspace_root(run.pk)
    copy = Asset.objects.get(run_id=run.pk, asset_id=extra.asset_id)
    assert (root / copy.path).is_file()

    rows = service.image_rows()
    used_id = next(r["im"].asset_id for r in rows if r["used"])
    unused = sum(1 for r in rows if not r["used"])
    with pytest.raises(service.ResumeError):  # v1 uses it
        service.delete_image(used_id)
    assert service.delete_unused_images() == unused
    assert not Asset.objects.filter(run_id=run.pk, asset_id=extra.asset_id).exists()
    assert not (root / copy.path).exists()  # the chat's own copy went too

    service.delete_version(1)
    assert service.delete_unused_images() == len(rows) - unused
    service.ensure_seed()  # deleting everything must not bring the sample back
    assert (ResumeVersion.objects.count(), ResumeImage.objects.count()) == (0, 0)

    service.delete_chat(run.pk)
    assert not Run.objects.filter(pk=run.pk).exists() and not root.exists()


def test_preview_is_page_pictures_built_once_and_pdf_is_only_a_download(client, monkeypatch):
    calls = []

    def fake(html_file, head, foot):
        calls.append(1)
        return blank_pdf(), blank_pdf()

    monkeypatch.setattr(kit, "PDF_RENDERER", fake)
    client.force_login(get_user_model().objects.create_user("u", password="x", is_staff=True))
    page = client.get("/panel/resume/")
    assert page.status_code == 200 and b"<iframe" not in page.content and not calls

    r = client.get("/panel/resume/preview/?theme=modern-split")
    urls = re.findall(rb"/panel/resume/page/[0-9a-f]{24}/\d+\.jpg", r.content)
    assert len(urls) == 2  # blank cover + blank body
    img = client.get(urls[0].decode())
    assert img["Content-Type"] == "image/jpeg"
    assert b"".join(img.streaming_content).startswith(b"\xff\xd8\xff")

    thumb = client.get("/panel/resume/thumb/?theme=modern-split")
    assert thumb.status_code == 200 and thumb["Content-Type"] == "image/jpeg"
    pdf = client.get("/panel/resume/pdf/?theme=modern-split")
    assert "attachment" in pdf["Content-Disposition"]
    assert len(calls) == 1  # preview, thumbnail and download share ONE build
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز است.
- [ ] **روی ماشین خودت (IDM روشن):** ورود و رفرش `/panel/resume/` هیچ دانلودی شروع نمی‌کند. در Network مرورگر هیچ درخواست `/panel/resume/pdf/` نیست. کلیک روی «دانلود PDF» فایل را می‌دهد.
- [ ] **روی ماشین خودت:** پنج کارت قالب با جلد واقعی رزومه پر می‌شوند. کلیک روی هر کارت آن قالب را انتخاب و صفحه‌های پیش‌نمایش را عوض می‌کند. صفحه‌ها خوانا و هم‌چیدمان PDF دانلودشده‌اند (هدر، فوتر، گرید تصویر، جلد). اگر ساخت شکست بخورد، پیام خطا و دکمه‌ی «دوباره تلاش کن» دیده می‌شود، نه کادر خالی.
- [ ] **روی ماشین خودت:** «پیش‌فرض کن» قالب را عوض می‌کند و بعد از رفرش `/panel/resume/` با همان باز می‌شود.
- [ ] **روی ماشین خودت:** نسخه‌ی v1 ردشده را حذف کن. نسخه‌ی منتشرشده دکمه‌ی «حذف» ندارد. ۱۲ تصویر بی‌استفاده می‌شوند و با دکمه‌ی «حذف بی‌استفاده‌ها» پاک می‌شوند. زیر تصویر استفاده‌شده «در نسخه‌ی N» نوشته شده و دکمه‌ی حذف ندارد. نمونه بعد از رفرش دوباره نمی‌آید.
- [ ] **روی ماشین خودت:** گفتگوی رزومه را حذف کن؛ از فهرست و از `media/jobs/` می‌رود و نسخه‌ها می‌مانند.
- [ ] **روی ماشین خودت:** با صفر نسخه، ویرایشگر `starter` را نشان می‌دهد. بعد از آپلود یک تصویر، ذخیره‌ی دستی یک draft می‌سازد. یک گفتگوی تازه هم از `starter` شروع می‌کند و خطا نمی‌دهد. ردکردن تنها نسخه، ویرایشگر را خالی نمی‌گذارد.
- [ ] **روی ماشین خودت:** وسط کار یک گفتگو، حذف نسخه، تصویر و آن گفتگو بسته‌اند.

## دام‌ها

- اولین باز کردن صفحه پنج PDF می‌سازد (پنج کارت قالب) و `render-worker` آن‌ها را پشت‌سرهم اجرا می‌کند. کارت‌ها یکی‌یکی پر می‌شوند، و دفعه‌ی بعد همه از کش می‌آیند. هر نسخه‌ی تازه دوباره پنج ساخت دارد.
- هیچ view ایجنت `delete_*` را صدا نمی‌زند. اگر روزی ایجنت حذف خواست، اول قاعده‌ی ۵۶ را عوض کن.
- حذف همه‌ی نسخه‌ها و تصویرها رزومه را به `starter` برمی‌گرداند و `starter` بدون تصویر lint را رد می‌کند (`cover_image`). اول یک تصویر آپلود کن.
- اگر بعد از برگشت با دکمه‌ی back دکمه‌ی «گفتگوی تازه» خاکستری ماند (مثل اسکرین‌شات)، علتش بازیابی صفحه از bfcache با `hx-disabled-elt` است و به این فاز ربطی ندارد. فقط گزارشش کن.

## پایان کار (قاعده‌ی ۷)

`STATUS.md` را به‌روز کن:

- تاریخ، «فاز جاری: ۳۸ تمام، منتظر تست روی ماشین خودت» و عدد `make test`.
- یک ردیف جدول: `| ۳۸ | بریف اصلاحی رزومه | ⚠ تمام ولی مورد باز دارد | حذف نسخه، تصویر بی‌استفاده و گفتگو، ‏seeded و last_number، starter و latest بدون crash، پیش‌نمایش با عکس صفحه‌ها (pypdfium2)، کارت‌های قالب، PDF فقط دانلود |`
- موارد «روی ماشین خودت» بالا را زیر عنوان «فاز ۳۸» به لیست باز اضافه کن.

سپس commit با پیام `phase-38: resume fixes`.