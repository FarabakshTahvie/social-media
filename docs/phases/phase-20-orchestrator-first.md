# فاز ۲۰ — Orchestrator اول: ورودی‌های آزاد (سند، صوت، عکس)، بوم خودکار و پژوهش مشروط

**هدف:** گراف دیگر «اول پژوهش وب، بعد Orchestrator» نیست. Orchestrator اول ورودی‌های کاربر را می‌بیند (متن، سند، صوت، عکس/لوگو) و **خودش تصمیم می‌گیرد** سند کافی است، صوت باید ترنسکریپت شود، یا پژوهش وب لازم است. بوم می‌تواند `auto` باشد. قرارداد `POST /panel/new/` عوض می‌شود (یک فیلد پیوست برای همه‌ی انواع).
**پیش‌نیاز:** فاز ۱۹.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. بخش‌های «ابهام» را خودت با تست قطعی کن و نتیجه را در `STATUS.md` بنویس.

## قواعد کار (برای Claude Code)

1. فقط این فایل‌ها را بخوان: `apps/workflows/{uploads,assets,transcript,contracts,events,prompts,skill_runtime,agent_loop,tools_fs,tools_media,tools_web,runner,models}.py`، `apps/workflows/graphs/slides.py`، `apps/panel/{views,urls,labels}.py`، `apps/panel/templates/panel/{studio,_upload_chip,_approval}.html`، `apps/panel/static/panel/panel.js` و `config/settings.py`. چیز دیگری نخوان.
2. دستورهای مجاز: `uv add pypdf python-docx`، `makemigrations workflows`، `migrate`، `make lint`، `make test`، `doctor`. دستور دیگری اجرا نکن.
3. تست قدیمی که با منطق جدید (حذف `route_input/research/from_source`، قرارداد `run_new`، `canvas`) تداخل دارد **بازنویسی شود، حذف نشود**؛ به‌ویژه `test_e2e_slides.py`، `test_studio.py`، `test_e2e_studio.py`، `test_playbook_skills.py`.
4. فقط تست‌های بخش «تست‌ها» را بنویس.
5. پایان: `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قانون ۲۱ پایین)، `docs/README.md` و `docs/architecture-agents.md` (یک بند کوتاه) و commit `phase-20: ...`.

## تصمیم‌ها

1. **گراف جدید:** `START → init → plan → scenario → approval → prep_assets → image_finder → dispatch → build_slide → assemble → END`. نودهای `research`، `from_source` و یال شرطی `route_input` حذف می‌شوند. `plan` یک `run_agent` با پروفایل `orchestrator` است؛ `scenario` همان تولید ساخت‌یافته‌ی قبلی است (رد کاربر هنوز به `scenario` برمی‌گردد، نه `plan`).
2. **پژوهش وب ابزار است، نه مرحله:** ابزار `web_research(goal)` همان ایجنت `research` قبلی را (پروفایل `search_agent`) به‌صورت تو در تو اجرا می‌کند و حداکثر ۳ بار در هر اجرا مجاز است.
3. **سند و صوت متن می‌شوند و روی دیسک می‌مانند:** متن استخراج‌شده در `research/inputs/<upload_id>.txt` می‌نشیند (نوشتن مستقیم با `Path`، نه `Workspace.write`، چون سقف ۲۰۰KB دارد) و ایجنت فقط از ابزار `read_document` تکه‌تکه می‌خواند.
4. **بوم:** `canvas_mode` ∈ `auto|fixed`. در `auto` Orchestrator در `ScenarioPackage.canvas` یکی از چهار پیش‌تنظیم را انتخاب می‌کند؛ کد آن را به نزدیک‌ترین پیش‌تنظیم می‌چسباند (`snap_canvas`). بعد از تایید کاربر، `canvas.json` و `state["canvas"]` از روی سناریوی تاییدشده به‌روز می‌شوند (باگ فعلی: `fan_out` بوم قدیمی `init` را می‌فرستد).
5. **ثبت مرحله‌ی فعلی:** هر نود رویداد `step` (`label` فارسی کوتاه) می‌فرستد؛ فاز ۲۲ آن را در کادر ورودی نشان می‌دهد.
6. **نقش عکس‌ها:** پیش‌فرض SVG ← `logo`، بقیه ← `photo`. Orchestrator می‌تواند با `look` عکس را ببیند و در یادداشت‌هایش بنویسد `ASSET ROLES: img_x = logo`؛ `scenario` موظف است رعایت کند (`design.logo_asset_ids`).

## ۱. آپلود سند و صوت

### `apps/workflows/models.py`
در `Upload.Kind` مقدار `DOCUMENT = "document"` را اضافه کن (`makemigrations workflows`؛ فقط تغییر choices).

### `apps/workflows/uploads.py`

```python
DOC_EXT = {".txt", ".md", ".pdf", ".docx"}
MAX_DOC = 10 * 1024 * 1024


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
```
در `store_upload` شاخه‌ی تازه **بعد از** شاخه‌ی صوت و SVG و **قبل از** `else`:

```python
    elif ext in DOC_EXT:
        if len(raw) > MAX_DOC:
            raise UploadError("سند بزرگ‌تر از ۱۰ مگابایت است")
        kind, data, out_ext = "document", check_document(ext, raw), ext
