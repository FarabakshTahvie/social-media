# فاز ۲۲ — فضای کار پروژه: جریان کار زنده، درخت فایل، ورودی یکپارچه و رفع کاستی‌های باقی‌مانده

**هدف:** صفحه‌ی پروژه مثل رابط ابزارهای ایجنتیک شود: وسط «روند کار» با هدف هر اقدام، سمت چپ درخت فایل‌ها (رسانه‌ی کاربر، یافته‌های ایجنت‌ها، اسلایدها)، سمت راست منوی پنل (همان `_nav.html`). یک ورودی یکپارچه برای کل عمر پروژه (شروع، مرحله‌ی فعلی، چت پس از ساخت) با پیوست از هر نوع و ضبط صوت. چند باگ و کاستی باقی‌مانده هم در همین فاز بسته شود.
**پیش‌نیاز:** فازهای ۱۹ تا ۲۱ سبز.
**وضعیت سند:** پیش‌نویس مرجع، اجرا نشده. بخش «ابهام‌ها» را خودت با تست یا بررسی چشمی قطعی کن و نتیجه را در `STATUS.md` بنویس.

## ممیزی: چه چیزی باقی است

| مورد | وضعیت | کجا در این فاز |
| --- | --- | --- |
| Orchestrator قبل از جستجو، بوم `auto`، `base_url` سه سرویس، صفحه‌ی CDN، QA کور | انجام شده (۱۹ تا ۲۱) | — |
| فیلد `why` در پرامپت‌ها هست ولی در Schema ابزارها نیست | **باگ** | بخش ۱ |
| `plan` با رسیدن به `max_steps` یادداشت خالی می‌دهد ← سناریوی بی‌منبع | **باگ** | بخش ۱ |
| چت پروژه: صوت رد می‌شود، سند ۵۰۰ می‌دهد، ابزار ترنسکریپت و `read_document` ندارد | **کاستی** | بخش ۶ |
| Firecrawl: SDK پیشوند مسیر `base_url` را حذف می‌کند (xfail فاز ۱۹) | **کاستی** | بخش ۷ |
| چیدمان سه‌ستونه، جریان کار، درخت فایل، پیش‌نمایش، دانلود، مرحله‌ی فعلی در ورودی، ضبط صوت، هدر مصرف | ساخته نشده (موکول‌شده از فاز ۲۰) | بخش‌های ۲ تا ۵ |
| رویداد `step` برای assemble و چت ندارد؛ آزمایشگاه با سند ۵۰۰ می‌دهد | ریزه‌کاری | بخش ۸ |

## قواعد سخت کار (برای Claude Code؛ نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/workflows/{agent_loop,orchestrator_chat,tools_inputs,uploads,assets,documents,events,prompts,runner,models,workspace}.py`، `apps/workflows/graphs/slides.py` (فقط نودهای `plan` و `assemble`)، `apps/panel/{views,urls,labels,chat,htmx}.py`، `apps/panel/templatetags/panel_extras.py`، `apps/panel/templates/panel/{base,studio,run_detail,keys,_approval,_event,_stale_modal,_status,_empty,_usage,_call_detail,_upload_chip,_setup_checklist}.html`، `apps/panel/static/panel/{panel.css,panel.js}`، `apps/services/{clients,keytest,keys,config}.py`، و تست‌هایی که با این فایل‌ها تداخل دارند. فقط برای بخش ۷ اجازه‌ی خواندن **فقط‌خواندنیِ** `firecrawl/v2/types.py` در `.venv` را داری. چیز دیگری نخوان.
2. **دستورهای مجاز:** `make lint`، `make test`، `uv run pytest <فایل> -q`، `uv run python manage.py doctor`. هیچ مهاجرتی لازم نیست؛ اگر لازم شد یعنی از مسیر خارج شده‌ای. `uv add`، `playwright install`، تماس شبکه‌ای و هر دستور دیگری ممنوع است.
3. **دست نزن به:** مدل‌ها و migrationها، `settings.py`، `seed.py`، `pyproject.toml`، `apps/llm/*`، پروفایل‌ها، گراف‌های غیر از `slides.py`، `skills*.py`، `render*.py`. `firecrawl-py` در `pyproject` و `doctor` می‌ماند.
4. **ممنوع:** WebSocket/SSE، کتابخانه‌ی CDN تازه، پولر جدای دیگر، `|safe`، ایموجی یا پیکان یونیکدی در قالب‌ها (تست guard فاز ۱۳)، رنگ بیرون از توکن‌های `panel.css`، `async`.
5. **تست:** فقط پنج فایل بخش «تست‌ها» را بنویس. تست قدیمی که با این فاز تداخل دارد (نام URLها، `run_stage`، گالری، چت‌پول، xfail فایرکراول) **بازنویسی شود، حذف نشود.**
6. **ابهام:** حدس نزن. با تست یا کنسول مرورگر روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && doctor`، به‌روزرسانی `STATUS.md` و `CLAUDE.md` (قاعده‌های ۲۳ و ۲۴ پایین)، یک بند در `docs/README.md` و `docs/architecture-agents.md`، و commit با پیام `phase-22: ...`.

## تصمیم‌ها

1. **`why` یک‌جا تزریق می‌شود:** `ToolSpec.schema()` آن را به همه‌ی ابزارها (حتی ابزارهای اسکیل) اضافه می‌کند و `run_agent` قبل از اعتبارسنجی جدایش می‌کند. مدل‌های آرگومان ابزارها دست نمی‌خورند. اگر مدل ننوشت، عنوان از `labels.action_title` ساخته می‌شود.
2. **سه ستون:** راست = منوی پنل (موجود)، وسط = جریان + ورودی، چپ = درخت فایل (در RTL ستون دوم گرید سمت چپ می‌افتد). روی موبایل درخت با یک دکمه باز می‌شود.
3. **جریان کار سمت سرور ساخته می‌شود** (`apps/panel/flow.py`): فاز (از رویداد `step`) ← خط (یک ایجنت) ← اقدام. هر اقدام یک سطر فشرده است با عنوان (`why`)، وضعیت و بندانگشتی. ورودی، نتیجه و diff فقط وقتی سطر باز شود بارگذاری می‌شود. فازهای قدیمی‌تر یک‌خطی جمع می‌شوند و باز کردنشان بارگذاری تنبل است.
4. **یک پولر:** `GET runs/<id>/flow/` هر ثانیه (فقط وقتی تب دیده می‌شود). اگر نسخه عوض نشده باشد ۲۰۴ می‌دهد؛ وگرنه چند عنصر OOB می‌فرستد. کارت تایید و فرم ورودی **هرگز** وسط ویرایش کاربر جایگزین نمی‌شوند.
5. **ورودی یکپارچه:** یک `_composer.html` در حالت `new` (استودیو) و `chat` (بعد از ساخت). در حالت‌های دیگر (running/waiting/orphan/failed) همان جا «مرحله‌ی فعلی» (`_strip.html`) نشان داده می‌شود. بوم و سقف هزینه و اسکیل‌ها فقط در `new` می‌آیند.
6. **stepper، گالری، lightbox و چت ستون راست حذف می‌شوند.** اسلایدها در درخت‌اند و با مودال پیش‌نمایش باز می‌شوند.
7. **ضبط صوت:** `MediaRecorder` ← تبدیل در مرورگر به WAV تک‌کاناله ۱۶kHz ← همان مسیر آپلود. سقف ۹ دقیقه (زیر سقف ۱۸MB).
8. **چت پروژه** هر نوع پیوست را می‌پذیرد. تصویر و لوگو ← `Asset`. سند ← متن در `research/inputs/<id>.txt`. صوت ← فقط `Upload`. Orchestrator چت `read_document` و `transcribe_audio` را می‌گیرد، **نه** `web_research`. ایجنت‌های research/builder/editor ابزار ترنسکریپت نمی‌گیرند و این عمدی است.
9. **Firecrawl:** یک کلاینت REST کوچک با `httpx` که پیشوند مسیر را نگه می‌دارد، جای SDK.

## ۱. `why` برای همه‌ی ابزارها، یادداشت `plan` و رویدادهای `step`

### `apps/workflows/agent_loop.py`

بالای فایل `import copy` و دو ثابت اضافه کن و `ToolSpec.schema` را عوض کن:

```python
import copy

WHY_DESC = "One short Persian sentence for the user: what you are doing now and why."
WHY_RULE = (
    "\n\nEvery tool call must include `why`: one short Persian sentence (under 15 words) "
    "telling the user what you are doing and why."
)


@dataclass
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable

    def schema(self) -> dict:
        params = copy.deepcopy(self.args.model_json_schema())
        props = params.get("properties") or {}
        params["type"] = "object"
        params["properties"] = {"why": {"type": "string", "description": WHY_DESC}, **props}
        params["required"] = ["why", *[r for r in params.get("required", []) if r != "why"]]
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": params,
            },
        }
```

در `run_agent`: امضا پارامتر `finalize: str = ""` بگیرد. پیام system با `WHY_RULE` ساخته شود. حلقه‌ی ابزارها `why` را جدا کند. بعد از حلقه، یک نوبت جمع‌بندی اجرا شود:

```python
def run_agent(*, ctx, profile, system, task, tools, history=None, max_steps=12,
              generate=None, effort="", finalize: str = "") -> AgentResult:
    generate = generate or ctx.extra.get("generate") or router.generate
    tool_map = {t.name: t for t in tools}
    tool_schemas = [t.schema() for t in tools] or None
    messages: list[dict] = [
        {"role": "system", "content": system + (WHY_RULE if tools else "")}
    ]
    # ... بدنه‌ی حلقه مثل قبل، با این تغییر در بخش ابزارها:

        for tc in res.tool_calls:
            raw = dict(tc.arguments or {})
            why = str(raw.pop("why", "") or "").strip()[:300]
            emit(ctx.run_id, "tool_call", agent=ctx.agent, tool=tc.name, why=why, args=raw)
            spec = tool_map.get(tc.name)
            if spec is None:
                out_text, ok = f"ERROR: unknown tool {tc.name}", False
            else:
                try:
                    parsed = spec.args.model_validate(raw)   # raw بدون why
                    result = spec.fn(ctx, parsed)
                    # ... بقیه دقیقاً مثل قبل
```

و به‌جای `return AgentResult(... stopped="max_steps")` در انتهای تابع:

```python
if finalize:  # سقف قدم‌ها تمام شد: یک نوبت بدون ابزار برای نوشتن جواب نهایی
    messages.append({"role": "user", "content": finalize})
    res = generate(profile, messages, tools=None, run_id=ctx.run_id, agent=ctx.agent, effort=effort)
    u = res.usage
    totals["input"] += u.input_tokens
    totals["output"] += u.output_tokens
    totals["reasoning"] += u.reasoning_tokens
    totals["cached"] += u.cached_tokens
    last_text = res.text or last_text
    emit(
        ctx.run_id,
        "llm",
        agent=ctx.agent,
        llm_call_id=res.call_id,
        text=last_text[:4000],
        tool_calls=[],
    )
return AgentResult(text=last_text, steps=max_steps, stopped="max_steps", tokens=totals)
```

(بخش ۹-الف این کد `finalize` را اصلاح می‌کند و بر آن مقدم است.)

### `apps/workflows/graphs/slides.py`

در نود `plan`:

```python
res = run_agent(
    ctx=ctx,
    profile=PLAN_PROFILE,
    system=prompts.PLAN + bundle.system,
    task=plan_task(state),
    tools=[*INPUT_TOOLS, LOOK_TOOL, *bundle.tools],
    max_steps=24,  # سند بزرگ چند خواندن می‌خواهد
    finalize="Stop calling tools. Write the final NOTES now from what you already read. Plain text, no JSON.",
)
notes = (res.text or "").strip()[:20000]
return {
    "notes": notes
    or "(no notes were produced: write only from the USER MESSAGE and do not invent facts)"
}
```

اول نود `assemble` (بعد از `rid = _run_id(config)`): `step(rid, "جمع‌بندی و گزارش")`.

### `apps/workflows/orchestrator_chat.py`

در `run_turn` بعد از `Run.objects.filter(pk=run_id).update(busy=True)`: `step(run_id, "گفتگو با Orchestrator")` (از `apps.workflows.events` import شود).

## ۲. منطق جریان کار: `apps/panel/flow.py` (جدید)

```python
"""Run timeline -> flow: phases (by `step` events) > lanes (one per agent) > actions.

Rows are compact: title (the model's `why`), status, thumbnail. Args/results/diffs load lazily
(action_detail) when the user opens a row.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from apps.llm.models import LLMCall
from apps.panel import labels
from apps.workflows.models import Run, RunEvent

CHILD_TYPES = {"file", "render", "page", "asset"}
HIDDEN = {"run", "node_start", "node_end", "custom", "interrupt", "llm_internal"}
FINDER = "image_finder"


@dataclass
class Action:
    id: int
    agent: str
    tool: str
    title: str
    ok: bool | None = None  # None = هنوز اجرا می‌شود
    thumb: str = ""
    files: list[str] = field(default_factory=list)
    asset_id: str = ""
    at: datetime | None = None
    kind: str = "action"


@dataclass
class Note:
    id: int
    text: str
    kind: str = "note"


@dataclass
class QA:
    id: int
    payload: dict
    kind: str = "qa"


@dataclass
class Lane:
    agent: str
    label: str
    items: list = field(default_factory=list)

    @property
    def actions(self) -> list:
        return [i for i in self.items if i.kind == "action"]

    @property
    def running(self) -> bool:
        return any(i.ok is None for i in self.actions)


@dataclass
class Phase:
    id: int
    label: str
    at: datetime | None = None
    end: datetime | None = None
    lanes: dict[str, Lane] = field(default_factory=dict)
    kind: str = "phase"

    @property
    def lane_list(self) -> list[Lane]:
        return list(self.lanes.values())

    @property
    def single(self) -> bool:
        return len(self.lanes) <= 1

    @property
    def n_actions(self) -> int:
        return sum(len(lane.actions) for lane in self.lanes.values())

    @property
    def running(self) -> bool:
        return any(lane.running for lane in self.lanes.values())

    @property
    def seconds(self) -> int:
        return int((self.end - self.at).total_seconds()) if self.at and self.end else 0


@dataclass
class Bubble:
    id: str
    role: str
    text: str
    chips: list[str] = field(default_factory=list)
    at: datetime | None = None
    kind: str = "bubble"


@dataclass
class Failure:
    id: int
    text: str
    kind: str = "error"


@dataclass
class Flow:
    items: list = field(default_factory=list)
    phase_label: str = ""
    goal: str = ""

    @property
    def phases(self) -> list[Phase]:
        return [i for i in self.items if i.kind == "phase"]

    @property
    def last_phase_id(self) -> int:
        ph = self.phases
        return ph[-1].id if ph else 0


def build_flow(
    run: Run, *, assets: dict[str, str] | None = None, names: dict[str, str] | None = None
) -> Flow:
    assets, names = assets or {}, names or {}
    flow = Flow()
    if run.workflow == "slides":
        inp = run.input or {}
        chips = [x["name"] for x in (*inp.get("files", []), *inp.get("refs", [])) if x.get("name")]
        flow.items.append(Bubble("topic", "user", inp.get("topic", ""), chips, run.created_at))

    rows = [(e.created_at, 0, e.id, e) for e in RunEvent.objects.filter(run=run).order_by("id")]
    rows += [(m.created_at, 1, m.id, m) for m in run.messages.all()]
    rows.sort(key=lambda r: r[:3])

    phase: Phase | None = None
    open_: dict[str, Action] = {}
    last_action: Action | None = None

    def new_phase(label: str, ev_id: int, at: datetime) -> Phase:
        nonlocal phase, last_action
        phase = Phase(id=ev_id, label=label, at=at, end=at)
        flow.items.append(phase)
        open_.clear()
        last_action = None
        return phase

    def lane(agent: str, at: datetime) -> Lane:
        ph = phase or new_phase("ادامه", 0, at)
        key = agent or "-"
        if key not in ph.lanes:
            ph.lanes[key] = Lane(key, labels.agent_label(agent) if agent else "")
        return ph.lanes[key]

    for at, kind, _, obj in rows:
        if kind == 1:  # RunMessage: فاز جاری بسته می‌شود
            phase, last_action = None, None
            open_.clear()
            chips = [names.get(str(x), str(x)) for x in (obj.attachments or [])]
            flow.items.append(Bubble(f"m{obj.id}", obj.role, obj.content, chips, at))
            continue
        e, p, t = obj, obj.payload or {}, obj.type
        if phase:
            phase.end = at
        if t == "step":
            new_phase(p.get("label", ""), e.id, at)
        elif t == "error":
            flow.items.append(Failure(e.id, p.get("error", "")))
        elif t == "llm":  # پاسخ بدون ابزار = یادداشت/جواب نهایی ایجنت
            text = (p.get("text") or "").strip()
            if text and not p.get("tool_calls"):
                lane(e.agent, at).items.append(Note(e.id, text))
        elif t == "tool_call":
            args = p.get("args") or {}
            a = Action(
                e.id,
                e.agent,
                p.get("tool", ""),
                labels.action_title(p.get("tool", ""), args, p.get("why", "")),
                at=at,
            )
            lane(e.agent, at).items.append(a)
            open_[e.agent] = last_action = a
        elif t == "tool_result":
            a = open_.pop(e.agent, None)
            if a:
                a.ok = bool(p.get("ok"))
        elif t == "find":  # خط لوله‌ی تصویر: یک سطر، نه ابزار
            aid = p.get("asset_id") or ""
            a = Action(
                e.id,
                FINDER,
                "image_finder",
                f"جست‌وجوی تصویر برای «{p.get('key', '')}»",
                ok=p.get("status") == "ok",
                thumb=assets.get(aid, ""),
                asset_id=aid,
                at=at,
            )
            lane(FINDER, at).items.append(a)
            last_action = a
        elif t == "qa":
            lane(e.agent or "qa", at).items.append(QA(e.id, p))
        elif t == "skill_try":
            lane(e.agent, at).items.append(
                Note(e.id, f"تلاش {p.get('attempt')}: اختلاف {p.get('distance')}")
            )
        elif t == "skill_saved":
            lane(e.agent, at).items.append(Note(e.id, "اسکیل ذخیره شد"))
        elif t in CHILD_TYPES and e.agent != FINDER:
            a = open_.get(e.agent)
            if a and t == "file":
                a.files.append(p.get("path", ""))
            elif a and t in ("render", "asset"):
                a.thumb = p.get("path") or a.thumb
        # بقیه (HIDDEN و ناشناخته): نمایش داده نمی‌شوند

    flow.phase_label = flow.phases[-1].label if flow.phases else ""
    flow.goal = last_action.title if last_action else ""
    return flow


def composer_state(run: Run, *, orphan: bool) -> str:
    """orphan | waiting | running | idle | closed | failed | cancelled"""
    S = Run.Status
    if orphan:
        return "orphan"
    if run.status == S.WAITING:
        return "waiting"
    if run.status in (S.QUEUED, S.RUNNING) or run.busy:  # busy = نوبت چت در حال اجراست
        return "running"
    if run.status == S.DONE:
        ok = run.workflow == "slides" and "scenario" in (run.output or {})
        return "idle" if ok else "closed"
    return "failed" if run.status == S.FAILED else "cancelled"


def action_detail(run: Run, ev: RunEvent) -> dict:
    """جزئیات یک سطر (بارگذاری تنبل): ورودی، نتیجه، فرزندها (diff/رندر/تصویر) و تماس مدل."""
    p = ev.payload or {}
    if ev.type == "find":
        return {"find": p}
    result, children = None, []
    later = RunEvent.objects.filter(run=run, agent=ev.agent, id__gt=ev.id).order_by("id")[:80]
    for e in later:
        if e.type == "tool_result":
            result = e.payload or {}
            break
        if e.type == "tool_call":
            break
        if e.type in CHILD_TYPES and e.agent != FINDER:
            children.append(e)
    llm = (
        RunEvent.objects.filter(run=run, agent=ev.agent, type="llm", id__lt=ev.id)
        .order_by("-id")
        .first()
    )
    call = None
    if llm and llm.llm_call_id:
        call = LLMCall.objects.select_related("model", "key").filter(pk=llm.llm_call_id).first()
    return {
        "args": p.get("args"),
        "result": result,
        "children": children,
        "say": ((llm.payload or {}).get("text") or "") if llm else "",
        "call": call,
    }
```

### `apps/panel/labels.py` (اضافه)

```python
TOOL_FA = {
    "fs_list": "مرور فایل‌ها",
    "fs_read": "خواندن فایل",
    "fs_write": "نوشتن فایل",
    "fs_edit": "ویرایش فایل",
    "render_slide": "رندر اسلاید",
    "contact_sheet": "نمای کلی اسلایدها",
    "look": "نگاه به تصویر",
    "view_image": "دیدن تصویر",
    "web_search": "جست‌وجوی وب",
    "read_page": "خواندن صفحه‌ی وب",
    "web_research": "پژوهش وب",
    "read_document": "خواندن سند",
    "transcribe_audio": "تبدیل صوت به متن",
    "list_slides": "فهرست اسلایدها",
    "slide_card": "بررسی اسلاید",
    "read_slide": "خواندن کد اسلاید",
    "view_slide": "دیدن اسلاید",
    "look_slide": "پرسش از مدل بینایی",
    "find_image": "یافتن تصویر",
    "delegate_edit": "سپردن ویرایش به ویرایشگر",
    "list_skills": "فهرست اسکیل‌ها",
    "read_skill": "خواندن اسکیل",
    "use_template": "ساخت از قالب",
    "create_skill": "ساخت اسکیل",
    "propose_skill_upgrade": "پیشنهاد ارتقای اسکیل",
    "skill_list": "فهرست فایل‌های اسکیل",
    "skill_read": "خواندن اسکیل",
    "skill_view_image": "دیدن تصویر اسکیل",
    "image_search": "جست‌وجوی تصویر",
    "asset_download": "دانلود تصویر",
}
HINT_KEYS = ("path", "scene", "id", "query", "url", "goal", "target", "slug")


def action_title(tool: str, args: dict, why: str) -> str:
    """هدفی که مدل نوشته؛ اگر ننوشته بود، نام فارسی ابزار + یک نشانه از ورودی."""
    if why:
        return why
    base = TOOL_FA.get(tool, tool)
    hint = next((str(args[k]) for k in HINT_KEYS if args.get(k)), "")
    return f"{base}: {hint}"[:140] if hint else base
```

### `apps/panel/templatetags/panel_extras.py` (اضافه)

```python
@register.filter
def compact(value):
    """12345 -> 12.3k ، 1200000 -> 1.2m"""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return value
    for unit, div in (("m", 1e6), ("k", 1e3)):
        if abs(n) >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + unit
    return str(int(n))


@register.filter
def basename(value):
    return str(value).rsplit("/", 1)[-1]
```

## ۳. درخت فایل و پیش‌نمایش: `apps/panel/tree.py` (جدید)

```python
"""Work tree of a run (left panel) and the file preview. Reads the DB and the run's workspace only."""

