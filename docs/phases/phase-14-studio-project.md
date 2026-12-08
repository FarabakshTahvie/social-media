# فاز ۱۴ — استودیو و صفحه‌ی پروژه: نقطه‌ی شروع روشن

**هدف:** کاربر بداند از کجا شروع کند. `/panel/` صفحه‌ی «پروژه‌ی جدید» است؛ می‌شود موضوع، متن یا **صوت** داد و **عکس و لوگو** پیوست کرد؛ پروژه یک صفحه‌ی واقعی دارد با گالری اسلایدها، دانلود، تایید سناریوی خوانا و گفتگو با Orchestrator.
**پیش‌نیاز:** فازهای ۱۲ و ۱۳.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- شروع ساخت اسلاید پشت `/panel/runs/` و یک `textarea` جیسون خام (`{"topic": ...}`) پنهان است و کاربر باید اسم گراف‌ها را بداند.
- هیچ‌جا نمی‌شود صوت یا تصویر داد. `transcript` مسیر مطلق فایل روی سرور می‌خواهد، و گراف `slides` اصلاً ورودی صوت یا ترنسکریپت ندارد.
- `LogoInput.upload` در `skill_author` به `MEDIA_ROOT/uploads/` اشاره می‌کند ولی هیچ view‌ای آنجا فایل نمی‌نویسد.
- رد کردن سناریو فیدبک نمی‌فرستد: `run_resume` فقط `approved` را می‌فرستد ولی گراف `feedback` را می‌خواند.
- تایید سناریو یک بلوک JSON است، و خروجی نهایی (اسلایدها) در صفحه‌ی اجرا دیده یا دانلود نمی‌شود.
- `ScenarioPackage.check_assets` هیچ‌جا صدا زده نمی‌شود.

## تصمیم‌ها

1. **یک مدل `Upload`** برای همه‌ی پیوست‌ها (در `workflows`، چون `skill_author` و گراف‌ها باید ببینندش). بایت فقط روی دیسک است؛ در state، `RunEvent` و تاریخچه فقط `upload_id` و `asset_id` می‌ماند (قاعده‌ی ۴).
2. آپلود جدا از ارسال پیام یا فرم است: `POST /panel/uploads/` فایل را اعتبارسنجی می‌کند و یک «چیپ» با `<input type="hidden" name="upload">` برمی‌گرداند. همین مکانیزم در فاز ۱۵ و ۱۶ دوباره استفاده می‌شود.
3. در شروع گراف، آپلودها به `Asset` تبدیل می‌شوند (`found_by="user"`)؛ سناریو می‌تواند به آن‌ها ارجاع بدهد و Finder برای صحنه‌هایی که تصویر کاربر دارند کاری نمی‌کند.
4. ورودی `source` (صوت یا متن) یک مسیر کوتاه را باز می‌کند: ترنسکریپت ← `ResearchBrief` ← سناریو، بدون پژوهش وب.
5. بوم از پیش‌تنظیم‌ها انتخاب می‌شود، نه عدد خام.

## قرارداد ورودی `Run` برای `slides`

```json
{
  "topic": "برج میلاد",
  "canvas": {"width": 1080, "height": 1350},
  "source": {"kind": "audio", "upload": "<uuid>", "language": "fa"},
  "refs": [{"upload": "<uuid>", "role": "logo", "name": "Acme"}]
}
```
`source.kind` یکی از `audio` یا `text` (برای `text` فیلد `text` به‌جای `upload` می‌آید و تا ۲۰۰KB). اگر `source` نباشد مسیر قبلی (پژوهش وب) اجرا می‌شود.

## مدل و ذخیره‌ی آپلود

**`apps/workflows/models.py`** (اضافه؛ `makemigrations workflows`)

```python
class Upload(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image"
        LOGO = "logo"  # SVG پاک‌سازی‌شده
        AUDIO = "audio"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    original_name = models.CharField(max_length=200)
    path = models.CharField(max_length=300)  # نسبت به MEDIA_ROOT
    mime = models.CharField(max_length=60)
    size_bytes = models.PositiveIntegerField()
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    def abspath(self):
        from pathlib import Path

        from django.conf import settings

        return Path(settings.MEDIA_ROOT) / self.path
```

**`apps/workflows/uploads.py`**

