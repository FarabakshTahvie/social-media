# فاز ۳۱ — حالت سازنده‌ی واحد: کل دک را یک سازنده با یک گفتگو می‌سازد

**هدف:** سه حالت پروژه، که حالت تازه پیش‌فرض فرم است:

| حالت | کلید `agent_mode` | چه کسی اسلایدها را می‌سازد |
| --- | --- | --- |
| **سازنده‌ی واحد (پیش‌فرض فرم)** | `one_builder` | Orchestrator و ایجنت تصویر مثل تیم، ولی **یک** سازنده با **یک** رشته‌ی پایدار (`builder:deck`) همه‌ی اسلایدها را پشت‌سرهم می‌سازد |
| چند نفره با سازنده‌ی جدا | `team` (نبودن کلید هم یعنی همین) | همان فاز ۲۹: رشته‌ی جدا برای هر اسلاید، موازی |
| تک‌نفره | `solo` | بدون تغییر |

**چرا:** در `team` هر سازنده فقط اسلاید خودش و یک `DesignSpec` نازک را می‌بیند، پس جزئیات ریز (divider، شعاع کارت، آیکون، سایه) هر بار دوباره اختراع می‌شود. با یک سازنده، اسلاید k با حافظه‌ی کامل اسلایدهای ۱ تا k−1 ساخته می‌شود و ویرایش‌ها هم از همان حافظه می‌آیند.

**پیش‌نیاز:** فازهای ۰ تا ۳۰ سبز (`guards.failure_text` از فاز ۳۰ لازم است).
**وضعیت سند:** مرجع، اجرا نشده. بدون migration و بدون وابستگی تازه.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{models,builders,orchestrate,prompts}.py`
   - `apps/panel/views.py` (فقط `run_new`)، `apps/panel/labels.py` (فقط `SUFFIX_FA`)
   - `apps/panel/templates/panel/{_composer,_run_head,runs}.html`
   - `tests/agent_fakes.py`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - از تست‌های قدیمی فقط آن‌هایی که شکست خوردند.
2. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`. **هیچ migration** (حالت داخل `Run.input` است)، `uv add` یا تماس شبکه‌ای.
3. **دست نزن به:**
   - `agent_loop.py`، `threads.py`، `AgentThread`، `solo.py`، `image_agent.py`، `guards.py`، گراف، `runner.py`
   - اسکیل‌ها، `tools_slides.py`، `flow.py`، قالب‌های دیگر، `panel.js`/`panel.css`
   - **نام و پارامترهای ابزارهای Orchestrator و سازنده** (فقط متن توضیح `build_slides` و `instruct_builder` عوض می‌شود)
   - رفتار حالت `team` و `solo`.
4. **ممنوع:**
   - ایجنت، ابزار یا جدول تازه.
   - فایل CSS مشترک بین اسلایدها (مثل `_deck.css`). این فاز فقط حافظه‌ی مشترک می‌دهد؛ جایگزین‌هایش در «ابهام‌ها» آمده.
   - موازی‌سازی در حالت `one_builder`، چون دو `run_agent` هم‌زمان روی یک رشته آن را خراب می‌کنند.
   - دادن چند اسلاید به یک `instruct_builder`، و `async`.
   - تغییر پیش‌فرض سمت سرور: نبودن کلید همچنان `team` است. فقط **فرم** پیش‌فرضش را عوض می‌کند.
5. **تست:** فقط `tests/test_one_builder.py` و تغییر `make_deck`. تست قدیمی که با رفتار تازه تداخل دارد **بازنویسی شود، حذف نشود**.
6. **ابهام:** حدس نزن؛ با اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد و commit با پیام `phase-31: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| کلید رشته | `builder:deck` در `one_builder`، و `builder:<scene>` در `team`. `thread_key(run_id, scene)` تنها جایی است که فرق می‌گذارد. |
| ترتیب | حلقه‌ی ترتیبی در ترد خود Orchestrator (بدون `ThreadPoolExecutor`)، به همان ترتیبی که Orchestrator داده. خطای یک اسلاید گزارش `NOT BUILT` است و بقیه ادامه می‌دهند. |
| `reference` | در `one_builder` نادیده گرفته می‌شود، چون سازنده همه‌ی اسلایدهای قبلی را در حافظه دارد. |
| یکدستی | یک خط `DECK CONSISTENCY` در هر تسک ساخت، به‌علاوه‌ی قاعده‌ی `ONE DESIGN SYSTEM` در پرامپت رشته‌ی سازنده: اولین اسلاید الگو است و بعدی‌ها اجزا را کاراکتر به کاراکتر کپی می‌کنند. |
| «حافظه‌ی یک اسلاید» | `has_thread(run_id, scene)` در `one_builder` یعنی رشته‌ی دک هست **و** مسیر `slides/main/<scene>.html` در آن آمده. اسلایدی که از قالب ساخته شده بدون حافظه است و سازنده باید اول فایل را بخواند. |
| تغییر سراسری | Orchestrator یک اسلاید را `instruct_builder` می‌کند، از جواب سازنده می‌فهمد کدام اسلایدها همان جزئیات را دارند و برای هرکدام دستور می‌دهد. سازنده بقیه را خودش ویرایش نمی‌کند. |
| پرامپت Orchestrator | یک تابع `orchestrator_prompt(one_builder)` که دو خط را جایگزین و یک بلوک قاعده اضافه می‌کند. تست «انحراف» ثابت می‌کند خطوط اصلی هنوز در `ORCHESTRATOR` هستند. |
| پیش‌فرض فرم | گزینه‌ی `one_builder` انتخاب‌شده است. |

## بخش ۱ — `apps/workflows/models.py`

در `Run` بعد از property `is_solo` (فقط property، بدون فیلد):

```python
@property
def agent_mode(
    self,
) -> str:  # solo | one_builder | team (a missing or unknown key is the old team mode)
    mode = (self.input or {}).get("agent_mode")
    return mode if mode in ("solo", "one_builder") else "team"


