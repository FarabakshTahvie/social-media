# فاز ۲۷ — حالت تک‌نفره: یک ایجنت Chat که تنها همه‌چیز را می‌سازد

*بریف برای Claude Code · 2026-12-11*

**هدف:** هر پروژه هنگام ساخت یکی از دو حالت را داشته باشد:

- **چند نفره (`team`، پیش‌فرض):** دقیقاً رفتار فعلی.
- **تک‌نفره (`solo`):** یک ایجنت به نام **Chat** ورودی‌ها را می‌خواند، پژوهش می‌کند، سناریو و DesignSpec را ثبت می‌کند، تصویر پیدا می‌کند، اسلایدها را می‌نویسد، رندر و اصلاح می‌کند و بعد در چت همان پروژه ویرایش‌ها را خودش انجام می‌دهد.

**پیش‌نیاز:** فازهای ۰ تا ۲۶ سبز.
**وضعیت سند:** مرجع، اجرا نشده. اگر کد مرجع با کد واقعی نخواند، رفتار توصیف‌شده و تست‌ها معیارند.

---

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{models,workspace,prompts,orchestrator_chat,skill_runtime,agent_loop,contracts,events,runner,tools_slides,tools_web,tools_inputs,tools_media}.py`
   - `apps/workflows/graphs/slides.py`
   - `apps/llm/seed.py`
   - `apps/panel/{views,flow,labels,setup}.py`
   - `apps/panel/templates/panel/{_composer,_run_head,runs}.html`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - تست‌ها را فقط وقتی شکست خوردند بخوان.
2. **فایل تازه فقط این دو تا:** `apps/workflows/solo.py` و `tests/test_solo_mode.py`.
3. **دستورهای مجاز:** `uv run python manage.py seed_models`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor` و `git`. دستورهای `makemigrations`، `uv add`، `playwright install` و هر تماس شبکه‌ای ممنوع است. اگر فکر کردی migration لازم است، از مسیر خارج شده‌ای.
4. **دست نزن به:**
   - `agent_loop.py`، `runner.py`، `contracts.py`، `tools_*.py`، `image_finder.py`، `render*.py`
   - `apps/llm/` (جز `seed.py`)
   - پرامپت‌های `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT` و متن خروجی `builder_prompt()`
   - `delegate_edit`، فهرست `CHAT_TOOLS`، نودهای موجود گراف
   - `panel.js`، `panel.css`، `urls.py`، `settings.py`، `tree.py`
5. **ممنوع:**
   - ساب‌ایجنت در حالت تک‌نفره (`delegate_edit`، `web_research`، builder، editor).
   - `interrupt`، `ask_user`، کارت تایید و نود QA در حالت تک‌نفره.
   - فیلد مدل تازه، workflow تازه، URL تازه، صفحه‌ی تازه، JS یا CSS تازه.
   - ابزار تازه‌ای جز `set_plan`. ابزار حذف اسلاید، حافظه یا یادداشت ساخته نشود.
   - ساختن کلاس پایه یا انتزاع مشترک برای «ایجنت‌ها»، و بازنویسی حالت چند نفره برای تمیزی.
   - هر تغییری در رفتار حالت چند نفره، حتی در محتوای `Run.input` آن.
   - تغییر حالت پروژه بعد از ساخت.
   - `async`، retry تازه، ایموجی و پیکان یونیکدی.
6. **تست:** فقط `tests/test_solo_mode.py`. تست قدیمی که تداخل دارد **بازنویسی شود، حذف نشود**.
7. **ابهام:** حدس نزن. با تست یا اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۹) و commit.

---

## تصمیم‌ها

1. حالت در `Run.input["agent_mode"] = "solo"` ذخیره می‌شود. کلید فقط برای تک‌نفره نوشته می‌شود؛ نبودنش یعنی چند نفره.
2. `workflow` همان `slides` می‌ماند. بعد از `init` یک یال شرطی هست: `plan` (چند نفره) یا `solo` (تک‌نفره) و بعد `END`.
3. ایجنت `chat` از پروفایل تازه‌ی `chat_agent` استفاده می‌کند. پروفایل `chat` آزمایشگاه دست نمی‌خورد.
4. کارت تایید ندارد. اگر واقعاً چیزی کم باشد، ایجنت نوبت را با یک پرسش تمام می‌کند و کاربر از کادر پیام جواب می‌دهد.
5. قرارداد مشترک حفظ می‌شود. ابزار `set_plan` همان `ScenarioPackage` و `DesignSpec` را می‌گیرد و در `Run.output["scenario"]` می‌نویسد. پس درخت فایل، `slide_card`، `find_image`، دانلود و اسکیل‌ها بدون تغییر کار می‌کنند.
6. QA کور ندارد. خود ایجنت در پایان یک بار کل دک را با `contact_sheet` یا `look_slide` بررسی می‌کند.
7. سقف‌ها: `MAX_STEPS=60`، `MAX_TOKENS=16000` برای هر تماس، `MAX_WEB_CALLS=8` برای هر پیام.
8. چون کل ساخت یک نود است، لغو باید **قبل از هر تماس مدل** بررسی شود.

| مورد | چند نفره | تک‌نفره |
| --- | --- | --- |
| ایجنت‌ها | Orchestrator، Builderها، Editor، QA | فقط Chat |
| پروفایل اصلی | `orchestrator`، `builder`، `search_agent` | `chat_agent` |
| تایید سناریو | دارد | ندارد |
| ساخت اسلاید | موازی | پشت‌سرهم |
| ویرایش بعدی | `delegate_edit` | خودش با `fs_edit` |
| مشترک | `Workspace`، lint، رندر، `image_finder`، `vision`، `web_cleaner`، `transcript` | همان |

---