import re

from django.conf import settings
from django.urls import reverse

from apps.workflows import runner, uploads
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, Upload
from apps.workflows.orchestrator_chat import scene_state
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

TEXT_EXT = {".html", ".css", ".json", ".md", ".txt", ".svg"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
SLIDE = re.compile(r"^slides/([a-z0-9_-]+)/([a-z0-9_-]+)\.html$")


class PreviewError(Exception):
    pass


def media_url(run: Run, rel: str) -> str:
    return f"/panel/media/{run.pk}/{rel}"


def scenario_of(run: Run) -> dict:
    sc = (run.output or {}).get("scenario") or {}
    if not sc:
        ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
        if ev:
            sc = ((ev.payload.get("payload") or [{}])[0]).get("scenario") or {}
    return sc


def slide_ids(run: Run) -> list[str]:
    root = runner.workspace_root(run.id)
    have = {p.stem for p in (root / "slides" / "main").glob("*.html")}
    have |= {p.stem for p in (root / "renders" / "main").glob("*.png")}
    order = [s["id"] for s in scenario_of(run).get("scenes", []) if s["id"] in have]
    return order + sorted(have - set(order))


def _asset_item(run: Run, a: Asset) -> dict:
    return {
        "ref": f"asset:{a.asset_id}",
        "label": (a.caption or a.asset_id)[:40],
        "icon": "image",
        "thumb": media_url(run, a.path),
        "status": "",
    }


def build_tree(run: Run) -> dict:
    root = runner.workspace_root(run.id)
    ids = uploads.run_upload_ids(run)
    ups = {str(u.pk): u for u in Upload.objects.filter(pk__in=ids)}
    assets = list(Asset.objects.filter(run_id=run.pk).order_by("id"))

    inputs = [_asset_item(run, a) for a in assets if a.found_by == "user"]
    for uid in ids:
        u = ups.get(uid)
        if u and u.kind in ("audio", "document"):
            inputs.append(
                {
                    "ref": f"upload:{uid}",
                    "label": u.original_name,
                    "thumb": "",
                    "status": "",
                    "icon": "file-audio" if u.kind == "audio" else "file-text",
                }
            )
    found = [_asset_item(run, a) for a in assets if a.found_by not in ("user", "skill")]

    titles = {
        s["id"]: s.get("title") or (s.get("text") or "")[:30]
        for s in scenario_of(run).get("scenes", [])
    }
    ctx = Ctx(run.id, "panel", Workspace(root, SCOPES["orchestrator"]), {})
    slides, n_png = [], 0
    for sid in slide_ids(run):
        png = root / "renders" / "main" / f"{sid}.png"
        has_html = (root / "slides" / "main" / f"{sid}.html").exists()
        status, _ = scene_state(ctx, sid)
        n_png += png.exists()
        slides.append(
            {
                "ref": f"file:slides/main/{sid}.html"
                if has_html
                else f"file:renders/main/{sid}.png",
                "label": f"{sid} {titles.get(sid, '')}".strip(),
                "icon": "file-code",
                "status": status,
                "thumb": f"{media_url(run, f'renders/main/{sid}.png')}?v={png.stat().st_mtime_ns}"
                if png.exists()
                else "",
            }
        )

    notes = []
    for sub in ("research", "notes"):
        base = root / sub
        for p in sorted(base.rglob("*")) if base.exists() else []:
            if (
                p.is_file()
                and p.suffix.lower() in TEXT_EXT
                and "inputs" not in p.relative_to(base).parts
            ):
                notes.append(
                    {
                        "ref": f"file:{p.relative_to(root).as_posix()}",
                        "label": p.name,
                        "icon": "file-text",
                        "thumb": "",
                        "status": "",
                    }
                )
    system = [
        {
            "ref": f"file:{rel}",
            "label": rel.rsplit("/", 1)[-1],
            "icon": "file-code",
            "thumb": "",
            "status": "",
        }
        for rel in ("slide-kit/design.json", "slide-kit/design.css", "canvas.json", "manifest.json")
        if (root / rel).exists()
    ]

    groups = [
        {
            "key": "inputs",
            "label": "ورودی‌های شما",
            "icon": "paperclip",
            "grid": False,
            "open": True,
            "items": inputs,
        },
        {
            "key": "slides",
            "label": "اسلایدها",
            "icon": "layers",
            "grid": True,
            "open": True,
            "items": slides,
        },
        {
            "key": "found",
            "label": "یافته‌های ایجنت‌ها",
            "icon": "images",
            "grid": True,
            "open": True,
            "items": found,
        },
        {
            "key": "notes",
            "label": "پژوهش و یادداشت‌ها",
            "icon": "notebook-text",
            "grid": False,
            "open": False,
            "items": notes,
        },
        {
            "key": "system",
            "label": "طراحی و تنظیمات",
            "icon": "settings-2",
            "grid": False,
            "open": False,
            "items": system,
        },
    ]
    return {
        "groups": [g for g in groups if g["items"]],
        "has_media": bool(
            found or any(u.kind in ("audio", "document", "image", "logo") for u in ups.values())
        ),
        "has_slides": n_png > 0,
    }


def _inputs_text(run: Run, key: str) -> str:
    p = runner.workspace_root(run.id) / "research" / "inputs" / f"{key}.txt"
    return (
        p.read_text("utf-8", errors="replace")[: settings.WORKSPACE_MAX_TEXT_BYTES]
        if p.is_file()
        else ""
    )


def preview_ctx(run: Run, ref: str) -> dict:
    kind, _, key = ref.partition(":")
    root = runner.workspace_root(run.id)
    if kind == "asset":
        a = Asset.objects.filter(run_id=run.pk, asset_id=key).first()
        if not a:
            raise PreviewError("asset")
        url = media_url(run, a.path)
        return {
            "title": a.caption or a.asset_id,
            "image": url,
            "download": url,
            "source": a.page_url,
            "meta": [
                ("جست‌وجو", a.query),
                ("ابعاد", f"{a.width}×{a.height}"),
                ("یابنده", a.found_by),
            ],
        }
    if kind == "upload":
        u = (
            Upload.objects.filter(pk=key).first()
            if key in set(uploads.run_upload_ids(run))
            else None
        )
        if not u:
            raise PreviewError("upload")
        url = reverse("panel-upload-file", args=[u.pk])
        out = {"title": u.original_name, "download": url}
        if u.kind in ("image", "logo"):
            out["image"] = url
        else:
            if u.kind == "audio":
                out["audio"] = url
            out["text"], out["markdown"] = _inputs_text(run, key), True
        return out
    if kind == "file":
        ws = Workspace(root, SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES)
        try:
            real, rel = ws.resolve(key)
        except WorkspaceError as exc:
            raise PreviewError(str(exc)) from exc
        if not rel or not real.is_file():
            raise PreviewError("file")
        ext, url = real.suffix.lower(), media_url(run, rel)
        out = {"title": rel, "download": url}
        if ext in IMG_EXT:
            out["image"] = url
        elif ext in TEXT_EXT:
            out["text"] = real.read_text("utf-8", errors="replace")[
                : settings.WORKSPACE_MAX_TEXT_BYTES
            ]
            out["markdown"] = ext == ".md"
        else:
            raise PreviewError("type")
        m = SLIDE.match(rel)
        if m:
            deck, scene = m.groups()
            png = root / "renders" / deck / f"{scene}.png"
            if png.exists():
                out["render"] = (
                    f"{media_url(run, f'renders/{deck}/{scene}.png')}?v={png.stat().st_mtime_ns}"
                )
            out["revisions"] = list(
                FileRevision.objects.filter(run=run, path=rel).order_by("-id")[:8]
            )
            ids = slide_ids(run)
            if scene in ids:
                i = ids.index(scene)
                out["prev"] = f"file:slides/main/{ids[i - 1]}.html" if i > 0 else ""
                out["next"] = f"file:slides/main/{ids[i + 1]}.html" if i + 1 < len(ids) else ""
        return out
    raise PreviewError("kind")
```

### `apps/workflows/uploads.py` (اضافه)

```python
import re

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def run_upload_ids(run) -> list[str]:
    """همه‌ی آپلودهای یک پروژه: ورودی اولیه + پیوست‌های چت (به ترتیب، بدون تکرار)."""
    ids: list[str] = []
    for key in ("files", "refs"):
        ids += [str(i["upload"]) for i in (run.input or {}).get(key, []) if i.get("upload")]
    for att in run.messages.values_list("attachments", flat=True):
        ids += [str(x) for x in (att or []) if UUID_RE.match(str(x))]
    return list(dict.fromkeys(ids))
```

## ۴. views، URLها و قالب‌های صفحه‌ی پروژه

### `apps/panel/urls.py`

حذف: `panel-run-events`، `panel-run-gallery`، `panel-run-chat-poll`. اضافه:

```python
(path("runs/<uuid:pk>/flow/", views.run_flow, name="panel-run-flow"),)
(path("runs/<uuid:pk>/phase/<int:phase_id>/", views.run_phase, name="panel-run-phase"),)
(path("runs/<uuid:pk>/action/<int:eid>/", views.run_action, name="panel-run-action"),)
(path("runs/<uuid:pk>/preview/", views.run_preview, name="panel-run-preview"),)
```

### `apps/panel/views.py`

**حذف شود:** `STAGES`، `ACTIVE_AFTER`، `run_stage`، `_stepper_ctx`، `_gallery_ctx`، `run_gallery`، `_events_ctx`، `run_events`، `run_chat_poll`، `_last_event_id`. این importها اضافه شوند: `from pathlib import Path`، `from django.db.models import Count, Max`، `from apps.panel import flow as flow_mod, tree as tree_mod`، `from apps.workflows import documents, tools_inputs`، `from apps.workflows.assets import AssetError`. `make lint` importهای بلااستفاده را پاک می‌کند.

`studio`: به context کلید `"canvas_presets": CANVAS_PRESETS` اضافه شود. `run_new`، `upload_*`، `runs`، `scenario_from_form`، `_recent_runs`، `_studio_playbooks`، `_telemetry_ctx` و `run_usage` دست‌نخورده می‌مانند. جایگزین بخش اجرا:

```python
# ------------------------------------------------------------- project workspace
def flow_version(run, orphan: bool) -> str:
    ev = RunEvent.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    ms = RunMessage.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    lc = LLMCall.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    return f"{ev}.{ms}.{lc}.{run.status}.{int(run.busy)}.{int(orphan)}"


def tree_version(run) -> str:
    renders = runner.workspace_root(run.id) / "renders"
    pngs = sum(1 for _ in renders.rglob("*.png")) if renders.exists() else 0
    a = Asset.objects.filter(run_id=run.pk).aggregate(n=Count("id"), m=Max("id"))
    rev = FileRevision.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    return f"{a['n']}.{a['m'] or 0}.{rev}.{pngs}.{len(uploads.run_upload_ids(run))}"


def _approval_ctx(run) -> dict:
    if run.status != Run.Status.WAITING:
        return {}
    ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
    payload = ((ev.payload.get("payload") or [{}])[0]) if ev else {}
    kind = payload.get("kind", "")
    scenario = payload.get("scenario") if kind == "approve_scenario" else None
    canvas_key = "4:5"
    if isinstance(scenario, dict) and "design" in scenario:
        needs = {n["scene_id"]: n for n in scenario.get("asset_needs", [])}
        for s in scenario.get("scenes", []):
            s["need"] = needs.get(s["id"])
        c = scenario.get("canvas") or {}
        canvas_key = next(
            (k for k, wh in CANVAS_PRESETS.items() if wh == (c.get("width"), c.get("height"))),
            "4:5",
        )
    else:
        scenario = None
    shown = {k: v for k, v in payload.items() if k != "images"}
    return {
        "approval": True,
        "interrupt_kind": kind,
        "interrupt_images": payload.get("images", []),
        "scenario": scenario,
        "canvas_presets": CANVAS_PRESETS,
        "canvas_key": canvas_key,
        "interrupt_json": json.dumps(shown, ensure_ascii=False, indent=1),
    }


def _flow_for(run):
    assets = list(Asset.objects.filter(run_id=run.pk))
    ups = {
        str(u.pk): u.original_name
        for u in Upload.objects.filter(pk__in=uploads.run_upload_ids(run))
    }
    names = {**{a.asset_id: (a.caption or a.asset_id) for a in assets}, **ups}
    return flow_mod.build_flow(run, assets={a.asset_id: a.path for a in assets}, names=names)


def _workspace_ctx(run, *, orphan: bool, v: str, tv: str, tree: bool = True) -> dict:
    state = flow_mod.composer_state(run, orphan=orphan)
    ctx = {
        "run": run,
        "orphan": orphan,
        "flow": _flow_for(run),
        "state": state,
        "v": v,
        "tv": tv,
        "active": state == "running",
        "cancellable": run.status in (Run.Status.QUEUED, Run.Status.RUNNING) and not orphan,
        "has_composer": run.workflow == "slides"
        and run.status not in (Run.Status.FAILED, Run.Status.CANCELLED),
        "status_key": "interrupted" if orphan else run.status,
        **_telemetry_ctx(run),
        **_approval_ctx(run),
    }
    if tree:
        ctx["tree"] = tree_mod.build_tree(run)
    return ctx


def _flow_response(request, run, *, force: bool = False):
    run.refresh_from_db()
    runner.heal_busy(run)
    orphan = runner.is_orphan(run)
    v, tv = flow_version(run, orphan), tree_version(run)
    q = request.GET
    if not force and q.get("v") == v and q.get("tv") == tv:
        return HttpResponse(status=204)  # چیزی عوض نشده: htmx هیچ swapی نمی‌کند
    ctx = _workspace_ctx(run, orphan=orphan, v=v, tv=tv, tree=force or q.get("tv") != tv)
    ctx["oob"] = True
    # کارت تایید فقط هنگام ورود/خروج از حالت waiting عوض می‌شود تا ویرایش کاربر پاک نشود
    ctx["with_approval"] = force or (q.get("ap") == "1") != bool(ctx.get("approval"))
    return render(request, "panel/_flow_oob.html", ctx)


@staff
def run_detail(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    orphan = runner.is_orphan(run)
    ctx = _workspace_ctx(run, orphan=orphan, v=flow_version(run, orphan), tv=tree_version(run))
    return render(request, "panel/run_detail.html", {"page": "runs", **ctx})


@staff
def run_flow(request, pk):
    return _flow_response(request, get_object_or_404(Run, pk=pk))


@staff
def run_phase(request, pk, phase_id):
    run = get_object_or_404(Run, pk=pk)
    phase = next((p for p in _flow_for(run).phases if p.id == phase_id), None)
    if phase is None:
        raise Http404
    return render(request, "panel/_flow_lanes.html", {"run": run, "phase": phase, "active": False})


@staff
def run_action(request, pk, eid):
    run = get_object_or_404(Run, pk=pk)
    ev = get_object_or_404(RunEvent, pk=eid, run=run, type__in=["tool_call", "find"])
    return render(
        request, "panel/_flow_action_body.html", {"run": run, **flow_mod.action_detail(run, ev)}
    )


@staff
def run_preview(request, pk):
    run = get_object_or_404(Run, pk=pk)
    try:
        ctx = tree_mod.preview_ctx(run, request.GET.get("ref", ""))
    except tree_mod.PreviewError as exc:
        raise Http404(str(exc)) from exc
    return render(request, "panel/_preview.html", {"run": run, **ctx})


def _unique(name: str, seen: set[str]) -> str:
    p, n, cand = Path(name), 1, name
    while cand in seen:
        n += 1
        cand = f"{p.stem}-{n}{p.suffix}"
    seen.add(cand)
    return cand


@staff
def run_download(request, pk):
    """?what=slides (پیش‌فرض، با ?scenes=s1,s2 اختیاری) | media (ورودی‌های کاربر + تصاویر یافت‌شده)"""
    run = get_object_or_404(Run, pk=pk)
    root = runner.workspace_root(run.id)
    files: list[tuple[str, Path]] = []
    if request.GET.get("what") == "media":
        seen: set[str] = set()
        for uid in uploads.run_upload_ids(run):
            u = Upload.objects.filter(pk=uid).first()
            if u and u.abspath().is_file():
                files.append((f"inputs/{_unique(u.original_name, seen)}", u.abspath()))
        for a in Asset.objects.filter(run_id=run.pk).exclude(found_by__in=["user", "skill"]):
            if (root / a.path).is_file():
                files.append((f"found/{Path(a.path).name}", root / a.path))
        stem = "media"
    else:
        only = {s for s in request.GET.get("scenes", "").split(",") if s}
        files = [
            (p.name, p)
            for p in sorted((root / "renders" / "main").glob("*.png"))
            if not only or p.stem in only
        ]
        if files and (root / "manifest.json").exists():
            files.append(("manifest.json", root / "manifest.json"))
        stem = "slides"
    if not files:
        raise Http404
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for arc, path in files:
            z.write(path, arcname=arc)
    buf.seek(0)
    return FileResponse(
        buf,
        as_attachment=True,
        filename=f"{stem}-{str(pk)[:8]}.zip",
        content_type="application/zip",
    )


@staff
@require_POST
def run_resume(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.status != Run.Status.WAITING:
        return toast(HttpResponse(status=409), "این اجرا منتظر تایید نیست", "warning")
    # ... منطق تصمیم approve/reject دقیقاً مثل قبل (value ساخته می‌شود) ...
    runner.start(run.id, resume=value)
    # بدون این، پاسخ فوری هنوز «waiting» را می‌بیند و کارت تایید یک ثانیه می‌ماند
    Run.objects.filter(pk=run.pk, status=Run.Status.WAITING).update(status=Run.Status.RUNNING)
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_continue(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if not runner.is_orphan(run):
        return toast(HttpResponse(status=409), "این اجرا نیاز به ادامه ندارد", "warning")
    runner.start(run.id, continue_=True)
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_fail_orphan(request, pk):
    from django.utils import timezone

    run = get_object_or_404(Run, pk=pk)
    if not runner.is_orphan(run):
        return toast(HttpResponse(status=409), "این اجرا در حال اجرا نیست", "warning")
    Run.objects.filter(pk=run.pk).update(
        status=Run.Status.FAILED,
        finished_at=timezone.now(),
        error="اجرا با ری‌استارت سرور قطع شد و توسط کاربر پایان داده شد.",
    )
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_chat(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    text = request.POST.get("message", "").strip()
    ids = [u for u in (_uuid_or_none(x) for x in request.POST.getlist("upload")) if u]
    if not text and not ids:
        return HttpResponse(status=204)
    if run.busy or run.status != Run.Status.DONE:
        return toast(HttpResponse(status=409), "اجرا هنوز مشغول است", "warning")
    order = {i: n for n, i in enumerate(ids)}
    ups = sorted(Upload.objects.filter(pk__in=ids), key=lambda u: order[str(u.pk)])
    if not request.POST.get("confirm_stale"):
        st = chat.cache_state(run.pk, agent="orchestrator")
        if st and st["stale"]:
            resp = render(
                request,
                "panel/_stale_modal.html",
                {
                    "st": st,
                    "post_url": request.path,
                    "target": "#composer-slot",
                    "swap": "none",
                    "fields": {"message": text, "upload": ids, "confirm_stale": "1"},
                },
            )
            resp["HX-Retarget"], resp["HX-Reswap"] = "#modal-slot", "innerHTML"
            return resp
    root, attachments = runner.workspace_root(run.id), []
    try:
        for u in ups:
            if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO):
                attachments.append(
                    workflow_assets.register_upload(
                        run.id, root, u, caption=u.original_name
                    ).asset_id
                )
            elif u.kind == Upload.Kind.DOCUMENT:
                d = tools_inputs.inputs_dir(run.id)
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{u.pk}.txt").write_text(documents.extract_text(u), encoding="utf-8")
                attachments.append(str(u.pk))
            else:  # audio: خود Orchestrator با ابزار transcribe_audio می‌خواند
                attachments.append(str(u.pk))
    except (documents.DocumentError, AssetError) as exc:
        return toast(HttpResponse(status=422), str(exc), "error")
    msg = RunMessage.objects.create(run=run, role="user", content=text, attachments=attachments)
    Run.objects.filter(pk=pk).update(busy=True)  # قبل از شروع ترد: ارسال دوباره‌ی همزمان ممکن نیست
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return _flow_response(request, run, force=True)
```

(بخش ۹-ب و ۹-ج اصلاحیه‌هایی بر `run_resume` و `tree_version` دارند و بر کد بالا مقدم‌اند.)

### `apps/workflows/tools_inputs.py` (اضافه)

```python
from apps.workflows.models import Run, Upload
from apps.workflows.uploads import UUID_RE


def run_inputs(run_id) -> dict[str, str]:
    """id -> kind برای سند/صوت‌های پروژه (ورودی اولیه + پیوست‌های چت)؛ ctx.extra['inputs']."""
    run = Run.objects.get(pk=run_id)
    ids = [str(i["upload"]) for i in (run.input or {}).get("files", []) if i.get("upload")]
    for att in run.messages.values_list("attachments", flat=True):
        ids += [str(x) for x in (att or []) if UUID_RE.match(str(x))]
    out = {
        str(u.pk): u.kind
        for u in Upload.objects.filter(pk__in=ids)
        if u.kind in ("audio", "document")
    }
    if (inputs_dir(run_id) / "message.txt").exists():
        out["message"] = "document"
    return out
```

### `apps/workflows/orchestrator_chat.py`

- importها: `from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs` و `from apps.workflows.events import step` و `import re` اگر نبود.
- قبل از `CHAT_TOOLS` یک خط اضافه: `CHAT_INPUT_TOOLS = [t for t in INPUT_TOOLS if t.name != "web_research"]` و داخل لیست `CHAT_TOOLS` قبل از `LOOK_TOOL`: `*CHAT_INPUT_TOOLS,`
- در `run_turn` داخل `Ctx(... {...})`: کلید `"inputs": run_inputs(run_id)` اضافه شود.
- `_format_user_message` عوض شود:

```python
def _format_user_message(content: str, attachments: list[str], run_id) -> str:
    if not attachments:
        return content
    by_id = {a.asset_id: a for a in Asset.objects.filter(run_id=run_id, asset_id__in=attachments)}
    ups = {
        str(u.pk): u
        for u in Upload.objects.filter(
            pk__in=[x for x in attachments if re.fullmatch(r"[0-9a-f-]{36}", x)]
        )
    }
    lines = [content] if content else []
    for aid in attachments:
        if a := by_id.get(aid):
            role = "logo" if a.mime == "image/svg+xml" else "image"
            lines.append(
                f'ATTACHED: {a.asset_id} ({role}, "{a.caption or a.path}", {a.width}x{a.height})'
            )
        elif u := ups.get(aid):
            tool = "read_document" if u.kind == "document" else "transcribe_audio"
            lines.append(
                f'ATTACHED INPUT: id={aid} kind={u.kind} name="{u.original_name}" (use {tool})'
            )
    return "\n".join(lines)
```

### `apps/workflows/prompts.py`: به `ORCHESTRATOR_CHAT` قبل از خط آخر («Reply in the user's language») اضافه شود:

```
Besides images, user attachments can arrive as `ATTACHED INPUT: id=... kind=document|audio`: read a document
with read_document, and turn audio into text with transcribe_audio, before using its content in an edit.
```

### `apps/panel/chat.py` (آزمایشگاه): در `capability_problem` بلافاصله بعد از `if not uploads: return None` اضافه شود:

```python
    if any(u.kind == "document" for u in uploads):
        return "سند در آزمایشگاه پشتیبانی نمی‌شود؛ متن آن را در پیام بچسبان"
```

### قالب‌ها

**حذف شوند:** `_events.html`، `_event.html`، `_gallery.html`، `_stepper.html`، `_telemetry.html`، `_run_chat.html`، `_chat_msg.html`، `_chat_poll.html`، `_chat_post.html`، `_orphan_banner.html`.

**`base.html`:** خط `<main>` به این تبدیل شود (بلاک برای صفحه‌ی کار تمام‌ارتفاع):

```html
      <main class="{% block main_class %}mx-auto w-full max-w-[1440px] p-4 lg:p-8{% endblock %}">{% block content %}{% endblock %}</main>
```

**`_approval.html`** (تغییرهای کوچک): ریشه `id="slot"` ← `id="approval-card"`. تگ `<form ...>` ← `hx-post="{% url 'panel-run-resume' run.pk %}" hx-swap="none" hx-disabled-elt="find button"`. خط `<input type="hidden" name="after" ...>` حذف شود. بقیه (پالت زنده، کارت صحنه‌ها، JSON خام) همان می‌ماند.

**`keys.html`:** پاراگراف توصیه‌ی «ریشه‌ی ساب‌دامین برای Firecrawl» حذف شود (بخش ۷ آن را بی‌مورد می‌کند).

**`run_detail.html`** (کامل؛ جایگزین هر نسخه‌ی ناتمام):

```html
{% extends "panel/base.html" %}
{% load panel_extras %}
{% block title %}{{ run.title|default:run.workflow }}{% endblock %}
{% block main_class %}h-[calc(100dvh-4rem)] w-full overflow-hidden p-0 lg:h-dvh{% endblock %}
{% block content %}
<div class="ws" data-preview-url="{% url 'panel-run-preview' run.pk %}">
  <section class="ws-center">
    {% include "panel/_run_head.html" %}
    <div id="flow-scroll" class="ws-scroll">
      <div id="flow-poll" hidden hx-get="{% url 'panel-run-flow' run.pk %}" hx-trigger="every 1s [!document.hidden]" hx-swap="none"
           hx-vals='js:{v: flowParam("flow", "data-v"), tv: flowParam("tree", "data-tv"), ap: document.getElementById("approval-card") ? "1" : ""}'></div>
      <div class="ws-col">
        {% include "panel/_flow.html" %}
        <div id="approval-slot" class="mt-4">{% if approval %}{% include "panel/_approval.html" %}{% endif %}</div>
      </div>
    </div>
    <div id="composer-slot" class="ws-composer">
      <div class="ws-col">
        {% include "panel/_strip.html" %}
        {% if has_composer %}{% include "panel/_composer.html" with mode="chat" field="upload" %}{% endif %}
      </div>
    </div>
  </section>
  <aside id="tree-panel" class="ws-tree" aria-label="فایل‌های پروژه">
    {% include "panel/_tree.html" %}
  </aside>
</div>
{% endblock %}
{% block scripts %}
<script>
(function () {
  // نمونه‌ی زنده‌ی پالت در کارت تایید (از صفحه‌ی قدیم منتقل شده)
  document.addEventListener("input", function (e) {
    var inp = e.target.closest("[data-palette-input]");
    if (!inp) return;
    var key = inp.dataset.paletteInput, val = inp.value;
    var hex = document.querySelector('[data-palette-hex="' + key + '"]');
    if (hex) hex.textContent = val;
    var box = document.getElementById("design-preview");
    if (!box) return;
    if (key === "bg") {
      box.style.background = val;
      var ac = box.querySelector("[data-preview-accent]");
      if (ac) ac.style.color = val;
    } else if (key === "fg") {
      box.style.color = val;
    } else if (key === "muted") {
      var mu = box.querySelector("[data-preview-muted]");
      if (mu) mu.style.color = val;
    } else if (key === "accent") {
      var a1 = box.querySelector("[data-preview-accent]");
      if (a1) a1.style.background = val;
    } else if (key === "accent_2") {
      var a2 = box.querySelector("[data-preview-accent2]");
      if (a2) { a2.style.color = val; a2.style.borderColor = val; }
    }
  });
})();
</script>
{% endblock %}
```

**`_run_head.html`** (جدید). هدر بالای ستون وسط است و دقیقاً هم‌عرض آن. منوی کشویی مصرف هم هم‌عرض ستون وسط باز می‌شود و جدول مصرف همین پروژه (مدل، کلید، پروفایل، ایجنت) را هر بار که باز شود تازه می‌خواند:

```html
{% load panel_extras %}
<header class="ws-head">
  <div class="ws-col">
    <h1 class="min-w-0 truncate text-sm font-medium">{{ run.title|default:run.workflow }}</h1>
    <span id="run-status">{% include "panel/_status.html" with s=status_key %}</span>
    <span class="flex-1"></span>
    <details class="head-usage" id="head-usage">
      <summary aria-label="جزئیات مصرف این پروژه">{% include "panel/_run_stats.html" %}{% icon "chevron-down" "size-4 text-3" %}</summary>
      <div class="head-usage-panel surface" hx-get="{% url 'panel-run-usage' run.pk %}"
           hx-trigger="toggle[target.open] from:closest details" hx-swap="innerHTML">
        <span class="loading loading-dots loading-sm"></span>
      </div>
    </details>
    <button type="button" class="btn btn-ghost btn-sm btn-square xl:hidden" data-tree-toggle aria-label="فایل‌ها" title="فایل‌ها">{% icon "folder-tree" %}</button>
  </div>
</header>
```

**`_run_stats.html`** (جدید):

```html
{% load panel_extras %}
<span id="run-stats" class="flex items-center gap-3 text-xs text-2"{% if oob %} hx-swap-oob="true"{% endif %}>
  <span><span class="num mono">{{ usage.calls }}</span> فراخوانی</span>
  <span><span class="num mono">{{ usage.input|compact }}</span> ورودی</span>
  <span><span class="num mono">{{ usage.output|compact }}</span> خروجی</span>
  <span class="hidden sm:inline">کش <span class="num mono">{{ cached_pct }}%</span></span>
  <span class="num mono">${{ usage.cost_usd|floatformat:4 }}</span>
</span>
```

**`_flow.html`** (جدید):

```html
{% load panel_extras %}
<div id="flow" class="flow" data-v="{{ v }}"{% if oob %} hx-swap-oob="true"{% endif %}>
  {% for it in flow.items %}
    {% if it.kind == "bubble" %}
      {% if it.text or it.chips %}
      <div class="chat {% if it.role == 'user' %}chat-end{% else %}chat-start{% endif %}">
        <div class="chat-bubble max-w-[85%] {% if it.role != 'user' %}border border-base-300 bg-base-100 text-base-content{% endif %}">
          {% if it.chips %}
          <div class="mb-1 flex flex-wrap gap-1">
            {% for c in it.chips %}<span class="badge badge-sm badge-ghost ltr gap-1">{% icon "paperclip" "size-3" %}{{ c|truncatechars:40 }}</span>{% endfor %}
          </div>
          {% endif %}
          {% if it.role == "user" %}<span class="whitespace-pre-wrap text-sm">{{ it.text|truncatechars:1500 }}</span>
          {% else %}<div class="markdown-body text-sm" data-md>{{ it.text }}</div>{% endif %}
        </div>
      </div>
      {% endif %}
    {% elif it.kind == "phase" %}
      {% include "panel/_flow_phase.html" with phase=it %}
    {% elif it.kind == "error" %}
      <div class="alert alert-error ltr text-xs">{{ it.text|truncatechars:600 }}</div>
    {% endif %}
  {% empty %}
    <div class="flex items-center gap-2 text-sm text-3"><span class="loading loading-dots loading-sm"></span>در صف اجرا</div>
  {% endfor %}
</div>
```

**`_flow_phase.html`** (جدید). فقط آخرین فاز کامل رندر می‌شود. فازهای قبلی یک‌خطی‌اند و محتوایشان وقتی باز شوند بارگذاری می‌شود:

```html
{% load panel_extras %}
<details class="phase" id="ph-{{ phase.id }}" data-keep{% if phase.id == flow.last_phase_id %} open{% endif %}>
  <summary class="phase-head">
    {% if phase.running and active %}<span class="loading loading-spinner loading-xs text-[var(--color-accent)]"></span>
    {% else %}{% icon "circle-check" "size-4 text-3" %}{% endif %}
    <span class="font-medium">{{ phase.label|default:"مرحله" }}</span>
    <span class="text-xs text-3"><span class="num">{{ phase.n_actions }}</span> اقدام{% if phase.seconds %} · <span class="num">{{ phase.seconds }}</span> ثانیه{% endif %}</span>
    {% icon "chevron-down" "phase-caret size-4" %}
  </summary>
  {% if phase.id == flow.last_phase_id %}
    {% include "panel/_flow_lanes.html" %}
  {% else %}
    <div class="py-2" hx-get="{% url 'panel-run-phase' run.pk phase.id %}" hx-trigger="toggle[target.open] once from:closest details" hx-swap="outerHTML">
      <span class="loading loading-dots loading-xs"></span>
    </div>
  {% endif %}
</details>
```

**`_flow_lanes.html`** (جدید). اگر فاز فقط یک ایجنت دارد، خط عنوان ایجنت نشان داده نمی‌شود. چند ایجنت موازی هرکدام یک خط جمع‌شدنی دارند و خطی که در حال کار است باز می‌ماند:

```html
{% load panel_extras %}
<div class="lanes">
  {% for lane in phase.lane_list %}
    {% if phase.single %}
      <div class="lane">{% for it in lane.items %}{% include "panel/_flow_item.html" %}{% endfor %}</div>
    {% else %}
      <details class="lane" id="ln-{{ phase.id }}-{{ forloop.counter }}" data-keep{% if lane.running and active %} open{% endif %}>
        <summary class="lane-head">
          {% icon "bot" "size-4" %}<span>{{ lane.label }}</span><span class="num">{{ lane.actions|length }}</span>
          {% if lane.running and active %}<span class="loading loading-dots loading-xs"></span>{% endif %}
        </summary>
        {% for it in lane.items %}{% include "panel/_flow_item.html" %}{% endfor %}
      </details>
    {% endif %}
  {% empty %}
    <div class="text-xs text-3">هنوز اقدامی ثبت نشده</div>
  {% endfor %}
</div>
```

**`_flow_item.html`** (جدید):

```html
{% load panel_extras %}
{% if it.kind == "action" %}
<details class="act" id="a-{{ it.id }}" data-keep>
  <summary class="act-row">
    {% if it.ok is None %}<span class="chip" data-s="{% if active %}running{% else %}interrupted{% endif %}"></span>
    {% elif it.ok %}<span class="chip" data-s="ok"></span>
    {% else %}<span class="chip" data-s="failed"></span>{% endif %}
    <span class="act-title">{{ it.title }}</span>
    {% if it.files %}<span class="ltr mono shrink-0 text-xs text-3">{{ it.files|last|basename }}</span>{% endif %}
    {% if it.thumb %}<img class="act-thumb" src="/panel/media/{{ run.pk }}/{{ it.thumb }}?e={{ it.id }}" alt="" loading="lazy">{% endif %}
  </summary>
  <div class="act-body" hx-get="{% url 'panel-run-action' run.pk it.id %}" hx-trigger="toggle[target.open] once from:closest details" hx-swap="innerHTML">
    <span class="loading loading-dots loading-xs"></span>
  </div>
</details>
{% elif it.kind == "note" %}
  {% if it.text|length > 240 %}
  <details class="note" id="n-{{ it.id }}" data-keep>
    <summary class="truncate">{{ it.text|truncatechars:140 }}</summary>
    <div class="markdown-body mt-1" data-md>{{ it.text }}</div>
  </details>
  {% else %}
  <div class="note whitespace-pre-wrap">{{ it.text }}</div>
  {% endif %}
{% elif it.kind == "qa" %}
<div class="act-body">
  <div class="flex items-center gap-2 text-sm">
    {% icon "eye" "size-4 text-3" %}<span>بازبینی یکدستی</span>
    <span class="chip" data-s="{% if it.payload.consistent %}ok{% else %}needs_attention{% endif %}">{% if it.payload.consistent %}یکدست{% else %}نیاز به اصلاح{% endif %}</span>
  </div>
  {% if it.payload.summary %}<div class="text-xs text-2">{{ it.payload.summary }}</div>{% endif %}
  {% for f in it.payload.findings %}<div class="text-xs text-2"><span class="mono">{{ f.scene_id }}</span> · {{ f.issue }}</div>{% endfor %}
</div>
{% endif %}
```

**`_flow_action_body.html`** (جدید؛ جزئیاتی که با باز کردن سطر بارگذاری می‌شود). هیچ جزئیاتی حذف نشده؛ فقط پشت سطر رفته است:

```html
{% load panel_extras %}
{% if find %}
  <div class="ltr text-xs text-2">queries: {{ find.queries|join:" | " }}</div>
  <div class="text-xs text-2">
    کاندید <span class="num">{{ find.candidates }}</span> · دانلودشده <span class="num">{{ find.downloaded }}</span>
    {% if find.asset_id %} · <span class="ltr mono">{{ find.asset_id }}</span>{% endif %}
    {% if find.verified %} · با مدل بینایی تایید شد{% endif %}
  </div>
  {% if find.reason %}<div class="text-xs text-3">{{ find.reason }}</div>{% endif %}
  {% for pr in find.problems %}<div class="ltr text-xs text-warning">{{ pr }}</div>{% endfor %}
{% else %}
  {% if say %}<div class="markdown-body text-sm" data-md>{{ say|truncatechars:3000 }}</div>{% endif %}
  <div class="text-xs text-3">ورودی</div>
  <pre class="ltr"><code class="language-json">{{ args|pretty }}</code></pre>
  {% if result %}
    <div class="flex items-center gap-2 text-xs text-3">نتیجه{% if not result.ok %} <span class="chip" data-s="failed">خطا</span>{% endif %}</div>
    <pre class="ltr whitespace-pre-wrap">{{ result.text }}</pre>
  {% else %}
    <div class="text-xs text-3">هنوز نتیجه‌ای نیامده</div>
  {% endif %}
  {% for c in children %}
    {% if c.type == "file" %}
      <div class="ltr mono text-xs text-3">{{ c.payload.kind }} {{ c.payload.path }} · <span class="num">{{ c.payload.bytes }}</span> B</div>
      <pre class="ltr"><code class="language-diff">{{ c.payload.diff }}</code></pre>
    {% elif c.type == "render" %}
      <img class="max-h-80 self-start rounded border border-base-300" src="/panel/media/{{ run.pk }}/{{ c.payload.path }}?e={{ c.id }}" alt="{{ c.payload.path }}" loading="lazy">
      {% for i in c.payload.issues %}<div class="ltr flex items-center gap-1 text-xs text-warning">{% icon "triangle-alert" "size-3" %}{{ i }}</div>{% endfor %}
    {% elif c.type == "page" %}
      <div class="text-xs text-2">صفحه‌ی خوانده‌شده:
        {% if c.payload.url|slice:":4" == "http" %}<a class="link ltr" href="{{ c.payload.url }}" target="_blank" rel="noopener noreferrer">{{ c.payload.url|truncatechars:80 }}</a>
        {% else %}<span class="ltr">{{ c.payload.url|truncatechars:80 }}</span>{% endif %}
        {% if not c.payload.relevant %} · نامرتبط{% endif %}
      </div>
    {% endif %}
  {% endfor %}
  {% if call %}
  <div class="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-base-300 pt-2 text-xs text-3">
    <span class="mono">{{ call.model.display_name }}</span>
    <span>کلید <span class="ltr">{{ call.key.label }}</span></span>
    <span>ورودی <span class="num">{{ call.input_tokens }}</span> · خروجی <span class="num">{{ call.output_tokens }}</span> · کش <span class="num">{{ call.cached_tokens }}</span></span>
    <span class="num">{{ call.latency_ms }}ms</span>
    <button type="button" class="btn btn-ghost btn-xs" hx-get="{% url 'panel-call' call.pk %}" hx-target="#modal-slot">جزئیات تماس</button>
  </div>
  {% endif %}
{% endif %}
```

**`_flow_oob.html`** (جدید؛ تنها پاسخ پولر). کارت تایید فقط با `with_approval` می‌آید و فرم ورودی اصلاً در آن نیست:

```html
{% load panel_extras %}
{% include "panel/_flow.html" %}
{% include "panel/_strip.html" %}
{% include "panel/_run_stats.html" %}
<span id="run-status" hx-swap-oob="true">{% include "panel/_status.html" with s=status_key %}</span>
{% if tree %}{% include "panel/_tree.html" %}{% endif %}
{% if with_approval %}<div id="approval-slot" class="mt-4" hx-swap-oob="true">{% if approval %}{% include "panel/_approval.html" %}{% endif %}</div>{% endif %}
```

**`_strip.html`** (جدید؛ «مرحله‌ی فعلی» دقیقاً به‌جای کادر ورودی و هم‌ارتفاع آن). در حالت `idle` با CSS پنهان می‌شود و فرم ورودی ظاهر می‌شود:

```html
{% load panel_extras %}
<div id="strip" class="strip surface" data-state="{{ state }}" role="status" aria-live="polite"{% if oob %} hx-swap-oob="true"{% endif %}>
  {% if state == "running" %}
    <span class="loading loading-spinner loading-sm shrink-0 text-[var(--color-accent)]"></span>
    <div class="min-w-0 flex-1">
      <div class="text-sm font-medium">{{ flow.phase_label|default:"در صف اجرا" }}</div>
      {% if flow.goal %}<div class="mt-1 truncate text-xs text-2">{{ flow.goal }}</div>{% endif %}
    </div>
    {% if cancellable %}
    <button type="button" class="btn btn-ghost btn-sm" hx-post="{% url 'panel-run-cancel' run.pk %}" hx-confirm="اجرا لغو شود؟" hx-swap="none">لغو</button>
    {% endif %}
  {% elif state == "waiting" %}
    {% icon "pause" "size-5 shrink-0 text-warning" %}
    <div class="min-w-0 flex-1">
      <div class="text-sm font-medium">منتظر تایید شما</div>
      <div class="mt-1 text-xs text-2">سناریو و قرارداد طراحی آماده است؛ بررسی، ویرایش و تایید کن.</div>
    </div>
    <button type="button" class="btn btn-sm" data-scroll-to="#approval-card">رفتن به کارت تایید</button>
  {% elif state == "orphan" %}
    {% icon "triangle-alert" "size-5 shrink-0 text-warning" %}
    <div class="min-w-0 flex-1 text-sm">اجرا با ری‌استارت سرور قطع شد؛ می‌توانی از آخرین چک‌پوینت ادامه دهی.</div>
    <button type="button" class="btn btn-sm btn-primary" hx-post="{% url 'panel-run-continue' run.pk %}" hx-swap="none" hx-disabled-elt="this">{% icon "rotate-ccw" %}ادامه</button>
    <button type="button" class="btn btn-sm btn-ghost text-error" hx-post="{% url 'panel-run-fail-orphan' run.pk %}" hx-swap="none" hx-disabled-elt="this">پایان با خطا</button>
  {% elif state == "failed" %}
    {% icon "circle-x" "size-5 shrink-0 text-error" %}
    <div class="min-w-0 flex-1">
      <div class="text-sm font-medium">اجرا ناموفق بود</div>
      {% if run.error %}<div class="ltr mt-1 line-clamp-2 text-xs text-2" title="{{ run.error }}">{{ run.error }}</div>{% endif %}
    </div>
    <a class="btn btn-sm" href="{% url 'panel-home' %}">پروژه‌ی جدید</a>
  {% elif state == "cancelled" %}
    {% icon "circle-slash" "size-5 shrink-0 text-3" %}
    <div class="min-w-0 flex-1 text-sm">این اجرا لغو شد.</div>
    <a class="btn btn-sm" href="{% url 'panel-home' %}">پروژه‌ی جدید</a>
  {% elif state == "closed" %}
    {% icon "circle-check" "size-5 shrink-0 text-3" %}
    <div class="min-w-0 flex-1 text-sm">این اجرا تمام شد و گفتگو ندارد.</div>
  {% endif %}
</div>
```

**`_tree.html`** (جدید؛ درخت فایل سمت چپ با دکمه‌های آیکونی دانلود در بالا):

```html
{% load panel_extras %}
<div id="tree" class="tree" data-tv="{{ tv }}"{% if oob %} hx-swap-oob="true"{% endif %}>
  <div class="tree-head">
    <span class="text-sm font-medium">فایل‌ها</span>
    <span class="flex-1"></span>
    {% if tree.has_slides %}
    <a class="btn btn-ghost btn-xs btn-square" href="{% url 'panel-run-download' run.pk %}" title="دانلود اسلایدها (ZIP)" aria-label="دانلود اسلایدها">{% icon "download" %}</a>
    {% endif %}
    {% if tree.has_media %}
    <a class="btn btn-ghost btn-xs btn-square" href="{% url 'panel-run-download' run.pk %}?what=media" title="دانلود رسانه‌ها (ZIP)" aria-label="دانلود رسانه‌ها">{% icon "folder-down" %}</a>
    {% endif %}
    <button type="button" class="btn btn-ghost btn-xs btn-square xl:hidden" data-tree-toggle aria-label="بستن">{% icon "x" %}</button>
  </div>
  {% for g in tree.groups %}
  <details class="tree-group" id="tg-{{ g.key }}" data-keep{% if g.open %} open{% endif %}>
    <summary>{% icon g.icon "size-4 text-3" %}<span>{{ g.label }}</span><span class="num text-3">{{ g.items|length }}</span></summary>
    {% if g.grid %}
    <div class="tree-grid">
      {% for it in g.items %}
      <button type="button" class="tree-tile" data-preview="{{ it.ref }}" title="{{ it.label }}">
        <span class="tree-tile-img">
          {% if it.thumb %}<img src="{{ it.thumb }}" alt="{{ it.label }}" loading="lazy">
          {% else %}<span class="flex h-full items-center justify-center">{% icon "loader" "size-4 text-3" %}</span>{% endif %}
          {% if it.status %}<span class="chip" data-s="{{ it.status }}"></span>{% endif %}
        </span>
        <span class="tree-tile-label">{{ it.label }}</span>
      </button>
      {% endfor %}
    </div>
    {% else %}
    <ul>
      {% for it in g.items %}
      <li><button type="button" class="tree-item" data-preview="{{ it.ref }}" title="{{ it.label }}">{% icon it.icon "size-4 text-3" %}<span class="truncate">{{ it.label }}</span></button></li>
      {% endfor %}
    </ul>
    {% endif %}
  </details>
  {% empty %}
  <p class="p-4 text-xs text-3">هنوز فایلی ساخته یا پیوست نشده است.</p>
  {% endfor %}
</div>
```

**`_preview.html`** (جدید؛ جای lightbox قدیم). برای اسلاید سه تب دارد: رندر، کد و تغییرات. کلیدهای چپ و راست بین اسلایدها جابه‌جا می‌کنند و `Esc` می‌بندد:

```html
{% load panel_extras %}
<dialog class="modal modal-open" id="preview-modal" aria-label="{{ title }}">
  <div class="modal-box flex max-h-[90vh] w-11/12 max-w-5xl flex-col gap-3 p-4">
    <div class="flex items-center gap-1">
      <span class="ltr mono min-w-0 flex-1 truncate text-sm">{{ title }}</span>
      {% if prev %}<button type="button" class="btn btn-ghost btn-xs btn-square" data-preview="{{ prev }}" data-nav="prev" aria-label="قبلی">{% icon "chevron-right" %}</button>{% endif %}
      {% if next %}<button type="button" class="btn btn-ghost btn-xs btn-square" data-preview="{{ next }}" data-nav="next" aria-label="بعدی">{% icon "chevron-left" %}</button>{% endif %}
      {% if download %}<a class="btn btn-ghost btn-xs btn-square" href="{{ download }}" download title="دانلود" aria-label="دانلود">{% icon "download" %}</a>{% endif %}
      {% if source %}<a class="btn btn-ghost btn-xs btn-square" href="{{ source }}" target="_blank" rel="noopener noreferrer" title="منبع" aria-label="منبع">{% icon "external-link" %}</a>{% endif %}
      <button type="button" class="btn btn-ghost btn-xs btn-square" data-preview-close aria-label="بستن">{% icon "x" %}</button>
    </div>
    {% if meta %}
    <div class="flex flex-wrap gap-x-4 gap-y-1 text-xs text-3">
      {% for k, v in meta %}{% if v %}<span>{{ k }}: <span class="ltr">{{ v }}</span></span>{% endif %}{% endfor %}
    </div>
    {% endif %}
    <div class="min-h-0 flex-1 overflow-auto">
      {% if render %}
      <div role="tablist" class="tabs tabs-lift">
        <input type="radio" name="pv" class="tab" aria-label="رندر" checked>
        <div class="tab-content bg-base-100 p-3"><img src="{{ render }}" alt="{{ title }}" class="mx-auto max-h-[68vh] rounded border border-base-300"></div>
        <input type="radio" name="pv" class="tab" aria-label="کد">
        <div class="tab-content bg-base-100 p-3"><pre class="ltr text-xs"><code class="language-html">{{ text }}</code></pre></div>
        {% if revisions %}
        <input type="radio" name="pv" class="tab" aria-label="تغییرات">
        <div class="tab-content space-y-3 bg-base-100 p-3">
          {% for r in revisions %}
          <div>
            <div class="text-xs text-3">{{ r.agent|agent_fa }} · <span class="num">{{ r.created_at|date:"H:i:s" }}</span></div>
            <pre class="ltr mt-1 text-xs"><code class="language-diff">{{ r.diff|truncatechars:8000 }}</code></pre>
          </div>
          {% endfor %}
        </div>
        {% endif %}
      </div>
      {% elif image %}
      <img src="{{ image }}" alt="{{ title }}" class="mx-auto max-h-[70vh] rounded border border-base-300 bg-white">
      {% else %}
        {% if audio %}<audio controls preload="metadata" src="{{ audio }}" class="mb-3 w-full"></audio>{% endif %}
        {% if text %}
          {% if markdown %}<div class="markdown-body text-sm" data-md>{{ text }}</div>
          {% else %}<pre class="ltr text-xs"><code{% if text|length > 60000 %} data-hl="1"{% endif %}>{{ text }}</code></pre>{% endif %}
        {% elif audio %}
          <p class="text-xs text-3">هنوز متنی از این صوت ساخته نشده است.</p>
        {% endif %}
      {% endif %}
    </div>
  </div>
  <div class="modal-backdrop" data-preview-close></div>
</dialog>
```

## ۵. ورودی یکپارچه، ضبط صوت، استودیو و پوسته (CSS/JS)

### `_composer.html` (جدید)

یک فرم برای دو حالت دارد. `new` در استودیو است: بوم، سقف هزینه و اسکیل‌ها فقط همین‌جا هستند. `chat` بعد از ساخت است. پیوست از هر نوعی پذیرفته می‌شود، دکمه‌ی ضبط کنار ورودی است و کادر متن تا ۵ خط بلند می‌شود:

```html
{% load panel_extras %}
<form id="composer" class="composer surface" data-mode="{{ mode }}"
      {% if mode == "new" %}hx-post="{% url 'panel-run-create' %}" hx-target="#new-error" hx-swap="innerHTML"{% else %}hx-post="{% url 'panel-run-chat' run.pk %}" hx-swap="none"{% endif %}
      hx-disabled-elt="find button[type=submit]">
  <div id="composer-chips" class="composer-chips"></div>
  <textarea name="{% if mode == 'new' %}topic{% else %}message{% endif %}" rows="1" data-autogrow class="composer-input"
            aria-label="{% if mode == 'new' %}موضوع یا متن{% else %}پیام به Orchestrator{% endif %}"
            placeholder="{% if mode == 'new' %}موضوع را بنویس یا متن آماده را بچسبان؛ سند، صوت و تصویر را پیوست کن{% else %}مثلاً: عنوان اسلاید ۲ را کوتاه‌تر کن{% endif %}"></textarea>
  {% if mode == "new" %}
  <div class="flex flex-wrap items-center gap-2 text-xs">
    <label class="flex items-center gap-1 text-2">{% icon "ratio" "size-4 text-3" %}
      <select name="canvas" class="select select-ghost select-xs" aria-label="ابعاد بوم">
        <option value="auto" selected>بوم خودکار</option>
        {% for key, wh in canvas_presets.items %}<option value="{{ key }}">{{ key }} · {{ wh.0 }}×{{ wh.1 }}</option>{% endfor %}
      </select>
    </label>
    <label class="flex items-center gap-1 text-2">{% icon "gauge" "size-4 text-3" %}
      <select name="budget" class="select select-ghost select-xs" aria-label="سقف هزینه">
        <option value="" selected>بدون سقف هزینه</option>
        <option value="300k">سقف ۳۰۰ هزار توکن</option>
        <option value="1m">سقف ۱ میلیون توکن</option>
        <option value="3m">سقف ۳ میلیون توکن</option>
      </select>
    </label>
    {% if playbooks %}
    <input type="hidden" name="skill_present" value="1">
    <details class="dropdown">
      <summary class="btn btn-ghost btn-xs">{% icon "book-open" "size-4" %}اسکیل‌ها <span class="num text-3">{{ playbooks|length }}</span></summary>
      <div class="dropdown-content surface z-20 mt-1 w-72 space-y-1 p-2">
        {% for pb in playbooks %}
        <label class="flex cursor-pointer items-start gap-2 rounded-[6px] p-1.5 hover:bg-[var(--raised)]">
          <input type="checkbox" name="skill" value="{{ pb.sk.slug }}" class="checkbox checkbox-xs mt-0.5" checked>
          <span><b class="block">{{ pb.sk.name }} <span class="ltr mono text-3">v{{ pb.version.number }}</span></b><span class="text-3">{{ pb.agents|join:"، " }}</span></span>
        </label>
        {% endfor %}
        <a href="{% url 'panel-skills' %}?tab=matrix" class="block px-1.5 pt-1 text-3 hover:underline">تنظیم اتصال‌ها</a>
      </div>
    </details>
    {% endif %}
  </div>
  {% endif %}
  <div class="composer-bar">
    <label class="btn btn-ghost btn-sm btn-square" title="پیوست (سند، صوت، تصویر، SVG)" aria-label="پیوست">
      {% icon "paperclip" %}
      <input type="file" class="hidden" multiple
             accept=".png,.jpg,.jpeg,.webp,.gif,.svg,.mp3,.wav,.m4a,.aac,.ogg,.flac,.txt,.md,.pdf,.docx"
             data-chat-upload="{% url 'panel-upload' %}" data-target="#composer-chips" data-field="{{ field }}" data-form="composer">
    </label>
    <button type="button" class="btn btn-ghost btn-sm btn-square" data-rec title="ضبط صدا" aria-label="ضبط صدا">
      {% icon "mic" "rec-mic size-4" %}{% icon "square" "rec-stop size-4" %}
    </button>
    <span data-rec-time class="num text-xs text-error" hidden>0:00</span>
    <span class="flex-1"></span>
    {% if mode == "new" and blockers %}<span class="text-xs text-error">{{ blockers.0.label }}</span>{% endif %}
    <button type="submit" class="btn btn-primary btn-sm"{% if mode == "new" and blockers %} disabled{% endif %}>
      {% if mode == "new" %}{% icon "play" %}شروع ساخت{% else %}{% icon "send" %}ارسال{% endif %}
    </button>
  </div>
</form>
```

### `studio.html` (کامل)

قرارداد `POST /panel/new/` همان فاز ۲۰ است: `topic`، `attach`، `canvas`، `budget`، `skill`، `skill_present`. پس `run_new` دست نمی‌خورد.

```html
{% extends "panel/base.html" %}
{% load panel_extras %}
{% block title %}پروژه‌ی جدید{% endblock %}
{% block content %}
<div class="mx-auto flex max-w-3xl flex-col gap-4 pt-4 lg:pt-16">
  <div class="mb-2 text-center">
    <h1 class="text-2xl font-medium tracking-tight">چه بسازیم؟</h1>
    <p class="mt-2 text-sm text-2">موضوع بنویس، متن بچسبان، یا سند، صوت و تصویر پیوست کن. بقیه را Orchestrator تصمیم می‌گیرد.</p>
  </div>
  {% include "panel/_setup_checklist.html" %}
  <div id="new-error"></div>
  {% include "panel/_composer.html" with mode="new" field="attach" %}
</div>

<div class="mx-auto mt-12 max-w-5xl">
  <div class="mb-3 flex items-center justify-between">
    <h2 class="text-base font-semibold">پروژه‌های اخیر</h2>
    <a href="{% url 'panel-runs' %}" class="text-xs text-2 hover:underline">همه‌ی پروژه‌ها</a>
  </div>
  {% if recent %}
  <div class="grid gap-3 md:grid-cols-2 lg:grid-cols-4">
    {% for it in recent %}
    <a href="{% url 'panel-run' it.r.pk %}" class="surface flex flex-col justify-between gap-3 p-4 transition-colors hover:bg-[var(--raised)]">
      <div class="flex items-start justify-between gap-2">
        <span class="line-clamp-2 font-medium">{{ it.r.title|default:it.r.pk|truncatechars:40 }}</span>
        {% if it.orphan %}{% include "panel/_status.html" with s="interrupted" %}{% else %}{% include "panel/_status.html" with s=it.r.status %}{% endif %}
      </div>
      <div class="flex flex-wrap items-center justify-between gap-2 text-xs text-3">
        <span class="num">{{ it.r.created_at|date:"m/d H:i" }}</span>
        <span><span class="num">{{ it.slides }}</span> اسلاید · <span class="num mono">${{ it.cost_usd|floatformat:4 }}</span></span>
      </div>
    </a>
    {% endfor %}
  </div>
  {% else %}
  {% include "panel/_empty.html" with title="هنوز پروژه‌ای نساخته‌اید" hint="از کادر بالا یک موضوع، متن یا فایل بدهید." %}
  {% endif %}
</div>
{% endblock %}
```

### `apps/panel/static/panel/panel.css` (به انتهای فایل اضافه شود؛ چیزی حذف نشود)

```css
/* ----------------------------------------------------------- project workspace */
.ws { display: grid; grid-template-columns: minmax(0, 1fr); height: 100%; min-height: 0; }
.ws-center { display: flex; flex-direction: column; min-width: 0; min-height: 0; }
.ws-col { width: 100%; max-width: 880px; margin-inline: auto; }
.ws-head { flex: none; height: 56px; padding: 0 24px; border-bottom: 1px solid var(--color-base-300); background: var(--color-base-100); }
.ws-head > .ws-col { position: relative; display: flex; align-items: center; gap: 12px; height: 100%; }
.head-usage > summary { list-style: none; display: flex; align-items: center; gap: 8px; height: 32px; padding: 0 8px; border-radius: 8px; cursor: pointer; transition: background-color .15s; }
.head-usage > summary::-webkit-details-marker { display: none; }
.head-usage > summary:hover, .head-usage[open] > summary { background: var(--raised); }
.head-usage-panel { position: absolute; inset-inline: 0; top: calc(100% + 4px); z-index: 20; max-height: 70vh; overflow-y: auto; padding: 16px; }
.ws-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 24px; }
.ws-composer { flex: none; padding: 12px 24px 16px; }
.ws-tree { display: none; flex-direction: column; min-height: 0; overflow-y: auto; background: var(--color-base-100); border-inline-start: 1px solid var(--color-base-300); }
.ws.tree-open .ws-tree { display: flex; position: fixed; inset-block: 0; inset-inline-end: 0; width: min(340px, 90vw); z-index: 40; }
@media (min-width: 1280px) {
  .ws { grid-template-columns: minmax(0, 1fr) 320px; }
  .ws-tree, .ws.tree-open .ws-tree { display: flex; position: static; width: auto; }
}

/* flow */
.flow { display: flex; flex-direction: column; gap: 16px; }
.flow details > summary, .tree details > summary { list-style: none; cursor: pointer; }
.flow details > summary::-webkit-details-marker, .tree details > summary::-webkit-details-marker { display: none; }
.phase-head { display: flex; align-items: center; gap: 8px; min-height: 32px; font-size: .875rem; }
.phase-caret { margin-inline-start: auto; color: var(--text-3); transition: transform .15s; }
.phase[open] .phase-caret { transform: rotate(180deg); }
.lanes { display: flex; flex-direction: column; gap: 8px; margin-top: 8px; padding-inline-start: 12px; border-inline-start: 1px solid var(--color-base-300); }
.lane-head { display: flex; align-items: center; gap: 8px; height: 28px; font-size: .75rem; color: var(--text-3); }
.act-row { display: flex; align-items: center; gap: 8px; min-height: 32px; padding: 4px 8px; border-radius: 8px; font-size: .8125rem; color: var(--text-2); transition: background-color .15s, color .15s; }
.act-row:hover, .act[open] > .act-row { background: var(--raised); color: var(--color-base-content); }
.act-title { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.act[open] .act-title { white-space: normal; }
.act-thumb { width: 24px; height: 24px; flex: none; border-radius: 4px; object-fit: cover; border: 1px solid var(--color-base-300); }
.act-body { display: flex; flex-direction: column; gap: 8px; margin: 4px 0 8px; padding: 12px; border-radius: 8px; background: var(--raised); font-size: .8125rem; }
.act-body pre { max-height: 320px; overflow: auto; font-size: .75rem; }
.note { padding: 4px 8px; font-size: .8125rem; color: var(--text-2); }

/* current step + composer: the same box, never both */
.strip { display: flex; align-items: center; gap: 12px; min-height: 112px; padding: 16px; }
.strip[data-state="idle"] { display: none; }
.composer { display: flex; flex-direction: column; gap: 8px; min-height: 112px; padding: 12px; transition: border-color .15s; }
.composer:focus-within { border-color: color-mix(in oklab, var(--color-accent) 50%, var(--color-base-300)); }
.ws-composer .composer { display: none; }
.ws-composer:has(#strip[data-state="idle"]) .composer { display: flex; }
.composer-input { width: 100%; resize: none; border: 0; background: transparent; padding: 4px; font-size: .9375rem; line-height: 1.75; min-height: 1.75em; max-height: calc(1.75em * 5 + 8px); overflow-y: auto; }
.composer-input:focus-visible { outline: 0; }
.composer-bar { display: flex; align-items: center; gap: 4px; margin-top: auto; }
.composer-chips { display: grid; gap: 8px; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); }
.composer-chips:empty { display: none; }
[data-rec] .rec-stop, [data-rec][data-recording] .rec-mic { display: none; }
[data-rec][data-recording] .rec-stop { display: inline-block; }
[data-rec][data-recording] { color: var(--color-error); }

/* work tree */
.tree-head { position: sticky; top: 0; z-index: 1; display: flex; align-items: center; gap: 4px; height: 56px; padding: 0 12px; border-bottom: 1px solid var(--color-base-300); background: var(--color-base-100); }
.tree-group { padding: 4px 8px; }
.tree-group > summary { display: flex; align-items: center; gap: 8px; height: 32px; padding: 0 4px; font-size: .8125rem; color: var(--text-2); }
.tree-item { display: flex; align-items: center; gap: 8px; width: 100%; height: 32px; padding: 0 8px; border-radius: 8px; font-size: .8125rem; color: var(--text-2); text-align: start; transition: background-color .15s, color .15s; }
.tree-item:hover { background: var(--raised); color: var(--color-base-content); }
.tree-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; padding: 4px; }
.tree-tile { display: flex; flex-direction: column; gap: 4px; min-width: 0; text-align: start; }
.tree-tile-img { position: relative; display: block; aspect-ratio: 4 / 5; overflow: hidden; border-radius: 6px; border: 1px solid var(--color-base-300); background: var(--raised); transition: border-color .15s; }
.tree-tile-img img { width: 100%; height: 100%; object-fit: contain; }
.tree-tile:hover .tree-tile-img { border-color: var(--text-3); }
.tree-tile-img .chip { position: absolute; top: 4px; inset-inline-start: 4px; }
.tree-tile-label { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: .6875rem; color: var(--text-3); }
```

### `apps/panel/static/panel/panel.js` (جایگزین کامل)

```javascript
(function () {
  // ------------------------------------------------------------- markdown + icons
  function renderMarkdown(root) {
    root.querySelectorAll("[data-md]:not([data-done])").forEach(function (el) {
      el.dataset.done = "1";
      if (!window.marked || !window.DOMPurify) return;
      el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent));
    });
    root.querySelectorAll("pre code:not([data-hl])").forEach(function (c) {
      c.dataset.hl = "1";
      if (window.hljs) hljs.highlightElement(c);
    });
  }

  function enhance(root) {
    root = root || document;
    renderMarkdown(root);
    if (window.lucide) {
      try {
        lucide.createIcons({ attrs: { "stroke-width": 1.5 } });
      } catch (e) {
        /* an unknown icon name must not break the page */
      }
    }
  }

  function applyTheme(t) {
    document.documentElement.dataset.theme = "slidegen-" + t;
    localStorage.setItem("theme", t);
    var light = document.getElementById("hl-light");
    var dark = document.getElementById("hl-dark");
    if (light) light.disabled = t === "dark";
    if (dark) dark.disabled = t !== "dark";
  }

  window.toast = function (text, kind) {
    var slot = document.getElementById("toast-slot");
    if (!slot) return;
    var el = document.createElement("div");
    el.className =
      "alert " +
      ({ error: "alert-error", success: "alert-success", warning: "alert-warning" }[kind] || "");
    el.textContent = text;
    slot.appendChild(el);
    setTimeout(function () {
      el.remove();
    }, 6000);
  };

  // ------------------------------------------------- flow: keep state across OOB swaps
  var kept = {}; // id of <details data-keep> -> open
  var stick = true; // the user is at the bottom of the flow
  var pending = false;

  function restoreFlow() {
    document.querySelectorAll("details[data-keep][id]").forEach(function (d) {
      if (d.id in kept && d.open !== kept[d.id]) d.open = kept[d.id];
    });
    var sc = document.getElementById("flow-scroll");
    if (sc && stick) sc.scrollTop = sc.scrollHeight;
  }

  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(function () {
      pending = false;
      enhance();
      restoreFlow();
    });
  }

  window.flowParam = function (id, attr) {
    var el = document.getElementById(id);
    return el ? el.getAttribute(attr) || "" : "";
  };

  // "toggle" does not bubble: listen in the capture phase
  document.addEventListener(
    "toggle",
    function (e) {
      var d = e.target;
      if (d.matches && d.matches("details[data-keep][id]")) kept[d.id] = d.open;
    },
    true
  );
  document.addEventListener(
    "scroll",
    function (e) {
      var s = e.target;
      if (s.id === "flow-scroll") stick = s.scrollHeight - s.scrollTop - s.clientHeight < 80;
    },
    true
  );

  // ------------------------------------------------------------------ uploads
  function csrfToken() {
    var h = document.body.getAttribute("hx-headers");
    return h ? JSON.parse(h)["X-CSRFToken"] : "";
  }

  function uploadFiles(files, inp) {
    var target = document.querySelector(inp.dataset.target);
    var field = inp.dataset.field || "upload";
    var formId = inp.dataset.form || "";
    Array.from(files).forEach(function (file) {
      var fd = new FormData();
      fd.append("file", file);
      fd.append("field", field);
      fetch(inp.dataset.chatUpload, { method: "POST", body: fd, headers: { "X-CSRFToken": csrfToken() } })
        .then(function (r) {
          var trig = r.headers.get("HX-Trigger");
          if (trig) {
            try {
              var obj = JSON.parse(trig);
              if (obj.toast) window.toast(obj.toast.text, obj.toast.kind);
            } catch (err) {}
          }
          return r.ok ? r.text() : "";
        })
        .then(function (html) {
          if (!html || !target) return;
          target.insertAdjacentHTML("beforeend", html);
          if (formId) {
            var added = target.lastElementChild;
            if (added) {
              added.querySelectorAll("input[type='hidden']").forEach(function (h) {
                h.setAttribute("form", formId);
              });
            }
          }
          enhance();
        })
        .catch(function () {
          window.toast("آپلود ناموفق بود", "error");
        });
    });
  }
  window.uploadFiles = uploadFiles;

  document.addEventListener("change", function (e) {
    var inp = e.target.closest("[data-chat-upload]");
    if (!inp) return;
    uploadFiles(inp.files || [], inp);
    inp.value = "";
  });

  // ---------------------------------------------------- voice -> WAV 16kHz mono
  var REC_MAX_S = 540; // ~17MB WAV, under the 18MB upload cap
  var rec = null;

  function wavFromBuffer(buf) {
    var data = buf.getChannelData(0);
    var n = data.length;
    var v = new DataView(new ArrayBuffer(44 + n * 2));
    function str(o, s) {
      for (var i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i));
    }
    str(0, "RIFF");
    v.setUint32(4, 36 + n * 2, true);
    str(8, "WAVE");
    str(12, "fmt ");
    v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); // PCM
    v.setUint16(22, 1, true); // mono
    v.setUint32(24, buf.sampleRate, true);
    v.setUint32(28, buf.sampleRate * 2, true);
    v.setUint16(32, 2, true);
    v.setUint16(34, 16, true);
    str(36, "data");
    v.setUint32(40, n * 2, true);
    for (var i = 0; i < n; i++) {
      var s = Math.max(-1, Math.min(1, data[i]));
      v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    }
    return new Blob([v], { type: "audio/wav" });
  }

  function toWav16k(blob) {
    return blob
      .arrayBuffer()
      .then(function (ab) {
        var AC = window.AudioContext || window.webkitAudioContext;
        var ctx = new AC();
        return ctx.decodeAudioData(ab).then(function (decoded) {
          ctx.close();
          var off = new OfflineAudioContext(1, Math.ceil(decoded.duration * 16000), 16000);
          var src = off.createBufferSource();
          src.buffer = decoded;
          src.connect(off.destination); // stereo is down-mixed to the 1-channel destination
          src.start();
          return off.startRendering();
        });
      })
      .then(wavFromBuffer);
  }

  function stopRec() {
    if (rec && rec.mr.state !== "inactive") rec.mr.stop();
  }

  function startRec(btn) {
    var form = btn.closest("form");
    var inp = form ? form.querySelector("[data-chat-upload]") : null;
    if (!inp || !navigator.mediaDevices || !window.MediaRecorder) {
      window.toast("مرورگر ضبط صوت را پشتیبانی نمی‌کند", "error");
      return;
    }
    navigator.mediaDevices
      .getUserMedia({ audio: true })
      .then(function (stream) {
        var chunks = [];
        var mr = new MediaRecorder(stream);
        var t0 = Date.now();
        var clock = btn.parentElement.querySelector("[data-rec-time]");
        rec = {
          mr: mr,
          timer: setInterval(function () {
            var s = Math.floor((Date.now() - t0) / 1000);
            if (clock) clock.textContent = Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
            if (s >= REC_MAX_S) stopRec();
          }, 500),
        };
        btn.dataset.recording = "1";
        if (clock) clock.hidden = false;
        mr.ondataavailable = function (e) {
          if (e.data.size) chunks.push(e.data);
        };
        mr.onstop = function () {
          clearInterval(rec.timer);
          rec = null;
          stream.getTracks().forEach(function (t) {
            t.stop();
          });
          delete btn.dataset.recording;
          if (clock) {
            clock.hidden = true;
            clock.textContent = "0:00";
          }
          toWav16k(new Blob(chunks, { type: mr.mimeType || "audio/webm" }))
            .then(function (wav) {
              var name = "voice-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".wav";
              uploadFiles([new File([wav], name, { type: "audio/wav" })], inp);
            })
            .catch(function () {
              window.toast("تبدیل صدا ناموفق بود", "error");
            });
        };
        mr.start(1000);
      })
      .catch(function () {
        window.toast("دسترسی به میکروفون داده نشد", "error");
      });
  }

  // ------------------------------------------------------------------ composer
  function grow(ta) {
    ta.style.height = "auto";
    var max = parseFloat(getComputedStyle(ta).maxHeight) || 9999;
    ta.style.height = Math.min(ta.scrollHeight, max) + "px";
  }

  function resetComposer(form) {
    var ta = form.querySelector("[data-autogrow]");
    if (ta) {
      ta.value = "";
      grow(ta);
    }
    var chips = form.querySelector(".composer-chips");
    if (chips) chips.innerHTML = "";
  }

  document.addEventListener("input", function (e) {
    if (e.target.matches && e.target.matches("[data-autogrow]")) grow(e.target);
  });

  document.addEventListener("keydown", function (e) {
    var ta = e.target.closest && e.target.closest("[data-autogrow]");
    if (ta && e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      var btn = ta.form.querySelector("button[type=submit]");
      if (!btn || !btn.disabled) ta.form.requestSubmit(btn || undefined);
      return;
    }
    var pm = document.getElementById("preview-modal");
    if (!pm) return;
    if (e.key === "Escape") {
      pm.remove();
    } else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.target.closest("input, textarea")) {
      var nav = pm.querySelector(e.key === "ArrowLeft" ? "[data-nav=next]" : "[data-nav=prev]"); // RTL
      if (nav) nav.click();
    }
  });

  // ------------------------------------------------------------------ clicks
  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-theme-toggle]")) {
      applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "light" : "dark");
    }
    var rm = e.target.closest("[data-remove-chip]");
    if (rm) rm.closest("[data-chip]").remove();

    var rb = e.target.closest("[data-rec]");
    if (rb) {
      if (rec) stopRec();
      else startRec(rb);
    }

    var p = e.target.closest("[data-preview]");
    if (p) {
      var ws = document.querySelector("[data-preview-url]");
      if (ws && window.htmx) {
        htmx.ajax("GET", ws.dataset.previewUrl + "?ref=" + encodeURIComponent(p.dataset.preview), {
          target: "#modal-slot",
          swap: "innerHTML",
        });
      }
    }
    if (e.target.closest("[data-preview-close]")) {
      var pm = document.getElementById("preview-modal");
      if (pm) pm.remove();
    }
    if (e.target.closest("[data-tree-toggle]")) {
      var w = document.querySelector(".ws");
      if (w) w.classList.toggle("tree-open");
    }
    var st = e.target.closest("[data-scroll-to]");
    if (st) {
      var t = document.querySelector(st.dataset.scrollTo);
      if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });

  // ------------------------------------------------------------------ htmx hooks
  document.addEventListener("DOMContentLoaded", function () {
    applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "dark" : "light");
    enhance();
    document.querySelectorAll("[data-autogrow]").forEach(grow);
    restoreFlow();
  });
  document.body.addEventListener("htmx:afterSettle", function () {
    enhance();
  });
  if (window.htmx) htmx.onLoad(schedule); // after htmx processed new (also OOB) content
  document.body.addEventListener("htmx:afterRequest", function (e) {
    var c = document.getElementById("composer");
    var cfg = e.detail.requestConfig || {};
    if (
      c &&
      c.dataset.mode === "chat" &&
      e.detail.successful &&
      cfg.path === c.getAttribute("hx-post") &&
      !e.detail.xhr.getResponseHeader("HX-Retarget") // the stale-cache modal is not a send
    ) {
      resetComposer(c);
    }
  });
  document.body.addEventListener("toast", function (e) {
    window.toast(e.detail.text, e.detail.kind);
  });
  document.body.addEventListener("htmx:responseError", function (e) {
    window.toast("خطا " + e.detail.xhr.status, "error");
  });
  document.body.addEventListener("htmx:sendError", function () {
    window.toast("ارتباط با سرور برقرار نشد", "error");
  });
})();
```

`lab.html` همان `data-chat-upload` قبلی را دارد و بدون تغییر با `uploadFiles` کار می‌کند؛ به آن دست نزن.

## ۶. چت پروژه: جمع‌بندی رفتار

کد این بخش در بخش ۴ آمده است: `run_chat`، `tools_inputs.run_inputs`، تغییرات `orchestrator_chat` و `prompts` و `chat.capability_problem`. رفتار نهایی:

| پیوست در چت پروژه | چه می‌شود | Orchestrator چطور می‌خواند |
| --- | --- | --- |
| تصویر / SVG | `register_upload` ← `Asset` | `ATTACHED: img_xxxx` ← `look` / `view_image` |
| سند (txt/md/pdf/docx) | متن در `research/inputs/<upload_id>.txt` | `ATTACHED INPUT ... (use read_document)` |
| صوت | فقط `Upload` | `ATTACHED INPUT ... (use transcribe_audio)` و بعد `read_document` |

- `RunMessage.attachments` از این به بعد ترکیبی است: `img_...` و UUID آپلود. `cleanup_uploads` همین حالا UUIDهای `RunMessage.attachments` را «در حال استفاده» حساب می‌کند، پس تغییری لازم ندارد. توضیح فیلد در `models.py` را **عوض نکن** (قاعده‌ی ۳).
- Orchestrator چت **`web_research` نمی‌گیرد.** پژوهش وب فقط در `plan` است (قاعده‌ی ۲۱).
- سند خراب یا بی‌متن ← ۴۲۲ با toast، بدون `RunMessage`، و `busy` هم روشن نمی‌شود.

## ۷. Firecrawl با REST (پیشوند مسیر `base_url` حفظ می‌شود)

`firecrawl-py` پیشوند مسیر را حذف می‌کند (xfail فاز ۱۹). هر سه تماس Firecrawl با یک تابع `httpx` جایگزین می‌شوند. Tavily روی SDK می‌ماند، چون فاز ۱۹ ثابت کرد پیشوند را نگه می‌دارد. اگر شکل payload در `firecrawl/v2/types.py` روشن نبود، **فقط** `firecrawl/v2/methods/search.py` و `scrape.py` در `.venv` را هم فقط‌خواندنی ببین.

### `apps/services/clients.py` (جایگزین کامل)

```python
"""Thin wrappers around Tavily (SDK) and Firecrawl (REST). Key rotation lives in with_service_key()."""