@property
def one_builder(self) -> bool:  # the whole deck is built by ONE builder with ONE conversation
    return self.agent_mode == "one_builder"
```

## بخش ۲ — `apps/workflows/prompts.py`

بعد از ثابت `ORCHESTRATOR` و `BUILDER_THREAD` این‌ها را اضافه کن. دو ثابت `TEAM_LINE` و `STEP5_LINE` باید **عیناً** همان دو خطی باشند که در `ORCHESTRATOR` هستند. اگر تست انحراف (بخش ۶) شکست خورد، متن این دو ثابت را از خود فایل کپی کن، نه تست را.

```python
TEAM_LINE = (
    "- Builders, one per slide. Each builder remembers only ITS OWN slide and writes the HTML. "
    "You never read or write code."
)
STEP5_LINE = "5. build_slides: first one slide alone, look at it (view_slide), then the rest with reference=<that scene>."

ONE_BUILDER_LINE = (
    "- ONE builder for the whole deck. It builds the slides one after another in ONE conversation, so it "
    "remembers every slide it made and keeps the small details (cards, dividers, tags, icons, spacing, shadows) "
    "identical across the deck. It writes the HTML. You never read or write code."
)
ONE_BUILDER_STEP5 = (
    "5. build_slides: send ALL the slides in ONE call, in reading order (the builder works through them one at a "
    "time and copies what it made before; do NOT use `reference`). Then look at the deck."
)
ONE_BUILDER_RULES = """

ONE BUILDER MODE (this project)
- The builder keeps every slide of the deck in its own memory, so ask_builder works for any slide and it can compare
  slides by itself ("which slides use the same divider?").
- When the user wants a change that must hold for the whole deck (a divider, a card style, the logo row, the heading
  weight): instruct_builder for ONE slide first, read its reply (it names the other slides that use the same detail),
  then send the same instruction to each of those slides and say which slide is the reference. Never restyle slides
  the user did not mention.
- When you see a detail that differs between slides (ONE look_slide call over all the scenes with ONE concrete
  question), fix the odd ones with instruct_builder and name the slide that is right.
- If build_slides is interrupted or some slides come back NOT BUILT, call it again only for the missing scenes: the
  builder continues in the same conversation."""


def orchestrator_prompt(one_builder: bool) -> str:
    """The Orchestrator's system prompt for a project: the team text, adapted when ONE builder does the deck."""
    if not one_builder:
        return ORCHESTRATOR
    return (
        ORCHESTRATOR.replace(TEAM_LINE, ONE_BUILDER_LINE).replace(STEP5_LINE, ONE_BUILDER_STEP5)
        + ONE_BUILDER_RULES
    )


BUILDER_DECK_THREAD = """

THREAD RULES (these replace the final-reply rule above). You keep this conversation for the whole project and you
build EVERY slide of this deck, one at a time, whenever you are asked.
- ONE DESIGN SYSTEM. All slides come from your hands, so they must look like one family down to the small details.
  Treat the first slide as the pattern: its cards, dividers, tags, icons, number blocks, quote marks, footer and logo
  row become the deck's components. Later slides copy those components exactly instead of inventing new ones. If you
  need to see a detail again, fs_read the earlier slide.
- You know ONLY the images listed under ASSETS or NEW ASSETS in the messages you received. You have NO image search.
  If you were given no image, build without photos. If a photo would clearly help, never invent a file name: write
  `NEEDS IMAGE: <what and where>` in your final reply.
- A message is a BUILD (write the slide it names), an INSTRUCTION (change the slide it names with the smallest edit;
  you remember your own file) or a QUESTION (answer only: do NOT write, edit or render anything). Touch only the
  slide the message names.
- Final reply, plain words, at most 5 short lines: what you built or changed (slide id); whether the automatic checks
  pass; which asset ids you used; anything you could not do; NEEDS IMAGE lines; and, for an INSTRUCTION, the OTHER
  slides of this deck that use the same detail (do not edit them). For a QUESTION answer in visible terms (which
  element, where, size, color, why), no code."""