## نقشه‌ی کار از ۰ تا ۱۰۰

0. تست‌های فعلی را اجرا کن و مطمئن شو سبزند (`make test`).
1. `Run.is_solo` و scope تازه‌ی `solo`.
2. پروفایل `chat_agent`، برچسب‌ها و نقش اسکیل.
3. پرامپت ایجنت Chat.
4. ماژول `solo.py`.
5. یال شرطی و نود `solo` در گراف.
6. هدایت چت پروژه به ایجنت Chat.
7. پنل: انتخاب حالت، باز ماندن کادر پیام، برچسب «تک‌نفره».
8. تست‌ها.
9. اسناد.
10. اجرای کامل، commit و تست روی ماشین واقعی.

---

## بخش ۱ — مدل و Workspace

### `apps/workflows/models.py`

در کلاس `Run` بعد از property `thread_id` (فقط property؛ **بدون فیلد و بدون migration**):

```python
    @property
    def is_solo(self) -> bool:  # one "Chat" agent does everything; missing key = team
        return (self.input or {}).get("agent_mode") == "solo"
```

### `apps/workflows/workspace.py`

در `SCOPES` بعد از `orchestrator`:

```python
    "solo": {
        "read": ["slide-kit/", "assets/", "slides/", "renders/", "notes/", "research/"],
        "write": ["slides/", "notes/"],
    },
```

---

## بخش ۲ — پروفایل، برچسب و نقش اسکیل

### `apps/llm/seed.py`

در `PROFILES` بعد از `orchestrator`:

```python
    "chat_agent": ("Chat agent (solo mode)", "ordered", ["claude-sonnet-5-5", "gemini-3-6-flash"]),
```

### `apps/workflows/skill_runtime.py`

در `ROLES`:

```python
    "solo": Role("ایجنت Chat (تک‌نفره)", True),
```

### `apps/panel/labels.py`

در `PROFILE_LABELS`:

```python
    "chat_agent": ("ایجنت Chat (تک‌نفره)", "یک ایجنت همه‌ی کار را می‌کند؛ مدل قوی با ابزار و vision"),
```

در `PROFILE_ORDER` بلافاصله بعد از `"orchestrator"` مقدار `"chat_agent"` را اضافه کن.

در `AGENT_LABELS`:

```python
    "chat": "ایجنت Chat",
```

در `TOOL_FA`:

```python
    "set_plan": "ثبت سناریو و طراحی",
```

---

## بخش ۳ — پرامپت: `apps/workflows/prompts.py`

تابع کمکی زیر را بالای `builder_prompt` بگذار:

```python
def _network_line() -> str:
    from apps.workflows.render_config import get_policy

    mode, allowed_hosts = get_policy()
    if mode == "offline":
        return "No network: use only local files (slide-kit/base.css, assets/)."
    hosts = ", ".join(allowed_hosts) if mode == "allowlist" else "any public https host"
    return (
        f"You MAY load CSS, JS libraries and web fonts from these https CDNs: {hosts}. Pin an exact "
        "version (cdn.jsdelivr.net/npm/pkg@1.2.3/...), never latest. Scripts run while rendering: "
        "keep them deterministic (no random/time) and turn animations off so drawing finishes at once."
    )
```

در `builder_prompt()` کل محاسبه‌ی `net` (import، خواندن policy و `if/else`) را با این یک خط عوض کن. f-string برگشتی **بدون تغییر** می‌ماند:

```python
    net = _network_line()
```

انتهای فایل اضافه کن:

```python
SOLO = """You are the Chat agent. You build the whole slide deck ALONE and you are the only one the user talks to.
There is no other agent: you read the inputs, research, plan, design, find photos, write the HTML, render, check and fix.

ORDER OF WORK for a new deck:
1. Read the inputs (read_document in chunks; transcribe_audio first for audio). Inputs are the source of truth.
Use web_search and read_page ONLY if there are no usable inputs or a requested fact is missing. Never invent facts.
2. Call set_plan: 5-10 scenes (scene 1 is a hook, the last is a call to action, about 35 words each at most,
language 'fa' unless asked otherwise) and ONE design contract for the whole deck. If CANVAS is AUTO pick one of
1080x1350, 1080x1080, 1080x1920, 1920x1080. Nothing can be written under slides/ before this.
3. Photos only where they help: find_image(scene, query). Photos and logos the user attached are already assets.
4. fs_read slide-kit/base.css once. Then for every scene: fs_write slides/main/<scene id>.html, render_slide,
fix every CHECK FAILED or LINT line with fs_edit and render again.
5. Check the whole deck once (contact_sheet with deck=main, or look_slide over all scenes) and fix what is visibly broken.
6. Finish with a short reply in the user's language, no technical terms: what you built, what you assumed,
what still needs them.

Do not wait for approval between steps. Only when you truly cannot continue without something that only the user
has (for example a file they mentioned but did not attach), stop and reply with ONE short question.

LATER MESSAGES: you get the CURRENT PLAN and the user's request. Look before you decide (slide_card, view_slide
or look_slide), fs_read the slide, make the smallest change with fs_edit, render_slide, then say what changed in
one or two sentences. Call set_plan again only when scenes or the design change, and always send every scene.
Attachments arrive as ATTACHED: img_xxxx (inspect with look) or ATTACHED INPUT: id=... (read_document or
transcribe_audio). Pictures are attached for ONE turn only: write what you see before any tool call.
If a tool answers 'system fault' or 'switched off', do not retry it.
Saved templates: list_skills, read_skill, use_template. Before create_skill you MUST interview the user (what they
liked, what stays, what changes, required elements and logos, strict or flexible) and wait for their answers."""


def solo_prompt() -> str:
    return f"""{SOLO}

SLIDE RULES (every slide you write):
Link BOTH, in this order: <link rel="stylesheet" href="../../slide-kit/base.css"><link rel="stylesheet" href="../../slide-kit/design.css">.
Use only the design contract's colors via CSS variables (var(--bg), var(--accent)), its fonts and type scale, and
the class that set_plan returned for the scene. Place design.logo_asset_ids logos with class "logo".
All slides must look like one deck. Set <html lang="fa" dir="rtl"> for Persian. {_network_line()}
PHOTOS ARE ALWAYS LOCAL: only files under ../../assets/ that exist (fs_list assets shows the exact names;
the extension may be jpg, png or svg). Never hot-link an image. Use the asset metadata (aspect, luminance,
lum_top, lum_bottom) to choose object-fit and text contrast."""
```

