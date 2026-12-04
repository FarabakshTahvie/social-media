# فاز ۷ — پژوهش، سناریو و تایید انسانی

**هدف:** از یک موضوع به یک `ScenarioPackage` معتبر برسیم و قبل از هر کار پرهزینه (تصویر و ساخت اسلاید) **شما تایید یا ویرایش کنید**.
**پیش‌نیاز:** فازهای ۴ تا ۶.

## قراردادهای بین ایجنت‌ها
همه‌ی ارتباط‌ها JSON کوچک و تایپ‌شده با pydantic هستند. تصویر فقط به‌شکل `asset_id`.

| قرارداد | تولید می‌کند | مصرف می‌کند |
| --- | --- | --- |
| `ResearchBrief` | ایجنت پژوهش (+ ساختاردهی) | Orchestrator |
| `ScenarioPackage` (کانواس، صحنه‌ها، `asset_needs`) | Orchestrator | تایید انسانی، Assets agent، Builderها |
| نگاشت `scene_id → [asset_id]` | زیرگراف `image_finder` (فاز ۵) | گراف (به صحنه‌ها وصل می‌کند) |

**`DesignSpec` (جدید):** `ScenarioPackage.design` یک قرارداد طراحی برای کل دک است (پالت `#rrggbb`، فونت‌ها، مقیاس تایپ، فاصله‌ها، چیدمان هر نقش صحنه از بین `hero-top/text-center/split/full-bleed/quote/cta`، `logo_asset_ids`، یادداشت هنری). چون هر اسلاید را یک Builder جدا می‌سازد، این تنها چیزی است که دک را یکدست نگه می‌دارد؛ همراه سناریو **تایید می‌شود** و بعد از تایید به `slide-kit/design.css` تبدیل می‌شود.

`ScenarioPackage` تضمین می‌کند: شناسه‌ی صحنه یکتا و با الگوی `^[a-z0-9_-]{1,24}$`، ۱ تا ۱۲ صحنه، هر `asset_need` به صحنه‌ی موجود اشاره کند؛ و `check_assets()` ارجاع به asset ناموجود را گزارش می‌دهد.

## ایجنت‌ها و پروفایل‌ها
- **Research agent** (`search_agent`): ابزارهای `web_search`، `read_page` و خواندن فایل. حداکثر ۶ تماس ابزار؛ خروجی: یادداشت متنی. سپس `generate_model` آن را به `ResearchBrief` تبدیل می‌کند.
- **Orchestrator** (`orchestrator`): `generate_model` با `ScenarioPackage`؛ در بازنویسی، فیدبک شما به prompt اضافه می‌شود.
- **نود `approval`**: `interrupt({"kind": "approve_scenario", "scenario": …})`.
  - رد ← `goto="scenario"` با فیدبک؛
  - تایید ← ادامه؛
  - تایید با **سناریوی ویرایش‌شده** ← دوباره با pydantic validate می‌شود؛ اگر نامعتبر بود به Orchestrator برمی‌گردد با پیام خطا (نمی‌گذاریم ورودی دستی خراب وارد ساخت شود).
- هیچ دانلود تصویر یا ساخت اسلایدی قبل از تایید رخ نمی‌دهد (تست e2e این را چک می‌کند). بعد از تایید، نود `prep_assets` فقط `asset_needs` را به ورودی `image_finder` تبدیل می‌کند (بدون LLM).

## وظایف
1. `contracts.py` و `prompts.py`.
2. نودهای `research`، `scenario`، `approval` در `graphs/slides.py` (فاز ۸ بقیه‌ی گراف را کامل می‌کند).
3. پنل: کارت تایید از قبل در `_events.html` هست؛ بررسی کن JSON سناریو ویرایش و ارسال شود.
4. تست قراردادها.

## کد مرجع
**`apps/workflows/contracts.py`**