```

## بخش ۳ — `apps/workflows/builders.py` (جایگزین کامل)

تغییرها نسبت به فاز ۲۹ و ۳۰: `single`، `DECK_THREAD`، `thread_key(run_id, scene)`، `has_thread` با معنای «حافظه‌ی این اسلاید»، پارامتر `deck` در `build_task` و `build_one`، `build_many` ترتیبی در حالت `one_builder`، و عبارت اسلاید در تسک `ask`. بقیه عیناً همان است.

```python
"""Builders: persistent threads. A builder remembers what it built and nothing else.

Two modes (Run.input["agent_mode"]):
  team         one thread per slide (builder:<scene>), slides built in parallel
  one_builder  ONE thread for the whole deck (builder:deck), slides built one after another,
               so every small detail of slide k is copied from slides 1..k-1

A builder has NO image search and does not know that any image exists: it only gets the asset_ids the
Orchestrator hands over (plus the logos of the design contract).
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import close_old_connections
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import orchestrator_chat as oc
from apps.workflows import prompts, runner, skill_runtime, threads
from apps.workflows.agent_loop import IMAGES_BUILDER, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.guards import RunCancelled, failure_text, guarded
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL
from apps.workflows.tools_slides import SLIDE_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "builder"
MAX_STEPS = 14
MAX_PARALLEL = 4
DECK_THREAD = "builder:deck"
NEEDS = re.compile(r"NEEDS IMAGE:\s*(.+)", re.I)
WRITERS = {"fs_write", "fs_edit", "render_slide"}
QUESTION_REFUSAL = "ERROR: this message is a QUESTION: answer in words, change nothing."
DECK_CONSISTENCY = (
    "DECK CONSISTENCY: you build every slide of this deck in this conversation. For the same kind of element "
    "(card, divider, tag, icon, number block, quote, footer, logo row) reuse, character for character, the markup "
    "and CSS you already wrote in earlier slides: same classes, sizes, radii, shadows, line widths, icon size and "
    "spacing. A new detail is allowed only when no earlier slide has anything like it; then write it so that "
    "later slides can copy it."
)


class BuildItem(BaseModel):
    scene: oc.SceneId
    assets: list[str] = Field(
        default_factory=list,
        description="asset_ids this slide may use. The builder knows NO other image: hand over every one it needs.",
    )
    note: str = Field(
        "",
        description="Where each asset goes (hero on top, background, logo row...) and anything else it must know",
    )


class BuildSlidesArgs(BaseModel):
    scenes: list[BuildItem] = Field(min_length=1, max_length=12)
    reference: str = Field(
        "",
        description="Scene id of an already built slide to match (optional; build it first, look, then the rest)",
    )


def single(run_id) -> bool:
    """True when this project uses ONE builder (one conversation) for the whole deck."""
    inp = Run.objects.filter(pk=run_id).values_list("input", flat=True).first() or {}
    return inp.get("agent_mode") == "one_builder"


def plan_of(run_id) -> ScenarioPackage | None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return ScenarioPackage.model_validate(out["scenario"]) if out.get("scenario") else None


def thread_key(run_id, scene: str) -> str:
    return DECK_THREAD if single(run_id) else f"builder:{scene}"


def has_thread(run_id, scene: str) -> bool:
    """Does the builder remember this slide? (team: its own thread exists; one_builder: the deck
    thread exists AND this slide's file was part of it. A slide made from a template has no memory.)"""
    key = thread_key(run_id, scene)
    if not threads.exists(run_id, key):
        return False
    if key != DECK_THREAD:
        return True
    needle = f"slides/main/{scene}.html"
    return any(needle in json.dumps(m, ensure_ascii=False) for m in threads.load(run_id, key))


def _briefs(run_id, ids: list[str]) -> tuple[list[dict], list[str]]:
    by = {a.asset_id: a for a in Asset.objects.filter(run_id=run_id, asset_id__in=ids)}
    return [by[i].brief() for i in ids if i in by], [i for i in ids if i not in by]


def build_task(
    pkg,
    scene_id: str,
    briefs: list[dict],
    note: str,
    reference: str,
    rebuild: bool = False,
    deck: bool = False,
) -> str:
    scene = next(s for s in pkg.scenes if s.id == scene_id)
    lines = []
    if rebuild:
        lines.append(
            "RE-BUILD: you already worked on this slide, so the file may exist. "
            "fs_read it first, keep what is right, fix the rest."
        )
    lines += [
        f"BUILD slides/main/{scene_id}.html",
        f"Canvas {pkg.canvas.width}x{pkg.canvas.height}. Slide class: slide layout-{pkg.design.layout_for(scene.role)}",
        "SCENE: " + json.dumps(scene.model_dump(exclude={"asset_ids"}), ensure_ascii=False),
        "DESIGN (shared by every slide; use ONLY these tokens/classes): "
        + json.dumps(pkg.design.model_dump(), ensure_ascii=False),
        ("ASSETS (the ONLY images you may use): " + json.dumps(briefs, ensure_ascii=False))
        if briefs
        else "ASSETS: none. Build this slide without photos.",
    ]
    if note:
        lines.append("PLACEMENT NOTE from the Orchestrator: " + note)
    if deck:  # the builder remembers the earlier slides: no `reference` needed
        lines.append(DECK_CONSISTENCY)
    elif reference:
        lines.append(
            f"REFERENCE: slides/main/{reference}.html is already built: fs_read it first and keep its "
            "structure, rhythm and spacing so the deck stays one family."
        )
    return "\n".join(lines)


def _readonly(spec: ToolSpec) -> ToolSpec:
    """Same name, description and schema (so the provider's prompt cache still matches), but it changes nothing."""
    if spec.name not in WRITERS:
        return spec
    return ToolSpec(
        spec.name, spec.description, spec.args, lambda ctx, a: ToolOutput(QUESTION_REFUSAL)
    )


def base_tools(readonly: bool = False) -> list[ToolSpec]:
    tools = [*SLIDE_TOOLS, LOOK_TOOL, VIEW_TOOL]
    return [_readonly(t) for t in tools] if readonly else tools


def run_builder(
    run_id, scene_id: str, task: str, *, renderer, generate=None, readonly: bool = False
):
    bundle = skill_runtime.for_run(run_id, "builder")
    key = thread_key(run_id, scene_id)
    rules = prompts.BUILDER_DECK_THREAD if key == DECK_THREAD else prompts.BUILDER_THREAD
    ctx = Ctx(
        run_id,
        key,
        Workspace(
            runner.workspace_root(run_id), SCOPES["builder"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"renderer": renderer, "generate": generate, "skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.builder_prompt() + rules + bundle.system,
        task=task,
        tools=[*base_tools(readonly), *bundle.tools],
        thread=key,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate),
        images=IMAGES_BUILDER,
    )
    return ctx, res


def _report(ctx: Ctx, scene_id: str, res, given: list[str]) -> dict:
    html = ctx.workspace.root / "slides" / "main" / f"{scene_id}.html"
    text = html.read_text(encoding="utf-8") if html.exists() else ""
    status, problems = oc.scene_state(ctx, scene_id)  # live: files + the last render event
    if res.stopped != "final":
        problems = [*problems, f"the builder stopped early ({res.stopped})"]
        status = "needs_attention" if status == "ok" else status
    said = res.text.strip()
    return {
        "scene": scene_id,
        "status": status,
        "problems": problems,
        "used": sorted(set(oc.IMG_REF.findall(text))),
        "given": list(given),
        "needs_image": [m.strip() for m in NEEDS.findall(said)],
        "said": said[:500],
    }


def build_one(
    run_id, pkg, item: BuildItem, *, reference, renderer, generate=None, deck: bool = False
) -> dict:
    ids = list(
        dict.fromkeys([*item.assets, *pkg.design.logo_asset_ids])
    )  # design logos are automatic
    briefs, unknown = _briefs(run_id, ids)
    if unknown:
        return {
            "scene": item.scene,
            "error": f"unknown asset ids {unknown}; use list_assets",
            "retry": False,
        }
    task = build_task(
        pkg,
        item.scene,
        briefs,
        item.note,
        reference,
        rebuild=has_thread(run_id, item.scene),
        deck=deck,
    )
    ctx, res = run_builder(run_id, item.scene, task, renderer=renderer, generate=generate)
    return _report(ctx, item.scene, res, given=item.assets)


def _attempt(fn, scene: str) -> dict:
    try:
        return fn()
    except RunCancelled:
        raise
    except Exception as exc:  # noqa: BLE001  (a failed slide is a result, not a dead run)
        return {"scene": scene, "error": failure_text(exc, f"builder {scene}"), "retry": True}


def _safe(fn, scene: str) -> dict:
    close_old_connections()  # these run in worker threads
    try:
        return _attempt(fn, scene)
    finally:
        close_old_connections()


def build_many(
    run_id, pkg, items: list[BuildItem], *, reference, renderer, generate=None
) -> list[dict]:
    deck = single(run_id)

    def job(it: BuildItem):
        return lambda: build_one(
            run_id,
            pkg,
            it,
            reference="" if deck else reference,
            renderer=renderer,
            generate=generate,
            deck=deck,
        )

    if deck:  # ONE conversation: slide k is built with everything the builder made in slides 1..k-1
        return [_attempt(job(it), it.scene) for it in items]
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(items))) as pool:
        futures = [pool.submit(_safe, job(it), it.scene) for it in items]
        return [f.result() for f in futures]


