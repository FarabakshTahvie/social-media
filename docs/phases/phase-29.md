# فاز ۲۹ — Orchestrator با رشته‌ی پایدار: سازنده‌های پایدار، ایجنت تصویر، تایید به‌عنوان وضعیت

**هدف:**
- یک Orchestrator با گفتگوی واحد از اول تا آخر پروژه که در هر لحظه هر چیزی را به هر ترتیبی اجرا می‌کند.
- هر اسلاید یک سازنده‌ی پایدار با حافظه‌ی اسلاید خودش دارد (Orchestrator کد را نمی‌خواند، با سازنده حرف می‌زند).
- یک ایجنت تصویر جدا، با حافظه‌ی خودش.
- تایید سناریو وضعیت است نه دیوار.
- خطا نتیجه است نه مرگ؛ «ادامه» برای failed، cancelled و orphan کار می‌کند.

**پیش‌نیاز:** فاز ۲۸ سبز.
**وضعیت سند:** مرجع، اجرا نشده. این فاز بزرگ است؛ ترتیب اجرا (بخش ۱۲) را رعایت کن.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{agent_loop,threads,orchestrator_chat,solo,prompts,skill_runtime,tools_media,tools_inputs,tools_slides,image_finder,runner,events,contracts,qa}.py`
   - `apps/workflows/graphs/slides.py`
   - `apps/llm/seed.py`
   - `apps/panel/{views,flow,labels,setup}.py`
   - `apps/panel/templates/panel/{_strip,_approval}.html`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - تست‌ها فقط وقتی شکست خوردند.
2. **فایل تازه فقط این‌ها:** `apps/workflows/{guards,image_agent,builders,orchestrate}.py` و تست‌های بخش ۱۱.
3. **دستورهای مجاز:** `uv run python manage.py seed_models`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`، و یک بار `uv run python manage.py shell -c "..."` فقط برای پاک‌کردن `SkillBinding`های نقش‌های حذف‌شده (بخش ۱۰). **هیچ migration.** اگر فکر کردی لازم است، از مسیر خارج شده‌ای.
4. **دست نزن به:** `router.py`، آداپترها، `runner.py`، `render*.py`، `workspace.py`، `contracts.py`، `tools_slides.py` (به‌جز ایمپورت)، `tools_web.py`، `image_finder.py` (گراف standalone و `find_one` می‌مانند)، `skills*.py`، `skill_author.py`، `panel.js`/`panel.css`، `tree.py`، `urls.py`، `settings.py` و مدل‌ها.
5. **ممنوع:**
   - `interrupt` و `ask_user` در حالت team (پرسش = پایان نوبت با یک جمله‌ی پرسشی).
   - هر ایجنت یا ابزاری برای نوشتن فایل در دست Orchestrator (سازنده‌ها فایل می‌نویسند).
   - دادن `find_image` یا هر ابزار جستجوی تصویر به سازنده.
   - ذخیره‌ی پیکسل در thread.
   - فیلد یا migration تازه، URL تازه، JS یا CSS تازه.
   - `async`.
   - انتزاع مشترک «برای همه‌ی ایجنت‌ها».
   - تغییر رفتار حالت تک‌نفره جز مهاجرت به `AgentThread`.
6. **تست:** فقط فایل‌های بخش ۱۱ + بازنویسی تست‌های قدیمی (بخش ۱۱.۳). تستی که رفتار حذف‌شده را می‌سنجد **حذف** شود؛ تستی که رفتار باقی‌مانده را می‌سنجد **بازنویسی** شود.
7. **ابهام:** حدس نزن. با اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، `seed_models`، اسناد (بخش ۱۰) و commit با پیام `phase-29: ...`.

## تصمیم‌ها

1. **رشته‌ها:** `orchestrator`، `builder:<scene>`، `image` و (تک‌نفره) `chat` هرکدام یک `AgentThread`. ایجنت یک گفتگوی پایدار است، نه یک تابع.
2. **گراف `slides`:** `init → (solo | orchestrate) → END`. نودهای `plan`، `scenario`، `approval`، `prep_assets`، `dispatch`، `build_slide`، `visual_qa`، `review`، `assemble` و زیرگراف `image_finder` حذف می‌شوند. `delegate_edit` و ایجنت `editor` هم حذف می‌شوند.
3. **نوبت اول** در نود `orchestrate` اجرا می‌شود و نوبت‌های بعدی با `run_turn` (چت). هر دو یک رشته را ادامه می‌دهند.
4. **تایید وضعیت است:**
   - `Run.output["approval"] = {"status": "none|pending|approved|rejected", "feedback": ""}`.
   - Orchestrator با `request_approval` (`pauses=True`) کارت را می‌خواهد و نوبتش تمام می‌شود.
   - فقط view پنل `approved` می‌گذارد. ابزارهای `build_slides` و `ask_image_agent` بدون آن خطا می‌دهند.
   - ویرایش‌های کاربر در کارت ذخیره می‌شود و به‌صورت یک پیام به رشته می‌رسد: «تایید شد؛ اسلاید s4 حذف شد؛ رنگ accent از … به …». پس Orchestrator **روی طرح قبلیِ خودش** ادامه می‌دهد، نه از صفر.
   - `set_plan` تا وقتی هیچ اسلایدی ساخته نشده، تایید را ریست می‌کند. بعد از ساخت تایید می‌ماند.
5. **تصویر و سازنده (خواسته‌ی تو):**
   - سازنده جستجوی تصویر ندارد و فقط تصویرهایی را می‌شناسد که Orchestrator `asset_id` بدهد.
   - لوگوهای `design.logo_asset_ids` خودکار اضافه می‌شوند.
   - `build_slides` می‌گوید کدام اسلایدها بدون تصویر ساخته شدند.
   - سازنده اگر عکس لازم داشت `NEEDS IMAGE: …` می‌نویسد.
6. **ایجنت تصویر** (`image_agent`، پروفایل جدا، رشته‌ی `image`): ابزارهایش `search_images`، `compare_images`، `describe_asset`، `list_assets`، `view_image`، `look`. توضیحش در `Asset.alt` می‌نشیند و در brief سازنده‌ها هم می‌آید.
7. **سازنده‌ها موازی** (`ThreadPoolExecutor`، سقف ۴) و هرکدام رشته‌ی خودشان را ادامه می‌دهند. به Orchestrator فقط یک گزارش کوتاه برمی‌گردد.
8. **Orchestrator کد نمی‌خواند.** با `ask_builder` درباره‌ی اسلاید می‌پرسد و با `instruct_builder` دستور می‌دهد. هر دو همان رشته‌ی سازنده را ادامه می‌دهند.
9. **QA کور** ابزار است (`blind_qa`)؛ Orchestrator خودش تصمیم می‌گیرد کی صدا بزند و چه چیزی را اصلاح کند.
10. **لغو و ادامه:**
    - لغو نوبت‌های چت با `status=CANCELLED` و گارد قبل از هر تماس مدل کار می‌کند و `run_turn` بعدش `DONE` برمی‌گرداند.
    - «ادامه» برای failed، cancelled و orphan یک نوبت چت با پیام «ادامه بده» است. چک‌پوینت LangGraph لازم نیست.
11. **نقش‌های اسکیل:** `orchestrator_plan`، `scenario` و `editor` حذف می‌شوند. `orchestrator_chat` می‌ماند با برچسب «Orchestrator». اسکیل‌هایت را در ماتریس دوباره وصل کن (مثلاً `unslop` ← Orchestrator + سازنده).

## بخش ۱ — `apps/workflows/guards.py` (جدید)

```python
"""Small guards shared by the long agent turns."""

from apps.llm import router
from apps.workflows.models import Run


class RunCancelled(Exception):
    """The user pressed cancel: stop before the next model call."""


def guarded(generate, max_tokens: int | None = None):
    """Wrap a generate function: refuse to call the model once the run is cancelled."""

    def wrapped(profile, messages, **kw):
        if Run.objects.filter(pk=kw.get("run_id"), status=Run.Status.CANCELLED).exists():
            raise RunCancelled
        if max_tokens:
            kw.setdefault("params", {"max_tokens": max_tokens})
        return generate(profile, messages, **kw)

    return wrapped


def safe_error(exc: Exception) -> str:
    """'Type: message' with every stored key removed (rule 19)."""
    from apps.llm.models import ApiKey
    from apps.services.models import ServiceKey

    secrets = [
        *ApiKey.objects.values_list("secret", flat=True),
        *ServiceKey.objects.values_list("secret", flat=True),
    ]
    return router.scrub(f"{type(exc).__name__}: {str(exc)[:300]}", *secrets)
```

## بخش ۲ — پرامپت‌ها: `apps/workflows/prompts.py`

**حذف شوند:** `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT`، `BRIEF`، `BRIEF_FROM_SOURCE`. `RESEARCH`، `builder_prompt`، `_network_line`، `SOLO`، `solo_prompt` می‌مانند. سه ثابت زیر را اضافه کن.

```python
ORCHESTRATOR = """You are the Orchestrator of a slide-making team and the ONLY agent the user talks to.
You keep ONE conversation for the whole project: what you read, decide and see stays in it. You may do anything,
in any order, at any time: plan again, build one slide, add slides, look, ask a builder, fix.

YOUR TEAM
- Builders, one per slide. Each builder remembers only ITS OWN slide and writes the HTML. You never read or write code.
- The image agent finds, compares and describes photos, and remembers its earlier searches.
- blind_qa: a reviewer who sees only the design contract and the renders, never the topic. It can be wrong.

WHAT BUILDERS KNOW ABOUT IMAGES (very important)
- A builder has NO image search and does NOT know that any image exists. It can use only the asset_ids YOU hand it:
  build_slides(scenes=[{scene, assets, note}]) for a slide, instruct_builder(scene, instruction, assets) later.
  Logos listed in the design contract are added automatically. Everything else (the user's photos, the user's
  logos, found photos) is NOT.
- So for every slide decide which asset_ids it gets and say in `note` where each one goes (hero on top,
  background, logo row...). If a slide needs a photo, get it first with ask_image_agent, then hand over its
  asset_id. Never assume a builder has an image or will ask for one.
- A builder reply with NEEDS IMAGE means: get that image, then send it with instruct_builder.
- build_slides lists the slides that were built without any image from you: check that this was intended.

ORDER OF WORK for a new deck
1. Inputs are the source of truth: read_document in chunks (transcribe_audio first for audio). Use web_research
   ONLY if there are no usable inputs or a requested fact is missing (at most 3 times). Never invent facts.
   If the user refers to a file that is not listed, end your turn with ONE short Persian question.
2. set_plan: 5-10 scenes (scene 1 a hook, the last a call to action, about 35 words each at most, language 'fa'
   unless asked otherwise), asset_needs only for scenes that need a photo (a concrete visual query), asset_ids only
   from the USER IMAGES list, and ONE design contract for the whole deck: palette as #rrggbb, fonts, type scale,
   spacing, which layout each scene role uses, art-direction notes. Be specific: every builder reads only this.
   If CANVAS is AUTO pick one of 1080x1350, 1080x1080, 1080x1920, 1920x1080.
3. request_approval, then stop. Nothing is searched or built before the user approves (the tools refuse).
4. After approval: ask_image_agent once for all slides that need photos (subjects, mood, canvas orientation, where
   the text sits so the picture needs calm space there). Read its report: it names asset_ids and what is in them.
5. build_slides: first one slide alone, look at it (view_slide), then the rest with reference=<that scene>.
   Give every slide its assets and say where they go.
6. Check the whole deck (contact_sheet, look_slide), run blind_qa once, fix REAL visible defects with
   instruct_builder (not taste). Then reply.

WHEN THE USER ANSWERS OR CHANGES THINGS
- Their answer to the approval card arrives as a message. Their edits in the card are ALREADY saved as the current
  plan: do not call set_plan again unless you must change something.
- When they reject the plan or ask for changes: change ONLY what they asked. Copy everything else (scene ids, texts,
  palette, fonts, layouts, canvas) exactly from the plan in this conversation. Never restyle the deck because of a
  text change.
- When they ask for a change to a slide: look first (slide_card, then view_slide or look_slide), then
  instruct_builder in VISIBLE terms: which element in plain words, what is wrong, the target value from the design
  contract, what must stay. Never write CSS selectors, line numbers or code. If you need to know why something is
  as it is, ask_builder (it answers in visible terms and changes nothing). Check the result once, at most 2 rounds.
- When they add or remove slides: set_plan with EVERY scene, then build only the new ones.
- A tool answer 'ERROR' that says a builder failed (network, provider): call build_slides again for those scenes; the
  builder continues its own work.

PICTURES ARE NOT MEMORY
A picture stays visible for a while and is then removed. When pictures arrive, your reply starts with plain text, one
line per picture: what you see and what is wrong (or 'nothing wrong'), before any tool call. To FIND something among
several slides use ONE look_slide call with all the scenes and one concrete question. Never inspect the same slide
twice for the same question. If after 3 inspection calls you cannot find what the user described, STOP and ask them
one short specific question.
If a tool answers 'system fault' or 'switched off', do not retry it: use another tool, or tell the user plainly.

SKILLS AND ATTACHMENTS
Saved templates: list_skills, read_skill, use_template. Before create_skill you MUST interview the user (what they
liked, what must stay, what changes, required elements and logos, strict or flexible) and wait for their answers.
propose_skill_upgrade makes a DRAFT they approve in the panel. Playbook skills listed below are read with
skill_list / skill_read / skill_view_image.
Attachments arrive as `ATTACHED: img_xxxx (...)` (look at it with look or view_image before using it) or
`ATTACHED INPUT: id=... kind=document|audio` (read_document / transcribe_audio first).
Reply in the user's language, two to four short sentences, no technical terms."""

BUILDER_THREAD = """

THREAD RULES (these replace the final-reply rule above). You keep this conversation for the whole project and you
own ONE slide only.
- You know ONLY the images listed under ASSETS or NEW ASSETS in the messages you received. You have NO image search.
  If you were given no image, build without photos. If a photo would clearly help, never invent a file name: write
  `NEEDS IMAGE: <what and where>` in your final reply.
- A message is a BUILD (write the slide), an INSTRUCTION (change this slide with the smallest edit; you remember your
  own file) or a QUESTION (answer only: do NOT write, edit or render anything).
- Final reply, plain words, at most 5 short lines: what you built or changed; whether the automatic checks pass;
  which asset ids you used; anything you could not do; NEEDS IMAGE lines. For a QUESTION answer in visible terms
  (which element, where, size, color, why), no code."""

IMAGE_AGENT = """You are the Image agent of a slide team. The Orchestrator sends you requests such as 'a photo for
scene s2: ..., calm empty space on the left'. You keep one conversation for the whole project, so you remember your
earlier searches and the images you rejected.
Tools: search_images (downloads up to N candidates and returns asset_ids with facts, NO pixels), compare_images (one
numbered sheet), view_image / look (see or ask about one image), describe_asset (save a note: builders and the
Orchestrator read it), list_assets.
Work: search (English first, then the user's language, vary the subject), look at the candidates, reject watermarks,
collages, screenshots, text overlays and wrong subjects, then describe the winners with describe_asset.
Reply with at most 8 lines. For each need: the chosen asset_id (+ alternates), what is in the picture, where the calm
space is, aspect and brightness (lum_top / lum_bottom tell whether text on top will be readable), and which role fits
(hero, background, inline). If nothing fits, say so plainly and say what you tried. Never invent asset ids."""
```