```python
"""ذخیره‌ی امن فایل کاربر. تنها راه ورود بایت کاربر به سیستم."""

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
    """پیام برای کاربر است."""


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
            data, e, w, h, _ = process_image(raw)  # اعتبارسنجی + بازکدگذاری + چرخش EXIF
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
        mime=mimetypes.guess_type(rel)[0] or "application/octet-stream",
        sha256=hashlib.sha256(data).hexdigest(),
    )
```

**`apps/workflows/assets.py`** (اضافه): تبدیل آپلود به `Asset` در workspace یک اجرا.

```python
def register_upload(run_id, root: Path, upload, *, caption: str = "") -> Asset:
    data = upload.abspath().read_bytes()
    if upload.kind == "logo":
        ext, w, h, meta, mime = (
            "svg",
            upload.width or 512,
            upload.height or 512,
            {},
            "image/svg+xml",
        )
        m = re.search(rb'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', data)
        if m:
            w, h = int(float(m.group(1))), int(float(m.group(2)))
    else:
        data, ext, w, h, meta = process_image(data)
        mime = "image/png" if ext == "png" else "image/jpeg"
    digest = hashlib.sha256(data).hexdigest()
    asset_id = f"img_{digest[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"assets/{asset_id}.{ext}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=digest,
        mime=mime,
        width=w,
        height=h,
        size_bytes=len(data),
        source_url=f"https://upload.local/{upload.id}",
        caption=caption or upload.original_name,
        meta=meta,
        found_by="user",
    )
```
(`import re` را اضافه کن.) فایل `skill_author._logo_bytes` را عوض کن تا `upload` یک **UUID آپلود** باشد: `Upload.objects.get(pk=logo["upload"]).abspath().read_bytes()`، نه نام فایل.

## تغییر گراف `slides`

**`graphs/slides.py`**

```python
class State(TypedDict, total=False):
    ...  # قبلی‌ها
    source: dict  # {"kind", "path"|"text", "language"}
    transcript: dict
    user_assets: list[dict]  # [{asset_id, role, name, aspect}] فقط متن
```

`init` آپلودها را ثبت می‌کند و مسیر صوت را می‌سازد:

```python
@node
def init(state: State, config):
    rid = _run_id(config)
    root = runner.workspace_root(rid)
    canvas = state.get("canvas") or {"width": 1080, "height": 1350}
    init_workspace(root, canvas)
    out: dict = {"canvas": canvas, "user_assets": []}
    for ref in state.get("refs", []):
        up = Upload.objects.get(pk=ref["upload"])
        a = register_upload(rid, root, up, caption=ref.get("name", ""))
        out["user_assets"].append(
            {
                "asset_id": a.asset_id,
                "role": ref.get("role", "photo"),
                "name": ref.get("name") or up.original_name,
                "aspect": round(a.width / a.height, 3),
            }
        )
    src = state.get("source")
    if src and src["kind"] == "audio":
        out["source"] = {**src, "path": str(Upload.objects.get(pk=src["upload"]).abspath())}
    return out
```
`refs` را هم به `State` اضافه کن (`refs: list[dict]`).

نود جدید `from_source` و مسیر شرطی:

```python
def route_input(state: State) -> str:
    return "from_source" if state.get("source") else "research"


@node
def from_source(state: State, config):
    rid, src = _run_id(config), state["source"]
    if src["kind"] == "audio":
        doc = transcribe_audio(
            Path(src["path"]), run_id=rid, language_hint=src.get("language", "fa")
        )
    else:
        doc = normalize_text(src["text"], src.get("language", "fa"))
    brief = generate_model(
        "search_agent",
        [
            {"role": "system", "content": prompts.BRIEF_FROM_SOURCE},
            {
                "role": "user",
                "content": f"Topic hint: {state.get('topic', '')}\n\nTRANSCRIPT:\n{doc.text[:60_000]}",
            },
        ],
        ResearchBrief,
        run_id=rid,
        agent="source",
    )
    return {"brief": brief.model_dump(), "transcript": doc.model_dump()}
```
```python
g.add_node("from_source", from_source)
# به‌جای g.add_edge("init", "research"):
g.add_conditional_edges("init", route_input, ["research", "from_source"])
g.add_edge("from_source", "scenario")
```
پرامپت جدید در `prompts.py`:

```python
BRIEF_FROM_SOURCE = """Turn the transcript into a ResearchBrief for a carousel. Use ONLY what the speaker/text
says; never add outside facts. Keep names, numbers and quotes exact. Write in the transcript's language."""
```