---

## بخش ۴ — فایل تازه: `apps/workflows/solo.py`

```python
"""Solo mode: ONE agent ("Chat") does the whole job and is the one the user talks to.

Same Workspace, lint, renderer, image_finder and router as the team; no sub-agents, no approval
interrupt, no blind QA. The first build is the graph node `solo`; later messages arrive through
orchestrator_chat.run_turn, which calls chat_turn() here.
"""

import json
from pathlib import Path

from django.conf import settings

from apps.llm import router
from apps.workflows import orchestrator_chat as oc
from apps.workflows import prompts, runner, skill_runtime
from apps.workflows.agent_loop import AgentResult, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.contracts import Canvas, DesignSpec, ScenarioPackage, snap_canvas
from apps.workflows.events import step
from apps.workflows.models import Asset, Run, RunMessage
from apps.workflows.tools_inputs import run_inputs
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL
from apps.workflows.tools_slides import SLIDE_TOOLS, build_manifest, write_design
from apps.workflows.tools_web import WEB_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

SOLO_PROFILE = "chat_agent"
SOLO_AGENT = "chat"
MAX_STEPS = 60  # model turns per message: plan + photos + write/render of about 10 slides
MAX_TOKENS = 16000  # a large fs_write / set_plan must not be cut off by a gateway default
MAX_WEB_CALLS = 8  # web_search + read_page together, per message
FROM_CHAT = {
    "list_slides",
    "slide_card",
    "view_slide",
    "look_slide",
    "find_image",
    "list_skills",
    "read_skill",
    "use_template",
    "create_skill",
    "propose_skill_upgrade",
}
NO_REPLY = "کار این نوبت تمام شد ولی گزارشی نوشته نشد؛ فایل‌ها را بررسی کن یا بنویس «ادامه بده»."


class RunCancelled(Exception):
    pass


def _plan(run_id) -> dict:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return out.get("scenario") or {}


def set_plan(ctx: Ctx, pkg: ScenarioPackage) -> ToolOutput:
    """Scenario + the ONE design contract -> canvas.json, slide-kit/design.*, Run.output."""
    given = set(pkg.model_fields_set)  # read before assigning anything
    run = Run.objects.get(pk=ctx.run_id)
    old = (run.output or {}).get("scenario") or {}
    if fixed := ctx.extra.get("canvas_fixed"):
        pkg.canvas = Canvas(**fixed)
    elif "canvas" not in given and old.get("canvas"):
        pkg.canvas = Canvas(**old["canvas"])
    else:
        pkg.canvas = snap_canvas(pkg.canvas)
    if "design" not in given and old.get("design"):
        pkg.design = DesignSpec(**old["design"])
    known = set(Asset.objects.filter(run_id=ctx.run_id).values_list("asset_id", flat=True))
    for scene in pkg.scenes:
        scene.asset_ids = [a for a in scene.asset_ids if a in known]
    pkg.design.logo_asset_ids = [a for a in pkg.design.logo_asset_ids if a in known]

    data = pkg.model_dump()
    root = ctx.workspace.root
    (root / "canvas.json").write_text(json.dumps(data["canvas"]))
    write_design(root, data["design"], data["canvas"])
    Run.objects.filter(pk=ctx.run_id).update(output={**(run.output or {}), "scenario": data})

    lines = [f"plan saved: {len(pkg.scenes)} scenes, canvas {pkg.canvas.width}x{pkg.canvas.height}"]
    lines += [
        f"{s.id} role={s.role} class='slide layout-{pkg.design.layout_for(s.role)}'"
        for s in pkg.scenes
    ]
    if old and (old.get("design") != data["design"] or old.get("canvas") != data["canvas"]):
        lines.append("design or canvas changed: render_slide every existing slide again")
    return ToolOutput("\n".join(lines))


def _plan_first(spec: ToolSpec) -> ToolSpec:
    def fn(ctx, a):
        rel = Path(a.path.strip().lstrip("/")).as_posix()
        if rel.startswith("slides/") and not _plan(ctx.run_id):
            return ToolOutput("ERROR: call set_plan first: every slide shares one design contract")
        return spec.fn(ctx, a)

    return ToolSpec(spec.name, spec.description, spec.args, fn)


def _capped(spec: ToolSpec) -> ToolSpec:
    def fn(ctx, a):
        used = ctx.extra.get("web_calls") or 0
        if used >= MAX_WEB_CALLS:
            return ToolOutput(
                f"ERROR: web limit ({MAX_WEB_CALLS} calls) reached; continue with what you have"
            )
        ctx.extra["web_calls"] = used + 1
        return spec.fn(ctx, a)

    return ToolSpec(spec.name, spec.description, spec.args, fn)


def solo_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "set_plan",
            "Save the scenario and the ONE design contract of the deck. Call before writing any slide; "
            "call again only to change them, always with every scene.",
            ScenarioPackage,
            set_plan,
        ),
        *[_plan_first(t) if t.name == "fs_write" else t for t in SLIDE_TOOLS],
        *[_capped(t) for t in WEB_TOOLS],
        *oc.CHAT_INPUT_TOOLS,
        *[t for t in oc.CHAT_TOOLS if t.name in FROM_CHAT],
        LOOK_TOOL,
        VIEW_TOOL,
    ]


def _guarded(generate):
    """Every turn of the long loop: stop if cancelled, and allow a large reply."""

    def wrapped(profile, messages, **kw):
        if Run.objects.filter(pk=kw.get("run_id"), status=Run.Status.CANCELLED).exists():
            raise RunCancelled
        kw.setdefault("params", {"max_tokens": MAX_TOKENS})
        return generate(profile, messages, **kw)

    return wrapped


def _run(
    run_id, task, *, inputs, renderer, history=None, canvas_fixed=None, generate=None
) -> AgentResult:
    bundle = skill_runtime.for_run(run_id, "solo")
    ctx = Ctx(
        run_id,
        SOLO_AGENT,
        Workspace(runner.workspace_root(run_id), SCOPES["solo"], settings.WORKSPACE_MAX_TEXT_BYTES),
        {
            "renderer": renderer,
            "generate": generate,
            "skills": bundle.allowed,
            "inputs": inputs,
            "canvas_fixed": canvas_fixed,
        },
    )
    return run_agent(
        ctx=ctx,
        profile=SOLO_PROFILE,
        system=prompts.solo_prompt() + bundle.system,
        task=task,
        history=history,
        tools=[*solo_tools(), *bundle.tools],
        max_steps=MAX_STEPS,
        generate=_guarded(generate or router.generate),
        finalize=oc.FINALIZE_CHAT,
    )


def _snapshot(run_id) -> dict:
    """Live state of the workspace in the same shape the panel already reads from Run.output."""
    run = Run.objects.get(pk=run_id)
    root = runner.workspace_root(run_id)
    ctx = Ctx(run_id, SOLO_AGENT, Workspace(root, SCOPES["solo"]), {})
    states = {sid: oc.scene_state(ctx, sid)[0] for sid in oc._scenes(run)}
    out = {
        "slides": [r["file"] for r in build_manifest(run_id, root)["renders"]],
        "failed": [s for s, v in states.items() if v == "failed"],
        "attention": [s for s, v in states.items() if v == "needs_attention"],
    }
    if (run.output or {}).get("scenario"):
        out["scenario"] = run.output["scenario"]
    return out


def sync_output(run_id) -> None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    Run.objects.filter(pk=run_id).update(output={**out, **_snapshot(run_id)})


def build(run_id, *, task: str, inputs: dict, canvas_fixed: dict | None, renderer) -> dict:
    """The first turn, run as the graph node `solo`."""
    step(run_id, "ساخت با ایجنت Chat")
    resumed = ""
    if plan := _plan(run_id):  # after a server restart the node runs again from its start
        resumed = (
            "\n\nRESUMED after an interruption: this plan is saved and some slides may exist. "
            "Call list_slides first, do what is missing, do not redo finished slides.\n"
            + json.dumps(plan, ensure_ascii=False)
        )
    try:
        res = _run(
            run_id,
            task + resumed,
            inputs=inputs,
            renderer=renderer,
            canvas_fixed=canvas_fixed,
        )
    except RunCancelled:
        return {"result": {}}  # the runner sees the cancelled status right after this node
    reply = res.text.strip()[:20000] or NO_REPLY
    if not RunMessage.objects.filter(run_id=run_id, role="assistant", content=reply).exists():
        RunMessage.objects.create(run_id=run_id, role="assistant", content=reply)
    return {"result": {**_snapshot(run_id), "request": task}}


def chat_turn(run: Run, task: str, history: list[dict], *, renderer, generate=None) -> AgentResult:
    """A later message. The caller (run_turn) owns busy, errors and the RunMessage rows."""
    out = run.output or {}
    if out.get("request"):
        history = [{"role": "user", "content": out["request"]}, *history]
    fixed = None
    if out.get("scenario"):
        task += "\n\nCURRENT PLAN (saved):\n" + json.dumps(out["scenario"], ensure_ascii=False)
    elif (run.input or {}).get("canvas_mode") == "fixed":
        fixed = run.input["canvas"]  # the first turn only asked a question: the choice still holds
    try:
        return _run(
            run.pk,
            task,
            history=history,
            inputs=run_inputs(run.pk),
            renderer=renderer,
            canvas_fixed=fixed,
            generate=generate,
        )
    finally:
        sync_output(run.pk)  # even a half-finished turn may have changed slides
```