## بخش ۳ — `apps/workflows/image_agent.py` (جدید)

```python
"""The image agent: finds, compares and describes photos. It keeps its own conversation for the project."""

from typing import Literal

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import image_finder, prompts, runner
from apps.workflows.agent_loop import IMAGES_BUILDER, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.assets import AssetError, register_image
from apps.workflows.events import emit
from apps.workflows.guards import guarded
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL, asset_line
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "image_agent"
AGENT = "image"
THREAD = "image"
MAX_STEPS = 14
FINALIZE = (
    "Stop calling tools. Write your report now (at most 8 lines): chosen asset_ids with what is in them, "
    "where the calm space is, and what you could not find."
)


class SearchArgs(BaseModel):
    query: str = Field(description="Concrete visual subject. English usually works best.")
    purpose: Literal["hero", "background", "inline"] = "hero"
    count: int = Field(4, ge=1, le=6, description="How many candidates to download")


class CompareArgs(BaseModel):
    asset_ids: list[str] = Field(min_length=2, max_length=6)


class DescribeArgs(BaseModel):
    asset_id: str
    note: str = Field(
        max_length=300,
        description="What the picture shows, where the calm empty space is, which role it fits",
    )


def search_images(ctx: Ctx, a: SearchArgs) -> ToolOutput:
    out = Run.objects.filter(pk=ctx.run_id).values_list("output", flat=True).first() or {}
    canvas = (out.get("scenario") or {}).get("canvas")
    found, problems = image_finder.gather([a.query], per_query=10)
    ranked = image_finder.rank(found, a.purpose, canvas, image_finder.POOL)
    assets: list[Asset] = []
    for c in ranked:
        if len(assets) >= a.count:
            break
        try:
            asset = register_image(
                ctx.run_id,
                ctx.workspace.root,
                c.image_url,
                page_url=c.page_url,
                query=a.query,
                caption=c.title,
                found_by="image_agent",
            )
        except AssetError as exc:
            problems.append(f"{c.image_url[:60]}: {exc}")
            continue
        if asset.asset_id not in {x.asset_id for x in assets}:
            assets.append(asset)
            emit(ctx.run_id, "asset", agent=ctx.agent, chosen=False, **asset.brief())
    if not assets:
        return ToolOutput(
            f"no usable image for {a.query!r} ({len(found)} candidates). "
            f"Problems: {problems[:3]}. Try another query."
        )
    tail = f"\n(skipped: {problems[:2]})" if problems else ""
    return ToolOutput("\n".join(asset_line(x) for x in assets) + tail)


def compare_images(ctx: Ctx, a: CompareArgs) -> ToolOutput:
    by = {x.asset_id: x for x in Asset.objects.filter(run_id=ctx.run_id, asset_id__in=a.asset_ids)}
    missing = [i for i in a.asset_ids if i not in by]
    if missing:
        return ToolOutput(f"ERROR: unknown asset ids {missing}")
    if any(by[i].mime == "image/svg+xml" for i in a.asset_ids):
        return ToolOutput("ERROR: SVG logos cannot be compared on a sheet; use view_image")
    paths = [ctx.workspace.root / by[i].path for i in a.asset_ids]
    sheet = image_finder.numbered_sheet(
        paths, ctx.workspace.root / "renders" / "finder" / "compare.jpg"
    )
    legend = ", ".join(f"{n}={i}" for n, i in enumerate(a.asset_ids, 1))
    return ToolOutput(f"numbered sheet ({legend})", [sheet])


def describe_asset(ctx: Ctx, a: DescribeArgs) -> ToolOutput:
    n = Asset.objects.filter(run_id=ctx.run_id, asset_id=a.asset_id).update(alt=a.note)
    return ToolOutput("saved" if n else f"ERROR: unknown asset {a.asset_id}")


TOOLS = [
    ToolSpec(
        "search_images",
        "Search the web for images and download the best candidates; returns asset_ids with facts (no pixels).",
        SearchArgs,
        search_images,
    ),
    ToolSpec(
        "compare_images",
        "One numbered sheet of 2-6 downloaded images, to choose between them in one look.",
        CompareArgs,
        compare_images,
    ),
    ToolSpec(
        "describe_asset",
        "Save a short note about an image. Builders and the Orchestrator will read it.",
        DescribeArgs,
        describe_asset,
    ),
    LIST_ASSETS_TOOL,
    VIEW_TOOL,
    LOOK_TOOL,
]


def run_image_agent(run_id, request: str, *, generate=None) -> str:
    """One request to the image agent; its thread continues from the previous requests."""
    ctx = Ctx(
        run_id,
        AGENT,
        Workspace(
            runner.workspace_root(run_id), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.IMAGE_AGENT,
        task=request,
        tools=TOOLS,
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate),
        finalize=FINALIZE,
        images=IMAGES_BUILDER,
    )
    return res.text.strip() or "(the image agent gave no report)"
```

## بخش ۴ — `apps/workflows/builders.py` (جدید، کامل)

```python
"""Builders: one persistent thread per slide. A builder remembers its own slide and nothing else.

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
from apps.workflows.guards import RunCancelled, guarded, safe_error
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL
from apps.workflows.tools_slides import SLIDE_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "builder"
MAX_STEPS = 14
MAX_PARALLEL = 4
NEEDS = re.compile(r"NEEDS IMAGE:\s*(.+)", re.I)
WRITERS = {"fs_write", "fs_edit", "render_slide"}
QUESTION_REFUSAL = "ERROR: this message is a QUESTION: answer in words, change nothing."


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


def plan_of(run_id) -> ScenarioPackage | None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return ScenarioPackage.model_validate(out["scenario"]) if out.get("scenario") else None


def thread_key(scene: str) -> str:
    return f"builder:{scene}"


def has_thread(run_id, scene: str) -> bool:
    return threads.exists(run_id, thread_key(scene))


def _briefs(run_id, ids: list[str]) -> tuple[list[dict], list[str]]:
    by = {a.asset_id: a for a in Asset.objects.filter(run_id=run_id, asset_id__in=ids)}
    return [by[i].brief() for i in ids if i in by], [i for i in ids if i not in by]


def build_task(
    pkg, scene_id: str, briefs: list[dict], note: str, reference: str, rebuild: bool = False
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
    if reference:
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
    key = thread_key(scene_id)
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
        system=prompts.builder_prompt() + prompts.BUILDER_THREAD + bundle.system,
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


def build_one(run_id, pkg, item: BuildItem, *, reference, renderer, generate=None) -> dict:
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
        pkg, item.scene, briefs, item.note, reference, rebuild=has_thread(run_id, item.scene)
    )
    ctx, res = run_builder(run_id, item.scene, task, renderer=renderer, generate=generate)
    return _report(ctx, item.scene, res, given=item.assets)


def _safe(fn, scene: str) -> dict:
    close_old_connections()  # these run in worker threads
    try:
        return fn()
    except RunCancelled:
        raise
    except Exception as exc:  # noqa: BLE001  (a failed slide is a result, not a dead run)
        return {"scene": scene, "error": safe_error(exc), "retry": True}
    finally:
        close_old_connections()


def build_many(
    run_id, pkg, items: list[BuildItem], *, reference, renderer, generate=None
) -> list[dict]:
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(items))) as pool:
        futures = [
            pool.submit(
                _safe,
                lambda it=it: build_one(
                    run_id, pkg, it, reference=reference, renderer=renderer, generate=generate
                ),
                it.scene,
            )
            for it in items
        ]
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
            f"ERROR: slide {scene} has no builder yet (not built, or made from a template). "
            "Use slide_card / view_slide / look_slide."
        )
    _, res = run_builder(
        run_id,
        scene,
        f"QUESTION (answer in words; change, write and render NOTHING):\n{question}",
        renderer=None,
        generate=generate,
        readonly=True,
    )
    return res.text.strip() or "(no answer)"
```

## بخش ۵ — `apps/workflows/orchestrate.py` (جدید)

### افزودنی‌های `prompts.ORCHESTRATOR`

دو جمله را به همان ثابتی که در بخش ۲ ساختی اضافه کن:

- بعد از خط `3. request_approval, then stop...`:
  `Approval is a click on the card, nothing else. If the user writes 'ok' in chat while the card is pending, tell them to press the button on the card (or to say what to change).`
- در بخش `SKILLS AND ATTACHMENTS`:
  `list_assets shows every image of the project (the user's uploads and found photos) with size, brightness and the notes the image agent wrote.`

### کد