def _line(r: dict) -> str:
    sid = r["scene"]
    if "error" in r:
        tail = (
            " Call build_slides again for it: its builder continues its own work."
            if r.get("retry")
            else ""
        )
        return f"{sid}: NOT BUILT: {r['error']}.{tail}"
    line = f"{sid}: {r['status']}; images used: {', '.join(r['used']) or 'none'}"
    if r["problems"]:
        line += "; problems: " + "; ".join(r["problems"][:3])
    if r["said"]:
        line += "\n   builder: " + r["said"].replace("\n", " | ")[:300]
    return line


def format_reports(reports: list[dict], pkg, items: list[BuildItem]) -> str:
    plan_assets = {s.id: s.asset_ids for s in pkg.scenes}
    lines = [_line(r) for r in reports]
    built = [r for r in reports if "error" not in r]
    no_image = [r["scene"] for r in built if not r["given"]]
    forgotten = [
        f"{r['scene']} ({', '.join(a for a in plan_assets.get(r['scene'], []) if a not in r['given'])})"
        for r in built
        if any(a not in r["given"] for a in plan_assets.get(r["scene"], []))
    ]
    needs = [f"{r['scene']}: {n}" for r in built for n in r["needs_image"]]
    if no_image:
        lines.append(
            "BUILT WITHOUT ANY IMAGE FROM YOU: "
            + ", ".join(no_image)
            + ". A builder cannot know an image "
            "exists unless you hand it one. Was that intended?"
        )
    if forgotten:
        lines.append("THE PLAN LISTS IMAGES YOU DID NOT HAND OVER: " + "; ".join(forgotten))
    if needs:
        lines.append("NEEDS IMAGE (the builders asked): " + " | ".join(needs))
    return "\n".join(lines)


def instruct(
    run_id, scene: str, instruction: str, asset_ids: list[str], *, renderer, generate=None
) -> str:
    briefs, unknown = _briefs(run_id, asset_ids)
    if unknown:
        return f"ERROR: unknown asset ids {unknown}; use list_assets"
    lines = []
    if not has_thread(run_id, scene):
        lines.append(
            f"You have no memory of slides/main/{scene}.html (it was made from a template, or by an earlier "
            "session): fs_read it first."
        )
        if pkg := plan_of(run_id):
            sc = next((s for s in pkg.scenes if s.id == scene), None)
            if sc:
                lines.append(
                    "SCENE: " + json.dumps(sc.model_dump(exclude={"asset_ids"}), ensure_ascii=False)
                )
            lines.append("DESIGN: " + json.dumps(pkg.design.model_dump(), ensure_ascii=False))
    lines.append(f"INSTRUCTION for slides/main/{scene}.html:\n{instruction}")
    if briefs:
        lines.append(
            "NEW ASSETS (you may use these in addition to any you already have): "
            + json.dumps(briefs, ensure_ascii=False)
        )
    ctx, res = run_builder(run_id, scene, "\n".join(lines), renderer=renderer, generate=generate)
    r = _report(ctx, scene, res, given=asset_ids)
    return _line(r) + ("\nNEEDS IMAGE: " + " | ".join(r["needs_image"]) if r["needs_image"] else "")