import threading
import time
from dataclasses import dataclass

import httpx
from tavily import TavilyClient
from tavily import errors as te

from apps.services import config
from apps.services.keys import ServiceError, classify_http, with_service_key

FIRECRAWL_DEFAULT = "https://api.firecrawl.dev"
_FC_LOCK = threading.Lock()
_FC_LAST = 0.0
FIRECRAWL_MIN_GAP_S = 0.6


def _firecrawl_throttle():
    global _FC_LAST
    with _FC_LOCK:
        wait = _FC_LAST + FIRECRAWL_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _FC_LAST = time.monotonic()


def _tavily_error(exc: Exception) -> ServiceError:
    msg = str(exc)[:300]
    if isinstance(exc, te.UsageLimitExceededError):
        return ServiceError("quota", msg)
    if isinstance(exc, (te.InvalidAPIKeyError, te.ForbiddenError, te.MissingAPIKeyError)):
        return ServiceError("auth", msg)
    if isinstance(exc, te.TimeoutError):
        return ServiceError("server", msg)
    return ServiceError("bad_request", msg)


def _guard(fn, mapper):
    def wrapped(secret):
        try:
            return fn(secret)
        except ServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise mapper(exc) from exc

    return wrapped


@dataclass
class ImageCandidate:
    title: str
    image_url: str
    width: int | None
    height: int | None
    page_url: str