---

## بخش ۵ — گراف: `apps/workflows/graphs/slides.py`

۱) در خط import ماژول‌ها `solo` را اضافه کن:

```python
from apps.workflows import documents, image_finder, prompts, qa, render, runner, skill_runtime, solo
```

۲) در `State`:

```python
    agent_mode: str  # "solo" or missing (team)
```

۳) بعد از تابع `plan_task`:

```python
def route_agents(state: State) -> str:
    return "solo" if state.get("agent_mode") == "solo" else "plan"


@node
def solo_build(state: State, config):
    return solo.build(
        _run_id(config),
        task=plan_task(state),
        inputs={i["id"]: i["kind"] for i in state.get("inputs", [])},
        canvas_fixed=state["canvas"] if state.get("canvas_mode") == "fixed" else None,
        renderer=RENDERER,
    )
```

۴) در `build()`:

- خط `g.add_edge("init", "plan")` را **حذف** کن و جایش بگذار:

```python
    g.add_node("solo", solo_build)
    g.add_conditional_edges("init", route_agents, ["plan", "solo"])
    g.add_edge("solo", END)
```

بقیه‌ی یال‌ها دست‌نخورده می‌مانند.

---

## بخش ۶ — چت پروژه: `apps/workflows/orchestrator_chat.py`