```python
"""Team mode: ONE Orchestrator with ONE persistent conversation.

Builders (one thread per slide) and the image agent (one thread per project) are persistent too.
The first turn is the graph node `orchestrate`; later messages arrive through orchestrator_chat.run_turn.
"""

import json

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows import builders, image_agent, prompts, qa, runner, skill_runtime, solo, threads
from apps.workflows import orchestrator_chat as oc
from apps.workflows.agent_loop import (
    IMAGES_ORCHESTRATOR,
    AgentResult,
    Ctx,
    ToolOutput,
    ToolSpec,
    run_agent,
)
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.events import emit, step
from apps.workflows.guards import RunCancelled, guarded, safe_error
from apps.workflows.models import Run, RunMessage
from apps.workflows.orchestrator_chat import NoArgs, SceneId
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL
from apps.workflows.tools_slides import write_design
from apps.workflows.workspace import SCOPES, Workspace

AGENT = "orchestrator"
THREAD = "orchestrator"
PROFILE = "orchestrator"
MAX_STEPS = 60
MAX_TOKENS = 16000
NO_REPLY = "کار این نوبت تمام شد ولی گزارشی نوشته نشد؛ بنویس «ادامه بده»."
RESUMED = (
    "RESUMED after an interruption (server restart or error). Your conversation so far is above. "
    "Call list_slides and list_assets, check the plan and what exists, and continue where you stopped. "
    "Do not redo finished work."
)
RESEARCH_TOOL = next(t for t in INPUT_TOOLS if t.name == "web_research")


# ------------------------------------------------------------------ approval is a state
def approval(run_id) -> dict:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return out.get("approval") or {"status": "none", "feedback": ""}


def set_approval(run_id, status: str, feedback: str = "") -> None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    Run.objects.filter(pk=run_id).update(
        output={**out, "approval": {"status": status, "feedback": feedback}}
    )


def apply_plan(run_id, plan: dict) -> None:
    """Save a plan the USER edited in the approval card: Run.output + canvas.json + slide-kit/design.*."""
    data = ScenarioPackage.model_validate(plan).model_dump()
    root = runner.workspace_root(run_id)
    root.mkdir(parents=True, exist_ok=True)
    (root / "canvas.json").write_text(json.dumps(data["canvas"]))
    write_design(root, data["design"], data["canvas"])
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    Run.objects.filter(pk=run_id).update(output={**out, "scenario": data})


def plan_diff(old: dict, new: dict) -> list[str]:
    lines: list[str] = []
    olds = {s["id"]: s for s in old.get("scenes", [])}
    news = {s["id"]: s for s in new.get("scenes", [])}
    lines += [f"اسلاید {sid} حذف شد" for sid in olds if sid not in news]
    for sid, s in news.items():
        if sid not in olds:
            lines.append(f"اسلاید {sid} اضافه شد")
            continue
        o = olds[sid]
        if (o.get("title") or "") != (s.get("title") or ""):
            lines.append(f"عنوان {sid} عوض شد: «{s.get('title') or ''}»")
        if o.get("text") != s.get("text"):
            lines.append(f"متن {sid} عوض شد: «{(s.get('text') or '')[:200]}»")
    old_pal = (old.get("design") or {}).get("palette") or {}
    for k, v in ((new.get("design") or {}).get("palette") or {}).items():
        if old_pal.get(k) != v:
            lines.append(f"رنگ {k} از {old_pal.get(k)} به {v}")
    if old.get("canvas") != new.get("canvas"):
        c = new.get("canvas") or {}
        lines.append(f"بوم به {c.get('width')}x{c.get('height')} عوض شد")
    return lines


def approval_message(old: dict, new: dict) -> str:
    diff = plan_diff(old, new)
    if not diff:
        return "سناریو و طرح را بدون تغییر تایید کردم. ادامه بده."
    return (
        "سناریو و طرح را تایید کردم؛ این تغییرها را خودم در کارت دادم "
        "(در طرح ذخیره شده‌اند؛ برای همین‌ها دوباره set_plan نزن):\n- "
        + "\n- ".join(diff)
        + "\nادامه بده."
    )


def rejection_message(feedback: str) -> str:
    return (
        f"سناریو را رد کردم. فقط این را عوض کن: {feedback}\n"
        "هرچه نگفتم (شناسه‌ها، متن‌ها، پالت، فونت، چیدمان، بوم) عیناً از طرح قبلی بماند. "
        "بعد دوباره request_approval بزن."
    )


def _approved(ctx: Ctx) -> str | None:
    st = approval(ctx.run_id)["status"]
    if st == "approved":
        return None
    return {
        "none": "ERROR: the plan is not approved yet. Call set_plan, then request_approval, and stop: "
        "nothing is searched or built before the user approves.",
        "pending": "ERROR: the approval card is waiting for the user. End your turn; nothing is searched "
        "or built before they answer.",
        "rejected": "ERROR: the user rejected the plan. Change it as they asked (set_plan), then call "
        "request_approval again.",
    }[st]


def _gated(spec: ToolSpec) -> ToolSpec:
    def fn(ctx, a):
        err = _approved(ctx)
        return ToolOutput(err) if err else spec.fn(ctx, a)

    return ToolSpec(spec.name, spec.description, spec.args, fn)


# ------------------------------------------------------------------ tools
class ApprovalArgs(BaseModel):
    message: str = Field(
        description="One or two Persian sentences for the user: what the plan is and what to check in the card"
    )


class AskImageArgs(BaseModel):
    request: str = Field(
        description="Which photos are needed: scene ids, subjects, mood, canvas orientation, where the text will sit"
    )


class AskBuilderArgs(BaseModel):
    scene: SceneId
    question: str = Field(
        description="What you want to know about this slide. It answers in visible terms."
    )


class InstructArgs(BaseModel):
    scene: SceneId
    instruction: str = Field(
        description="In VISIBLE terms: which element in plain words, what is wrong, the target value, what must stay"
    )
    assets: list[str] = Field(
        default_factory=list,
        description="NEW asset_ids the builder may use in addition. It knows no image unless you hand it one.",
    )


def _anything_built(ctx: Ctx) -> bool:
    return any((ctx.workspace.root / "slides" / "main").glob("*.html"))


def set_plan(ctx: Ctx, pkg: ScenarioPackage) -> ToolOutput:
    out = solo.set_plan(ctx, pkg)
    if not _anything_built(ctx):
        set_approval(ctx.run_id, "none")
        out.text += "\nNothing is built yet, so the plan needs the user's approval: call request_approval and stop."
    return out


def request_approval(ctx: Ctx, a: ApprovalArgs) -> ToolOutput:
    if builders.plan_of(ctx.run_id) is None:
        return ToolOutput("ERROR: call set_plan first")
    set_approval(ctx.run_id, "pending")
    return ToolOutput(a.message.strip() or "سناریو و طرح آماده است؛ در کارت بالا بررسی و تایید کن.")


def ask_image_agent(ctx: Ctx, a: AskImageArgs) -> ToolOutput:
    report = image_agent.run_image_agent(ctx.run_id, a.request, generate=ctx.extra.get("generate"))
    return ToolOutput(report[:4000])


def build_slides(ctx: Ctx, a: builders.BuildSlidesArgs) -> ToolOutput:
    pkg = builders.plan_of(ctx.run_id)
    if pkg is None:
        return ToolOutput("ERROR: no plan yet: call set_plan first")
    known = {s.id for s in pkg.scenes}
    ids = [i.scene for i in a.scenes]
    if len(set(ids)) != len(ids):
        return ToolOutput("ERROR: a scene is listed twice")
    bad = [i for i in [*ids, a.reference] if i and i not in known]
    if bad:
        return ToolOutput(f"ERROR: unknown scenes {bad}; the plan has {sorted(known)}")
    reports = builders.build_many(
        ctx.run_id,
        pkg,
        a.scenes,
        reference=a.reference,
        renderer=ctx.extra["renderer"],
        generate=ctx.extra.get("generate"),
    )
    return ToolOutput(builders.format_reports(reports, pkg, a.scenes))


def instruct_builder(ctx: Ctx, a: InstructArgs) -> ToolOutput:
    return ToolOutput(
        builders.instruct(
            ctx.run_id,
            a.scene,
            a.instruction,
            a.assets,
            renderer=ctx.extra["renderer"],
            generate=ctx.extra.get("generate"),
        )
    )


def ask_builder(ctx: Ctx, a: AskBuilderArgs) -> ToolOutput:
    return ToolOutput(
        builders.ask(ctx.run_id, a.scene, a.question, generate=ctx.extra.get("generate"))
    )


def _auto_findings(ctx: Ctx, scene_ids: list[str]) -> list[qa.QAFinding]:
    out = []
    for sid in scene_ids:
        status, problems = oc.scene_state(ctx, sid)
        if status != "ok":
            out.append(
                qa.QAFinding(
                    scene_id=sid,
                    severity="blocker",
                    issue=f"automatic: {status}: {'; '.join(problems)[:300]}",
                    fix="fix the listed render problems, keep the shared design",
                )
            )
    return out


def blind_qa(ctx: Ctx, a: NoArgs) -> ToolOutput:
    pkg = builders.plan_of(ctx.run_id)
    if pkg is None:
        return ToolOutput("ERROR: no plan yet")
    root = ctx.workspace.root
    slides = [
        {
            "id": s.id,
            "layout": f"layout-{pkg.design.layout_for(s.role)}",
            "png": root / "renders" / "main" / f"{s.id}.png",
        }
        for s in pkg.scenes
        if (root / "renders" / "main" / f"{s.id}.png").exists()
    ]
    if not slides:
        return ToolOutput("ERROR: nothing is rendered yet: build the slides first")
    auto = _auto_findings(ctx, [s.id for s in pkg.scenes])
    report = qa.QAReport(consistent=True, summary="بازبینی در دسترس نبود")
    try:
        report = generate_model(
            "vision",
            qa.build_messages(pkg.design.model_dump(), pkg.canvas.model_dump(), slides),
            qa.QAReport,
            run_id=ctx.run_id,
            agent="qa",
            generate=ctx.extra.get("generate"),
        )
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        pass
    need = qa.blockers(report, auto)
    everything = [*report.findings, *auto]
    emit(
        ctx.run_id,
        "qa",
        agent="qa",
        consistent=not need,
        summary=report.summary,
        findings=[f.model_dump() for f in everything][:20],
    )
    lines = [f"consistent: {not need}", report.summary]
    lines += [f"{f.scene_id} [{f.severity}] {f.issue} | fix: {f.fix}" for f in everything]
    lines.append(
        "The reviewer never saw the topic and can be wrong: look at each blocker yourself (slide_card, "
        "view_slide) before you act. Minor items are taste: skip them."
    )
    return ToolOutput("\n".join(lines))


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "set_plan",
            "Save the scenario and the ONE design contract of the deck (always send EVERY scene). "
            "Changing the plan before anything is built asks the user to approve again.",
            ScenarioPackage,
            set_plan,
        ),
        ToolSpec(
            "request_approval",
            "Show the user the approval card for the saved plan and END your turn. Nothing is searched or "
            "built before they approve.",
            ApprovalArgs,
            request_approval,
            pauses=True,
        ),
        _gated(
            ToolSpec(
                "ask_image_agent",
                "Ask the image agent for photos. It reports asset_ids and what is in each picture. "
                "Builders do not see these until you hand the asset_ids over.",
                AskImageArgs,
                ask_image_agent,
            )
        ),
        _gated(
            ToolSpec(
                "build_slides",
                "Have builders (one per slide, in parallel) write and render slides. A builder has no image "
                "search and knows no image unless you list its asset_ids in `assets` (design logos are automatic).",
                builders.BuildSlidesArgs,
                build_slides,
            )
        ),
        _gated(
            ToolSpec(
                "instruct_builder",
                "Tell the builder of ONE slide what to change, in visible terms. It remembers its own slide.",
                InstructArgs,
                instruct_builder,
            )
        ),
        ToolSpec(
            "ask_builder",
            "Ask the builder of a slide a question (why is it like this, what is where). It changes nothing.",
            AskBuilderArgs,
            ask_builder,
        ),
        ToolSpec(
            "blind_qa",
            "A reviewer who sees only the design contract and the renders checks that the deck is one family.",
            NoArgs,
            blind_qa,
        ),
        LIST_ASSETS_TOOL,
        RESEARCH_TOOL,
        *[_gated(t) if t.name == "use_template" else t for t in oc.CHAT_TOOLS],
    ]


# ------------------------------------------------------------------ turns
def snapshot(run_id) -> dict:
    solo.sync_output(run_id)  # live slide lists merged into Run.output (scenario and approval stay)
    return Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}


def _run(run_id, task, *, inputs, renderer, canvas_fixed=None, generate=None) -> AgentResult:
    bundle = skill_runtime.for_run(run_id, "orchestrator_chat")
    ctx = Ctx(
        run_id,
        AGENT,
        Workspace(
            runner.workspace_root(run_id), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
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
        profile=PROFILE,
        system=prompts.ORCHESTRATOR + bundle.system,
        task=task,
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=oc.FINALIZE_CHAT,
        images=IMAGES_ORCHESTRATOR,
    )


def build(run_id, *, task: str, inputs: dict, canvas_fixed: dict | None, renderer) -> dict:
    """The first turn, run as the graph node `orchestrate`. An error is a message, not a dead run."""
    step(run_id, "ساخت با Orchestrator")
    if threads.exists(run_id, THREAD):  # the node runs again after a restart
        task = RESUMED
    try:
        res = _run(run_id, task, inputs=inputs, renderer=renderer, canvas_fixed=canvas_fixed)
        reply = res.text.strip()[:20000] or NO_REPLY
    except RunCancelled:
        return {
            "result": snapshot(run_id)
        }  # the runner sees the cancelled status right after this node
    except Exception as exc:  # noqa: BLE001
        reply = f"خطا در این نوبت: {safe_error(exc)}\nبنویس «ادامه بده» تا از همین‌جا ادامه دهد."
    if not RunMessage.objects.filter(run_id=run_id, role="assistant", content=reply).exists():
        RunMessage.objects.create(run_id=run_id, role="assistant", content=reply)
    return {"result": snapshot(run_id)}


def turn(run: Run, task: str, *, renderer, generate=None) -> AgentResult:
    """A later message: the same conversation continues. The caller (run_turn) owns busy and the RunMessages."""
    fixed = None
    if not (run.output or {}).get("scenario") and (run.input or {}).get("canvas_mode") == "fixed":
        fixed = run.input["canvas"]  # the user's canvas choice still holds until a plan exists
    try:
        return _run(
            run.pk,
            task,
            inputs=run_inputs(run.pk),
            renderer=renderer,
            canvas_fixed=fixed,
            generate=generate,
        )
    finally:
        solo.sync_output(run.pk)
```