def ask(run_id, scene: str, question: str, *, generate=None) -> str:
    if not has_thread(run_id, scene):
        return (
            f"ERROR: slide {scene} has no builder memory yet (not built, or made from a template). "
            "Use slide_card / view_slide / look_slide."
        )
    _, res = run_builder(
        run_id,
        scene,
        f"QUESTION about slides/main/{scene}.html (answer in words; change, write and render NOTHING):\n{question}",
        renderer=None,
        generate=generate,
        readonly=True,
    )
    return res.text.strip() or "(no answer)"
```

## بخش ۴ — `apps/workflows/orchestrate.py`

سه تغییر کوچک.

۱) در `_run` خط `system=` را این‌طور کن (`builders` از قبل import شده است):

```python
system = (prompts.orchestrator_prompt(builders.single(run_id)) + bundle.system,)
```

۲) در `tools()` توضیح `build_slides` را این‌طور عوض کن (نام و schema بدون تغییر، تا کش پیشوندی نشکند):

```python
"Have the builder write and render slides: in team mode one builder per slide in parallel, in"

"one-builder mode one builder working through the list in order. A builder has no image "
(
    "search and knows no image unless you list its asset_ids in `assets` (design logos are automatic).",
)
```

۳) توضیح `instruct_builder` را این‌طور کن:

```python
("Tell the builder what to change in ONE slide, in visible terms. It remembers what it built.",)
```

## بخش ۵ — پنل

### `apps/panel/views.py` (فقط `run_new`)

دو خط

```python
    if solo_mode:
        data["agent_mode"] = "solo"
```

را با این عوض کن. خط `solo_mode = p.get("agent_mode") == "solo"` و بررسی `_solo_ready` همان‌طور بمانند:

```python
    if p.get("agent_mode") in ("solo", "one_builder", "team"):
        data["agent_mode"] = p["agent_mode"]  # a form without the field keeps the old meaning: team
```

### `apps/panel/templates/panel/_composer.html`

دو `option` انتخاب حالت پروژه را با این سه جایگزین کن:

```html
        <option value="one_builder" selected>چند نفره با یک سازنده (پیشنهادی)</option>
        <option value="team">چند نفره با سازنده‌ی جدا برای هر اسلاید</option>
        <option value="solo">تک‌نفره (ایجنت Chat)</option>
```

### `apps/panel/templates/panel/_run_head.html`

خط نشان «تک‌نفره» را این‌طور کن:

```html
    {% if run.is_solo %}<span class="badge badge-sm badge-ghost">تک‌نفره</span>{% elif run.one_builder %}<span class="badge badge-sm badge-ghost">سازنده‌ی واحد</span>{% endif %}
```

### `apps/panel/templates/panel/runs.html`

همین‌طور:

```html
          {% if it.r.is_solo %}<span class="badge badge-sm badge-ghost">تک‌نفره</span>{% elif it.r.one_builder %}<span class="badge badge-sm badge-ghost">سازنده‌ی واحد</span>{% endif %}
```

### `apps/panel/labels.py`

به `SUFFIX_FA` اضافه کن (تا `builder:deck` در روند کار و مصرف «سازنده · کل دک» نشان داده شود):

```python
    "deck": "کل دک",
```

## بخش ۶ — تست‌ها

### `tests/agent_fakes.py` — `make_deck`

امضا را این‌طور کن:

```python
def make_deck(n: int = 2, logos=(), approval: str = "approved", mode: str = ""):
```

و آرگومان `input=` در `Run.objects.create(...)` همان تابع را این‌طور:

```python
input = ({"topic": "x", **({"agent_mode": mode} if mode else {})},)
```

### `tests/test_one_builder.py` (جدید)

```python
import threading

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_deck, say, tool

from apps.workflows import builders, orchestrate, prompts, runner
from apps.workflows.models import AgentThread, Run

pytestmark = pytest.mark.django_db(transaction=True)

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


def slide(sid):
    path = f"slides/main/{sid}.html"
    return [
        tool("fs_write", path=path, content=HTML.replace("سلام", f"عنوان {sid}")),
        tool("render_slide", path=path),
        say(f"{sid} ساخته شد؛ چک‌ها سبز."),
    ]


def build(run, scenes, scripts, reference=""):
    """Run build_many and remember which threads the model was called from."""
    names, inner = set(), ByAgent(scripts)

    def fake(profile, messages, **kw):
        names.add(threading.current_thread().name)
        return inner(profile, messages, **kw)

    pkg = builders.plan_of(run.id)
    items = [builders.BuildItem(scene=s) for s in scenes]
    reports = builders.build_many(
        run.id, pkg, items, reference=reference, renderer=fake_renderer, generate=fake
    )
    return reports, names


def keys(run):
    return set(AgentThread.objects.filter(run=run).values_list("key", flat=True))


def test_the_mode_is_read_from_the_run_input():
    assert make_deck(1).agent_mode == "team"
    assert make_deck(1, mode="team").agent_mode == "team"
    assert make_deck(1, mode="whatever").agent_mode == "team"
    assert make_deck(1, mode="solo").agent_mode == "solo"
    run = make_deck(1, mode="one_builder")
    assert run.agent_mode == "one_builder" and run.one_builder and not run.is_solo
    assert builders.single(run.id) and not builders.single(make_deck(1).id)