فقط تابع `run_turn` را با این جایگزین کن:

```python
def run_turn(run_id, user_text: str, *, renderer=None, generate=None, user_message_id=None) -> str:
    """One chat turn. History is text only; tool traces go to the run timeline as events.

    The panel saves the user's message first (so it shows at once) and passes its id.
    A solo project is answered by its Chat agent, a team project by the Orchestrator.
    """
    from apps.workflows import solo  # lazy: solo imports this module

    if renderer is None:
        from apps.workflows.graphs import slides as slides_graph

        renderer = slides_graph.RENDERER
    run = Run.objects.get(pk=run_id)
    prior = run.messages.all()
    if user_message_id:
        user_msg = RunMessage.objects.get(pk=user_message_id)
        prior = prior.filter(id__lt=user_message_id)
    else:
        user_msg = RunMessage.objects.create(run=run, role="user", content=user_text)
        user_message_id = user_msg.pk
    history = [
        {
            "role": m.role,
            "content": _format_user_message(m.content, m.attachments, run_id)
            if m.role == "user"
            else m.content,
        }
        for m in prior
    ]
    task_text = _format_user_message(user_msg.content or user_text, user_msg.attachments, run_id)
    Run.objects.filter(pk=run_id).update(busy=True)
    step(run_id, "گفتگو با ایجنت Chat" if run.is_solo else "گفتگو با Orchestrator")
    try:
        if run.is_solo:
            res = solo.chat_turn(run, task_text, history, renderer=renderer, generate=generate)
        else:
            bundle = skill_runtime.for_run(run_id, "orchestrator_chat")
            ctx = Ctx(
                run_id,
                "orchestrator",
                Workspace(
                    runner.workspace_root(run_id),
                    SCOPES["orchestrator"],
                    settings.WORKSPACE_MAX_TEXT_BYTES,
                ),
                {
                    "renderer": renderer,
                    "generate": generate,
                    "skills": bundle.allowed,
                    "inputs": run_inputs(run_id),
                },
            )
            res = run_agent(
                ctx=ctx,
                profile="orchestrator",
                system=prompts.ORCHESTRATOR_CHAT + bundle.system,
                task=task_text,
                history=history,
                tools=[*CHAT_TOOLS, *bundle.tools],
                max_steps=16,
                generate=generate,
                finalize=FINALIZE_CHAT,
            )
        reply = res.text or f"(stopped: {res.stopped})"
    except Exception as exc:  # noqa: BLE001  (a failed turn must still answer, never hang the UI)
        from apps.llm.models import ApiKey
        from apps.llm.router import scrub
        from apps.services.models import ServiceKey

        secrets = list(ApiKey.objects.values_list("secret", flat=True)) + list(
            ServiceKey.objects.values_list("secret", flat=True)
        )
        reply = scrub(f"خطا در این نوبت: {type(exc).__name__}: {str(exc)[:300]}", *secrets)
    finally:
        Run.objects.filter(pk=run_id).update(busy=False)
    RunMessage.objects.create(run=run, role="assistant", content=reply)
    return reply
```

---

## بخش ۷ — پنل

### `apps/panel/flow.py` (فقط `composer_state`)

شاخه‌ی `DONE` را عوض کن. پروژه‌ی تک‌نفره حتی وقتی هنوز سناریو ندارد (فقط پرسیده) باید کادر پیام داشته باشد:

```python
    if run.status == S.DONE:
        ok = run.workflow == "slides" and ("scenario" in (run.output or {}) or run.is_solo)
        return "idle" if ok else "closed"
```

### `apps/panel/views.py`

۱) در بلوک `from apps.workflows import (...)` مقدار `solo` را اضافه کن.

۲) بالای `run_new`:

```python
def _solo_ready() -> bool:
    profile = Profile.objects.filter(slug=solo.SOLO_PROFILE, is_active=True).first()
    return bool(profile) and setup.profile_ready(profile)[0]
```

۳) در `run_new` بلوک اعتبارسنجی `err` را به این شکل کن:

```python
    solo_mode = p.get("agent_mode") == "solo"
    err = None
    if not topic and not ups:
        err = "موضوع را بنویس یا فایلی پیوست کن"
    elif len(topic.encode("utf-8")) > 200_000:
        err = "متن بیشتر از ۲۰۰ کیلوبایت است؛ آن را به‌صورت فایل پیوست کن"
    elif solo_mode and not _solo_ready():
        err = "پروفایل «ایجنت Chat» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار"
```

۴) در `run_new` بلافاصله بعد از خط `data: dict = {"topic": topic, "files": [], "refs": []}`:

```python
    if solo_mode:
        data["agent_mode"] = "solo"
```

۵) در `run_chat` خط `st = chat.cache_state(run.pk, agent="orchestrator")` را عوض کن:

```python
        st = chat.cache_state(run.pk, agent=solo.SOLO_AGENT if run.is_solo else "orchestrator")
```

### `apps/panel/templates/panel/_composer.html`

۱) داخل بلوک `{% if mode == "new" %}`، **قبل از** label انتخاب بوم (همان که آیکون `ratio` دارد):

```html
    <label class="flex items-center gap-1 text-2">{% icon "users" "size-4 text-3" %}
      <select name="agent_mode" class="select select-ghost select-xs" aria-label="حالت پروژه">
        <option value="team" selected>چند نفره (تیم ایجنت‌ها)</option>
        <option value="solo">تک‌نفره (ایجنت Chat)</option>
      </select>
    </label>
```

۲) ویژگی `aria-label` تگ `textarea` را عوض کن:

```html
aria-label="{% if mode == 'new' %}موضوع یا متن{% elif run.is_solo %}پیام به ایجنت Chat{% else %}پیام به Orchestrator{% endif %}"
```