## بخش ۶ — `apps/workflows/orchestrator_chat.py`

۱) **حذف کن:** کلاس `EditArgs`، تابع `delegate_edit` و `ToolSpec` با نام `delegate_edit` از `CHAT_TOOLS`. تابع `read_slide` همان‌طور می‌ماند و به هیچ ایجنتی داده نمی‌شود.

۲) `find_image` و `FindArgs` می‌مانند، چون تک‌نفره به آن‌ها نیاز دارد. `ToolSpec` آن را از `CHAT_TOOLS` بردار و جدا تعریف کن (درست قبل از `CHAT_TOOLS`):

```python
FIND_IMAGE_TOOL = ToolSpec(
    "find_image",
    "Find a new photo for a scene (Firecrawl); returns an asset_id.",
    FindArgs,
    find_image,
)
```

۳) در `scene_state`، بلافاصله بعد از خط `root = ctx.workspace.root` اضافه کن. اسلایدی که هنوز ساخته نشده دیگر «failed» نیست و Orchestrator درست می‌بیند چه چیزی مانده:

```python
    if not (root / html_rel).exists() and not (root / png_rel).exists():
        return "pending", ["not built yet"]
```

۴) `run_turn` را کامل با این جایگزین کن (هر دو حالت از رشته‌ی پایدار استفاده می‌کنند و تاریخچه‌ی `RunMessage` دیگر به مدل نمی‌رود):

```python
def run_turn(run_id, user_text: str, *, renderer=None, generate=None, user_message_id=None) -> str:
    """One chat turn. The agent's own persistent thread is its memory; RunMessage rows are only the UI record.

    The panel saves the user's message first (so it shows at once) and passes its id.
    A solo project is answered by its Chat agent, a team project by the Orchestrator.
    """
    from apps.workflows import orchestrate, solo  # lazy: both import this module
    from apps.workflows.guards import RunCancelled, safe_error

    if renderer is None:
        from apps.workflows.graphs import slides as slides_graph

        renderer = slides_graph.RENDERER
    run = Run.objects.get(pk=run_id)
    if user_message_id:
        user_msg = RunMessage.objects.get(pk=user_message_id)
    else:
        user_msg = RunMessage.objects.create(run=run, role="user", content=user_text)
    task_text = _format_user_message(user_msg.content or user_text, user_msg.attachments, run_id)
    Run.objects.filter(pk=run_id).update(busy=True)
    step(run_id, "گفتگو با ایجنت Chat" if run.is_solo else "گفتگو با Orchestrator")
    try:
        if run.is_solo:
            res = solo.chat_turn(run, task_text, renderer=renderer, generate=generate)
        else:
            res = orchestrate.turn(run, task_text, renderer=renderer, generate=generate)
        reply = res.text or f"(stopped: {res.stopped})"
    except RunCancelled:
        reply = "کار متوقف شد."
    except Exception as exc:  # noqa: BLE001  (a failed turn must still answer, never hang the UI)
        reply = f"خطا در این نوبت: {safe_error(exc)}"
    finally:
        Run.objects.filter(pk=run_id).update(busy=False)
        Run.objects.filter(pk=run_id, status=Run.Status.CANCELLED).update(status=Run.Status.DONE)
    RunMessage.objects.create(run=run, role="assistant", content=reply)
    return reply
```

## بخش ۷ — تک‌نفره روی رشته‌ی پایدار و گراف تازه

### `apps/workflows/solo.py`

۱) کلاس `RunCancelled` و تابع `_guarded` را حذف کن و import بگذار:

```python
from apps.workflows import orchestrator_chat as oc
from apps.workflows import prompts, runner, skill_runtime, threads
from apps.workflows.agent_loop import IMAGES_SOLO, AgentResult, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.guards import RunCancelled, guarded
```

۲) بعد از `SOLO_AGENT = "chat"` اضافه کن: `SOLO_THREAD = "chat"`.

۳) در `FROM_CHAT` مقدار `"find_image"` را حذف کن. در `solo_tools()` خط `*[t for t in oc.CHAT_TOOLS if t.name in FROM_CHAT],` را این‌طور کن:

```python
(*[t for t in oc.CHAT_TOOLS if t.name in FROM_CHAT],)
(oc.FIND_IMAGE_TOOL,)
```

۴) سه تابع `_run`، `build` و `chat_turn` را با این‌ها جایگزین کن (`_snapshot` و `sync_output` دست نخورند):

```python
def _run(run_id, task, *, inputs, renderer, canvas_fixed=None, generate=None) -> AgentResult:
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
        tools=[*solo_tools(), *bundle.tools],
        thread=SOLO_THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=oc.FINALIZE_CHAT,
        images=IMAGES_SOLO,
    )


def build(run_id, *, task: str, inputs: dict, canvas_fixed: dict | None, renderer) -> dict:
    """The first turn, run as the graph node `solo`."""
    step(run_id, "ساخت با ایجنت Chat")
    if threads.exists(
        run_id, SOLO_THREAD
    ):  # after a server restart the node runs again from its start
        task = (
            "RESUMED after an interruption: your conversation so far is above. Call list_slides, do what "
            "is missing, do not redo finished slides."
        )
    try:
        res = _run(run_id, task, inputs=inputs, renderer=renderer, canvas_fixed=canvas_fixed)
    except RunCancelled:
        return {"result": {}}  # the runner sees the cancelled status right after this node
    reply = res.text.strip()[:20000] or NO_REPLY
    if not RunMessage.objects.filter(run_id=run_id, role="assistant", content=reply).exists():
        RunMessage.objects.create(run_id=run_id, role="assistant", content=reply)
    return {"result": _snapshot(run_id)}


def chat_turn(run: Run, task: str, *, renderer, generate=None) -> AgentResult:
    """A later message: the same thread continues. The caller (run_turn) owns busy, errors and the RunMessages."""
    fixed = None
    if not (run.output or {}).get("scenario") and (run.input or {}).get("canvas_mode") == "fixed":
        fixed = run.input["canvas"]  # the first turn only asked a question: the choice still holds
    try:
        return _run(
            run.pk,
            task,
            inputs=run_inputs(run.pk),
            renderer=renderer,
            canvas_fixed=fixed,
            generate=generate,
        )
    finally:
        sync_output(run.pk)  # even a half-finished turn may have changed slides
```

### `apps/workflows/graphs/slides.py` (جایگزین کامل)

```python
"""Main graph: init -> (orchestrate | solo) -> END.

Team mode is ONE Orchestrator conversation (apps/workflows/orchestrate.py); solo mode is ONE Chat agent
(apps/workflows/solo.py). Planning, approval, images, builders and QA are the agents' tools now.
"""

import json
from functools import wraps
from typing import TypedDict

from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph

from apps.workflows import documents, orchestrate, render, runner, solo
from apps.workflows.assets import register_upload
from apps.workflows.events import step
from apps.workflows.models import Upload
from apps.workflows.registry import register
from apps.workflows.tools_slides import init_workspace

RENDERER = render.render_html  # tests swap this for a fake


class State(TypedDict, total=False):
    agent_mode: str  # "solo" or missing (team)
    topic: str
    canvas: dict
    canvas_mode: str  # "auto" | "fixed"
    refs: list[dict]  # [{"upload": uuid, "role": "logo"|"photo", "name": ...}]
    files: list[dict]  # [{"upload": uuid, "kind": ..., "name": ...}]
    inputs: list[dict]  # [{"id": str, "kind": str, "name": str, "chars"?: int, "error"?: str}]
    user_assets: list[dict]  # [{asset_id, role, name, aspect}] text only
    result: dict


def node(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _run_id(config) -> str:
    return config["configurable"]["run_id"]


@node
def init(state: State, config):
    rid = _run_id(config)
    root = runner.workspace_root(rid)
    mode = "auto" if state.get("canvas_mode") == "auto" or not state.get("canvas") else "fixed"
    canvas = state.get("canvas") or {
        "width": 1080,
        "height": 1350,
    }  # in auto only a placeholder until approval
    init_workspace(root, canvas)
    step(rid, "آماده‌سازی ورودی‌ها")
    out: dict = {"canvas": canvas, "canvas_mode": mode, "user_assets": [], "inputs": []}
    for ref in state.get("refs", []):
        up = Upload.objects.get(pk=ref["upload"])
        a = register_upload(rid, root, up, caption=ref.get("name", ""))
        out["user_assets"].append(
            {
                "asset_id": a.asset_id,
                "role": ref.get("role", "photo"),
                "name": ref.get("name") or up.original_name,
                "aspect": round(a.width / a.height, 3) if a.height else 1.0,
            }
        )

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
    if (
        len(topic.encode()) > 4000
    ):  # a long message behaves like a document so it does not fill the prompt
        (inputs_dir / "message.txt").write_text(topic, encoding="utf-8")
        out["inputs"].append(
            {"id": "message", "kind": "document", "name": "پیام کاربر", "chars": len(topic)}
        )
        out["topic"] = topic[:600] + " …(ادامه در input با id=message)"
    return out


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


def route_agents(state: State) -> str:
    return "solo" if state.get("agent_mode") == "solo" else "orchestrate"


def _fixed_canvas(state: State):
    return state["canvas"] if state.get("canvas_mode") == "fixed" else None


def _input_kinds(state: State) -> dict:
    return {i["id"]: i["kind"] for i in state.get("inputs", [])}


@node
def solo_build(state: State, config):
    return solo.build(
        _run_id(config),
        task=plan_task(state),
        inputs=_input_kinds(state),
        canvas_fixed=_fixed_canvas(state),
        renderer=RENDERER,
    )


@node
def orchestrate_build(state: State, config):
    return orchestrate.build(
        _run_id(config),
        task=plan_task(state),
        inputs=_input_kinds(state),
        canvas_fixed=_fixed_canvas(state),
        renderer=RENDERER,
    )


@register("slides")
def build(checkpointer):
    g = StateGraph(State)
    g.add_node("init", init)
    g.add_node("solo", solo_build)
    g.add_node("orchestrate", orchestrate_build)
    g.add_edge(START, "init")
    g.add_conditional_edges("init", route_agents, ["orchestrate", "solo"])
    g.add_edge("orchestrate", END)
    g.add_edge("solo", END)
    return g.compile(checkpointer=checkpointer)
```

### `apps/workflows/prompts.py`

این ثابت‌ها را حذف کن: `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT`، `BRIEF`، `BRIEF_FROM_SOURCE`. بقیه می‌مانند.

## بخش ۸ — پروفایل، نقش اسکیل، برچسب‌ها، چک‌لیست

**`apps/llm/seed.py`** — در `PROFILES` بعد از `builder`:

```python
    "image_agent": ("Image agent", "smart", ["gemini-3-5-flash-lite", "claude-haiku-5-5"]),
```

**`apps/workflows/skill_runtime.py`** — `ROLES` را این‌طور کن. نقش‌های `orchestrator_plan`، `scenario` و `editor` حذف می‌شوند و کلید `orchestrator_chat` می‌ماند تا اتصال‌های قبلی کار کنند:

```python
ROLES = {
    "research": Role("پژوهشگر", True),
    "builder": Role("سازنده‌ی اسلاید", True),
    "orchestrator_chat": Role("Orchestrator", True, interactive=True),
    "solo": Role("ایجنت Chat (تک‌نفره)", True),
    "skill_author": Role("سازنده‌ی اسکیل قالبی", False),
}
```

**`apps/panel/labels.py`:**

- در `PROFILE_LABELS`:
  - `"orchestrator": ("Orchestrator", "برنامه‌ریزی، گفتگو و هماهنگی همه‌ی ایجنت‌ها؛ مدل قوی"),`
  - `"image_agent": ("ایجنت تصویر", "جستجو، مقایسه و توصیف عکس برای اسلایدها؛ مدل ارزان با ابزار و vision"),`
- در `PROFILE_ORDER` بعد از `"builder"` مقدار `"image_agent"` را بگذار.
- در `AGENT_LABELS`: `"image": "ایجنت تصویر",`
- در `TOOL_FA`:

```python
    "request_approval": "درخواست تایید سناریو",
    "ask_image_agent": "درخواست از ایجنت تصویر",
    "build_slides": "ساخت اسلایدها",
    "instruct_builder": "دستور به سازنده",
    "ask_builder": "پرسش از سازنده",
    "blind_qa": "بازبینی کور یکدستی",
    "search_images": "جستجوی تصویر",
    "compare_images": "مقایسه‌ی تصویرها",
    "describe_asset": "ثبت توضیح تصویر",
    "list_assets": "فهرست تصویرها",
```

**`apps/panel/setup.py`** — در `REQUIRED` اضافه کن: `"image_agent": "ایجنت تصویر (جستجو و توصیف عکس)",`

## بخش ۹ — پنل: تایید به‌عنوان وضعیت، لغو و ادامه

### `apps/panel/flow.py` — شاخه‌ی `DONE` در `composer_state`

کادر پیام برای هر پروژه‌ی slides بعد از اتمام نوبت باز است، حتی اگر Orchestrator فقط پرسشی پرسیده باشد:

```python
    if run.status == S.DONE:
        return "idle" if run.workflow == "slides" else "closed"
```

### `apps/panel/templates/panel/_strip.html`

در دو شاخه‌ی `failed` و `cancelled`، قبل از دکمه‌ی «پروژه‌ی جدید»:

```html
    {% if run.workflow == "slides" %}<button type="button" class="btn btn-sm btn-primary" hx-post="{% url 'panel-run-continue' run.pk %}" hx-swap="none" hx-disabled-elt="this">{% icon "rotate-ccw" %}ادامه</button>{% endif %}
```

### `apps/panel/views.py`

۱) در بلوک `from apps.workflows import (...)` مقدارهای `orchestrate` و `threads` را اضافه کن.

۲) `_approval_ctx` را کامل با این جایگزین کن. برای پروژه‌ی slides کارت از وضعیت `Run.output["approval"]` می‌آید، و فقط `approve_skill` هنوز از interrupt می‌آید:

```python
def _approval_ctx(run) -> dict:
    if run.workflow == "slides":
        out = run.output or {}
        if (out.get("approval") or {}).get("status") != "pending" or not out.get("scenario"):
            return {}
        scenario = json.loads(
            json.dumps(out["scenario"])
        )  # a copy: the card adds a "need" key per scene
        needs = {n["scene_id"]: n for n in scenario.get("asset_needs", [])}
        for s in scenario.get("scenes", []):
            s["need"] = needs.get(s["id"])
        c = scenario.get("canvas") or {}
        canvas_key = next(
            (k for k, wh in CANVAS_PRESETS.items() if wh == (c.get("width"), c.get("height"))),
            "4:5",
        )
        return {
            "approval": True,
            "interrupt_kind": "approve_scenario",
            "interrupt_images": [],
            "scenario": scenario,
            "canvas_presets": CANVAS_PRESETS,
            "canvas_key": canvas_key,
            "interrupt_json": json.dumps(out["scenario"], ensure_ascii=False, indent=1),
        }
    if run.status != Run.Status.WAITING:
        return {}
    ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
    payload = ((ev.payload.get("payload") or [{}])[0]) if ev else {}
    shown = {k: v for k, v in payload.items() if k != "images"}
    return {
        "approval": True,
        "interrupt_kind": payload.get("kind", ""),
        "interrupt_images": payload.get("images", []),
        "scenario": None,
        "canvas_presets": CANVAS_PRESETS,
        "canvas_key": "4:5",
        "interrupt_json": json.dumps(shown, ensure_ascii=False, indent=1),
    }
```

۳) در `_workspace_ctx` دو تغییر بده:
- دو خط `if approval_ctx.get("interrupt_kind") == "ask_user": state = "idle"` را حذف کن.
- `cancellable` را این‌طور کن:

```python
        "cancellable": (run.status in (Run.Status.QUEUED, Run.Status.RUNNING) or run.busy) and not orphan,
```

۴) `run_resume` را کامل با این دو تابع جایگزین کن:

```python
def _answer_approval(request, run):
    """The user answered the approval card of a slides project: a state change plus ONE message to the Orchestrator."""
    out = run.output or {}
    if (out.get("approval") or {}).get("status") != "pending" or run.busy:
        return toast(HttpResponse(status=409), "سناریویی منتظر تایید نیست", "warning")
    post, original = request.POST, out.get("scenario") or {}
    if post.get("decision") == "approve":
        raw = post.get("scenario", "").strip()
        try:
            edited = json.loads(raw) if raw else scenario_from_form(original, post)
            new = ScenarioPackage.model_validate(edited).model_dump()
        except (json.JSONDecodeError, ValueError) as exc:
            resp = toast(HttpResponse(status=409), f"سناریو نامعتبر است: {str(exc)[:200]}", "error")
            resp["HX-Reswap"] = "none"
            return resp
        text = orchestrate.approval_message(original, new)
        orchestrate.apply_plan(run.pk, new)  # also rewrites canvas.json and slide-kit/design.*
        orchestrate.set_approval(run.pk, "approved")
    else:
        feedback = post.get("feedback", "").strip() or "کوتاه‌تر و دقیق‌تر بازنویسی کن"
        text = orchestrate.rejection_message(feedback)
        orchestrate.set_approval(run.pk, "rejected", feedback)
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=run.pk).update(busy=True)  # before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return _flow_response(request, run, force=True)


@staff
@require_POST
def run_resume(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.workflow == "slides":
        return _answer_approval(request, run)
    if (
        run.status != Run.Status.WAITING
    ):  # other workflows (approve_skill) still pause on a LangGraph interrupt
        return toast(HttpResponse(status=409), "این اجرا منتظر تایید نیست", "warning")
    if request.POST.get("decision") == "approve":
        value: dict = {"approved": True}
    else:
        value = {
            "approved": False,
            "feedback": request.POST.get("feedback", "").strip() or "کوتاه‌تر و دقیق‌تر بازنویسی کن",
        }
    Run.objects.filter(pk=run.pk, status=Run.Status.WAITING).update(status=Run.Status.RUNNING)
    runner.start(run.id, resume=value)
    return _flow_response(request, run, force=True)
```

۵) `run_cancel` و `run_continue` را کامل با این‌ها جایگزین کن. لغو حالا نوبت چت را هم می‌ایستاند، و «ادامه» برای failed و cancelled یک نوبت چت است:

```python
@staff
@require_POST
def run_cancel(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.busy or run.status in (Run.Status.QUEUED, Run.Status.RUNNING, Run.Status.WAITING):
        Run.objects.filter(pk=pk).update(
            status=Run.Status.CANCELLED
        )  # guarded() stops before the next model call
    return HttpResponse(status=204)


@staff
@require_POST
def run_continue(request, pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    if run.workflow == "slides" and run.status in (Run.Status.FAILED, Run.Status.CANCELLED):
        key = solo.SOLO_THREAD if run.is_solo else orchestrate.THREAD
        if not threads.exists(run.pk, key):
            return toast(
                HttpResponse(status=409), "چیزی برای ادامه نیست؛ پروژه‌ی جدید بساز", "warning"
            )
        Run.objects.filter(pk=run.pk).update(status=Run.Status.DONE, error="")
        msg = RunMessage.objects.create(run=run, role="user", content="ادامه بده")
        Run.objects.filter(pk=run.pk).update(busy=True)
        runner.start_chat(run.id, "ادامه بده", user_message_id=msg.pk)
        return _flow_response(request, run, force=True)
    if not runner.is_orphan(run):
        return toast(HttpResponse(status=409), "این اجرا نیاز به ادامه ندارد", "warning")
    runner.start(
        run.id, continue_=True
    )  # the node resumes from the LangGraph checkpoint and finds its thread
    return _flow_response(request, run, force=True)
```

۶) در `run_chat`:
- بلوک `if run.status == Run.Status.WAITING:` را (از `ev = ...` تا `return _flow_response(...)`) کامل حذف کن.
- خط `st = chat.cache_state(...)` را این‌طور کن: `st = chat.cache_state(run.pk, agent=solo.SOLO_AGENT if run.is_solo else orchestrate.AGENT)`

`make lint` importهای بلااستفاده (`emit` و مشابه) را پاک می‌کند. `_approval.html`، `run_detail.html` و URLها تغییری نمی‌کنند.

## بخش ۱۰ — اسناد و پاک‌سازی داده

### تبدیل اتصال‌های قدیمی اسکیل

اتصال نقش‌های حذف‌شده را به نقش‌های تازه منتقل کن (`unslop` ← Orchestrator و سازنده)، بدون پاک‌کردن:

```bash
uv run python manage.py seed_models
uv run python manage.py shell -c "
from apps.workflows.models import SkillBinding as B
move = {'orchestrator_plan': 'orchestrator_chat', 'scenario': 'orchestrator_chat', 'editor': 'builder'}
for b in B.objects.filter(agent__in=list(move)):
    if B.objects.filter(skill=b.skill, agent=move[b.agent]).exists():
        b.delete()
    else:
        B.objects.filter(pk=b.pk).update(agent=move[b.agent])
"
```

سپس در `/panel/keys/` برای ارائه‌دهنده‌ی پروفایل `image_agent` (Gemini و Claude) کلید فعال باشد.

### `CLAUDE.md`

این قوانین را بازنویسی یا اضافه کن:

- **۵ (تصویر)**: «تصویر فقط از Firecrawl و فقط از مسیر `image_finder` (`gather`، `rank`، `register_image`) می‌آید: ابزارهای `search_images` ایجنت تصویر (حالت چند نفره) و `find_image` (تک‌نفره). سازنده هیچ ابزار جستجوی تصویر ندارد.»
- **۱۱**: «Orchestrator فایل نمی‌نویسد و کد نمی‌خواند. چشم‌هایش: `list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet`، `list_assets`، `view_image`، `look`. دست‌هایش: `build_slides`، `instruct_builder`، `ask_builder`، `ask_image_agent`، `blind_qa`، `set_plan`، `request_approval`. با سازنده‌ی همان اسلاید حرف می‌زند و دستورش به زبان چیزهای دیدنی است (المان به زبان ساده، مشکل، مقدار هدف، چه چیزی دست‌نخورده بماند). `delegate_edit` و ایجنت `editor` وجود ندارند. تصمیم درباره‌ی یک اسلاید بدون دیدنش ممنوع است.»
- **۱۲**: به انتها اضافه کن: «هر سازنده رشته‌ی پایدار خودش را دارد و فقط اسلاید خودش را به خاطر می‌آورد.»
- **۲۱**: «پژوهش وب فقط با تصمیم Orchestrator و حداکثر ۳ بار در هر نوبت.»
- **۲۲**: «`blind_qa` ابزار Orchestrator است و فقط `DesignSpec` و عکس رندر را می‌بیند؛ اصلاح فقط از راه `instruct_builder`.»
- **۲۶** را با این عوض کن: «پرسش از کاربر = پایان نوبت با یک جمله‌ی پرسشی؛ `ask_user` و `interrupt` در slides وجود ندارند. تایید سناریو وضعیت است (`Run.output["approval"]` با `none/pending/approved/rejected`)؛ فقط view پنل `approved` می‌گذارد و ابزارهای هزینه‌دار (`build_slides`، `ask_image_agent`، `instruct_builder`، `use_template`) بدون آن خطا می‌دهند. `request_approval` ابزار `pauses` است.»
- **۳۰**: به انتها اضافه کن: «حالت چند نفره: گراف `init → orchestrate → END`. حالت تک‌نفره بدون تغییر ولی روی رشته‌ی پایدار.»
- **۳۱ (تازه)**: «ایجنت = رشته‌ی پایدار (`AgentThread`): `orchestrator`، `builder:<scene>`، `image` و `chat` فقط با `run_agent(thread=...)` کار می‌کنند. ایجنت یک‌بارمصرف جدید ساخته نمی‌شود.»
- **۳۲ (تازه)**: «سازنده هیچ تصویری نمی‌شناسد مگر Orchestrator `asset_id` بدهد (لوگوهای `DesignSpec` خودکارند). `build_slides` اسلایدهای بدون تصویر را گزارش می‌کند و سازنده نیاز را با `NEEDS IMAGE:` می‌نویسد.»
- **۳۳ (تازه)**: «خطا نتیجه است: خطای یک سازنده گزارش `NOT BUILT` به Orchestrator می‌دهد؛ خطای نوبت پیام دستیار می‌شود؛ «ادامه» برای failed، cancelled و orphan یک نوبت چت است.»