```python
"""Typed contracts between agents. Small JSON only: images travel as asset_ids."""

import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Fact(BaseModel):
    text: str
    source_url: str = ""


class ResearchBrief(BaseModel):
    topic: str
    key_points: list[str] = Field(min_length=1)
    facts: list[Fact] = []
    sources: list[str] = []
    open_questions: list[str] = []


class Canvas(BaseModel):
    width: int = Field(1080, ge=320, le=4000)
    height: int = Field(1350, ge=320, le=4000)  # 4:5 carousel by default


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
LAYOUTS = ("hero-top", "text-center", "split", "full-bleed", "quote", "cta")
DEFAULT_LAYOUTS = {
    "hook": "hero-top",
    "body": "text-center",
    "data": "split",
    "quote": "quote",
    "cta": "cta",
}


class DesignSpec(BaseModel):
    """ONE visual contract for the whole deck. Every builder gets the same one, so slides built
    in parallel still look like one deck. Approved by the user together with the scenario."""

    name: str = "default"
    palette: dict[str, str] = Field(
        default_factory=lambda: {
            "bg": "#0f172a",
            "fg": "#f8fafc",
            "muted": "#94a3b8",
            "accent": "#38bdf8",
            "accent_2": "#a78bfa",
        }
    )
    font_heading: str = "Vazirmatn"
    font_body: str = "Vazirmatn"
    font_h1: int = Field(84, ge=40, le=160)
    font_h2: int = Field(56, ge=28, le=120)
    font_body_size: int = Field(40, ge=24, le=72)
    safe: int = Field(72, ge=24, le=160)
    gap: int = Field(32, ge=8, le=96)
    radius: int = Field(28, ge=0, le=80)
    layouts: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_LAYOUTS))  # role -> layout
    logo_asset_ids: list[str] = []  # logos that must appear (registry ids); builders place them
    notes: str = ""  # free-text art direction ("calm, lots of whitespace, photo on top")

    @model_validator(mode="after")
    def _valid(self):
        for k, v in self.palette.items():
            if not HEX.match(v):
                raise ValueError(f"palette.{k} must be #rrggbb, got {v!r}")
        for role, layout in self.layouts.items():
            if layout not in LAYOUTS:
                raise ValueError(f"layout {layout!r} for {role!r} is unknown; use one of {LAYOUTS}")
        return self

    def layout_for(self, role: str) -> str:
        return self.layouts.get(role) or DEFAULT_LAYOUTS.get(role, "text-center")


class AssetNeed(BaseModel):
    scene_id: str
    query: str = Field(description="Concrete visual subject for Firecrawl image search")
    purpose: Literal["hero", "background", "inline"] = "hero"


class SceneSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{1,24}$")
    role: Literal["hook", "body", "data", "quote", "cta"] = "body"
    title: str = ""
    text: str
    asset_ids: list[str] = []  # filled after the assets agent ran
    layout_hint: str = ""


class ScenarioPackage(BaseModel):
    title: str
    language: str = "fa"
    canvas: Canvas = Canvas()
    design: DesignSpec = Field(default_factory=DesignSpec)
    scenes: list[SceneSpec] = Field(min_length=1, max_length=12)
    asset_needs: list[AssetNeed] = []

    @model_validator(mode="after")
    def _consistent(self):
        ids = [s.id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        for need in self.asset_needs:
            if need.scene_id not in ids:
                raise ValueError(f"asset_need references unknown scene {need.scene_id!r}")
        return self

    def check_assets(self, known_asset_ids: set[str]) -> list[str]:
        """Scenes may only reference asset_ids that exist in the registry."""
        return [
            f"{s.id}: unknown asset {a}"
            for s in self.scenes
            for a in s.asset_ids
            if a not in known_asset_ids
        ]
```

**`apps/workflows/prompts.py`**