### `apps/panel/templates/panel/_run_head.html`

بلافاصله بعد از تگ `h1`:

```html
    {% if run.is_solo %}<span class="badge badge-sm badge-ghost">تک‌نفره</span>{% endif %}
```

### `apps/panel/templates/panel/runs.html`

بعد از خط `<div class="ltr mono text-xs text-3">{{ it.r.workflow }}</div>`:

```html
          {% if it.r.is_solo %}<span class="badge badge-sm badge-ghost">تک‌نفره</span>{% endif %}
```

---

## بخش ۸ — تست: `tests/test_solo_mode.py`

```python
import itertools
import json

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from apps.llm.models import ApiKey, Profile, Provider
from apps.llm.types import ChatResult, ToolCall, Usage
from apps.panel import flow, labels
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner, skill_runtime, solo
from apps.workflows.agent_loop import Ctx
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Run, RunEvent, RunMessage
from apps.workflows.render import RenderReport
from apps.workflows.tools_slides import init_workspace
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db(transaction=True)

HTML = (
    '<!doctype html><html lang="fa" dir="rtl"><head>'
    '<link rel="stylesheet" href="../../slide-kit/base.css">'
    '<link rel="stylesheet" href="../../slide-kit/design.css"></head>'
    '<body><div class="slide layout-hero-top"><h1>سلام</h1></div></body></html>'
)
IDS = itertools.count(1)


def tool(tool_name, **args):
    cid = f"c{next(IDS)}"
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=cid, name=tool_name, arguments=args)],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": cid,
                    "type": "function",
                    "function": {"name": tool_name, "arguments": json.dumps(args)},
                }
            ],
        },
    )


def say(text):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    def __init__(self, *results):
        self.results, self.calls = list(results), []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.calls.append(
            {
                "profile": profile,
                "agent": agent,
                "params": params,
                "messages": list(messages),
                "tools": {t["function"]["name"] for t in tools or []},
            }
        )
        return self.results.pop(0)


def fake_renderer(root, html_rel, out_rel, *, width, height, **kw):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", [], [])


@pytest.fixture(autouse=True)
def env(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)


def solo_run():
    return Run.objects.create(
        workflow="slides",
        input={
            "topic": "x",
            "agent_mode": "solo",
            "canvas_mode": "auto",
            "files": [],
            "refs": [],
        },
    )


def build_one_slide(monkeypatch):
    script = Script(
        tool("fs_write", path="slides/main/s1.html", content=HTML),  # refused: no plan yet
        tool("set_plan", title="آزمایش", scenes=[{"id": "s1", "role": "hook", "text": "سلام"}]),
        tool("fs_write", path="slides/main/s1.html", content=HTML),
        tool("render_slide", path="slides/main/s1.html"),
        say("یک اسلاید ساختم."),
    )
    monkeypatch.setattr("apps.llm.router.generate", script)
    run = solo_run()
    runner.execute(run.id)
    run.refresh_from_db()
    return run, script


def test_solo_run_is_built_by_one_agent_and_leaves_the_chat_open(monkeypatch):
    run, script = build_one_slide(monkeypatch)
    assert run.status == Run.Status.DONE, run.error
    assert run.output["slides"] == ["renders/main/s1.png"]
    assert run.output["failed"] == [] and run.output["attention"] == []
    assert run.output["scenario"]["scenes"][0]["id"] == "s1"
    assert run.output["request"].startswith("USER MESSAGE: x")
    assert run.messages.get().content == "یک اسلاید ساختم."
    assert flow.composer_state(run, orphan=False) == "idle"
    assert {c["agent"] for c in script.calls} == {solo.SOLO_AGENT}
    assert {c["profile"] for c in script.calls} == {solo.SOLO_PROFILE}
    assert script.calls[0]["params"] == {"max_tokens": solo.MAX_TOKENS}
    names = script.calls[0]["tools"]
    assert {
        "set_plan",
        "fs_write",
        "fs_edit",
        "render_slide",
        "find_image",
        "web_search",
        "read_document",
        "look_slide",
    } <= names
    assert not names & {"delegate_edit", "web_research", "ask_user"}
    first = RunEvent.objects.filter(run=run, type="tool_result").order_by("id").first()
    assert not first.payload["ok"] and "set_plan" in first.payload["text"]
    assert not RunEvent.objects.filter(run=run, type="interrupt").exists()


def test_a_later_message_goes_to_the_same_agent_with_history_and_plan(monkeypatch):
    run, _ = build_one_slide(monkeypatch)
    script = Script(
        tool("fs_edit", path="slides/main/s1.html", old_str="سلام", new_str="درود"),
        tool("render_slide", path="slides/main/s1.html"),
        say("عنوان عوض شد."),
    )
    monkeypatch.setattr("apps.llm.router.generate", script)
    msg = RunMessage.objects.create(run=run, role="user", content="عنوان را عوض کن")
    assert oc.run_turn(run.id, msg.content, user_message_id=msg.pk) == "عنوان عوض شد."
    sent = script.calls[0]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "user"]
    assert sent[1]["content"].startswith("USER MESSAGE: x")
    assert "CURRENT PLAN" in sent[-1]["content"]
    assert {c["agent"] for c in script.calls} == {solo.SOLO_AGENT}
    html = runner.workspace_root(run.id) / "slides/main/s1.html"
    assert "درود" in html.read_text(encoding="utf-8")
    run.refresh_from_db()
    assert run.busy is False and run.output["slides"] == ["renders/main/s1.png"]


def test_set_plan_keeps_omitted_design_and_canvas_and_respects_a_fixed_canvas():
    run = Run.objects.create(workflow="slides", input={"agent_mode": "solo"})
    root = runner.workspace_root(run.id)
    init_workspace(root, {"width": 1080, "height": 1350})
    ctx = Ctx(run.id, "chat", Workspace(root, SCOPES["solo"]), {})
    scenes = [{"id": "s1", "text": "a"}]

    def saved():
        return Run.objects.get(pk=run.pk).output["scenario"]

    solo.set_plan(
        ctx,
        ScenarioPackage(
            title="t",
            scenes=scenes,
            canvas={"width": 1080, "height": 1080},
            design={"font_h1": 72},
        ),
    )
    solo.set_plan(ctx, ScenarioPackage(title="t2", scenes=scenes))
    assert saved()["canvas"] == {"width": 1080, "height": 1080}
    assert saved()["design"]["font_h1"] == 72
    ctx.extra["canvas_fixed"] = {"width": 1920, "height": 1080}
    solo.set_plan(
        ctx,
        ScenarioPackage(title="t3", scenes=scenes, canvas={"width": 1080, "height": 1920}),
    )
    assert saved()["canvas"] == {"width": 1920, "height": 1080}
    assert json.loads((root / "canvas.json").read_text()) == saved()["canvas"]
    assert "--fs-h1: 72px" in (root / "slide-kit/design.css").read_text(encoding="utf-8")


def test_cancel_stops_the_loop_before_the_next_model_call(monkeypatch):
    run = solo_run()
    calls = []

    def fake(profile, messages, **kw):
        calls.append(1)
        Run.objects.filter(pk=run.pk).update(status=Run.Status.CANCELLED)
        return tool("list_slides")

    monkeypatch.setattr("apps.llm.router.generate", fake)
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.CANCELLED and len(calls) == 1


def test_web_tools_are_capped_per_message(monkeypatch):
    monkeypatch.setattr("apps.services.clients.tavily_search", lambda *a, **k: [])
    spec = {t.name: t for t in solo.solo_tools()}["web_search"]
    ctx = Ctx(None, "chat", None, {})
    for _ in range(solo.MAX_WEB_CALLS):
        assert spec.fn(ctx, spec.args(query="q")).text == "no results"
    assert spec.fn(ctx, spec.args(query="q")).text.startswith("ERROR")


def test_new_project_form_stores_the_mode_and_needs_a_key_for_solo(client, monkeypatch):
    call_command("seed_models")
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    monkeypatch.setattr(runner, "start", lambda *a, **k: None)
    assert 'name="agent_mode"' in client.get(reverse("panel-home")).content.decode()

    url = reverse("panel-run-create")
    res = client.post(url, {"topic": "x", "agent_mode": "solo"}, HTTP_HX_REQUEST="true")
    assert "ایجنت Chat" in res.content.decode() and not Run.objects.exists()

    ApiKey.objects.create(
        provider=Provider.objects.get(slug="claude"), label="c", secret="sk-test-123456"
    )
    res = client.post(url, {"topic": "x", "agent_mode": "solo"}, HTTP_HX_REQUEST="true")
    assert res.status_code == 204 and Run.objects.get().is_solo

    client.post(url, {"topic": "y"}, HTTP_HX_REQUEST="true")
    assert "agent_mode" not in Run.objects.get(title="y").input


def test_profile_role_labels_and_routing():
    call_command("seed_models")
    steps = Profile.objects.get(slug=solo.SOLO_PROFILE).steps.order_by("order")
    assert [s.model.slug for s in steps] == ["claude-sonnet-5-5", "gemini-3-6-flash"]
    assert "solo" in skill_runtime.ROLES
    assert labels.agent_label("chat:look") == "ایجنت Chat · پرسش بصری"
    assert slides_graph.route_agents({}) == "plan"
    assert slides_graph.route_agents({"agent_mode": "solo"}) == "solo"
```