در بخش «ساختار» فایل‌های `orchestrate.py`، `builders.py`، `image_agent.py`، `threads.py` و `guards.py` را اضافه کن.

### بقیه‌ی اسناد

- **`STATUS.md`**: ردیف ۲۹ با وضعیت ⚠ و موارد «روی ماشین خودت» از بخش ۱۲.
- **`docs/README.md`**: ردیف ۲۹ با عنوان «Orchestrator با رشته‌ی پایدار».
- **`docs/architecture-agents.md`**: بالای §۱ بنویس «از فاز ۲۹ §۱ (نمودار)، §۸ و §۱۱.۵ منسوخ‌اند؛ §۱۱.۹ را ببین». بعد این بخش را اضافه کن:

```markdown
## ۱۱.۹ تیم با رشته‌ی پایدار (فاز ۲۹)
گراف slides فقط `init → orchestrate → END` است. Orchestrator یک گفتگوی واحد از اول تا آخر پروژه دارد (`AgentThread`) و خودش برنامه می‌نویسد (`set_plan`)، تایید می‌خواهد (`request_approval`؛ وضعیت در `Run.output["approval"]`)، از ایجنت تصویر عکس می‌گیرد (`ask_image_agent`)، سازنده‌ها را موازی اجرا می‌کند (`build_slides`) و با سازنده‌ی همان اسلاید حرف می‌زند (`ask_builder`، `instruct_builder`). هر سازنده رشته‌ی پایدار اسلاید خودش را دارد و جستجوی تصویر ندارد: فقط `asset_id`هایی را می‌شناسد که Orchestrator بدهد. ویرایش‌های کاربر در کارت تایید در طرح ذخیره و به‌صورت یک پیام به همان رشته داده می‌شود، پس Orchestrator روی طرح قبلی خودش ادامه می‌دهد.
```

## بخش ۱۱ — تست‌ها

### ۱۱.۱ افزودن به `tests/agent_fakes.py`

```python
from PIL import Image

HTML = (
    '<!doctype html><html lang="fa" dir="rtl"><head>'
    '<link rel="stylesheet" href="../../slide-kit/base.css">'
    '<link rel="stylesheet" href="../../slide-kit/design.css"></head>'
    '<body><div class="slide layout-hero-top"><h1>سلام</h1></div></body></html>'
)


def fake_renderer(root, html_rel, out_rel, *, width, height, **kw):
    from apps.workflows.render import RenderReport

    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", [], [])


class ByAgent:
    """A fake router.generate: every agent has its own Script (matched by the exact agent name).

    Calls with the `vision` profile (notes, look, blind_qa) get the fixed text `vision`.
    """

    def __init__(self, scripts: dict, vision: str = "a short visual note"):
        self.scripts, self.vision, self.calls = scripts, vision, []

    def __call__(self, profile, messages, **kw):
        agent = kw.get("agent", "")
        self.calls.append((profile, agent))
        if profile == "vision":
            return say(self.vision)
        return self.scripts[agent](profile, messages, **kw)


def make_deck(n: int = 2, logos=(), approval: str = "approved"):
    """A DONE slides run with a saved plan (n scenes), its workspace and design files."""
    from apps.workflows import runner
    from apps.workflows.contracts import ScenarioPackage
    from apps.workflows.models import Run
    from apps.workflows.tools_slides import init_workspace, write_design

    pkg = ScenarioPackage(
        title="t",
        scenes=[
            {"id": f"s{i}", "role": "hook" if i == 1 else "body", "text": f"متن {i}"}
            for i in range(1, n + 1)
        ],
    )
    pkg.design.logo_asset_ids = list(logos)
    data = pkg.model_dump()
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        input={"topic": "x"},
        output={"scenario": data, "approval": {"status": approval, "feedback": ""}},
    )
    root = runner.workspace_root(run.id)
    init_workspace(root, data["canvas"])
    write_design(root, data["design"], data["canvas"])
    return run


def make_asset(
    run,
    asset_id: str = "img_aaaa0001",
    color: str = "#336699",
    alt: str = "",
    found_by="image_agent",
):
    from apps.workflows import runner
    from apps.workflows.models import Asset

    root = runner.workspace_root(run.id)
    rel = f"assets/{asset_id}.jpg"
    (root / "assets").mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1600, 1000), color).save(root / rel)
    return Asset.objects.create(
        run=run,
        asset_id=asset_id,
        path=rel,
        sha256=asset_id,
        mime="image/jpeg",
        width=1600,
        height=1000,
        size_bytes=1000,
        source_url=f"https://x/{asset_id}",
        alt=alt,
        found_by=found_by,
        meta={"luminance": 0.4, "lum_top": 0.4, "lum_bottom": 0.4},
    )
```

اگر `from tests.agent_fakes import ...` خطا داد، یک `tests/__init__.py` خالی بساز.

### ۱۱.۲ فایل‌های تازه

**`tests/test_builders.py`**

```python
import pytest

from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_asset, make_deck, say, tool

from apps.workflows import builders, runner
from apps.workflows.models import AgentThread

pytestmark = pytest.mark.django_db(transaction=True)

IMG_HTML = HTML.replace(
    "<h1>سلام</h1>", '<img class="hero" src="../../assets/img_aaaa0001.jpg"><h1>سلام</h1>'
)


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


def scripted(sid, html=HTML, final="ساخته شد؛ چک‌ها سبز."):
    path = f"slides/main/{sid}.html"
    return Script(
        tool("fs_write", path=path, content=html), tool("render_slide", path=path), say(final)
    )


def build(run, scripts, items, reference=""):
    pkg = builders.plan_of(run.id)
    fake = ByAgent(scripts)
    reports = builders.build_many(
        run.id, pkg, items, reference=reference, renderer=fake_renderer, generate=fake
    )
    return pkg, reports


def test_each_scene_gets_its_own_thread_and_only_the_assets_it_was_handed():
    run = make_deck(2)
    make_asset(run)
    b1, b2 = scripted("s1", IMG_HTML), scripted("s2")
    items = [
        builders.BuildItem(scene="s1", assets=["img_aaaa0001"], note="hero on top"),
        builders.BuildItem(scene="s2"),
    ]
    pkg, reports = build(run, {"builder:s1": b1, "builder:s2": b2}, items)
    assert [r["status"] for r in reports] == ["ok", "ok"] and reports[0]["used"] == ["img_aaaa0001"]
    assert set(AgentThread.objects.filter(run=run).values_list("key", flat=True)) == {
        "builder:s1",
        "builder:s2",
    }
    task1, task2 = b1.seen[0][-1]["content"], b2.seen[0][-1]["content"]
    assert "ASSETS (the ONLY images you may use)" in task1 and "hero on top" in task1
    assert "ASSETS: none" in task2 and "img_aaaa0001" not in task2
    text = builders.format_reports(reports, pkg, items)
    assert "BUILT WITHOUT ANY IMAGE FROM YOU: s2" in text


def test_the_plan_listing_an_image_that_was_not_handed_over_is_flagged():
    run = make_deck(1)
    make_asset(run)
    out = run.output
    out["scenario"]["scenes"][0]["asset_ids"] = ["img_aaaa0001"]
    type(run).objects.filter(pk=run.pk).update(output=out)
    items = [builders.BuildItem(scene="s1")]
    pkg, reports = build(run, {"builder:s1": scripted("s1")}, items)
    assert (
        "THE PLAN LISTS IMAGES YOU DID NOT HAND OVER: s1 (img_aaaa0001)"
        in builders.format_reports(reports, pkg, items)
    )


def test_design_logos_are_automatic_and_unknown_assets_never_reach_the_builder():
    run = make_deck(1, logos=["img_logo0001"])
    make_asset(run, "img_logo0001")
    b = scripted("s1")
    build(run, {"builder:s1": b}, [builders.BuildItem(scene="s1")])
    assert "img_logo0001" in b.seen[0][-1]["content"]
    idle = Script()
    _, reports = build(
        run, {"builder:s1": idle}, [builders.BuildItem(scene="s1", assets=["img_nope0000"])]
    )
    assert "unknown asset ids" in reports[0]["error"] and idle.seen == []


def test_a_builder_can_ask_for_an_image_and_the_orchestrator_sees_it():
    run = make_deck(1)
    items = [builders.BuildItem(scene="s1")]
    pkg, reports = build(
        run,
        {"builder:s1": scripted("s1", final="ساخته شد\nNEEDS IMAGE: میز کار، بالای اسلاید")},
        items,
    )
    assert reports[0]["needs_image"] == ["میز کار، بالای اسلاید"]
    assert "NEEDS IMAGE (the builders asked): s1: میز کار" in builders.format_reports(
        reports, pkg, items
    )


def test_a_failing_builder_is_reported_and_the_others_still_finish():
    run = make_deck(2)
    items = [builders.BuildItem(scene="s1"), builders.BuildItem(scene="s2")]
    pkg, reports = build(
        run,
        {"builder:s1": scripted("s1"), "builder:s2": Script(RuntimeError("provider down"))},
        items,
    )
    assert reports[0]["status"] == "ok" and reports[1]["retry"] is True
    text = builders.format_reports(reports, pkg, items)
    assert "s2: NOT BUILT" in text and "build_slides again" in text
    assert builders.has_thread(run.id, "s2")  # its task was saved before the failing call
    assert builders.build_task(pkg, "s2", [], "", "", rebuild=True).startswith("RE-BUILD")


def test_a_question_cannot_change_the_slide_and_keeps_the_same_tools():
    run = make_deck(1)
    build_script = scripted("s1")
    build(run, {"builder:s1": build_script}, [builders.BuildItem(scene="s1")])
    path = runner.workspace_root(run.id) / "slides/main/s1.html"
    before = path.read_text(encoding="utf-8")
    ask = Script(
        tool("fs_write", path="slides/main/s1.html", content="x", overwrite=True),
        tool("render_slide", path="slides/main/s1.html"),
        say("عنوان بالا راست است؛ ۸۴ پیکسل."),
    )
    answer = builders.ask(run.id, "s1", "عنوان کجاست؟", generate=ByAgent({"builder:s1": ask}))
    assert "۸۴" in answer and path.read_text(encoding="utf-8") == before
    assert (
        ask.tools[0] == build_script.tools[0]
    )  # same tools: the provider's prompt cache keeps hitting
    assert "QUESTION" in ask.seen[0][-1]["content"]
    assert all(
        "QUESTION" in m["content"] for m in [m for m in ask.seen[-1] if m["role"] == "tool"][-2:]
    )
    assert builders.ask(make_deck(1).id, "s1", "?").startswith("ERROR")  # no builder thread yet


def test_instructing_a_slide_without_a_thread_tells_the_builder_to_read_it_first():
    run = make_deck(1)
    root = runner.workspace_root(run.id)
    (root / "slides/main").mkdir(parents=True, exist_ok=True)
    (root / "slides/main/s1.html").write_text(HTML, encoding="utf-8")  # made from a template
    b = Script(tool("fs_read", path="slides/main/s1.html"), say("عنوان بزرگ‌تر شد."))
    out = builders.instruct(
        run.id,
        "s1",
        "عنوان اصلی بزرگ‌تر شود",
        [],
        renderer=fake_renderer,
        generate=ByAgent({"builder:s1": b}),
    )
    task = b.seen[0][-1]["content"]
    assert "no memory" in task and "fs_read it first" in task and "DESIGN:" in task
    assert out.startswith("s1:") and builders.has_thread(run.id, "s1")
```