def test_one_builder_builds_every_slide_in_order_in_one_conversation():
    run = make_deck(3, mode="one_builder")
    script = Script(*slide("s1"), *slide("s2"), *slide("s3"))
    reports, names = build(run, ["s1", "s2", "s3"], {"builder:deck": script}, reference="s1")
    assert [r["scene"] for r in reports] == ["s1", "s2", "s3"]
    assert {r["status"] for r in reports} == {"ok"}
    assert keys(run) == {"builder:deck"}
    assert names == {threading.current_thread().name}  # no worker threads: one slide after another
    first, second, third = (script.seen[i] for i in (0, 3, 6))  # the first model call of each slide
    assert "BUILD slides/main/s1.html" in first[-1]["content"]
    assert "BUILD slides/main/s2.html" in second[-1]["content"]
    for task in (first[-1]["content"], second[-1]["content"], third[-1]["content"]):
        assert "DECK CONSISTENCY" in task and "REFERENCE:" not in task  # `reference` is ignored
    blob = " ".join(str(m.get("content")) + str(m.get("tool_calls", "")) for m in third)
    assert (
        "slides/main/s1.html" in blob and "slides/main/s2.html" in blob
    )  # it still has both earlier slides
    assert (
        "ONE slide only" not in script.seen[0][0]["content"]
    )  # the deck rules, not the one-slide rules


def test_a_failing_slide_does_not_stop_the_next_one_and_is_retried_in_the_same_thread():
    run = make_deck(2, mode="one_builder")
    broken = Script(RuntimeError("provider down"), *slide("s2"))
    reports, _ = build(run, ["s1", "s2"], {"builder:deck": broken})
    assert "error" in reports[0] and reports[0]["retry"] and reports[1]["status"] == "ok"
    assert builders.has_thread(run.id, "s1")  # its task was saved, so the retry says RE-BUILD
    again = Script(*slide("s1"))
    reports, _ = build(run, ["s1"], {"builder:deck": again})
    assert reports[0]["status"] == "ok" and again.seen[0][-1]["content"].startswith("RE-BUILD")


def test_team_mode_is_unchanged_parallel_with_one_thread_per_slide():
    run = make_deck(2, mode="team")
    scripts = {"builder:s1": Script(*slide("s1")), "builder:s2": Script(*slide("s2"))}
    _, names = build(run, ["s1", "s2"], scripts, reference="s1")
    assert keys(run) == {"builder:s1", "builder:s2"}
    assert threading.current_thread().name not in names  # worker threads
    task = scripts["builder:s2"].seen[0][-1]["content"]
    assert "DECK CONSISTENCY" not in task and "REFERENCE: slides/main/s1.html" in task


def test_the_deck_builder_answers_about_any_slide_it_built_and_admits_the_ones_it_did_not():
    run = make_deck(3, mode="one_builder")
    build(run, ["s1", "s2"], {"builder:deck": Script(*slide("s1"), *slide("s2"))})
    assert builders.has_thread(run.id, "s1") and builders.has_thread(run.id, "s2")
    assert not builders.has_thread(
        run.id, "s3"
    )  # the deck thread exists, but s3 was never part of it
    asker = Script(say("عنوان بالا راست است."))
    answer = builders.ask(run.id, "s1", "عنوان کجاست؟", generate=ByAgent({"builder:deck": asker}))
    assert "بالا راست" in answer
    task = asker.seen[0][-1]["content"]
    assert "QUESTION about slides/main/s1.html" in task
    assert builders.ask(run.id, "s3", "?").startswith("ERROR")


def test_an_instruction_continues_the_deck_conversation_and_a_template_slide_has_no_memory():
    run = make_deck(3, mode="one_builder")
    build(run, ["s1", "s2"], {"builder:deck": Script(*slide("s1"), *slide("s2"))})
    fix = Script(say("عنوان s2 بزرگ‌تر شد. s1 هم همین عنوان را دارد."))
    out = builders.instruct(
        run.id,
        "s2",
        "عنوان اصلی بزرگ‌تر شود",
        [],
        renderer=fake_renderer,
        generate=ByAgent({"builder:deck": fix}),
    )
    sent = fix.seen[0]
    assert "INSTRUCTION for slides/main/s2.html" in sent[-1]["content"]
    assert "no memory" not in sent[-1]["content"]
    assert any(
        "slides/main/s1.html" in str(m.get("tool_calls", "")) for m in sent
    )  # the WHOLE deck is there
    assert out.startswith("s2:")
    root = runner.workspace_root(run.id)  # s3 comes from a template: the builder never saw it
    (root / "slides/main/s3.html").write_text(HTML, encoding="utf-8")
    tpl = Script(say("فایل را خواندم."))
    builders.instruct(
        run.id, "s3", "x", [], renderer=fake_renderer, generate=ByAgent({"builder:deck": tpl})
    )
    assert "no memory" in tpl.seen[0][-1]["content"]


def test_the_orchestrator_prompt_changes_only_where_the_builders_differ():
    team, one = prompts.orchestrator_prompt(False), prompts.orchestrator_prompt(True)
    assert team == prompts.ORCHESTRATOR
    for old in (
        prompts.TEAM_LINE,
        prompts.STEP5_LINE,
    ):  # guards against drift of the two replaced lines
        assert old in prompts.ORCHESTRATOR and old not in one
    assert "ONE builder for the whole deck" in one and "do NOT use `reference`" in one
    assert "ONE BUILDER MODE" in one
    assert "WHAT BUILDERS KNOW ABOUT IMAGES" in one and "NEEDS IMAGE" in one  # the image rules stay
    assert "read_slide" not in one
    for p in (prompts.BUILDER_THREAD, prompts.BUILDER_DECK_THREAD):
        assert "NO image search" in p and "NEEDS IMAGE" in p
    assert "ONE DESIGN SYSTEM" in prompts.BUILDER_DECK_THREAD
    assert "ONE slide only" not in prompts.BUILDER_DECK_THREAD