### تست‌های قدیمی که ممکن است تداخل داشته باشند (بازنویسی، نه حذف)

- هر تستی که تعداد نقش‌های اسکیل یا ستون‌های ماتریس را عدد ثابت گرفته (`test_playbook_skills.py`).
- هر تستی که تعداد یا ترتیب کامل پروفایل‌ها را عدد ثابت گرفته (`test_settings_pages.py`).
- تست‌های حالت چند نفره نباید هیچ تغییر منطقی لازم داشته باشند. اگر لازم شد، اشتباه در کد این فاز است.

---

## بخش ۹ — اسناد

### `CLAUDE.md`

بعد از قانون ۲۹:

- **۳۰. حالت پروژه:** `Run.input["agent_mode"]="solo"` یعنی تک‌نفره و نبودنش یعنی چند نفره (`Run.is_solo`). در تک‌نفره فقط ایجنت `chat` (پروفایل `chat_agent`، فایل `apps/workflows/solo.py`) کار می‌کند: نود `solo` بعد از `init` و نوبت‌های بعدی از `orchestrator_chat.run_turn`. ساب‌ایجنت، `interrupt`/`ask_user`، کارت تایید و نود QA در این حالت ممنوع‌اند. هیچ اسلایدی پیش از `set_plan` نوشته نمی‌شود. قانون‌های ۱۱ و ۲۲ فقط برای حالت چند نفره‌اند؛ بقیه‌ی قانون‌ها برای هر دو حالت برقرارند.

در «دام‌های شناخته‌شده»:

- ایجنت `chat` (حالت تک‌نفره، پروفایل `chat_agent`) با پروفایل `chat` آزمایشگاه یکی نیست.

### `STATUS.md`

- ردیف تازه: «۲۷ · حالت تک‌نفره (ایجنت Chat) · ⚠ تمام ولی مورد باز دارد» با یادداشت: `solo.py`، پروفایل `chat_agent`، ابزار `set_plan`، یال شرطی بعد از `init`، هدایت `run_turn`، انتخاب حالت در استودیو، `tests/test_solo_mode.py` و تعداد تست‌های سبز.
- «فاز جاری» و «سشن بعدی از اینجا شروع کند» را به‌روز کن.
- موارد «روی ماشین خودت» (بخش معیار پذیرش) را به فهرست باز اضافه کن.