نود `scenario`: دارایی‌های کاربر را به مدل بده و ارجاع نامعتبر را بیانداز:

```python
ua = state.get("user_assets", [])
known = {a["asset_id"] for a in ua}
content = (
    f"Canvas: {state['canvas']}\nUSER ASSETS (already uploaded; reference them in scenes[].asset_ids; "
    f"logos also in design.logo_asset_ids):\n{json.dumps(ua, ensure_ascii=False)}\n"
    f"BRIEF:\n{json.dumps(state['brief'], ensure_ascii=False)}{note}"
)
...
pkg = generate_model(...)
for s in pkg.scenes:
    s.asset_ids = [a for a in s.asset_ids if a in known]
pkg.design.logo_asset_ids = [a for a in pkg.design.logo_asset_ids if a in known]
```
و در `prompts.SCENARIO` جمله‌ی «Never reference asset_ids yet» را عوض کن: «Only reference asset_ids from the USER ASSETS list; never invent ids.»

`prep_assets`: برای صحنه‌هایی که خودشان تصویر کاربر دارند need نساز:

```python
have = {s.id for s in pkg.scenes if s.asset_ids}
"needs": [... for n in pkg.asset_needs if n.scene_id not in have]
```

`fan_out`: ادغام تصویر کاربر و نتیجه‌ی Finder:

```python
own = list(s.asset_ids)  # از سناریوی تاییدشده
ids_for = list(dict.fromkeys([*own, *ids.get(s.id, [])]))
... "asset_ids": ids_for, ...
```

## فرم پروژه‌ی جدید

`GET /panel/` (نام `panel-home`، `page="home"`) و `POST /panel/new/`.

**بخش‌های صفحه:**
1. *منبع* (تب): «موضوع» (textarea ۳ خطی، پیش‌فرض)، «متن یا ترنسکریپت» (textarea بزرگ)، «فایل صوتی» (dropzone؛ `mp3/wav/m4a/aac/ogg/flac` تا ۱۸MB).
2. *ابعاد:* گزینه‌های `4:5` (۱۰۸۰×۱۳۵۰، پیش‌فرض)، `1:1`، `9:16` (۱۰۸۰×۱۹۲۰)، `16:9` (۱۹۲۰×۱۰۸۰).
3. *تصاویر و لوگو:* dropzone چندفایلی؛ هر فایل یک چیپ با پیش‌نمایش، نام قابل‌ویرایش و انتخاب «لوگو / عکس».
4. *اسکیل‌ها:* چک‌لیست اسکیل‌هایی که به ایجنت‌ها وصل‌اند (فاز ۱۶؛ تا آن موقع پنهان).
5. *سقف هزینه:* `بدون سقف`، `۳۰۰ هزار`، `۱ میلیون`، `۳ میلیون` توکن.
6. دکمه‌ی «شروع ساخت». زیر آن خلاصه‌ی پیش‌بینی‌شده: «پژوهش وب ← سناریو ← **تایید شما** ← تصاویر ← اسلایدها».
7. زیر فرم: پروژه‌های اخیر (کارت: عنوان، وضعیت، زمان، تعداد اسلاید، هزینه).
8. بالای صفحه چک‌لیست راه‌اندازی (فاز ۱۷) اگر مورد ناقصی باشد.