@pytest.mark.parametrize(
    "mode,needle",
    [
        ("one_builder", "ONE builder for the whole deck"),
        ("team", "Builders, one per slide"),
        ("", "Builders, one per slide"),
    ],
)
def test_the_orchestrator_gets_the_prompt_of_its_projects_mode(mode, needle):
    run = make_deck(1, mode=mode)
    orch = Script(say("سلام"))
    orchestrate.turn(run, "سلام", renderer=fake_renderer, generate=ByAgent({"orchestrator": orch}))
    assert needle in orch.seen[0][0]["content"]


@pytest.fixture
def c(client, monkeypatch):
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    monkeypatch.setattr(runner, "start", lambda *a, **k: None)
    return client


def test_new_projects_default_to_one_builder_and_the_choice_is_stored(c):
    html = c.get(reverse("panel-home")).content.decode()
    assert 'value="one_builder" selected' in html and 'value="team" selected' not in html
    assert 'value="solo"' in html
    url = reverse("panel-run-create")
    for mode in ("one_builder", "team"):
        assert c.post(url, {"topic": mode, "agent_mode": mode}, **HX).status_code == 204
        assert Run.objects.get(title=mode).input["agent_mode"] == mode
    c.post(url, {"topic": "junk", "agent_mode": "parallel-universe"}, **HX)
    c.post(url, {"topic": "bare"}, **HX)  # an old client without the field keeps the old meaning
    assert "agent_mode" not in Run.objects.get(title="junk").input
    assert Run.objects.get(title="bare").agent_mode == "team"


def test_the_pages_show_a_badge_only_for_the_one_builder_mode(c):
    one, plain = make_deck(1, mode="one_builder"), make_deck(1)
    assert "سازنده‌ی واحد" in c.get(reverse("panel-run", args=[one.pk])).content.decode()
    assert "سازنده‌ی واحد" not in c.get(reverse("panel-run", args=[plain.pk])).content.decode()
    assert c.get(reverse("panel-runs")).content.decode().count("سازنده‌ی واحد") == 1