def firecrawl_base() -> str:
    return config.base_url("firecrawl") or FIRECRAWL_DEFAULT


def firecrawl_post(secret: str, path: str, payload: dict, *, timeout: float = 60.0) -> dict:
    """POST {base}{path} and return `data`. The base keeps its path prefix (a gateway at /fc works)."""
    url = firecrawl_base() + path
    try:
        r = httpx.post(
            url,
            json=payload,
            timeout=timeout,
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
        )
    except httpx.TimeoutException as exc:
        raise ServiceError("server", f"timeout: {type(exc).__name__}") from exc
    except httpx.HTTPError as exc:  # SSL/VPN/DNS: never crash a pipeline, image_finder catches it
        raise ServiceError("network", type(exc).__name__) from exc
    body = r.text[:300].replace(secret, "***")
    if r.status_code >= 400:
        retry = None
        try:
            retry = float(r.headers.get("retry-after"))
        except (TypeError, ValueError):
            pass
        raise ServiceError(
            classify_http(r.status_code, body), f"HTTP {r.status_code}: {body}", retry
        )
    try:
        data = r.json()
    except ValueError as exc:
        raise ServiceError("bad_request", f"not JSON: {body[:120]}") from exc
    if data.get("success") is False:
        raise ServiceError("bad_request", str(data.get("error") or body)[:300])
    return data.get("data") or {}