```
پیام خطای پسوند ناشناخته را به «(تصویر، SVG، صوت یا سند txt/md/pdf/docx)» تغییر بده. صوت: `FORMATS` همان قبلی می‌ماند (mp3، wav، m4a، aac، ogg، flac)؛ ضبط مرورگر در فاز ۲۲ به **WAV** تبدیل می‌شود، پس `webm` اضافه نکن (پشتیبانی رسمی Gemini از `audio/webm` را نمی‌توانیم تضمین کنیم).

### `apps/workflows/documents.py` (جدید)

```python
"""Upload -> plain text. Never executes anything from the file."""

from apps.workflows.uploads import decode_text  # noqa: F401  (برای استفاده‌ی مجدد)

MAX_CHARS = 300_000


class DocumentError(Exception):
    """Message is shown to the agent (and the user)."""


def extract_text(upload) -> str:
    p = upload.abspath()
    ext = p.suffix.lower()
    if ext in (".txt", ".md"):
        text = p.read_text("utf-8")
    elif ext == ".pdf":
        from pypdf import PdfReader

        try:
            pages = PdfReader(str(p)).pages
            text = "\n\n".join(
                f"## صفحه {i}\n{pg.extract_text() or ''}" for i, pg in enumerate(pages, 1)
            )
        except Exception as exc:  # noqa: BLE001
            raise DocumentError(f"PDF خوانده نشد: {type(exc).__name__}") from exc
    elif ext == ".docx":
        import docx

        d = docx.Document(str(p))
        rows = [para.text for para in d.paragraphs]
        for t in d.tables:
            rows += [" | ".join(c.text for c in r.cells) for r in t.rows]
        text = "\n".join(rows)
    else:
        raise DocumentError("نوع سند پشتیبانی نمی‌شود")
    if len(text.strip()) < 20:
        raise DocumentError("متنی در سند پیدا نشد (اسکن‌شده؟ OCR پشتیبانی نمی‌شود)")
    return text[:MAX_CHARS]
```
**ابهام:** استخراج متن فارسی از PDF با `pypdf` ممکن است ترتیب/اتصال حروف را خراب کند. نمی‌توانی آن را بدون فایل واقعی بسنجی؛ رفتار را عوض نکن، فقط در `STATUS.md` بخش «روی ماشین خودت» یک مورد بگذار: «PDF فارسی واقعی را آپلود کن و خروجی `research/inputs/<id>.txt` را بخوان».

## ۲. قراردادها (`contracts.py`)

```python
import math