**`tests/test_image_agent.py`**

```python
import pytest

from tests.agent_fakes import ByAgent, Script, make_asset, make_deck, say, tool

from apps.services.clients import ImageCandidate
from apps.workflows import image_agent
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset
from apps.workflows.workspace import SCOPES, Workspace
from apps.workflows import runner

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def web(monkeypatch):
    cands = [
        ImageCandidate(f"t{i}", f"https://x/{i}.jpg", 1600, 1000, f"https://p/{i}")
        for i in range(5)
    ]
    monkeypatch.setattr("apps.services.clients.firecrawl_image_search", lambda q, limit=8: cands)
    made = iter(range(1, 99))

    def fake_register(run_id, root, url, **kw):
        run = type("R", (), {"id": run_id})  # only .id is used by make_asset's Run lookup below
        from apps.workflows.models import Run

        return make_asset(Run.objects.get(pk=run_id), f"img_aaaa{next(made):04d}")

    monkeypatch.setattr("apps.workflows.image_agent.register_image", fake_register)


def test_search_images_returns_asset_ids_with_facts_and_no_pixels(web):
    run = make_deck(1)
    ctx = Ctx(run.id, "image", Workspace(runner.workspace_root(run.id), SCOPES["orchestrator"]), {})
    out = image_agent.search_images(ctx, image_agent.SearchArgs(query="desk", count=2))
    assert out.images == [] and len(out.text.splitlines()) == 2
    assert out.text.startswith("img_aaaa0001") and "aspect=1.6" in out.text


def test_the_image_agent_remembers_earlier_requests_and_its_notes_reach_the_asset(web):
    run = make_deck(1)
    first = Script(
        tool("search_images", query="desk", count=2),
        tool("describe_asset", asset_id="img_aaaa0001", note="میز کار، جای خالی سمت چپ"),
        say("img_aaaa0001: میز کار؛ جای خالی چپ."),
    )
    image_agent.run_image_agent(run.id, "عکس برای s1", generate=ByAgent({"image": first}))
    assert Asset.objects.get(run=run, asset_id="img_aaaa0001").alt == "میز کار، جای خالی سمت چپ"
    second = Script(say("تیره‌ترش را پیدا نکردم."))
    image_agent.run_image_agent(run.id, "تیره‌تر", generate=ByAgent({"image": second}))
    assert [m["content"] for m in second.seen[0] if m["role"] == "user"][0] == "عکس برای s1"
    assert second.seen[0][-1]["content"] == "تیره‌تر"
```

(در `fake_register` خط `run = type(...)` اضافه است و بی‌اثر؛ `make_asset` همان `Run` را می‌گیرد.)

**`tests/test_orchestrate.py`**

```python
import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_deck, say, tool

from apps.workflows import builders, orchestrate, runner
from apps.workflows import orchestrator_chat as oc
from apps.workflows.agent_loop import Ctx
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import AgentThread, Run, RunEvent, RunMessage
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db(transaction=True)

PLAN = dict(
    title="آزمایش",
    scenes=[
        {"id": "s1", "role": "hook", "text": "سلام"},
        {"id": "s2", "role": "cta", "text": "خداحافظ"},
    ],
)


@pytest.fixture(autouse=True)
def env(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)


def ctx_for(run, **extra):
    root = runner.workspace_root(run.id)
    return Ctx(
        run.id,
        "orchestrator",
        Workspace(root, SCOPES["orchestrator"]),
        {"renderer": fake_renderer, **extra},
    )


def spec(name):
    return {t.name: t for t in orchestrate.tools()}[name]


@pytest.mark.parametrize(
    "status,needle", [("none", "not approved"), ("pending", "waiting"), ("rejected", "rejected")]
)
def test_costly_tools_refuse_until_the_user_approved(status, needle):
    run = make_deck(2, approval=status)
    cases = {
        "build_slides": builders.BuildSlidesArgs(scenes=[builders.BuildItem(scene="s1")]),
        "ask_image_agent": orchestrate.AskImageArgs(request="x"),
        "instruct_builder": orchestrate.InstructArgs(scene="s1", instruction="x"),
    }
    for name, args in cases.items():
        out = spec(name).fn(ctx_for(run), args).text
        assert out.startswith("ERROR") and needle in out


def test_request_approval_needs_a_plan_and_sets_pending():
    s = spec("request_approval")
    assert s.pauses
    empty = Run.objects.create(workflow="slides", input={})
    assert s.fn(ctx_for(empty), s.args(message="x")).text.startswith("ERROR")
    run = make_deck(1, approval="none")
    assert s.fn(ctx_for(run), s.args(message="طرح آماده است")).text == "طرح آماده است"
    assert orchestrate.approval(run.id)["status"] == "pending"


def test_changing_the_plan_asks_again_only_while_nothing_is_built():
    run = make_deck(2)  # approved
    pkg = ScenarioPackage(title="t2", scenes=[{"id": "s1", "text": "a"}])
    out = spec("set_plan").fn(ctx_for(run), pkg)
    assert orchestrate.approval(run.id)["status"] == "none" and "request_approval" in out.text
    orchestrate.set_approval(run.id, "approved")
    html = runner.workspace_root(run.id) / "slides/main/s1.html"
    html.parent.mkdir(parents=True, exist_ok=True)
    html.write_text(HTML, encoding="utf-8")
    spec("set_plan").fn(ctx_for(run), pkg)
    assert orchestrate.approval(run.id)["status"] == "approved"


def test_the_users_edits_in_the_card_become_a_short_message_and_are_applied():
    run = make_deck(2)
    old = run.output["scenario"]
    new = ScenarioPackage.model_validate(old).model_dump()
    new["scenes"] = [new["scenes"][0]]
    new["design"]["palette"]["bg"] = "#112233"
    msg = orchestrate.approval_message(old, new)
    assert (
        "اسلاید s2 حذف شد" in msg
        and "رنگ bg از #0f172a به #112233" in msg
        and msg.startswith("سناریو و طرح را")
    )
    assert orchestrate.approval_message(old, old).startswith("سناریو و طرح را بدون تغییر")
    orchestrate.apply_plan(run.id, new)
    css = (runner.workspace_root(run.id) / "slide-kit/design.css").read_text(encoding="utf-8")
    assert "#112233" in css
    assert "فقط این را عوض کن: کوتاه‌تر" in orchestrate.rejection_message("کوتاه‌تر")


def test_blind_qa_reports_findings_and_emits_a_qa_event():
    run = make_deck(2)
    root = runner.workspace_root(run.id)
    for sid in ("s1", "s2"):
        (root / "slides/main").mkdir(parents=True, exist_ok=True)
        (root / "slides/main" / f"{sid}.html").write_text(HTML, encoding="utf-8")
        fake_renderer(
            root, f"slides/main/{sid}.html", f"renders/main/{sid}.png", width=1080, height=1350
        )
    report = (
        '{"consistent": false, "summary": "s2 ناهماهنگ است", '
        '"findings": [{"scene_id": "s2", "severity": "blocker", "issue": "رنگ پس‌زمینه فرق دارد", "fix": "bg = var(--bg)"}]}'
    )
    out = spec("blind_qa").fn(ctx_for(run, generate=ByAgent({}, vision=report)), oc.NoArgs()).text
    assert "consistent: False" in out and "s2 [blocker]" in out and "can be wrong" in out
    assert RunEvent.objects.filter(run=run, type="qa", agent="qa").exists()


def test_cancel_during_a_chat_turn_stops_before_the_next_model_call_and_reopens_the_chat(
    monkeypatch,
):
    run = make_deck(1)
    calls = []

    def fake(profile, messages, **kw):
        calls.append(1)
        Run.objects.filter(pk=run.pk).update(status=Run.Status.CANCELLED)
        return tool("list_slides")

    monkeypatch.setattr("apps.llm.router.generate", fake)
    reply = oc.run_turn(run.id, "سلام", renderer=fake_renderer)
    run.refresh_from_db()
    assert len(calls) == 1 and reply == "کار متوقف شد."
    assert run.status == Run.Status.DONE and run.busy is False


def test_team_run_plans_waits_for_the_card_then_builds_in_the_same_conversation(
    monkeypatch, client
):
    orch = Script(
        tool("set_plan", **PLAN),
        tool("request_approval", message="طرح آماده است؛ بررسی کن."),
        tool("build_slides", scenes=[{"scene": "s1"}, {"scene": "s2"}]),
        say("دو اسلاید ساختم."),
    )

    def builder(sid):
        p = f"slides/main/{sid}.html"
        return Script(
            tool("fs_write", path=p, content=HTML), tool("render_slide", path=p), say("ساخته شد.")
        )

    fake = ByAgent({"orchestrator": orch, "builder:s1": builder("s1"), "builder:s2": builder("s2")})
    monkeypatch.setattr("apps.llm.router.generate", fake)
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda run_id, text, user_message_id=None: oc.run_turn(
            run_id, text, user_message_id=user_message_id
        ),
    )
    run = Run.objects.create(
        workflow="slides", input={"topic": "x", "canvas_mode": "auto", "files": [], "refs": []}
    )

    runner.execute(run.id)  # turn 1: plan, then stop at the card
    run.refresh_from_db()
    assert run.status == Run.Status.DONE and orchestrate.approval(run.id)["status"] == "pending"
    assert run.messages.get().content == "طرح آماده است؛ بررسی کن."
    assert not (runner.workspace_root(run.id) / "slides/main/s1.html").exists()

    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    res = client.post(
        reverse("panel-run-resume", args=[run.pk]), {"decision": "approve"}, HTTP_HX_REQUEST="true"
    )
    assert res.status_code == 200  # turn 2 ran inside the view (start_chat is synchronous here)

    run.refresh_from_db()
    assert orchestrate.approval(run.id)["status"] == "approved"
    assert set(AgentThread.objects.filter(run=run).values_list("key", flat=True)) == {
        "orchestrator",
        "builder:s1",
        "builder:s2",
    }
    assert orch.seen[2][1]["content"].startswith(
        "USER MESSAGE: x"
    )  # the SAME conversation: turn 1 is still there
    assert orch.seen[2][-1]["content"].startswith("سناریو و طرح را")
    assert [m.role for m in run.messages.all()] == ["assistant", "user", "assistant"]
    built = RunEvent.objects.filter(run=run, type="tool_result", payload__tool="build_slides").get()
    assert "BUILT WITHOUT ANY IMAGE FROM YOU: s1, s2" in built.payload["text"]
    assert run.output["slides"] == ["renders/main/s1.png", "renders/main/s2.png"]
```

**`tests/test_approval_state.py`** (لایه‌ی پنل)