def tavily_search(
    query: str, *, max_results: int = 5, depth: str = "basic", topic: str = "general"
) -> list[dict]:
    def call(secret):
        r = TavilyClient(api_key=secret, api_base_url=config.base_url("tavily")).search(
            query, max_results=max_results, search_depth=depth, topic=topic
        )
        return [
            {
                "title": x.get("title", ""),
                "url": x["url"],
                "snippet": x.get("content", ""),
                "score": x.get("score"),
            }
            for x in r.get("results", [])
        ]

    return with_service_key("tavily", _guard(call, _tavily_error))


def firecrawl_web_search(query: str, *, limit: int = 5) -> list[dict]:
    def call(secret):
        _firecrawl_throttle()
        d = firecrawl_post(secret, "/v2/search", {"query": query, "limit": limit}, timeout=30)
        return [
            {"title": x.get("title") or "", "url": x["url"], "snippet": x.get("description") or ""}
            for x in (d.get("web") or [])
            if x.get("url")
        ]

    return with_service_key("firecrawl", call)


def firecrawl_image_search(query: str, *, limit: int = 8) -> list[ImageCandidate]:
    """Images come ONLY from Firecrawl (sources=images). Add 'imagesize:1920x1080' for HD."""

    def call(secret):
        _firecrawl_throttle()
        d = firecrawl_post(
            secret,
            "/v2/search",
            {"query": query, "limit": limit, "sources": ["images"]},
            timeout=30,
        )
        return [
            ImageCandidate(
                x.get("title") or "",
                x["imageUrl"],
                x.get("imageWidth"),
                x.get("imageHeight"),
                x.get("url") or "",
            )
            for x in (d.get("images") or [])
            if x.get("imageUrl")
        ]

    return with_service_key("firecrawl", call)