CANVAS_PRESETS = {
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


def snap_canvas(c: "Canvas") -> "Canvas":
    """نزدیک‌ترین پیش‌تنظیم به نسبت ابعاد داده‌شده (مدل ممکن است عدد دلخواه بدهد)."""
    ratio = c.width / c.height
    w, h = min(CANVAS_PRESETS.values(), key=lambda wh: abs(math.log(ratio / (wh[0] / wh[1]))))
    return Canvas(width=w, height=h)
```
`views.py:CANVAS` حذف و از `CANVAS_PRESETS` استفاده شود. `ResearchBrief` و تستش بماند (استفاده‌ی گراف از آن برداشته می‌شود، قرارداد حذف نمی‌شود).

## ۳. ابزارهای ورودی (`apps/workflows/tools_inputs.py`، جدید)

```python
"""Tools of the planning Orchestrator: read documents, transcribe audio, delegate web research."""

from django.conf import settings
from pydantic import BaseModel, Field

from apps.workflows import prompts, runner, skill_runtime
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Upload
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_web import WEB_TOOLS
from apps.workflows.transcript import transcribe_audio
from apps.workflows.workspace import SCOPES, Workspace

MAX_WEB_RESEARCH = 3


def inputs_dir(run_id):
    return runner.workspace_root(run_id) / "research" / "inputs"


class ReadDocArgs(BaseModel):
    id: str = Field(description="id of an input listed in INPUTS (or 'message')")
    offset: int = Field(0, ge=0)
    limit: int = Field(12000, ge=500, le=20000)


def read_document(ctx: Ctx, a: ReadDocArgs) -> ToolOutput:
    if a.id not in ctx.extra.get("inputs", {}):
        return ToolOutput("ERROR: unknown input id")
    p = inputs_dir(ctx.run_id) / f"{a.id}.txt"
    if not p.exists():
        return ToolOutput(
            "ERROR: no text yet (audio needs transcribe_audio first, or extraction failed)"
        )
    text = p.read_text("utf-8")
    end = a.offset + a.limit
    rest = max(0, len(text) - end)
    return ToolOutput(
        f"[{a.offset}-{min(end, len(text))} of {len(text)} chars; {rest} remaining]\n{text[a.offset : end]}"
    )


class TranscribeArgs(BaseModel):
    id: str
    language: str = "fa"


def transcribe_tool(ctx: Ctx, a: TranscribeArgs) -> ToolOutput:
    if ctx.extra.get("inputs", {}).get(a.id) != "audio":
        return ToolOutput("ERROR: not an audio input")
    up = Upload.objects.get(pk=a.id)
    doc = transcribe_audio(up.abspath(), run_id=ctx.run_id, language_hint=a.language)
    d = inputs_dir(ctx.run_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{a.id}.txt").write_text(doc.text, encoding="utf-8")
    head = doc.text[:6000]
    more = "\n(read the rest with read_document)" if len(doc.text) > 6000 else ""
    return ToolOutput(f"{len(doc.text)} chars transcribed.\n{head}{more}")


class ResearchArgs(BaseModel):
    goal: str = Field(
        description="What exactly to find out on the web. Specific; not the whole topic if documents cover it."
    )


def run_research(run_id, goal: str) -> str:
    bundle = skill_runtime.for_run(run_id, "research")
    ctx = Ctx(
        run_id,
        "research",
        Workspace(
            runner.workspace_root(run_id), SCOPES["research"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile="search_agent",
        system=prompts.RESEARCH + bundle.system,
        task=f"Goal: {goal}",
        tools=[*WEB_TOOLS, *FS_TOOLS[:2], *bundle.tools],
        max_steps=12,
    )
    return res.text


def research_tool(ctx: Ctx, a: ResearchArgs) -> ToolOutput:
    n = ctx.extra.setdefault("research_calls", 0)
    if n >= MAX_WEB_RESEARCH:
        return ToolOutput(
            f"ERROR: web_research limit ({MAX_WEB_RESEARCH}) reached; write the notes with what you have"
        )
    ctx.extra["research_calls"] = n + 1
    return ToolOutput(run_research(ctx.run_id, a.goal)[:8000])


INPUT_TOOLS = [
    ToolSpec(
        "read_document",
        "Read a chunk of an uploaded document / transcript / pasted message.",
        ReadDocArgs,
        read_document,
    ),
    ToolSpec(
        "transcribe_audio",
        "Transcribe an uploaded audio input to text (needed before reading it).",
        TranscribeArgs,
        transcribe_tool,
    ),
    ToolSpec(
        "web_research",
        "Search the web and read pages for ONE specific goal. Use only when the inputs lack the facts.",
        ResearchArgs,
        research_tool,
    ),
]
```
`ctx.extra["inputs"]` یک dict `{upload_id: kind}` است که نود `plan` می‌سازد (کلید ویژه‌ی `"message"` با kind `document`).

## ۴. گراف (`graphs/slides.py`)

`State`: کلیدهای `source`، `transcript`، `brief` حذف؛ این‌ها اضافه شوند: `canvas_mode: str`، `files: list[dict]`، `inputs: list[dict]`، `notes: str`. (`refs`، `user_assets`، `topic`، `canvas` می‌مانند.)

`apps/workflows/events.py`:

```python
def step(run_id, label: str, **kw):
    return emit(run_id, "step", label=label, **kw)
```

### `init`

```python
@node
def init(state: State, config):
    rid = _run_id(config)
    root = runner.workspace_root(rid)
    mode = "auto" if state.get("canvas_mode") == "auto" or not state.get("canvas") else "fixed"
    canvas = state.get("canvas") or {
        "width": 1080,
        "height": 1350,
    }  # در auto فقط جای‌نگهدار تا تایید
    init_workspace(root, canvas)
    step(rid, "آماده‌سازی ورودی‌ها")
    out: dict = {"canvas": canvas, "canvas_mode": mode, "user_assets": [], "inputs": []}
    # عکس/لوگو: همان کد قبلی refs -> register_upload -> user_assets (بدون تغییر)

    inputs_dir = root / "research" / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    for f in state.get("files", []):
        up = Upload.objects.get(pk=f["upload"])
        entry = {"id": str(up.pk), "kind": up.kind, "name": f.get("name") or up.original_name}
        if up.kind == "document":
            try:
                text = documents.extract_text(up)
                (inputs_dir / f"{up.pk}.txt").write_text(text, encoding="utf-8")
                entry["chars"] = len(text)
            except documents.DocumentError as exc:
                entry["error"] = str(exc)
        out["inputs"].append(entry)
    topic = state.get("topic", "")
    if len(topic.encode()) > 4000:  # پیام بلند مثل سند رفتار می‌کند تا پرامپت را پر نکند
        (inputs_dir / "message.txt").write_text(topic, encoding="utf-8")
        out["inputs"].append(
            {"id": "message", "kind": "document", "name": "پیام کاربر", "chars": len(topic)}
        )
        out["topic"] = topic[:600] + " …(ادامه در input با id=message)"
    return out
```

### `plan`

```python
PLAN_PROFILE = "orchestrator"


def plan_task(state: State) -> str:
    lines = [f"USER MESSAGE: {state.get('topic') or '(none)'}", "INPUTS:"]
    for i in state.get("inputs", []):
        extra = f", {i['chars']} chars" if i.get("chars") else ""
        err = f" [UNREADABLE: {i['error']}]" if i.get("error") else ""
        lines.append(f"- id={i['id']} kind={i['kind']} name={i['name']!r}{extra}{err}")
    if not state.get("inputs"):
        lines.append("- (no documents or audio)")
    lines.append(
        "USER IMAGES/LOGOS: " + json.dumps(state.get("user_assets", []), ensure_ascii=False)
    )
    lines.append(
        f"CANVAS: {'AUTO (decided later)' if state.get('canvas_mode') == 'auto' else state['canvas']}"
    )
    return "\n".join(lines)


@node
def plan(state: State, config):
    rid = _run_id(config)
    step(rid, "خواندن ورودی‌ها و برنامه‌ریزی")
    bundle = skill_runtime.for_run(rid, "orchestrator_plan")
    inputs = {i["id"]: i["kind"] for i in state.get("inputs", [])}
    ctx = _ctx(config, "orchestrator:plan", "orchestrator", skills=bundle.allowed, inputs=inputs)
    res = run_agent(
        ctx=ctx,
        profile=PLAN_PROFILE,
        system=prompts.PLAN + bundle.system,
        task=plan_task(state),
        tools=[*INPUT_TOOLS, LOOK_TOOL, *bundle.tools],
        max_steps=14,
    )
    return {"notes": (res.text or "").strip()[:20000]}
```
`from apps.workflows.tools_inputs import INPUT_TOOLS` و `documents` ایمپورت شوند؛ تابع `research` قدیمی حذف و منطقش در `tools_inputs.run_research` است.

### `scenario`
پیام کاربر به این شکل تغییر کند (بقیه‌ی منطق: فیلتر `asset_ids` و `logo_asset_ids`، `feedback`):

```python
mode = state.get("canvas_mode", "fixed")
presets = ", ".join(f"{w}x{h}" for w, h in CANVAS_PRESETS.values())
canvas_line = (
    f"CANVAS: AUTO. Pick exactly ONE of [{presets}] for the content and where it will be posted "
    "(carousel post 1080x1350, square post 1080x1080, story/reel 1080x1920, presentation 1920x1080)."
    if mode == "auto"
    else f"CANVAS (fixed, copy exactly): {state['canvas']}"
)
content = (
    f"{canvas_line}\nUSER ASSETS (reference in scenes[].asset_ids; logos also in design.logo_asset_ids):\n"
    f"{json.dumps(ua, ensure_ascii=False)}\nNOTES FROM PLANNING (the ONLY factual source):\n{state['notes']}{note}"
)
...
pkg = generate_model(...)
pkg.canvas = Canvas(**state["canvas"]) if mode != "auto" else snap_canvas(pkg.canvas)
```
اول تابع: `step(rid, "نوشتن سناریو")`.

### `prep_assets` — همگام‌سازی بوم (رفع باگ `fan_out`)

```python
def prep_assets(state: State, config):
    rid = _run_id(config)
    step(rid, "پیدا کردن تصاویر")
    pkg = ScenarioPackage.model_validate(state["scenario"])
    root = runner.workspace_root(rid)
    canvas = pkg.canvas.model_dump()
    (root / "canvas.json").write_text(json.dumps(canvas))
    write_design(root, pkg.design.model_dump(), canvas)
    have = {s.id for s in pkg.scenes if s.asset_ids}
    needs = [
        {"key": n.scene_id, "query": n.query, "purpose": n.purpose}
        for n in pkg.asset_needs
        if n.scene_id not in have
    ]
    return {"canvas": canvas, "needs": needs}
```
در `dispatch` اول کار `step(rid, "ساخت اسلایدها")` (نیاز به `config`: امضا را `dispatch(state, config)` کن) و در `assemble` پایان کار نیازی به step نیست.

### سیم‌کشی

```python
    g.add_node("init", init)
    g.add_node("plan", plan)
    g.add_node("scenario", scenario)
    ...
    g.add_edge(START, "init")
    g.add_edge("init", "plan")
    g.add_edge("plan", "scenario")
    g.add_edge("scenario", "approval")
```
(`research`، `from_source`، `route_input`، `add_conditional_edges("init", ...)` حذف.)

### پرامپت‌ها (`prompts.py`)

```python
PLAN = """You are the Orchestrator, and you decide how the deck's facts are gathered.
You get a USER MESSAGE and INPUTS (documents, audio, pasted long messages) plus user images.
Rules:
- Documents and transcripts are the source of truth. Read them with read_document in chunks (offset/limit)
  until you have everything needed; audio must be transcribed first with transcribe_audio.
- Call web_research ONLY if there are no usable inputs, or a specific fact the user asked for is missing.
  If documents cover the topic, do NOT search the web. At most 3 web_research calls.
- You may look at an attached image/logo with `look` to decide its role (logo vs photo).
- Every tool call has a `why` field: one short Persian sentence saying what you are doing and why.
- Finish with plain-text NOTES (no JSON), in the language of the sources: key points; exact names, numbers and
  quotes; for each fact its source (file name or URL); open questions; and a line per image
  `ASSET ROLES: img_xxxx = logo|photo (why)` when you decided something. Never invent facts."""
```
در `SCENARIO` یک بند اضافه کن: «از NOTES FROM PLANNING به‌عنوان تنها منبع واقعیت‌ها استفاده کن؛ نام/عدد/نقل‌قول را عیناً نگه دار؛ ASSET ROLES را رعایت کن؛ در حالت CANVAS: AUTO فقط یکی از پیش‌تنظیم‌ها را بنویس.» (عبارت `Never reference asset_ids yet` قبلاً به «Only reference asset_ids from the USER ASSETS list» تغییر کرده؛ همان بماند.)

`skill_runtime.ROLES`: نقش `"orchestrator_plan": Role("Orchestrator (برنامه‌ریزی)", True)` اضافه شود (اسکیل‌های موجود دست‌نخورده می‌مانند).

`labels.py:agent_label`: برای پسوندهای ثابت نام فارسی بده تا «ارکستراتور · plan» نیاید:

```python
SUFFIX_FA = {"plan": "برنامه‌ریزی", "review": "بازبینی"}
...
    return f"{name} · {SUFFIX_FA.get(suffix, suffix)}" if suffix else name
```

## ۵. قرارداد `POST /panel/new/` (`views.py:run_new`)

فیلدها: `topic` (اختیاری اگر پیوست هست)، `attach` (چندتایی؛ uuid آپلود از هر نوعی)، `canvas` ∈ `auto|4:5|1:1|9:16|16:9` (پیش‌فرض `auto`)، `budget`، `skill`/`skill_present`. فیلدهای قدیمی `mode`، `text`، `audio`، `ref`، `role-*`، `name-*` حذف.

```python
def _uuid_or_none(v):
    try:
        return str(uuid.UUID(str(v)))
    except ValueError:
        return None


@staff
@require_POST
def run_new(request):
    p = request.POST
    topic = p.get("topic", "").strip()
    ids = [u for u in (_uuid_or_none(x) for x in p.getlist("attach")) if u]
    by_id = {str(u.pk): u for u in Upload.objects.filter(pk__in=ids)}
    ups = [by_id[i] for i in ids if i in by_id]
    err = None
    if not topic and not ups:
        err = "موضوع را بنویس یا فایلی پیوست کن"
    elif len(topic.encode("utf-8")) > 200_000:
        err = "متن بیشتر از ۲۰۰ کیلوبایت است؛ آن را به‌صورت فایل پیوست کن"
    if err:
        resp = render(request, "panel/_new_form_error.html", {"error": err})
        resp["HX-Retarget"], resp["HX-Reswap"] = "#new-error", "innerHTML"
        return resp
    key = p.get("canvas", "auto")
    data: dict = {"topic": topic, "files": [], "refs": []}
    if key in CANVAS_PRESETS:
        w, h = CANVAS_PRESETS[key]
        data.update(canvas={"width": w, "height": h}, canvas_mode="fixed")
    else:
        data["canvas_mode"] = "auto"
    for u in ups:
        item = {"upload": str(u.pk), "name": u.original_name}
        if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO):
            data["refs"].append({**item, "role": "logo" if u.kind == Upload.Kind.LOGO else "photo"})
        else:
            data["files"].append({**item, "kind": u.kind})
    snap = skill_runtime.snapshot(
        [s for s in p.getlist("skill") if s] if "skill_present" in p else None
    )
    run = Run.objects.create(
        workflow="slides",
        title=(topic or (ups[0].original_name if ups else "پروژه"))[:60],
        input=data,
        token_budget=BUDGETS.get(p.get("budget", "")),
        skills=snap,
    )
    runner.start(run.id)
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp
```

### حداقل تغییر قالب (فاز ۲۲ کل رابط را بازطراحی می‌کند)
`studio.html`: تب‌ها و بخش‌های «متن»/«صوت»/«تصاویر و لوگو» جای خود را به **یک** `textarea[name=topic]` و **یک** `<input type=file multiple data-chat-upload="{% url 'panel-upload' %}" data-target="#attach-chips" data-field="attach" data-form="new-run-form">` بدهند (همان مکانیزم چیپ `panel.js`)؛ رادیوی بوم یک گزینه‌ی اول `auto` (پیش‌فرض) بگیرد. `_upload_chip.html`: شاخه‌ی `field == "ref"` (نام/نقش) حذف؛ برای `kind == "document"` آیکون `file-text` نشان بدهد. اسکریپت inline مربوط به `setMode` در `studio.html` حذف شود.

`_approval.html` و `scenario_from_form` (انتخاب بوم در کارت تایید): یک `<select name="canvas">` با چهار پیش‌تنظیم (مقدار فعلی `scenario.canvas` انتخاب‌شده) در سرتیتر کارت بگذار و در `scenario_from_form`:

```python
    if post.get("canvas") in CANVAS_PRESETS:
        w, h = CANVAS_PRESETS[post["canvas"]]
        sc["canvas"] = {"width": w, "height": h}
```
`views.ACTIVE_AFTER`: کلید `"plan": 2` اضافه کن (پیش از حذف stepper در فاز ۲۲).

## تست‌ها (فقط این سه)

1. **`tests/test_documents.py`** — `store_upload` برای `.txt` با بایت‌های `cp1256` فارسی، متن را UTF-8 ذخیره می‌کند؛ `.pdf` بدون `%PDF` و `.docx` بدون `PK` با `UploadError` رد می‌شوند؛ سند ۱۱MB رد می‌شود؛ `extract_text` روی یک `.docx` ساخته‌شده با `python-docx` (پاراگراف + جدول) متن را برمی‌گرداند و روی `.txt` خالی `DocumentError` می‌دهد.
2. **`tests/test_plan_inputs.py`** — با FakeLLM و checkpointer حافظه (الگوی `test_e2e_slides.py`): ورودی شامل یک سند `.txt` و `canvas_mode="auto"`. اثبات: `plan` ابزار `read_document` را صدا می‌زند و `web_search`/`web_research` **هرگز** صدا نمی‌خورد؛ سناریوی FakeLLM با بوم `1000x1300` به `1080x1350` چسبانده می‌شود؛ بعد از تایید `canvas.json` و `state["canvas"]` ارسالی به Builderها همان `1080x1350` است؛ رویدادهای `step` به ترتیب ثبت شده‌اند. در همین فایل: `transcribe_tool` با `transcribe_audio` مونکی‌پچ‌شده فایل `research/inputs/<id>.txt` را می‌نویسد و `read_document` همان را برمی‌گرداند؛ idی که در `inputs` نیست `ERROR` می‌دهد؛ `web_research` بار چهارم `ERROR` می‌دهد.
3. **`tests/test_studio.py` (بازنویسی)** — `run_new` با `attach`های ترکیبی (عکس، SVG، صوت، سند) `Run.input` را درست می‌سازد (`refs` با نقش، `files` با kind، `canvas_mode`)، بدون موضوع و بدون پیوست خطا می‌دهد، و `canvas=auto` هیچ کلید `canvas` نمی‌گذارد.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز.
- [ ] **روی ماشین خودت:** یک PDF/docx فارسی آپلود کن و موضوع نده؛ در تایم‌لاین هیچ `web_search` دیده نشود و سناریو از متن سند ساخته شود. بوم `auto` برای محتوای استوری‌مانند `1080x1920` انتخاب شود و رندر نهایی همان ابعاد را داشته باشد.
- [ ] **روی ماشین خودت:** فقط موضوع بده؛ `web_research` صدا زده شود و رفتار قبلی حفظ شود.
- [ ] `CLAUDE.md` قانون ۲۱: «ورودی‌های کاربر (سند/صوت) فقط از `store_upload` وارد می‌شوند و متنشان فقط با ابزار `read_document` خوانده می‌شود؛ پژوهش وب فقط با تصمیم Orchestrator و حداکثر ۳ بار».