```python
import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from tests.agent_fakes import make_deck

from apps.panel import flow
from apps.workflows import orchestrate, runner, threads
from apps.workflows.models import Run, RunMessage

pytestmark = pytest.mark.django_db


@pytest.fixture
def c(client, tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    client.started = []
    monkeypatch.setattr(
        runner, "start_chat", lambda run_id, text, user_message_id=None: client.started.append(text)
    )
    return client


HX = {"HTTP_HX_REQUEST": "true"}


def test_a_pending_plan_shows_the_card_and_keeps_the_composer_open(c):
    run = make_deck(2, approval="pending")
    html = c.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert "data-approval-card" in html and 'id="composer"' in html
    assert (
        flow.composer_state(
            Run.objects.create(workflow="slides", status=Run.Status.DONE), orphan=False
        )
        == "idle"
    )


def test_approving_with_edits_saves_the_plan_rewrites_the_design_and_tells_the_orchestrator(c):
    run = make_deck(2, approval="pending")
    res = c.post(
        reverse("panel-run-resume", args=[run.pk]),
        {"decision": "approve", "del-s2": "1", "pal-bg": "#112233"},
        **HX,
    )
    assert res.status_code == 200
    run.refresh_from_db()
    assert run.output["approval"]["status"] == "approved"
    assert [s["id"] for s in run.output["scenario"]["scenes"]] == ["s1"]
    assert "#112233" in (runner.workspace_root(run.id) / "slide-kit/design.css").read_text(
        encoding="utf-8"
    )
    msg = RunMessage.objects.get(run=run, role="user")
    assert "اسلاید s2 حذف شد" in msg.content and c.started == [msg.content]


def test_rejecting_keeps_the_plan_and_sends_only_the_feedback(c):
    run = make_deck(2, approval="pending")
    c.post(
        reverse("panel-run-resume", args=[run.pk]),
        {"decision": "reject", "feedback": "کوتاه‌تر"},
        **HX,
    )
    run.refresh_from_db()
    assert run.output["approval"] == {"status": "rejected", "feedback": "کوتاه‌تر"}
    assert len(run.output["scenario"]["scenes"]) == 2 and "عیناً" in c.started[0]


def test_answering_without_a_pending_card_or_with_a_broken_plan_is_refused(c):
    done = make_deck(1, approval="approved")
    assert (
        c.post(
            reverse("panel-run-resume", args=[done.pk]), {"decision": "approve"}, **HX
        ).status_code
        == 409
    )
    run = make_deck(1, approval="pending")
    assert (
        c.post(
            reverse("panel-run-resume", args=[run.pk]),
            {"decision": "approve", "scenario": "{oops"},
            **HX,
        ).status_code
        == 409
    )
    assert orchestrate.approval(run.id)["status"] == "pending" and c.started == []


@pytest.mark.parametrize("status", [Run.Status.FAILED, Run.Status.CANCELLED])
def test_continue_reopens_a_failed_or_cancelled_project_as_a_chat_turn(c, status):
    run = make_deck(1)
    Run.objects.filter(pk=run.pk).update(status=status, error="شبکه قطع شد")
    url = reverse("panel-run-continue", args=[run.pk])
    assert c.post(url, **HX).status_code == 409  # no conversation to continue yet
    threads.save(run.id, orchestrate.THREAD, [{"role": "user", "content": "x"}])
    assert c.post(url, **HX).status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.DONE and c.started == ["ادامه بده"]


def test_cancel_works_during_a_chat_turn_but_not_on_an_idle_project(c):
    run = make_deck(1)
    url = reverse("panel-run-cancel", args=[run.pk])
    c.post(url)
    assert Run.objects.get(pk=run.pk).status == Run.Status.DONE
    Run.objects.filter(pk=run.pk).update(busy=True)
    c.post(url)
    assert Run.objects.get(pk=run.pk).status == Run.Status.CANCELLED
```

### ۱۱.۳ تست‌های قدیمی

| فایل | کار |
| --- | --- |
| `test_e2e_slides.py`، `test_e2e_studio.py`، `test_plan_inputs.py`، `test_qa_loop.py`، `test_run_chat_ask_user.py` | **حذف** (رفتارشان حذف شد؛ جایگزین: `test_orchestrate.py` و `test_approval_state.py`) |
| `test_orchestrator_chat.py` | تست‌های `delegate_edit` و `find_image` در چت را حذف کن؛ تست‌های کارت‌ها، `list_slides`، `slide_card`، اعتبارسنجی شناسه، `view_slide`/`look_slide` و `test_failed_turn_still_answers_and_clears_busy` بمانند (برای تست خطا مدل را با `monkeypatch` روی `orchestrate.turn` بشکن) |
| `test_orchestrator_boundary.py` | **بازنویسی** (پایین) |
| `test_chat_turn_guards.py` | `test_a_chat_turn_that_runs_out_of_steps...`: با `monkeypatch.setattr(orchestrate, "MAX_STEPS", 3)` و انتظار ۴ تماس (۳ قدم و یک `finalize`)؛ در تست پرامپت `ORCHESTRATOR_CHAT` ← `ORCHESTRATOR` و `"NOT memory"` ← `"NOT MEMORY"` |
| `test_chat_inputs.py`، `test_studio.py`، `test_workspace_page.py` | هرجا به `ORCHESTRATOR_CHAT`، `ask_user`، interrupt سناریو یا `WAITING` برای تایید اشاره دارد به وضعیت `approval` بازنویسی شود |
| `test_playbook_skills.py` | تست «inline برای نقش بدون ابزار» با `skill_author` و تست «index» با `builder`؛ تست‌های `scenario`/`editor` حذف |
| `test_settings_pages.py` | شمارش `REQUIRED` با `image_agent` |
| `test_solo_mode.py` | بخش پایین |

**`tests/test_orchestrator_boundary.py` (جایگزین کامل):**

```python
from apps.workflows import builders, orchestrate, prompts

CODE = {"read_slide", "fs_list", "fs_read", "fs_write", "fs_edit", "render_slide", "delegate_edit"}
IMAGE_SEARCH = {
    "find_image",
    "image_search",
    "search_images",
    "asset_download",
    "web_search",
    "read_page",
}


def test_orchestrator_has_eyes_and_hands_but_no_code_and_no_image_search():
    names = {t.name for t in orchestrate.tools()}
    assert {
        "list_slides",
        "slide_card",
        "view_slide",
        "look_slide",
        "contact_sheet",
        "list_assets",
        "set_plan",
        "request_approval",
        "build_slides",
        "instruct_builder",
        "ask_builder",
        "ask_image_agent",
        "blind_qa",
    } <= names
    assert not names & (CODE | IMAGE_SEARCH | {"ask_user"})


def test_builders_cannot_search_for_images():
    assert not {t.name for t in builders.base_tools()} & IMAGE_SEARCH


def test_prompts_make_the_orchestrator_hand_images_over_explicitly():
    p = prompts.ORCHESTRATOR
    for needle in (
        "WHAT BUILDERS KNOW ABOUT IMAGES",
        "NO image search",
        "NEEDS IMAGE",
        "never read or write code",
        "Approval is a click",
    ):
        assert needle in p
    assert "read_slide" not in p
    assert "NEEDS IMAGE" in prompts.BUILDER_THREAD and "NO image search" in prompts.BUILDER_THREAD
```

**`tests/test_solo_mode.py`:**
- خط `assert run.output["request"].startswith("USER MESSAGE: x")` را حذف کن.
- تست `test_a_later_message_goes_to_the_same_agent_with_history_and_plan` را این‌طور بازنویس:

```python
sent = script.calls[0]["messages"]
assert sent[0]["role"] == "system" and sent[-1]["role"] == "user"
assert sent[1]["content"].startswith("USER MESSAGE: x")  # the first task is still in the thread
assert any(m["role"] == "tool" for m in sent)  # and so are the tool results of the first build
assert (
    sent[-1]["content"].startswith("عنوان را عوض کن") and "CURRENT PLAN" not in sent[-1]["content"]
)
```

## بخش ۱۲ — ترتیب اجرا، معیار پذیرش، دام‌ها

### ترتیب اجرا

1. بخش‌های ۱ تا ۴ (`guards.py`، پرامپت‌ها، `image_agent.py`، `builders.py`)، سپس `tests/test_builders.py` و `tests/test_image_agent.py`.
2. بخش ۵ (`orchestrate.py` و افزودنی پرامپت) و بخش ۶ (`orchestrator_chat.py`)، سپس بخش ۷ (`solo.py`، گراف، حذف ثابت‌های `prompts`).
3. بخش ۸ (seed، نقش‌ها، برچسب‌ها، setup) و بخش ۹ (`flow.py`، `_strip.html`، `views.py`).
4. `tests/test_orchestrate.py`، `tests/test_approval_state.py` و بازنویسی تست‌های قدیمی (۱۱.۳).
5. اسناد و تبدیل اتصال‌های اسکیل (بخش ۱۰). بعد:

```bash
uv run pytest tests/test_builders.py tests/test_image_agent.py tests/test_orchestrate.py tests/test_approval_state.py tests/test_solo_mode.py -q
make lint && make test && uv run python manage.py seed_models && uv run python manage.py doctor
git add -A && git commit -m "phase-29: one persistent Orchestrator, persistent builders, image agent, approval as state"
```

### معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت، رفتار مشکل قبلی:** پروژه‌ی چند نفره بساز. در کارت تایید فقط یک متن را عوض کن و تایید بزن. Orchestrator نباید پالت یا تعداد اسلایدها را عوض کند و باید فقط همان متن را اعمال شده ببیند. همین را با «رد + بازخورد کوتاه» هم امتحان کن: هرچه نگفتی باید عیناً بماند.
- [ ] **روی ماشین خودت، تصویر:** در روند کار `ask_image_agent` و بعد `build_slides` با `assets` پر دیده شود. اگر `assets` را خالی بدهد، خروجی `BUILT WITHOUT ANY IMAGE FROM YOU` را نشان بدهد. اگر سازنده `NEEDS IMAGE` نوشت، Orchestrator باید عکس بگیرد و با `instruct_builder` بدهد.
- [ ] **روی ماشین خودت، گفتگو با سازنده:** بعد از ساخت بنویس «عنوان اسلاید ۲ بزرگه». باید `slide_card`، `view_slide` و بعد `ask_builder` یا `instruct_builder` ببینی، بدون `read_slide`. سازنده در پاسخ باید از کار قبلی خودش حرف بزند.
- [ ] **روی ماشین خودت، خطا:** وسط ساخت شبکه را قطع کن. پروژه نباید `failed` شود. اسلایدهای خراب `NOT BUILT` باشند، پیام فارسی بیاید و «ادامه» بقیه را بسازد. همین را با «لغو» و بعد «ادامه» امتحان کن.
- [ ] **روی ماشین خودت، مقایسه‌ی منصفانه:** همان موضوع و پیوست‌ها را در حالت تک‌نفره و چند نفره بساز. هزینه (با `price_cached_per_m` فاز ۲۸)، `cached_tokens`، زمان و کیفیت را در `STATUS.md` ثبت کن. سهم Orchestrator را از جدول «هر ایجنت» جدا بخوان.
- [ ] **روی ماشین خودت، DeepSeek:** در آزمایشگاه به پروفایل `orchestrator` با DeepSeek یک عکس بده. اگر نمی‌بیند، Orchestrator باید فقط با `look_slide` و یادداشت vision کار کند و `view_slide` را به او نده. (در اجرای تک‌نفره‌ات هیچ `view_*` ندیدم.)
- [ ] `CLAUDE.md`، `STATUS.md`، `docs/README.md` و `architecture-agents.md` طبق بخش ۱۰ به‌روزند.

### دام‌ها

- Orchestrator حالا هزینه‌ی غالب است و کانتکستش از اول تا آخر پروژه رشد می‌کند. گزارش سازنده‌ها عمداً کوتاه است (حداکثر ۵۰۰ نویسه برای هر اسلاید)؛ آن را بلند نکن و HTML هرگز وارد کانتکست Orchestrator نمی‌شود.
- پنج سازنده‌ی موازی همه به یک Chromium می‌رسند و رندرها پشت‌سرهم می‌شوند. این عمدی است و زمان ساخت را زیاد نمی‌کند، چون بیشتر زمان مدل است.
- `ask_builder` با ابزارهای نوشتن غیرفعال همان ToolSpecها را دارد تا کش پیشوندی سازنده نشکند. لیست ابزار سازنده را بین نوبت‌ها عوض نکن.
- اسلاید ساخته‌شده از `use_template` رشته‌ی سازنده ندارد. `instruct_builder` برای آن به سازنده می‌گوید فایل را اول بخواند، و `ask_builder` خطای روشن می‌دهد.
- بعد از ری‌استارت، `orchestrate` دوباره از ابتدای نودش اجرا می‌شود ولی چون رشته هست، پیام «RESUMED» می‌گیرد و کار انجام‌شده تکرار نمی‌شود.
- لغو، تماس مدل در حال اجرا و ابزار در حال اجرا را نمی‌کُشد و فقط جلوی تماس بعدی را می‌گیرد.

### ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا schema تودرتوی `build_slides` (`BuildItem`) و `set_plan` را Gemini از طریق gateway می‌پذیرد؟ اگر `bad_request` داد، فقط `pattern` را از `SceneId` بردار.
2. آیا `max_tokens=16000` برای Orchestrator پذیرفته می‌شود؟ اگر نه، فقط `MAX_TOKENS` را در `orchestrate.py` کم کن.
3. آیا مدل Orchestrator واقعاً در هر `build_slides` به هر اسلاید `assets` می‌دهد؟ اگر هشدار «BUILT WITHOUT ANY IMAGE» زیاد دیدی، متن همان بخش پرامپت را قوی‌تر کن، نه کد را.
4. آیا سازنده‌ها `NEEDS IMAGE:` را وقتی لازم است می‌نویسند؟ اگر هیچ‌وقت ننوشتند، قاعده‌ی `BUILDER_THREAD` را دقیق‌تر کن.