```python
CANVAS = {"4:5": (1080, 1350), "1:1": (1080, 1080), "9:16": (1080, 1920), "16:9": (1920, 1080)}
BUDGETS = {"": None, "300k": 300_000, "1m": 1_000_000, "3m": 3_000_000}


@staff
@require_POST
def run_new(request):
    p = request.POST
    mode = p.get("mode", "topic")
    topic = p.get("topic", "").strip()
    err = None
    data: dict = {
        "canvas": dict(zip(("width", "height"), CANVAS.get(p.get("canvas", "4:5"), CANVAS["4:5"])))
    }
    if mode == "topic" and not topic:
        err = "موضوع را بنویس"
    elif mode == "text":
        text = p.get("text", "").strip()
        if len(text.encode()) > 200_000:
            err = "متن بیشتر از ۲۰۰ کیلوبایت است؛ فایل صوتی یا بخشی از متن را بده"
        data["source"] = {"kind": "text", "text": text, "language": "fa"}
    elif mode == "audio":
        aid = p.get("audio")
        if not aid or not Upload.objects.filter(pk=aid, kind="audio").exists():
            err = "فایل صوتی را آپلود کن"
        data["source"] = {"kind": "audio", "upload": aid, "language": "fa"}
    if topic:
        data["topic"] = topic
    data["refs"] = [
        {"upload": u, "role": p.get(f"role-{u}", "photo"), "name": p.get(f"name-{u}", "")}
        for u in p.getlist("ref")
        if Upload.objects.filter(pk=u, kind__in=["image", "logo"]).exists()
    ]
    if err:
        resp = render(request, "panel/_new_form_error.html", {"error": err})
        resp["HX-Retarget"], resp["HX-Reswap"] = "#new-error", "innerHTML"
        return resp
    run = Run.objects.create(
        workflow="slides",
        title=(topic or data.get("source", {}).get("kind", "پروژه"))[:60],
        input=data,
        token_budget=BUDGETS.get(p.get("budget", "")),
        skills=skill_runtime.snapshot(p.getlist("skill") or None) if HAS_SKILLS else [],
    )
    runner.start(run.id)
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp
```
(`HAS_SKILLS` و `skills=` در فاز ۱۶ فعال می‌شوند؛ تا آن موقع این خط را حذف کن.)

**آپلود:** `POST /panel/uploads/` (`file`) ← `store_upload` ← چیپ `_upload_chip.html`؛ خطا با `toast(resp, str(exc), "error")` و وضعیت 422 (htmx آن را swap نمی‌کند، toast کافی است). `GET /panel/uploads/<uuid>/` فایل را سرو می‌کند (فقط staff، `X-Content-Type-Options: nosniff` و `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox` مثل `skill_file`).

## صفحه‌ی پروژه (`run_detail`)

**چیدمان (دسکتاپ):** هدر پروژه (عنوان، وضعیت، لغو، دانلود)، نوار تله‌متری، مراحل (stepper)، و زیر آن دو ستون: **چپ (۷/۱۲)** گالری اسلایدها یا کارت تایید، **راست (۵/۱۲)** گفتگوی Orchestrator (چسبیده). پایین: «جزئیات اجرا» (تایم‌لاین قبلی) در `<details>`، باز در حین اجرا و بسته بعد از پایان. موبایل: همه زیر هم، چت بعد از گالری.

**نوار تله‌متری** (سیگنیچر): `فراخوانی مدل · توکن ورودی · توکن خروجی · کش‌شده (٪ ورودی) · هزینه‌ی تخمینی`؛ کلاس `num mono`.

**مراحل:** هفت مرحله از روی آخرین `node_end`.

```python
STAGES = ["آماده‌سازی", "پژوهش یا منبع", "سناریو", "تایید شما", "تصاویر", "ساخت اسلاید", "تمام"]
ACTIVE_AFTER = {  # آخرین نود تمام‌شده ← مرحله‌ی فعال
    None: 0,
    "init": 1,
    "research": 2,
    "from_source": 2,
    "scenario": 3,
    "approval": 4,
    "prep_assets": 4,
    "image_finder": 5,
    "dispatch": 5,
    "build_slide": 5,
    "assemble": 6,
}


def run_stage(run) -> int:
    if run.status == "done":
        return 6
    if run.status == "waiting_input":
        return 3
    last = (
        RunEvent.objects.filter(run=run, type="node_end")
        .order_by("-id")
        .values_list("node", flat=True)
        .first()
    )
    return ACTIVE_AFTER.get(last, 0)
```
تقریبی است؛ تایید skill (`approve_skill`) در گراف `skill_author` استفاده نمی‌شود.

**گالری** `GET /panel/runs/<id>/gallery/`: شبکه‌ی ۲ تا ۴ ستونی با نسبت بوم؛ هر کارت تصویر `renders/main/<scene>.png?v=<mtime>`، شناسه‌ی صحنه، عنوان (از `run.output.scenario` اگر هست)، `chip` وضعیت (`scene_state`)، و هشدارها در tooltip. کلیک: lightbox (`<dialog>`) با پیکان‌ها. وقتی اجرا تمام نشده خودش را هر ۳ ثانیه تازه می‌کند (الگوی «poller خودجایگزین» فاز ۴). اگر صحنه‌ای رندر ندارد، اسکلت خاکستری با «در صف».