### `docs/README.md`

```markdown
| ۲۷ | حالت تک‌نفره (ایجنت Chat) | انتخاب چند نفره/تک‌نفره، نود `solo`، ابزار `set_plan`، ویرایش مستقیم در چت | [phase-27](phases/phase-27-solo-mode.md) |
```

### `docs/architecture-agents.md`

```markdown
## ۱۱.۸ حالت تک‌نفره (`solo`)
با `Run.input["agent_mode"]="solo"` گراف بعد از `init` به نود `solo` می‌رود و ایجنت `chat` (پروفایل `chat_agent`) با ابزارهای فایل، رندر، وب، تصویر و دیدن به‌علاوه‌ی `set_plan` کل دک را می‌سازد. تایید انسانی، ساب‌ایجنت و QA کور ندارد. نوبت‌های بعدی از همان `run_turn` می‌آیند و ایجنت خودش ویرایش می‌کند (فاز ۲۷).
```

---

## ترتیب اجرا و دستورها

1. بخش‌های ۱ تا ۳.
2. بخش‌های ۴ تا ۶.
3. بخش‌های ۷ و ۸.
4. بخش ۹.
5. اجرای کامل:

```bash
uv run pytest tests/test_solo_mode.py -q
uv run pytest tests/test_e2e_slides.py tests/test_studio.py tests/test_orchestrator_chat.py tests/test_playbook_skills.py tests/test_settings_pages.py tests/test_workspace_page.py tests/test_panel_shell.py -q
make lint
make test
uv run python manage.py seed_models
uv run python manage.py doctor
git add -A
git commit -m "phase-27: solo mode, one Chat agent builds the whole deck"
```

---

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت:** بعد از `seed_models` پروفایل «ایجنت Chat (تک‌نفره)» در `/panel/models/` دیده شود و کلید آماده داشته باشد.
- [ ] **روی ماشین خودت:** یک پروژه‌ی تک‌نفره فقط با موضوع بساز. در روند کار فقط ایجنت Chat (و یابنده‌ی تصویر) دیده شود، کارت تایید نیاید، اول `set_plan` و بعد نوشتن و رندر باشد، اسلایدها در درخت بیایند و در پایان کادر پیام باز شود.
- [ ] **روی ماشین خودت:** بنویس «عنوان اسلاید ۲ را کوتاه‌تر کن». باید `fs_edit` و `render_slide` ببینی و `delegate_edit` نبینی.
- [ ] **روی ماشین خودت:** یک PDF فارسی با بوم خودکار بده و ببین بدون جستجوی وب از متن سند می‌سازد.
- [ ] **روی ماشین خودت:** وسط ساخت «لغو» بزن؛ باید حداکثر بعد از ابزار در حال اجرا متوقف شود.
- [ ] **روی ماشین خودت:** وسط ساخت سرور را ببند و دوباره بالا بیاور؛ «ادامه» باید بقیه‌ی اسلایدها را بسازد.
- [ ] **روی ماشین خودت:** یک پروژه‌ی چند نفره بساز؛ رفتارش باید دقیقاً مثل قبل باشد.
- [ ] **روی ماشین خودت:** یک موضوع یکسان را در هر دو حالت بساز و توکن ورودی، `cached_tokens`، هزینه و زمان را در `STATUS.md` مقایسه کن.

---

## دام‌ها

- تک‌نفره لزوماً ارزان‌تر نیست. HTML اسلایدها در تاریخچه‌ی یک ایجنت جمع می‌شود و در هر قدم دوباره فرستاده می‌شود. برای پروژه‌ی آزمایشی سقف توکن بگذار.
- اسلایدها پشت‌سرهم ساخته می‌شوند، پس از حالت چند نفره کندتر است.
- `bad_request` در روتر یعنی شکست فوری. اگر gateway مقدار `max_tokens=16000` را رد کرد، فقط `MAX_TOKENS` را کم کن.
- بعد از ری‌استارت و «ادامه»، نود `solo` از اول اجرا می‌شود. گفتگوی داخلی از دست می‌رود ولی پلن و فایل‌ها می‌مانند.
- وقتی ایجنت با پرسش نوبت را تمام می‌کند، وضعیت پروژه «تمام شد» است و کادر پیام باز. عمدی است.
- دک بزرگ ممکن است به سقف ۶۰ قدم برسد. ایجنت جمع‌بندی می‌نویسد و با پیام «ادامه بده» ادامه می‌دهد.
- حذف اسلاید در هیچ‌کدام از دو حالت پشتیبانی نمی‌شود و این فاز اضافه‌اش نمی‌کند.
- دکمه‌ی «شروع ساخت» همچنان با موارد مسدودکننده‌ی چک‌لیست حالت چند نفره غیرفعال می‌شود، حتی اگر تک‌نفره انتخاب شده باشد.

---

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا gateway برای مدل Claude مقدار `max_tokens=16000` را می‌پذیرد؟
2. آیا Gemini (گام fallback) schema ابزار `set_plan` را می‌پذیرد (`$defs`، فیلدهای `dict` و `pattern`)؟ پروفایل را موقتاً فقط با Gemini تست کن.
3. آیا مدل واقعاً بدون توقف وسط کار تا ساخت همه‌ی اسلایدها جلو می‌رود؟ اگر زود متوقف شد، فقط متن `SOLO` را دقیق‌تر کن و دروازه یا حلقه‌ی تازه نساز.
4. آیا `cached_tokens` از قدم دوم به بعد غیرصفر است؟