def firecrawl_scrape_markdown(url: str, *, only_main_content: bool = True) -> str:
    def call(secret):
        _firecrawl_throttle()
        d = firecrawl_post(
            secret,
            "/v2/scrape",
            {"url": url, "formats": ["markdown"], "onlyMainContent": only_main_content},
            timeout=90,
        )
        return d.get("markdown") or ""

    return with_service_key("firecrawl", call)
```

### `apps/services/keytest.py` (جایگزین کامل)

```python
"""Real (but cheap) test calls for service keys: Tavily (SDK) and Firecrawl (REST)."""

from tavily import TavilyClient

from apps.services import config
from apps.services.clients import _tavily_error, firecrawl_post
from apps.services.keys import ServiceError


def test_service_key(key) -> dict:
    """One real, cheap call with THIS key. Costs 1 credit."""
    try:
        if key.service == "tavily":
            TavilyClient(api_key=key.secret, api_base_url=config.base_url("tavily")).search(
                "ping", max_results=1
            )
        else:
            firecrawl_post(key.secret, "/v2/search", {"query": "ping", "limit": 1}, timeout=30)
    except ServiceError as e:
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    except Exception as exc:  # noqa: BLE001
        e = (
            _tavily_error(exc)
            if key.service == "tavily"
            else ServiceError("unknown", type(exc).__name__)
        )
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    return {"ok": True, "model": key.service, "tokens": 1}
```

`apps/panel/labels.py`: در `KEY_ERRORS` اگر کلید `network` نبود اضافه شود. الان هست، پس فقط بررسی کن. پاراگراف Firecrawl در `keys.html` در بخش ۴ حذف شد. `firecrawl-py` در `pyproject.toml` و `doctor` می‌ماند (قاعده‌ی ۳).

## ۸. ریزه‌کاری‌ها و پاک‌سازی

- رویداد `step` در `assemble` («جمع‌بندی و گزارش») و `run_turn` («گفتگو با Orchestrator»): کدش در بخش ۱ است.
- سند در آزمایشگاه: کدش در بخش ۴ (`chat.capability_problem`) است.
- قالب‌های حذف‌شده (فهرست بخش ۴) نباید جای دیگری `include` شوند. با ابزار جست‌وجوی خود Claude Code (نه shell) نام‌هایشان را در `apps/panel` بگرد. `api_runs.py` (`/panel/api/runs/<id>/events/`) API است و **می‌ماند**.
- `runs.html` و `_recent_runs` تغییر نمی‌کنند.
- `docs/README.md`: یک بند کوتاه. صفحه‌ی پروژه سه‌ستونه است (منو، روند کار، فایل‌ها)، پولر واحد `runs/<id>/flow/` دارد و ورودی یکپارچه با ضبط صوت.
- `docs/architecture-agents.md`: یک بند کوتاه درباره‌ی `why` (تزریق در `ToolSpec.schema`)، `finalize` در `run_agent` و REST فایرکراول.
- `CLAUDE.md` قاعده‌های تازه:
  - **۲۳. روند کار:** هر ابزار ایجنت فیلد `why` دارد که فقط `ToolSpec.schema()` تزریق و `run_agent` جدا می‌کند؛ مدل‌های آرگومان ابزارها `why` نمی‌گیرند. هر نود گراف و هر نوبت چت با `events.step` شروع می‌شود. پنل روند کار را فقط از `apps/panel/flow.py` و یک پولر (`runs/<id>/flow/`، ۲۰۴ وقتی چیزی عوض نشده) می‌خواند.
  - **۲۴. فضای کار پروژه:** فرم ورودی و کارت تایید هرگز در پولینگ جایگزین نمی‌شوند. پیش‌نمایش فایل فقط از `tree.preview_ctx` و با همان قواعد مسیر `Workspace` انجام می‌شود. Firecrawl فقط از `clients.firecrawl_post` (REST، نه SDK).

## ۹. اصلاحیه بر کد بخش‌های ۱ و ۴ (بر کد بالا مقدم است)

**الف) `finalize` در `agent_loop.run_agent`:** تماس بدون ابزار با تاریخچه‌ای که `tool_calls` و پیام `tool` دارد، روی Claude (از طریق gateway) خطای «tool_use بدون tools» می‌دهد. پس قبل از نوبت جمع‌بندی تاریخچه تخت می‌شود:

```python
def _flatten_tools(messages: list[dict]) -> list[dict]:
    """History without tool_calls / tool messages, so a tools=None call is valid on every provider."""
    out = []
    for m in messages:
        if m["role"] == "tool":
            out.append(
                {"role": "user", "content": f"[result of {m.get('name', 'tool')}]\n{m['content']}"}
            )
        elif m["role"] == "assistant":
            text = m.get("content") or ""
            if m.get("tool_calls"):
                names = ", ".join(tc["function"]["name"] for tc in m["tool_calls"])
                text = (text + "\n" if text else "") + f"[called: {names}]"
            out.append({"role": "assistant", "content": text})  # provider_data هم حذف می‌شود
        else:
            out.append(m)
    return out