```python
@staff
def run_gallery(request, pk):
    run = get_object_or_404(Run, pk=pk)
    root = runner.workspace_root(run.id)
    ctx = Ctx(run.id, "panel", Workspace(root, SCOPES["orchestrator"]), {})
    titles = {
        s["id"]: s.get("title") or s["text"][:40]
        for s in ((run.output or {}).get("scenario") or {}).get("scenes", [])
    }
    items = []
    for png in sorted((root / "renders" / "main").glob("*.png")):
        sid = png.stem
        status, problems = orchestrator_chat.scene_state(ctx, sid)
        items.append(
            {
                "id": sid,
                "title": titles.get(sid, ""),
                "status": status,
                "problems": problems,
                "url": f"/panel/media/{run.pk}/renders/main/{png.name}",
                "v": png.stat().st_mtime_ns,
            }
        )
    polling = run.status in ("queued", "running", "waiting_input") or run.busy
    return render(request, "panel/_gallery.html", {"run": run, "items": items, "polling": polling})
```

**دانلود** `GET /panel/runs/<id>/download/?scenes=s1,s2`:

```python
@staff
def run_download(request, pk):
    root = runner.workspace_root(pk)
    only = {s for s in request.GET.get("scenes", "").split(",") if s}
    files = [
        p for p in sorted((root / "renders" / "main").glob("*.png")) if not only or p.stem in only
    ]
    if not files:
        raise Http404
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # PNG از قبل فشرده است
        for p in files:
            z.write(p, arcname=p.name)
        if (root / "manifest.json").exists():
            z.write(root / "manifest.json", arcname="manifest.json")
    buf.seek(0)
    return FileResponse(
        buf,
        as_attachment=True,
        filename=f"slides-{str(pk)[:8]}.zip",
        content_type="application/zip",
    )
```
امنیت: `only` فقط با نام فایل‌های موجود تطبیق داده می‌شود، پس هیچ مسیر دلخواهی خوانده نمی‌شود.

## کارت تایید سناریو

به‌جای JSON، `_events_ctx` وقتی `interrupt_kind == "approve_scenario"` است، `scenario` (دیکشنری) را هم به قالب بدهد. کارت:
- **بالا:** عنوان، زبان، بوم.
- **قرارداد طراحی:** پالت به‌صورت پنج مربع رنگ + `input[type=color]`‌ی کوچک برای هر کدام (`pal-bg` ، `pal-fg` ...)، فونت و یادداشت هنری. یک نمونه‌ی زنده (یک مستطیل با رنگ زمینه، یک تیتر و یک دکمه) تا اثر پالت دیده شود.
- **صحنه‌ها:** کارت برای هر صحنه با نقش (hook, body...)، فیلد عنوان (`title-<id>`)، متن (`text-<id>`)، تصویر مورد نیاز (متن query) و چک‌باکس «حذف» (`del-<id>`).
- **پایین:** textarea «اگر رد می‌کنی، چه تغییری بخواهم؟» (`feedback`)، دکمه‌ی «تایید و ادامه» و «رد و بازنویسی». JSON کامل داخل `<details>` ویرایش پیشرفته (فیلد `scenario`، مثل قبل).

```python
def scenario_from_form(original: dict, post) -> dict:
    sc = json.loads(json.dumps(original))
    keep = []
    for s in sc["scenes"]:
        if post.get(f"del-{s['id']}"):
            continue
        s["title"] = post.get(f"title-{s['id']}", s.get("title", ""))
        s["text"] = post.get(f"text-{s['id']}", s["text"])
        keep.append(s)
    sc["scenes"] = keep
    for k in sc["design"]["palette"]:
        if post.get(f"pal-{k}"):
            sc["design"]["palette"][k] = post[f"pal-{k}"]
    ids = {s["id"] for s in keep}
    sc["asset_needs"] = [n for n in sc.get("asset_needs", []) if n["scene_id"] in ids]
    return sc
```
`run_resume`:

```python
if post.get("decision") == "approve":
    value = {"approved": True}
    raw = post.get("scenario", "").strip()
    try:
        edited = json.loads(raw) if raw else scenario_from_form(original, post)
        ScenarioPackage.model_validate(edited)  # خطا قبل از ادامه‌ی اجرا
    except (json.JSONDecodeError, ValueError) as exc:
        return toast(HttpResponse(status=409), f"سناریو نامعتبر است: {str(exc)[:200]}", "error")
    if edited != original:
        value["scenario"] = edited
else:
    value = {
        "approved": False,
        "feedback": post.get("feedback", "").strip() or "کوتاه‌تر و دقیق‌تر بازنویسی کن",
    }
```
`original` از آخرین رویداد `interrupt` همین اجرا خوانده می‌شود (`payload[0]["scenario"]`). پاسخ 409 + `HX-Reswap: none` تا فرم خراب نشود.