```python
"""System prompts of the agents. Keep them short, concrete, and tool-oriented."""

RESEARCH = """You are the Research agent. Goal: collect verifiable facts about the user's topic.
Use web_search to find sources and read_page (with a clear goal) to read the best ones.
Never invent facts or URLs. Stop after at most 6 tool calls and reply with plain notes:
key points, facts with their source URLs, and open questions."""

BRIEF = """Turn the research notes into a ResearchBrief. Keep only facts that have a source URL
or are marked as common knowledge. Write in the topic's language."""

SCENARIO = """You are the Orchestrator. Write a ScenarioPackage for a carousel from the ResearchBrief.
Rules: language 'fa' unless asked otherwise; 5-10 scenes; scene 1 is a hook, the last is a call to
action; each scene has short text (max ~35 words); list asset_needs only for scenes that need a
photo, with a concrete visual query. Never reference asset_ids yet.
Also fill `design`: ONE visual contract for the whole deck (palette as #rrggbb, fonts, type scale,
spacing, which layout each scene role uses, art-direction notes). Every slide is built in parallel by a
separate builder, so the design is the only thing that keeps the deck consistent: make it specific."""


def builder_prompt() -> str:
    from django.conf import settings

    mode = settings.RENDER_NETWORK
    if mode == "offline":
        net = "No network: use only local files (slide-kit/base.css, assets/)."
    else:
        hosts = (
            ", ".join(settings.RENDER_ALLOWED_HOSTS)
            if mode == "allowlist"
            else "any public https host"
        )
        net = (
            f"You MAY load CSS, JS libraries and web fonts from these https CDNs: {hosts}. Pin an exact "
            "version (cdn.jsdelivr.net/npm/pkg@1.2.3/...), never latest. Scripts run while rendering: "
            "keep them deterministic (no random/time) and turn animations off so drawing finishes at once."
        )
    return f"""You are the Slide builder. Build ONE slide as a single HTML file.
Read slide-kit/base.css and slide-kit/design.json first (fs_read). Link BOTH, in this order:
<link rel="stylesheet" href="../../slide-kit/base.css"><link rel="stylesheet" href="../../slide-kit/design.css">.
The DESIGN in your task is shared with every other slide: use only its colors via CSS variables
(var(--bg), var(--accent)…), its fonts, its type scale, and the layout class named in the scene
(<div class="slide layout-…">). Do not invent new colors/fonts. If design.logo_asset_ids is set, place
those logos (class "logo"). Your slide must look like a sibling of the others, not a new design.
Set <html lang="fa" dir="rtl">. {net}
PHOTOS ARE ALWAYS LOCAL: only ../../assets/img_xxxx.jpg from the ASSETS list. Never hot-link an image
from any URL (the renderer blocks it). Use the asset metadata (aspect, luminance, lum_top/lum_bottom)
to choose object-fit and text contrast.
Workflow: fs_write the file -> render_slide -> fix every CHECK FAILED/LINT line with fs_edit
(never rewrite the whole file for a small fix) -> render_slide again. Use look() only when a visual
judgement is really needed. Finish when all automatic checks pass, and reply with one line: the slide path."""


ORCHESTRATOR_CHAT = """You are the Orchestrator and the ONLY agent the user talks to about the finished deck.
You never edit files yourself. You look, decide, and give precise instructions to a slide editor.
Before answering about or changing a slide you MUST look at it: slide_card (text facts: copy, assets,
layout, revisions, render problems), read_slide (the HTML) and view_slide / look_slide (the picture).
list_slides shows every slide with its status; contact_sheet shows the whole deck at once.
When the user asks for a change: (1) identify the exact slide from their words, asking if it is ambiguous;
(2) call delegate_edit(scene, instruction) with a PRECISE instruction: which element, what to change, to
what value, and what must stay untouched (the shared design); (3) view the result and confirm or
refine (at most 2 rounds); (4) tell the user what changed in one or two sentences.
For a new photo use find_image(scene, query) first, then delegate_edit to place the returned asset_id.
Skills: before building a slide that resembles saved work, call list_skills; if one fits, read_skill and
build with use_template instead of starting from scratch (then verify by looking).
When the user wants to SAVE slides as a reusable style/template, INTERVIEW THEM FIRST (do not call
create_skill before they answer): say what you see in the slides and ask (a) what exactly they liked,
(b) what must stay identical, (c) what changes each time, (d) required elements such as a logo, footer
or brand colors, and whether they will upload logos or you should look for them, (e) strict copy or
flexible inspiration. Put their answers into the interview. If they later ask for a change to a skill
(for example one more partner logo), use propose_skill_upgrade: it makes a DRAFT they approve in the panel.
Reply in the user's language."""

EDITOR = """You are the Slide editor. You change ONE EXISTING slide exactly as instructed.
fs_read it first. Make the smallest change that satisfies the instruction with fs_edit (never rewrite the
whole file). Keep the shared design (CSS variables, fonts, layout class) and everything not mentioned.
Photos are only ../../assets/img_xxxx.jpg ids that exist. Then render_slide, fix every CHECK FAILED/LINT
line, render again. Finish with one line saying what you changed and whether the checks pass."""
```

**`apps/workflows/graphs/slides.py`** (بخشی از فایل)