```

و در بلوک `if finalize:` به‌جای `messages.append(...)` و `generate(profile, messages, tools=None, ...)`:

```python
    if finalize:
        res = generate(
            profile,
            [*_flatten_tools(messages), {"role": "user", "content": finalize}],
            tools=None,
            run_id=ctx.run_id,
            agent=ctx.agent,
            effort=effort,
        )
        # ... بقیه‌ی بلوک (جمع توکن، last_text، emit) همان
```

**ب) `views.run_resume`:** به‌روزرسانی وضعیت **قبل از** `runner.start` بیاید. اگر بعدش بیاید، ترد ممکن است تا interrupt بعدی برود و ما `waiting_input` تازه را به `running` برگردانیم:

```python
    Run.objects.filter(pk=run.pk, status=Run.Status.WAITING).update(status=Run.Status.RUNNING)
    runner.start(run.id, resume=value)
    return _flow_response(request, run, force=True)
```

**ج) `views.tree_version`:** رندر دوباره بدون تغییر فایل، وضعیت اسلاید را عوض می‌کند (مثلاً «HTML بعد از رندر ویرایش شد» پاک می‌شود). پس آخرین رویداد `render` هم در نسخه بیاید:

```python
def tree_version(run) -> str:
    renders = runner.workspace_root(run.id) / "renders"
    pngs = sum(1 for _ in renders.rglob("*.png")) if renders.exists() else 0
    a = Asset.objects.filter(run_id=run.pk).aggregate(n=Count("id"), m=Max("id"))
    rev = FileRevision.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    rnd = RunEvent.objects.filter(run_id=run.pk, type="render").aggregate(m=Max("id"))["m"] or 0
    return f"{a['n']}.{a['m'] or 0}.{rev}.{rnd}.{pngs}.{len(uploads.run_upload_ids(run))}"
```

## ابهام‌ها (با تست یا مرورگر قطعی کن و در `STATUS.md` بنویس)

1. **`htmx:load` برای عنصرهای OOB با `hx-swap="none"`:** در کنسول مرورگر ببین بعد از هر تغییر در روند کار آیکون‌ها رندر می‌شوند، باز بودن سطرها حفظ می‌شود و جزئیات سطر باز دوباره بارگذاری می‌شود. اگر `htmx:load` برای OOB نیامد، `schedule` را به `htmx:oobAfterSwap` وصل کن، نه به `setTimeout`.
2. **شکل REST فایرکراول v2:** نام فیلدها (`imageUrl`، `imageWidth`، `imageHeight`، `url`، `description`، `markdown`) و شکل `sources` (رشته یا `{"type": "images"}`) را از کد SDK بخوان و با همان جور کن. تست‌های بخش ۷ را هم با همان شکل بنویس.
3. **صوت ضبط‌شده‌ی بلند:** WAV نُه‌دقیقه‌ای حدود ۱۷MB است و base64 آن حدود ۲۳MB. اگر Gemini تماس inline را با این حجم رد کرد، `REC_MAX_S` در `panel.js` را کم کن (مثلاً ۳۰۰). منطق سمت سرور را عوض نکن.
4. **`why` در عمل:** روی هر provider (Gemini، DeepSeek، Claude) یک اجرا ببین که مدل `why` را پر می‌کند. اگر providerی آن را نمی‌نویسد، عنوان از `labels.action_title` ساخته می‌شود. فقط در `STATUS.md` ثبت کن.
5. **پیام‌های user پشت‌سرهم در `_flatten_tools`:** اگر gateway Claude آن‌ها را رد کرد، در همان تابع پیام‌های user پیاپی را با `\n\n` ادغام کن.
6. **`:has()` در CSS:** نسخه‌ی مرورگر خودت را بررسی کن (Firefox ۱۲۱ به بالا، Chromium ۱۰۵ به بالا). اگر قدیمی بود، در `restoreFlow` کلاس `is-idle` را روی `#composer-slot` بگذار و CSS را با آن بنویس.

## تست‌ها (فقط این پنج فایل)

fixture مشترک (در هر فایل یا `conftest` موجود): `MEDIA_ROOT` روی `tmp_path`، `LANGGRAPH_CHECKPOINTER="memory"` و کاربر staff:

```python
@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"


@pytest.fixture
def staff(client, django_user_model):
    u = django_user_model.objects.create_user(
        "owner", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client
```

### ۱. `tests/test_tool_why.py`

```python
import pytest
from pydantic import BaseModel, ConfigDict

from apps.llm.types import ChatResult, ToolCall
from apps.workflows import orchestrator_chat
from apps.workflows.agent_loop import AgentResult, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.graphs import slides
from apps.workflows.models import Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # اگر why جدا نشود اعتبارسنجی می‌شکند
    path: str


def test_schema_injects_why_first_without_touching_the_model():
    p = ToolSpec("t", "d", Strict, lambda c, a: ToolOutput("ok")).schema()["function"]["parameters"]
    assert list(p["properties"])[0] == "why"
    assert p["required"][0] == "why" and "path" in p["required"]
    assert "why" not in Strict.model_json_schema()["properties"]
    nested = ToolSpec("c", "d", orchestrator_chat.CreateSkillArgs, lambda c, a: None).schema()
    assert "$defs" in nested["function"]["parameters"]


@pytest.mark.django_db
def test_why_is_stripped_logged_and_system_rule_added(tmp_path):
    run = Run.objects.create(workflow="slides")
    seen, systems = [], []
    replies = iter(
        [
            ChatResult(tool_calls=[ToolCall("c1", "t", {"why": "خواندن طراحی", "path": "x"})]),
            ChatResult(text="پایان"),
        ]
    )

    def gen(profile, messages, **kw):
        systems.append(messages[0]["content"])
        return next(replies)

    def fn(ctx, a):
        seen.append(a.path)
        return ToolOutput("done")

    ctx = Ctx(run.id, "builder:s1", Workspace(tmp_path, SCOPES["builder"]), {})
    res = run_agent(
        ctx=ctx,
        profile="builder",
        system="S",
        task="T",
        tools=[ToolSpec("t", "d", Strict, fn)],
        generate=gen,
    )
    assert seen == ["x"] and res.stopped == "final"
    assert "`why`" in systems[0]
    ev = RunEvent.objects.get(run=run, type="tool_call")
    assert ev.payload["why"] == "خواندن طراحی" and "why" not in ev.payload["args"]


@pytest.mark.django_db
def test_finalize_turn_runs_without_tools_on_flat_history(tmp_path):
    run = Run.objects.create(workflow="slides")
    final_call = {}

    def gen(profile, messages, tools=None, **kw):
        if tools is None:
            final_call["messages"] = messages
            return ChatResult(text="NOTES")
        return ChatResult(
            tool_calls=[ToolCall("c", "t", {"why": "w", "path": "p"})],
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c", "type": "function", "function": {"name": "t", "arguments": "{}"}}
                ],
            },
        )

    ctx = Ctx(run.id, "orchestrator:plan", Workspace(tmp_path, SCOPES["orchestrator"]), {})
    res = run_agent(
        ctx=ctx,
        profile="orchestrator",
        system="S",
        task="T",
        max_steps=2,
        tools=[ToolSpec("t", "d", Strict, lambda c, a: ToolOutput("r"))],
        generate=gen,
        finalize="write notes",
    )
    msgs = final_call["messages"]
    assert res.text == "NOTES" and res.stopped == "max_steps"
    assert all(m["role"] != "tool" and "tool_calls" not in m for m in msgs)
    assert msgs[-1]["content"] == "write notes"


@pytest.mark.django_db
def test_plan_never_returns_empty_notes(monkeypatch):
    run = Run.objects.create(workflow="slides")
    got = {}

    def fake(**kw):
        got.update(kw)
        return AgentResult(text="", steps=24, stopped="max_steps")

    monkeypatch.setattr(slides, "run_agent", fake)
    out = slides.plan(
        {"topic": "x", "inputs": [], "user_assets": [], "canvas_mode": "auto"},
        {"configurable": {"run_id": str(run.id)}},
    )
    assert out["notes"].startswith("(no notes")
    assert got["max_steps"] == 24 and got["finalize"]
```

### ۲. `tests/test_flow.py`

```python
import pytest

from apps.panel import flow as F
from apps.workflows.events import emit, step
from apps.workflows.models import Run, RunMessage


@pytest.mark.django_db
def test_phases_lanes_actions_and_goal():
    run = Run.objects.create(workflow="slides", input={"topic": "قهوه", "files": [], "refs": []})
    step(run.id, "خواندن ورودی‌ها و برنامه‌ریزی")
    a = emit(
        run.id,
        "tool_call",
        agent="orchestrator:plan",
        tool="read_document",
        why="خواندن سند برای یافتن عددها",
        args={"id": "u1"},
    )
    emit(
        run.id, "tool_result", agent="orchestrator:plan", tool="read_document", ok=True, text="..."
    )
    step(run.id, "ساخت اسلایدها")
    emit(
        run.id,
        "tool_call",
        agent="builder:s1",
        tool="fs_write",
        why="",
        args={"path": "slides/main/s1.html"},
    )
    emit(
        run.id,
        "file",
        agent="builder:s1",
        path="slides/main/s1.html",
        kind="write",
        bytes=10,
        diff="+",
    )
    emit(
        run.id, "tool_call", agent="builder:s2", tool="render_slide", why="رندر اسلاید دوم", args={}
    )
    emit(run.id, "find", agent="image_finder", key="s1", status="ok", asset_id="img_aaaa0000")

    f = F.build_flow(run, assets={"img_aaaa0000": "assets/img_aaaa0000.jpg"})
    assert [i.kind for i in f.items][:3] == ["bubble", "phase", "phase"]
    p1, p2 = f.phases
    act = p1.lanes["orchestrator:plan"].actions[0]
    assert act.title == "خواندن سند برای یافتن عددها" and act.ok is True and act.id == a.id
    assert not p2.single and p2.running
    b1 = p2.lanes["builder:s1"].actions[0]
    assert (
        b1.title.startswith("نوشتن فایل") and b1.files == ["slides/main/s1.html"] and b1.ok is None
    )
    assert p2.lanes["image_finder"].actions[0].thumb == "assets/img_aaaa0000.jpg"
    assert f.phase_label == "ساخت اسلایدها" and f.goal.startswith("جست‌وجوی تصویر")


@pytest.mark.django_db
def test_message_closes_phase_and_detail_is_lazy():
    run = Run.objects.create(workflow="slides", status="done", output={"scenario": {"scenes": []}})
    step(run.id, "گفتگو با Orchestrator")
    c = emit(
        run.id,
        "tool_call",
        agent="orchestrator",
        tool="delegate_edit",
        why="کوچک کردن تیتر",
        args={"scene": "s2"},
    )
    emit(
        run.id,
        "file",
        agent="orchestrator",
        path="slides/main/s2.html",
        kind="edit",
        bytes=5,
        diff="-a\n+b",
    )
    emit(run.id, "tool_result", agent="orchestrator", tool="delegate_edit", ok=True, text="ok")
    emit(run.id, "tool_call", agent="orchestrator", tool="view_slide", why="دیدن نتیجه", args={})
    RunMessage.objects.create(run=run, role="assistant", content="تیتر کوچک شد")
    f = F.build_flow(run)
    assert f.items[-1].kind == "bubble" and f.items[-1].role == "assistant"
    d = F.action_detail(run, run.events.get(pk=c.pk))
    assert d["args"] == {"scene": "s2"} and d["result"]["ok"] is True
    assert [e.type for e in d["children"]] == ["file"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status,busy,orphan,output,expected",
    [
        ("running", False, True, {}, "orphan"),
        ("waiting_input", False, False, {}, "waiting"),
        ("running", False, False, {}, "running"),
        ("done", True, False, {"scenario": {}}, "running"),
        ("done", False, False, {"scenario": {}}, "idle"),
        ("done", False, False, {}, "closed"),
        ("failed", False, False, {}, "failed"),
        ("cancelled", False, False, {}, "cancelled"),
    ],
)
def test_composer_state(status, busy, orphan, output, expected):
    run = Run.objects.create(workflow="slides", status=status, busy=busy, output=output)
    assert F.composer_state(run, orphan=orphan) == expected
```