```

### تست‌های قدیمی

- هر تستی که متن گزینه‌ی «چند نفره (تیم ایجنت‌ها)» یا `<option value="team" selected>` را می‌سنجد (`test_studio.py`، `test_solo_mode.py`) برای گزینه‌های تازه بازنویسی شود. تست فاز ۲۷ که پست بدون `agent_mode` می‌فرستد و نبودن کلید را انتظار دارد دست‌نخورده سبز می‌ماند.
- تست‌های فاز ۲۹ `test_builders.py` و `test_orchestrate.py` با `make_deck(...)` بدون `mode` اجرا می‌شوند، یعنی `team`، و نباید تغییر کنند. اگر فقط عبارت تسک `ask` را می‌سنجند (`"QUESTION" in ...`) سبزند.
- اگر تستی `builders.thread_key("s1")` را مستقیم صدا می‌زند، امضا حالا `thread_key(run_id, scene)` است.

## بخش ۷ — اسناد

**`CLAUDE.md`:**
- قاعده‌ی ۳۰ را این‌طور بازنویس: «`Run.input["agent_mode"]` سه مقدار دارد: `one_builder` (پیش‌فرض فرم)، `team` و `solo`. نبودن کلید یا مقدار ناشناخته یعنی `team` (`Run.agent_mode`). `one_builder` و `team` هر دو از گراف `init → orchestrate → END` می‌روند و فقط در سازنده‌ها فرق دارند. `solo` بدون تغییر است.»
- در قاعده‌ی ۳۱ بعد از «`builder:<scene>`» اضافه کن: «و `builder:deck` در حالت `one_builder`».
- قاعده‌ی ۱۲ و ۳۲ را با «در `team` هر سازنده‌ی اسلاید خودش؛ در `one_builder` سازنده‌ی واحد همه‌ی اسلایدها را به خاطر می‌آورد» کامل کن.
- قاعده‌ی تازه **۳۷. سازنده‌ی واحد:** در `one_builder` فقط `builders.build_many` ترتیبی کار می‌کند و هرگز دو `run_agent` هم‌زمان روی رشته‌ی `builder:deck` اجرا نمی‌شوند. `reference` نادیده گرفته می‌شود. `has_thread(run_id, scene)` برای این حالت یعنی «مسیر این اسلاید در رشته‌ی دک آمده»؛ اسلاید بدون آن (مثلاً از قالب) باید توسط سازنده اول خوانده شود. تغییر سراسری را Orchestrator اسلاید به اسلاید با `instruct_builder` اعمال می‌کند.

**`STATUS.md`:** ردیف فاز ۳۱ با وضعیت ⚠. موارد «روی ماشین خودت» از بخش بعد.

**`docs/README.md`:**

```markdown
| ۳۱ | حالت سازنده‌ی واحد | `agent_mode="one_builder"`: یک سازنده‌ی پایدار (`builder:deck`) همه‌ی اسلایدها را پشت‌سرهم می‌سازد؛ پیش‌فرض فرم؛ `team` و `solo` بدون تغییر | [phase-31](phases/phase-31-one-builder.md) |
```

**`docs/architecture-agents.md`:**

```markdown
## ۱۱.۱۰ حالت سازنده‌ی واحد (فاز ۳۱)
در `team` هر اسلاید رشته‌ی سازنده‌ی خودش را دارد و فقط `DesignSpec` را با اسلایدهای دیگر شریک است؛ پس جزئیات ریز از اسلایدی به اسلاید دیگر فرق می‌کند. در `one_builder` Orchestrator و ایجنت تصویر همان‌اند ولی یک سازنده با رشته‌ی `builder:deck` اسلایدها را به ترتیب می‌سازد و هرکدام را با حافظه‌ی همه‌ی قبلی‌ها. هزینه‌اش زمان (ترتیبی) و رشد کانتکست سازنده است؛ ویرایش‌ها هم از حافظه‌ی کل دک بهره می‌برند.
```

## ترتیب اجرا

1. بخش‌های ۱ تا ۳ (مدل، پرامپت، `builders.py`) و بخش ۴ (`orchestrate.py`).
2. بخش ۵ (پنل) و تغییر `make_deck`.
3. `tests/test_one_builder.py` و بازنویسی تست‌های قدیمی.
4. اسناد و commit:

```bash
uv run pytest tests/test_one_builder.py -q
uv run pytest tests/test_builders.py tests/test_orchestrate.py tests/test_orchestrator_boundary.py tests/test_studio.py tests/test_solo_mode.py -q
make lint && make test && uv run python manage.py doctor
git add -A && git commit -m "phase-31: one builder mode, one persistent builder builds the whole deck"
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت، فرم:** صفحه‌ی `/panel/` گزینه‌ی «چند نفره با یک سازنده (پیشنهادی)» را انتخاب‌شده نشان بدهد. پروژه‌ی ساخته‌شده نشان «سازنده‌ی واحد» دارد و `Run.input["agent_mode"] == "one_builder"` است.
- [ ] **روی ماشین خودت، رفتار:** در روند کار فقط یک lane با عنوان «سازنده · کل دک» باشد (نه یک lane برای هر اسلاید) و `build_slides` اسلایدها را پشت‌سرهم بسازد. در `/panel/usage/` ایجنت `builder:deck` یک ردیف است.
- [ ] **روی ماشین خودت، کیفیت (اصل کار):** همان موضوع، پیوست و اسکیل را یک بار در `one_builder` و یک بار در `team` بساز. در هر دو بنویس: «ضخامت و رنگ خط جداکننده، شعاع کارت‌ها، اندازه‌ی آیکون و سایه را در همه‌ی اسلایدها با هم مقایسه کن». یک `look_slide` روی همه‌ی اسلایدها در `one_builder` باید جزئیات یکسان‌تری بدهد. نتیجه را در `STATUS.md` بنویس.
- [ ] **روی ماشین خودت، ویرایش سراسری:** در `one_builder` بنویس «ضخامت خط‌های جداکننده را در همه‌ی اسلایدها نصف کن». Orchestrator باید یک `instruct_builder`، بعد برای هر اسلایدی که سازنده نام برد یک `instruct_builder` بدهد و بقیه را دست نزند.
- [ ] **روی ماشین خودت، خطا و ادامه:** وسط ساخت اینترنت را قطع کن. اسلایدهای تمام‌شده باید بمانند، اسلاید قطع‌شده `NOT BUILT` بگیرد و «ادامه بده» همان رشته را ادامه دهد (تسک `RE-BUILD`).
- [ ] **روی ماشین خودت، هزینه و زمان:** هزینه (با `price_cached_per_m`)، `cached_tokens` سازنده در آخر ساخت، و زمان کل را در دو حالت ثبت کن.
- [ ] `CLAUDE.md`، `STATUS.md`، `docs/README.md` و `architecture-agents.md` به‌روزند.

## دام‌ها

- **زمان:** ۹ اسلاید پشت‌سرهم است. تخمینم (اندازه‌گیری‌نشده) چند برابر `team` است، چون رندر و مدل موازی نیستند. این بهایی است که برای یکدستی می‌دهی.
- **رشد کانتکست:** HTML هر اسلاید (حدود ۳ تا ۵ هزار توکن) تا آخر پروژه در رشته می‌ماند و هر `instruct_builder` بعدی هم همه را دوباره می‌فرستد. با cache hit بالا و مدل ارزان قابل‌تحمل است، ولی `cached_tokens` را بعد از هر اجرا ببین. اگر پایین بود، پیشوند رشته جایی تغییر می‌کند.
- **تغییر سراسری گران‌تر از `team` نیست ولی طولانی‌تر است:** هر اسلاید یک `instruct_builder` جدا می‌خواهد. عمداً چند اسلاید را در یک دستور نمی‌دهیم تا گزارش و شکست هر اسلاید جدا بماند.
- **هم‌زمانی ممنوع:** Orchestrator اگر در یک نوبت دو `tool_call` به سازنده بدهد، `run_agent` آن‌ها را پشت‌سرهم اجرا می‌کند و مشکلی نیست. ولی هرگز `build_many` را با `ThreadPoolExecutor` برای این حالت برنگردان.
- **اسلاید ساخته‌شده از قالب:** سازنده‌ی واحد درباره‌اش حافظه ندارد. `ask_builder` برایش خطا می‌دهد و `instruct_builder` اول به سازنده می‌گوید فایل را بخواند.
- **پروژه‌های قدیمی:** بدون کلید `agent_mode`، `team` می‌مانند و هیچ چیزشان عوض نمی‌شود.
- **حذف یک اسلاید از پلن:** فایل و حافظه‌ی آن در رشته می‌ماند (مثل `team`). سازنده فقط وقتی به آن اشاره می‌کند که پیام بگوید.