```python
class State(TypedDict, total=False):
    topic: str
    canvas: dict
    brief: dict
    scenario: dict
    feedback: str
    needs: list[dict]  # [{key, query, purpose}] -> input of the image_finder subgraph
    assets: Annotated[dict, image_finder.merge_asset_maps]  # scene_id -> [asset_id]
    find_reports: Annotated[list[dict], operator.add]  # one report per image need
    reports: Annotated[list[dict], operator.add]  # one report per builder
    result: dict


def node(fn):
    """Parallel nodes run in worker threads: give each its own DB connection lifecycle."""

    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


@node
def research(state: State, config):
    ctx = _ctx(config, "research", "research")
    res = run_agent(
        ctx=ctx,
        profile="search_agent",
        system=prompts.RESEARCH,
        task=f"Topic: {state['topic']}",
        tools=[*WEB_TOOLS, *FS_TOOLS[:2]],
        max_steps=12,
    )
    brief = generate_model(
        "search_agent",
        [
            {"role": "system", "content": prompts.BRIEF},
            {"role": "user", "content": f"Topic: {state['topic']}\n\nNOTES:\n{res.text}"},
        ],
        ResearchBrief,
        run_id=ctx.run_id,
        agent="research",
    )
    return {"brief": brief.model_dump()}


@node
def scenario(state: State, config):
    rid = _run_id(config)
    note = (
        f"\n\nREVISION REQUEST FROM THE USER: {state['feedback']}" if state.get("feedback") else ""
    )
    pkg = generate_model(
        "orchestrator",
        [
            {"role": "system", "content": prompts.SCENARIO},
            {
                "role": "user",
                "content": f"Canvas: {state['canvas']}\nBRIEF:\n{json.dumps(state['brief'], ensure_ascii=False)}{note}",
            },
        ],
        ScenarioPackage,
        run_id=rid,
        agent="orchestrator",
    )
    return {"scenario": pkg.model_dump(), "feedback": ""}


def approval(state: State):
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if not decision.get("approved"):
        return Command(
            goto="scenario", update={"feedback": decision.get("feedback", "Please rewrite.")}
        )
    if "scenario" in decision:  # the user edited it in the panel: re-validate before trusting it
        try:
            return Command(
                goto="prep_assets",
                update={
                    "scenario": ScenarioPackage.model_validate(decision["scenario"]).model_dump()
                },
            )
        except ValueError as exc:
            return Command(
                goto="scenario", update={"feedback": f"Your edit was invalid: {str(exc)[:300]}"}
            )
    return Command(goto="prep_assets")
```

### تست
**`tests/test_contracts.py`**

```python
import pytest
from pydantic import ValidationError

from apps.workflows.contracts import AssetNeed, ScenarioPackage, SceneSpec


def test_scenario_contract_rules():
    ok = ScenarioPackage(
        title="t",
        scenes=[SceneSpec(id="s1", text="x", asset_ids=["img_1"]), SceneSpec(id="s2", text="y")],
        asset_needs=[AssetNeed(scene_id="s2", query="tower")],
    )
    assert ok.check_assets({"img_1"}) == [] and ok.check_assets(set()) == [
        "s1: unknown asset img_1"
    ]
    with pytest.raises(ValidationError):
        ScenarioPackage(
            title="t", scenes=[SceneSpec(id="a", text="x"), SceneSpec(id="a", text="y")]
        )
    with pytest.raises(ValidationError):
        ScenarioPackage(
            title="t",
            scenes=[SceneSpec(id="a", text="x")],
            asset_needs=[AssetNeed(scene_id="zzz", query="q")],
        )
    with pytest.raises(ValidationError):
        SceneSpec(id="Bad ID", text="x")


def test_design_spec_is_validated_and_shared():
    from apps.workflows.contracts import DesignSpec

    d = DesignSpec()
    assert d.layout_for("hook") == "hero-top" and d.layout_for("unknown-role") == "text-center"
    with pytest.raises(ValidationError, match="#rrggbb"):
        DesignSpec(palette={"bg": "blue"})
    with pytest.raises(ValidationError, match="unknown"):
        DesignSpec(layouts={"hook": "parallax"})
    with pytest.raises(ValidationError):
        DesignSpec(font_h1=400)
    pkg = ScenarioPackage(
        title="t", scenes=[SceneSpec(id="a", text="x")], design={"name": "calm", "notes": "n"}
    )
    assert (
        pkg.design.name == "calm" and pkg.model_dump()["design"]["palette"]["accent"] == "#38bdf8"
    )
```

## معیار پذیرش
- [ ] `test_contracts.py` سبز.
- [ ] **روی ماشین خودت** (با مدل و کلید واقعی): یک موضوع بده؛ اجرا روی «منتظر تایید» بایستد و سناریو ۵ تا ۱۰ صحنه‌ی فارسی داشته باشد.
- [ ] رد با فیدبک «کوتاه‌تر» یک سناریوی جدید می‌سازد و دوباره می‌ایستد.
- [ ] ویرایش دستی که id تکراری دارد با پیام مشخص به Orchestrator برمی‌گردد.

## دام‌ها
- مدل‌های ارزان گاهی JSON را ناقص می‌دهند؛ `generate_model` دو بار ترمیم می‌کند. اگر باز هم شکست خورد، کیفیت prompt یا انتخاب مدل در پروفایل را عوض کن (نه منطق را).
- `interrupt()` نود را از اول دوباره اجرا می‌کند؛ نود `approval` عمداً هیچ کار جانبی ندارد.