### ۳. `tests/test_workspace_page.py`

```python
import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.panel import views
from apps.workflows import runner, uploads
from apps.workflows.contracts import ScenarioPackage, SceneSpec
from apps.workflows.events import emit, step
from apps.workflows.models import Asset, Run

pytestmark = pytest.mark.django_db


def _png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (108, 135), "#123456").save(path)


def _done_run(**kw):
    sc = {"scenes": [{"id": "s1", "role": "hook", "title": "", "text": "متن"}]}
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": sc},
        input={"topic": "t", "files": [], "refs": []},
        **kw,
    )
    root = runner.workspace_root(run.id)
    (root / "slides" / "main").mkdir(parents=True)
    (root / "slides" / "main" / "s1.html").write_text("<html></html>", encoding="utf-8")
    _png(root / "renders" / "main" / "s1.png")
    return run


def test_page_has_three_regions_and_composer_only_when_chat_is_possible(staff):
    run = _done_run()
    html = staff.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert 'id="flow-poll"' in html and 'id="tree"' in html and 'id="composer"' in html
    assert 'id="strip"' in html and 'data-state="idle"' in html
    failed = Run.objects.create(workflow="slides", status="failed", error="boom")
    html = staff.get(reverse("panel-run", args=[failed.pk])).content.decode()
    assert 'id="composer"' not in html and "اجرا ناموفق بود" in html


def test_poll_is_204_until_something_changes(staff):
    run = _done_run()
    url = reverse("panel-run-flow", args=[run.pk])
    q = {"v": views.flow_version(run, False), "tv": views.tree_version(run)}
    assert staff.get(url, q).status_code == 204
    step(run.id, "گفتگو با Orchestrator")
    r = staff.get(url, q)
    html = r.content.decode()
    assert r.status_code == 200 and 'id="flow"' in html and 'hx-swap-oob="true"' in html
    assert 'id="tree"' not in html and 'id="composer"' not in html


def test_approval_card_is_sent_only_when_it_appears(staff):
    sc = ScenarioPackage(title="t", scenes=[SceneSpec(id="s1", text="a")]).model_dump()
    run = Run.objects.create(workflow="slides", status="waiting_input", input={"topic": "x"})
    emit(run.id, "interrupt", payload=[{"kind": "approve_scenario", "scenario": sc}])
    url = reverse("panel-run-flow", args=[run.pk])
    assert 'id="approval-card"' in staff.get(url, {"v": "0", "tv": "0", "ap": ""}).content.decode()
    assert (
        'id="approval-slot"'
        not in staff.get(url, {"v": "0", "tv": "0", "ap": "1"}).content.decode()
    )


def test_preview_tabs_and_path_rules(staff):
    run = _done_run()
    url = reverse("panel-run-preview", args=[run.pk])
    html = staff.get(url, {"ref": "file:slides/main/s1.html"}).content.decode()
    assert "language-html" in html and "renders/main/s1.png" in html
    assert staff.get(url, {"ref": "file:../../etc/passwd"}).status_code == 404
    other = uploads.store_upload(SimpleUploadedFile("o.txt", "متن دیگری برای پروژه‌ی دیگر".encode()))
    assert staff.get(url, {"ref": f"upload:{other.pk}"}).status_code == 404
    assert staff.get(url, {"ref": "nope:x"}).status_code == 404


def test_media_zip_has_inputs_and_found(staff):
    doc = uploads.store_upload(
        SimpleUploadedFile("brief.txt", "سند ورودی پروژه برای آزمون".encode())
    )
    run = _done_run()
    run.input = {
        "topic": "t",
        "files": [{"upload": str(doc.pk), "kind": "document", "name": "brief.txt"}],
        "refs": [],
    }
    run.save()
    root = runner.workspace_root(run.id)
    _png(root / "assets" / "img_aaaa0000.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_aaaa0000",
        path="assets/img_aaaa0000.jpg",
        sha256="x",
        mime="image/jpeg",
        width=108,
        height=135,
        size_bytes=1,
        source_url="https://e.x/a.jpg",
        found_by="image_finder:s1",
    )
    r = staff.get(reverse("panel-run-download", args=[run.pk]), {"what": "media"})
    names = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content))).namelist()
    assert "inputs/brief.txt" in names and "found/img_aaaa0000.jpg" in names
    r = staff.get(reverse("panel-run-download", args=[run.pk]))
    assert "s1.png" in zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content))).namelist()


def test_lazy_phase_and_action(staff):
    run = _done_run()
    s = step(run.id, "خواندن ورودی‌ها و برنامه‌ریزی")
    c = emit(
        run.id,
        "tool_call",
        agent="orchestrator:plan",
        tool="read_document",
        why="خواندن سند",
        args={"id": "u1"},
    )
    emit(
        run.id,
        "tool_result",
        agent="orchestrator:plan",
        tool="read_document",
        ok=True,
        text="بخش اول",
    )
    step(run.id, "نوشتن سناریو")
    assert (
        "خواندن سند" in staff.get(reverse("panel-run-phase", args=[run.pk, s.id])).content.decode()
    )
    body = staff.get(reverse("panel-run-action", args=[run.pk, c.id])).content.decode()
    assert "u1" in body and "بخش اول" in body
```

### ۴. `tests/test_chat_inputs.py`

```python
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.panel import chat
from apps.workflows import orchestrator_chat, runner, tools_inputs, uploads
from apps.workflows.models import Run, RunMessage

pytestmark = pytest.mark.django_db


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "#336699").save(buf, "PNG")
    return buf.getvalue()


def _run():
    return Run.objects.create(
        workflow="slides",
        status="done",
        input={"topic": "t", "files": [], "refs": []},
        output={"scenario": {"scenes": []}},
    )


def test_chat_accepts_document_audio_and_image(staff, monkeypatch):
    run, started = _run(), []
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: started.append(user_message_id),
    )
    doc = uploads.store_upload(
        SimpleUploadedFile("brief.txt", "این متن سند پروژه است و باید خوانده شود".encode())
    )
    aud = uploads.store_upload(SimpleUploadedFile("voice.wav", b"RIFF0000WAVEfmt "))
    img = uploads.store_upload(SimpleUploadedFile("p.png", _png_bytes()))
    r = staff.post(
        reverse("panel-run-chat", args=[run.pk]),
        {"message": "از سند استفاده کن", "upload": [str(doc.pk), str(aud.pk), str(img.pk)]},
    )
    assert r.status_code == 200 and started
    msg = RunMessage.objects.get(run=run, role="user")
    assert msg.attachments[:2] == [str(doc.pk), str(aud.pk)] and msg.attachments[2].startswith(
        "img_"
    )
    assert (
        (tools_inputs.inputs_dir(run.id) / f"{doc.pk}.txt").read_text("utf-8").startswith("این متن")
    )
    assert tools_inputs.run_inputs(run.id) == {str(doc.pk): "document", str(aud.pk): "audio"}
    text = orchestrator_chat._format_user_message(msg.content, msg.attachments, run.id)
    assert "read_document" in text and "transcribe_audio" in text and "ATTACHED: img_" in text


def test_unreadable_document_is_422_without_message(staff, monkeypatch):
    run = _run()
    monkeypatch.setattr(runner, "start_chat", lambda *a, **k: pytest.fail("must not start"))
    bad = uploads.store_upload(SimpleUploadedFile("x.txt", "کوتاه".encode()))
    r = staff.post(reverse("panel-run-chat", args=[run.pk]), {"upload": [str(bad.pk)]})
    assert r.status_code == 422 and not RunMessage.objects.filter(run=run).exists()
    run.refresh_from_db()
    assert not run.busy


def test_chat_tools_and_lab_rules():
    names = {t.name for t in orchestrator_chat.CHAT_TOOLS}
    assert {"read_document", "transcribe_audio"} <= names and "web_research" not in names
    doc = uploads.store_upload(SimpleUploadedFile("a.md", "# سند آزمایشی برای آزمایشگاه".encode()))
    assert "سند" in chat.capability_problem("chat", [doc])
```

### ۵. `tests/test_firecrawl_rest.py`

```python
import httpx
import pytest

from apps.services import clients
from apps.services.keys import ServiceError
from apps.services.keytest import test_service_key as service_key_test
from apps.services.models import ServiceConfig, ServiceKey

pytestmark = pytest.mark.django_db


@pytest.fixture
def fc(monkeypatch):
    ServiceConfig.objects.update_or_create(
        slug="firecrawl", defaults={"name": "Firecrawl", "base_url": "https://gw.example/fc/"}
    )
    ServiceKey.objects.create(service="firecrawl", label="k1", secret="fc-secret-123456")
    monkeypatch.setattr(clients, "FIRECRAWL_MIN_GAP_S", 0)
    calls = []

    def install(status=200, payload=None, resp_headers=None, exc=None):
        def fake(url, *, json=None, timeout=None, headers=None):
            calls.append({"url": url, "json": json, "auth": headers["Authorization"]})
            if exc:
                raise exc
            return httpx.Response(
                status,
                json=payload or {},
                headers=resp_headers or {},
                request=httpx.Request("POST", url),
            )

        monkeypatch.setattr(clients.httpx, "post", fake)

    return calls, install


def test_image_search_keeps_gateway_prefix_and_parses(fc):
    calls, install = fc
    install(
        payload={
            "success": True,
            "data": {
                "images": [
                    {
                        "title": "t",
                        "imageUrl": "https://i.example/a.jpg",
                        "imageWidth": 1600,
                        "imageHeight": 900,
                        "url": "https://p.example",
                    }
                ]
            },
        }
    )
    out = clients.firecrawl_image_search("tehran", limit=3)
    assert calls[0]["url"] == "https://gw.example/fc/v2/search"
    assert calls[0]["auth"] == "Bearer fc-secret-123456" and calls[0]["json"]["sources"] == [
        "images"
    ]
    assert out[0].image_url == "https://i.example/a.jpg" and out[0].width == 1600


def test_scrape_returns_markdown(fc):
    calls, install = fc
    install(payload={"success": True, "data": {"markdown": "# hi"}})
    assert clients.firecrawl_scrape_markdown("https://x.example") == "# hi"
    assert calls[0]["url"].endswith("/fc/v2/scrape") and calls[0]["json"]["onlyMainContent"] is True


@pytest.mark.parametrize("status,kind", [(429, "rate_limit"), (402, "quota"), (401, "auth")])
def test_http_errors_map_to_service_kinds(fc, status, kind):
    calls, install = fc
    install(status=status, payload={"error": "x"}, resp_headers={"retry-after": "7"})
    with pytest.raises(ServiceError) as e:
        clients.firecrawl_post("fc-secret-123456", "/v2/search", {"query": "q"})
    assert e.value.kind == kind


def test_network_error_never_leaks_the_key(fc):
    calls, install = fc
    install(exc=httpx.ConnectError("ssl handshake failed"))
    with pytest.raises(ServiceError) as e:
        clients.firecrawl_post("fc-secret-123456", "/v2/search", {"query": "q"})
    assert e.value.kind == "network" and "fc-secret" not in str(e.value)
    res = service_key_test(ServiceKey.objects.get(label="k1"))
    assert res["ok"] is False and res["kind"] == "network"
```

تست قدیمی `xfail` فاز ۱۹ (حذف پیشوند Firecrawl در `test_base_urls.py`) **بازنویسی شود**: همان ادعا بدون `xfail` و با `clients.httpx.post` مونکی‌پچ‌شده، مثل `test_image_search_keeps_gateway_prefix_and_parses`. تست‌های قدیمی که احتمالاً با این فاز تداخل دارند و باید بازنویسی شوند (نه حذف): `test_studio.py`، `test_e2e_studio.py`، `test_recovery.py` (بنر و پاسخ `run_continue`)، `test_orchestrator_chat.py` (پاسخ `run_chat`)، `test_phase12_hotfixes.py` (۴۰۹ و toast)، `test_settings_pages.py` (متن Firecrawl در `keys.html`)، و هر تستی که `clients.Firecrawl` یا `panel-run-events` / `panel-run-gallery` / `panel-run-chat-poll` را صدا می‌زند.

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ هیچ migration تازه‌ای ساخته نشده.
- [ ] تست guard فاز ۱۳ سبز (بدون ایموجی و پیکان یونیکدی در قالب‌های تازه).
- [ ] **روی ماشین خودت:** از `/panel/` یک سند و یک صوت ضبط‌شده با دکمه‌ی میکروفون پیوست کن و بوم را خودکار بگذار. در صفحه‌ی پروژه ستون راست منو، وسط روند کار و چپ درخت فایل باشد. هر اقدام یک جمله‌ی فارسی هدف داشته باشد و با باز کردنش ورودی، نتیجه، diff و رندر دیده شود.
- [ ] **روی ماشین خودت:** وسط کارت تایید یک رنگ و یک متن را عوض کن و ۱۰ ثانیه صبر کن؛ هیچ‌چیز پاک نشود. بعد از تایید، کارت فوراً برود و کادر «مرحله‌ی فعلی» هم‌ارتفاع ورودی بیاید.
- [ ] **روی ماشین خودت:** در درخت، روی یک اسلاید کلیک کن؛ تب‌های رندر، کد و تغییرات باشد، با چپ و راست بین اسلایدها برو و با `Esc` ببند. هر دو دکمه‌ی ZIP (اسلایدها و رسانه‌ها) فایل درست بدهند.
- [ ] **روی ماشین خودت:** منوی مصرف بالا دقیقاً هم‌عرض ستون وسط باز شود و جدول مدل، کلید و ایجنت همین پروژه را نشان دهد.
- [ ] **روی ماشین خودت:** بعد از پایان، در چت یک صوت پیوست کن و بخواه یک اسلاید را مطابق آن عوض کند؛ در روند کار `transcribe_audio` و بعد `delegate_edit` دیده شود.
- [ ] **روی ماشین خودت:** gateway جدای Firecrawl را با مسیر پیشوندی (مثلاً `https://gw.example/firecrawl`) در `/panel/keys/` بگذار؛ «تست» کلید و یافتن تصویر کار کند.
- [ ] **روی ماشین خودت:** زیر ۱۲۸۰ پیکسل درخت با دکمه‌ی هدر باز و بسته شود؛ زیر ۱۰۲۴ منوی پنل drawer باشد و صفحه اسکرول افقی نداشته باشد.
- [ ] `STATUS.md` با نتیجه‌ی ابهام‌ها و موارد «روی ماشین خودت» فاز ۲۲ به‌روز است. `CLAUDE.md` قاعده‌های ۲۳ و ۲۴ را دارد.

## دام‌ها

- رویداد `toggle` حباب نمی‌زند؛ شنونده‌ی `kept` باید در فاز capture باشد (همان‌طور که در `panel.js` آمده).
- `#composer` و `#approval-card` هرگز داخل پاسخ پولر نیایند. اگر آمدند، ویرایش کاربر پاک می‌شود. `_flow_oob.html` عمداً فرم ورودی را ندارد.
- `{% if it.ok is None %}` را با `{% if not it.ok %}` عوض نکن؛ `False` (ناموفق) و `None` (در حال اجرا) فرق دارند.
- `hx-vals='js:...'` به `htmx.config.allowEval` (پیش‌فرض روشن) نیاز دارد؛ خاموشش نکن.
- سطر بازِ آخرین فاز با هر تغییر دوباره رندر و جزئیاتش دوباره بارگذاری می‌شود. این عمدی و ارزان است؛ برایش کش نساز.
- فاز با `id=0` («ادامه») فقط وقتی پیش می‌آید که رویدادی قبل از هر `step` بیاید. اگر دیدی، نودی `step` را جا انداخته؛ آن نود را درست کن، نه `flow.py` را.
- موضوع می‌تواند تا ۲۰۰KB باشد؛ حباب فقط ۱۵۰۰ کاراکتر نشان می‌دهد. متن کامل در `research/inputs/message.txt` است، اگر از ۴۰۰۰ بایت بیشتر بوده باشد.
- در RTL، کلید «چپ» یعنی «بعدی»؛ دکمه‌ی بعدی آیکون `chevron-left` دارد.
- `dialog.modal-open` با `showModal` باز نمی‌شود، پس `Esc` خودکار کار نمی‌کند؛ `panel.js` آن را می‌بندد.
- ارتفاع `main` روی موبایل `100dvh - 4rem` است (navbar). اگر daisyUI ارتفاع navbar را عوض کرد، همین عدد را در `run_detail.html` عوض کن، نه چیز دیگری.
- `firecrawl_post` کلید را از متن پاسخ خطا پاک می‌کند، ولی هرگز `url` یا `headers` را در پیام خطا نگذار (قاعده‌ی ۲).