## وظایف
1. مدل `Upload`، `uploads.py`، `register_upload`، migrate.
2. تغییرات گراف و پرامپت‌ها (بخش بالا).
3. `studio` (`/panel/`)، `run_new`، آپلود و سرو آپلود، چیپ.
4. بازنویسی `run_detail.html` و قالب‌های `_gallery`، `_approval`، `_stepper`، `_telemetry`.
5. `run_gallery`، `run_download`، `run_resume` جدید.
6. `runs.html`: فقط فهرست (بدون فرم جیسون)، با جست‌وجو و فیلتر وضعیت؛ ایجاد فقط از `/panel/`. گراف‌های `demo`, `transcript`, `image_finder` از UI حذف می‌شوند (مسیر API می‌ماند).
7. تست‌ها.

## تست‌ها

**`tests/test_studio.py`** (طرح؛ fixture‌های `c`، FakeLLM و `fake_renderer` مثل `test_e2e_slides.py`)

```python
def test_new_run_from_topic_builds_input_and_redirects(c): ...
    # POST /panel/new/ → Run.input == {"canvas": {...}, "topic": "..."}، HX-Redirect به صفحه‌ی اجرا

def test_audio_upload_then_run_uses_transcript_path(c, tmp_media, monkeypatch):
    up = c.post("/panel/uploads/", {"file": SimpleUploadedFile("a.mp3", b"ID3x")}, **HX)
    assert up.status_code == 200 and b'name="upload"' in up.content
    # اجرا: transcribe_audio جعلی؛ بررسی کن agent «research» هیچ‌وقت صدا نخورده و brief از ترنسکریپت آمده

def test_upload_rejects_fake_image_and_bad_extension(c): ...        # 422 + toast، فایلی روی دیسک نیست
def test_user_logo_is_referenced_not_searched(e2e):  # صحنه‌ای با asset کاربر ← هیچ need برای Finder
def test_unknown_asset_ids_from_the_model_are_dropped(e2e): ...
def test_reject_sends_feedback_to_scenario(c): ...               # کلید feedback در resume و پرامپت سناریو
def test_scenario_form_edit_is_merged_and_validated(c): ...      # حذف صحنه، تغییر پالت؛ hex نامعتبر → 409 و اجرا ادامه نمی‌یابد
def test_gallery_and_zip_download_only_contain_renders(c): ...   # ?scenes=../../etc/passwd → فقط نام‌های موجود
def test_stage_mapping(): ...                                    # run_stage برای چند ترکیب وضعیت و آخرین نود
```

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** از `/panel/` یک موضوع می‌دهی، تا تایید جلو می‌روی، سناریو را به‌صورت کارت می‌بینی، یک صحنه را حذف و یک رنگ را عوض می‌کنی و ادامه می‌دهی.
- [ ] **روی ماشین خودت:** رد با فیدبک «کوتاه‌تر» سناریوی تازه می‌سازد.
- [ ] **روی ماشین خودت:** یک mp3 کوتاه فارسی آپلود می‌کنی؛ بدون پژوهش وب سناریو ساخته می‌شود.
- [ ] **روی ماشین خودت:** یک لوگوی SVG آپلود می‌کنی و در اسلایدها کنار هم جای می‌گیرد.
- [ ] بعد از پایان، گالری، دانلود zip و چت کنار هم‌اند.

## دام‌ها
- `transcribe_audio` از `Path` مطلق می‌خواند؛ فقط در `init` ساخته شود و در `Run.input` ذخیره نشود (فقط `upload` id).
- ورودی `refs` در checkpoint می‌ماند. اگر `Upload` پاک شود، resume می‌شکند؛ `cleanup_uploads` فاز ۱۸ فقط آپلودهای بدون ارجاع را پاک می‌کند.
- `process_image` عکس را تا ۲۴۰۰px کوچک می‌کند، پس لوگوی PNG بزرگ‌تر کوچک می‌شود؛ SVG بدون افت می‌ماند.
- پاسخ‌های 4xx فقط با تنظیم فاز ۱۲ swap می‌شوند؛ توست خطا هر دو حالت را پوشش می‌دهد.
