# فاز ۱۰ — Orchestrator مکالمه‌ای: می‌بیند، تصمیم می‌گیرد، ویرایش را می‌سپارد

**هدف:** کسی که با کاربر حرف می‌زند (Orchestrator) بعد از ساخت هم زنده بماند؛ وقتی می‌گویید «اسلاید ۳ عنوانش بزرگه» بداند منظور کدام اسلاید و چیست، با دیدنش تصمیم بگیرد، دستور دقیق بدهد، نتیجه را ببیند و تایید کند.
**پیش‌نیاز:** فاز ۸ (و ۹).

## طراحی
- **چشم‌ها:** `list_slides` (وضعیت زنده از فایل‌ها و آخرین رویداد رندر)، `slide_card` (متن: عنوان/متن، asset‌هایی که HTML **واقعاً** استفاده می‌کند، چیدمان، تعداد نسخه‌ها، تغییرات اخیر، مشکلات رندر)، `read_slide` (HTML)، `view_slide` (تصویر فقط یک نوبت)، `look_slide` (پاسخ متنی مدل vision)، `contact_sheet` (نمای کل). «کارت متنی» یعنی حتی بدون دیدن تصویر هم می‌داند چه چیزی کجاست.
- **دست‌ها:** `delegate_edit(scene, instruction)` یک **ویرایشگر** را روی اسلاید موجود اجرا می‌کند (همان ابزارهای Builder + lint + رندر، prompt ویرایشی «کوچک‌ترین تغییر»)؛ `find_image(scene, query)` همان `image_finder`. Orchestrator **هرگز فایل نمی‌نویسد**.
- **حلقه:** ببین ← دستور دقیق (کدام المان، چه تغییری، به چه مقدار، چه چیزی دست‌نخورده بماند) ← `delegate_edit` ← دوباره ببین ← حداکثر ۲ دور ← خلاصه‌ی کوتاه برای کاربر.
- **حافظه:** مکالمه فقط متن در `RunMessage` است (تصویر هرگز)؛ ابزارها و کار ویرایشگر به‌صورت رویداد در همان تایم‌لاین اجرا دیده می‌شوند. چون پیام تصویر همیشه آخرین پیام است و بعد جایگزین می‌شود، کش پرامپت خراب نمی‌شود.
- **اسلاید جدید** (مثلاً از اسکیل) که در سناریو نبوده هم شناخته می‌شود (هر `slides/main/*.html`).
- **پنل:** بخش «گفتگو با Orchestrator» در صفحه‌ی اجرا (بعد از `done`)؛ پیام کاربر فوراً ذخیره و نمایش داده می‌شود، نوبت در thread اجرا می‌شود (`Run.busy`)، پاسخ با polling می‌آید و تایم‌لاین هم زنده می‌شود. نوبتِ شکست‌خورده هم جواب (پیام خطا) می‌دهد و busy را پاک می‌کند.

## وظایف
1. مدل‌های `Run.busy` و `RunMessage` (در `models.py` فاز ۴ هست؛ migrate).
2. `prompts.ORCHESTRATOR_CHAT` و `prompts.EDITOR`.
3. `orchestrator_chat.py` (ابزارها + `run_turn`)، `runner.start_chat`.
4. نمایش چت در `run_detail.html` و endpointهای `chat` / `chat/poll`.
5. `assemble` در گراف اسلاید `scenario` را در خروجی بگذارد (Orchestrator بعد از ساخت به آن نیاز دارد).
6. تست‌ها.

## کد مرجع
**`apps/workflows/orchestrator_chat.py`**

```python
"""The Orchestrator after the build: it talks to the user, LOOKS at slides, and delegates edits.

It never writes files. Its eyes: text cards (always), the HTML, and pictures (one turn at a time).
Its hands: delegate_edit (an editor agent runs on the existing slide) and find_image (image_finder).
"""

import json
import re

from django.conf import settings
from pydantic import BaseModel, Field

from apps.workflows import image_finder, prompts, runner, skills
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, RunMessage, Skill
from apps.workflows.skill_author import SkillInterview
from apps.workflows.tools_media import LOOK_TOOL
from apps.workflows.tools_slides import SLIDE_TOOLS, contact_sheet, slide_status
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

DECK = "main"
SCENE_ID = Field(pattern=r"^[a-z0-9_-]{1,24}$", description="scene id such as s2")
IMG_REF = re.compile(r"img_[0-9a-f]{8}|img_\w+")


class SceneArgs(BaseModel):
    scene: str = SCENE_ID


class LookArgs(SceneArgs):
    question: str


class EditArgs(SceneArgs):
    instruction: str = Field(description="Precise: element, change, new value, what must stay")


class FindArgs(SceneArgs):
    query: str
    purpose: str = Field("hero", pattern="^(hero|background|inline)$")


class NoArgs(BaseModel):
    pass


def _paths(scene: str) -> tuple[str, str]:
    return f"slides/{DECK}/{scene}.html", f"renders/{DECK}/{scene}.png"


def _scenes(run: Run) -> dict[str, dict]:
    """Planned scenes + any other slide that exists in the workspace (e.g. one made from a skill)."""
    sc = (run.output or {}).get("scenario") or {}
    scenes = {s["id"]: s for s in sc.get("scenes", [])}
    folder = runner.workspace_root(run.id) / "slides" / DECK
    if folder.exists():
        for f in sorted(folder.glob("*.html")):
            scenes.setdefault(f.stem, {"id": f.stem, "role": "extra", "title": "", "text": ""})
    return scenes


def _require(run: Run, scene: str) -> dict:
    scenes = _scenes(run)
    if scene not in scenes:
        raise WorkspaceError(f"unknown scene {scene!r}. Scenes: {sorted(scenes)}")
    return scenes[scene]


def scene_state(ctx: Ctx, scene: str) -> tuple[str, list[str]]:
    """Live status from files + the latest render event (never stale like a stored report)."""
    html_rel, png_rel = _paths(scene)
    root = ctx.workspace.root
    ev = (
        RunEvent.objects.filter(run_id=ctx.run_id, type="render", payload__path=png_rel)
        .order_by("-id")
        .first()
    )
    last = None
    if ev:
        from apps.workflows.render import RenderReport

        last = RenderReport(
            png_rel,
            0,
            0,
            0,
            "",
            issues=ev.payload.get("issues", []),
            blocked_requests=ev.payload.get("blocked", []),
        )
    return slide_status(
        png=root / png_rel if (root / png_rel).exists() else None,
        html=root / html_rel,
        stopped="final",
        last_render=last,
    )


def list_slides(ctx: Ctx, a: NoArgs) -> ToolOutput:
    run = Run.objects.get(pk=ctx.run_id)
    lines = []
    for sid, sc in _scenes(run).items():
        status, problems = scene_state(ctx, sid)
        lines.append(
            f"{sid} [{sc['role']}] status={status} title={sc.get('title') or sc['text'][:40]!r}"
            + (f" problems={problems}" if problems else "")
        )
    return ToolOutput("\n".join(lines) or "no slides")


def slide_card(ctx: Ctx, a: SceneArgs) -> ToolOutput:
    """Everything about a slide as TEXT, so the Orchestrator knows what the user is talking about."""
    run = Run.objects.get(pk=ctx.run_id)
    sc = _require(run, a.scene)
    html_rel, png_rel = _paths(a.scene)
    path = ctx.workspace.root / html_rel
    html = path.read_text(encoding="utf-8") if path.exists() else ""
    ids = sorted(set(IMG_REF.findall(html)))  # what the HTML REALLY uses (not what the plan said)
    assets = [x.brief() for x in Asset.objects.filter(run_id=ctx.run_id, asset_id__in=ids)]
    status, problems = scene_state(ctx, a.scene)
    revs = FileRevision.objects.filter(run_id=ctx.run_id, path=html_rel).order_by("-id")
    card = {
        "scene": a.scene,
        "role": sc["role"],
        "title": sc.get("title", ""),
        "text": sc["text"],
        "planned_layout": sc.get("layout_hint", ""),
        "status": status,
        "problems": problems,
        "files": {
            "html": html_rel,
            "render": png_rel if (ctx.workspace.root / png_rel).exists() else None,
        },
        "html_lines": html.count("\n") + 1 if html else 0,
        "assets_used": assets,
        "revisions": revs.count(),
        "recent_changes": [{"by": r.agent, "diff": r.diff[:400]} for r in revs[:3]],
    }
    return ToolOutput(json.dumps(card, ensure_ascii=False, indent=1))


def read_slide(ctx: Ctx, a: SceneArgs) -> ToolOutput:
    _require(Run.objects.get(pk=ctx.run_id), a.scene)
    return ToolOutput(ctx.workspace.read(_paths(a.scene)[0]))


def view_slide(ctx: Ctx, a: SceneArgs) -> ToolOutput:
    _require(Run.objects.get(pk=ctx.run_id), a.scene)
    png = ctx.workspace.root / _paths(a.scene)[1]
    if not png.exists():
        return ToolOutput(f"ERROR: {a.scene} has no render yet")
    return ToolOutput(f"picture of {a.scene} (shown for this turn only)", [png])


def look_slide(ctx: Ctx, a: LookArgs) -> ToolOutput:
    from apps.workflows.tools_media import LookArgs as MediaLook
    from apps.workflows.tools_media import look

    _require(Run.objects.get(pk=ctx.run_id), a.scene)
    return look(ctx, MediaLook(target=_paths(a.scene)[1], question=a.question))


def deck_sheet(ctx: Ctx, a: NoArgs) -> ToolOutput:
    from apps.workflows.tools_slides import SheetArgs

    return contact_sheet(ctx, SheetArgs(deck=DECK))


def find_image(ctx: Ctx, a: FindArgs) -> ToolOutput:
    run = Run.objects.get(pk=ctx.run_id)
    _require(run, a.scene)
    canvas = ((run.output or {}).get("scenario") or {}).get("canvas")
    rep = image_finder.find_one(
        image_finder.Need(key=a.scene, query=a.query, purpose=a.purpose),
        run_id=ctx.run_id,
        root=ctx.workspace.root,
        canvas=canvas,
    )
    brief = (
        Asset.objects.filter(run_id=ctx.run_id, asset_id=rep["asset_id"]).first()
        if rep["asset_id"]
        else None
    )
    return ToolOutput(
        json.dumps({"report": rep, "asset": brief.brief() if brief else None}, ensure_ascii=False)
    )


def delegate_edit(ctx: Ctx, a: EditArgs) -> ToolOutput:
    """Run an editor agent on the EXISTING slide. The Orchestrator then verifies by looking."""
    run = Run.objects.get(pk=ctx.run_id)
    sc = _require(run, a.scene)
    html_rel, png_rel = _paths(a.scene)
    editor = Ctx(
        ctx.run_id,
        f"editor:{a.scene}",
        Workspace(
            runner.workspace_root(ctx.run_id), SCOPES["builder"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"renderer": ctx.extra["renderer"], "generate": ctx.extra.get("generate")},
    )
    design = (((run.output or {}).get("scenario")) or {}).get("design", {})
    res = run_agent(
        ctx=editor,
        profile="builder",
        system=prompts.EDITOR,
        task=(
            f"Edit {html_rel}\nSCENE: {json.dumps(sc, ensure_ascii=False)}\n"
            f"DESIGN: {json.dumps(design, ensure_ascii=False)}\nINSTRUCTION: {a.instruction}"
        ),
        tools=[*SLIDE_TOOLS, LOOK_TOOL],
        max_steps=12,
    )
    root = editor.workspace.root
    status, problems = slide_status(
        png=root / png_rel if (root / png_rel).exists() else None,
        html=root / html_rel,
        stopped=res.stopped,
        last_render=editor.extra.get("renders", {}).get(html_rel),
    )
    return ToolOutput(
        json.dumps(
            {
                "scene": a.scene,
                "status": status,
                "problems": problems,
                "editor_said": res.text[:400],
                "steps": res.steps,
            },
            ensure_ascii=False,
        )
    )


class SkillArgs(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    version: str = Field(
        "latest", description="'latest' (newest approved) or a number to pin, e.g. 2"
    )


class UseTemplateArgs(SkillArgs):
    scene: str = SCENE_ID
    template: str
    data: dict = Field(
        default_factory=dict, description="Slot values; anything omitted uses the skill's defaults"
    )
    preview: bool = Field(
        False, description="Allow a DRAFT (unapproved) version, only to show the user"
    )


class CreateSkillArgs(BaseModel):
    scenes: list[str] = Field(min_length=1, description="Scene ids of the slides the user liked")
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    name: str
    description: str = Field(description="WHEN to use this skill (what future requests it fits)")
    interview: SkillInterview


class UpgradeOp(BaseModel):
    op: str = Field(
        pattern="^(add_logo_from_asset|append_data|set_data|remove_asset|edit_template)$"
    )
    key: str = ""
    name: str = ""
    asset_id: str = ""
    template: str = ""
    path: str = "logos"
    value: object = None
    old: str = ""
    new: str = ""


class UpgradeArgs(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    note: str = Field(description="One line for the changelog, e.g. 'added Gamma as a partner'")
    ops: list[UpgradeOp] = Field(min_length=1)


def list_skills(ctx: Ctx, a: NoArgs) -> ToolOutput:
    rows = []
    for sk in Skill.objects.all():
        v = sk.current()
        drafts = list(sk.versions.filter(status="draft").values_list("number", flat=True))
        rows.append(
            {
                "slug": sk.slug,
                "name": sk.name,
                "use_when": sk.description,
                "current_version": v.number if v else None,
                "pending_drafts": drafts,
                "templates": [
                    {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "slots": [x["key"] for x in t.get("slots", [])],
                    }
                    for t in (v.manifest["templates"] if v else [])
                ],
                "assets": sorted(v.manifest["assets"]) if v else [],
            }
        )
    return ToolOutput(json.dumps(rows, ensure_ascii=False, indent=1) if rows else "no skills yet")


def read_skill(ctx: Ctx, a: SkillArgs) -> ToolOutput:
    try:
        v = skills.resolve(a.slug, a.version)
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    d = skills.version_dir(a.slug, v.number)
    data = {
        t["name"]: json.loads((d / "data" / f"{t['name']}.json").read_text(encoding="utf-8"))
        for t in v.manifest["templates"]
    }
    return ToolOutput(
        f"{a.slug}@{v.number}\n\n{(d / 'SKILL.md').read_text(encoding='utf-8')}\nDEFAULT DATA:\n"
        + json.dumps(data, ensure_ascii=False, indent=1)
    )


def use_template(ctx: Ctx, a: UseTemplateArgs) -> ToolOutput:
    """Skill template -> slides/main/<scene>.html, then the normal render + checks."""
    from apps.workflows.tools_slides import RenderArgs, render_slide

    try:
        v = skills.resolve(a.slug, a.version, allow_draft=a.preview)
        out = skills.instantiate(
            ctx.run_id, ctx.workspace.root, v, a.template, a.scene, data=a.data
        )
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    rendered = render_slide(ctx, RenderArgs(path=out["path"]))
    return ToolOutput(f"wrote {out['path']} from {out['skill']}\n{rendered.text}")


def create_skill_tool(ctx: Ctx, a: CreateSkillArgs) -> ToolOutput:
    """Start the skill_author workflow. The interview is validated by SkillInterview: no interview, no skill."""
    run = Run.objects.get(pk=ctx.run_id)
    missing = [s for s in a.scenes if s not in _scenes(run)]
    if missing:
        return ToolOutput(f"ERROR: unknown scenes {missing}")
    if skills.Skill.objects.filter(slug=a.slug).exists():
        return ToolOutput(f"ERROR: skill {a.slug!r} exists; use propose_skill_upgrade")
    req = {
        "source_run_id": str(ctx.run_id),
        "scenes": a.scenes,
        "slug": a.slug,
        "name": a.name,
        "description": a.description,
        "interview": a.interview.model_dump(),
    }
    job = Run.objects.create(
        workflow="skill_author", title=f"skill: {a.name}", input={"request": req}
    )
    runner.start(job.id)
    return ToolOutput(
        f"started the skill author (run {job.id}). It will rebuild each slide from a template and compare "
        "it with the original; the user approves the result in the panel (Runs)."
    )


def propose_skill_upgrade(ctx: Ctx, a: UpgradeArgs) -> ToolOutput:
    skill = Skill.objects.filter(slug=a.slug).first()
    if not skill:
        return ToolOutput(f"ERROR: unknown skill {a.slug!r}")
    ops: list[dict] = []
    root = runner.workspace_root(ctx.run_id)
    for o in a.ops:
        if o.op == "add_logo_from_asset":
            asset = Asset.objects.filter(run_id=ctx.run_id, asset_id=o.asset_id).first()
            if not asset or not o.key or not o.template:
                return ToolOutput(
                    "ERROR: add_logo_from_asset needs key, template and an asset_id from this run"
                )
            ops += [
                {
                    "op": "add_asset",
                    "key": o.key,
                    "filename": asset.path,
                    "bytes": (root / asset.path).read_bytes(),
                    "label": o.name or o.key,
                },
                {
                    "op": "append_data",
                    "template": o.template,
                    "path": o.path,
                    "value": {"key": o.key, "name": o.name or o.key},
                },
            ]
        elif o.op in ("append_data", "set_data"):
            ops.append({"op": o.op, "template": o.template, "path": o.path, "value": o.value})
        elif o.op == "remove_asset":
            ops.append({"op": "remove_asset", "key": o.key})
        else:
            ops.append({"op": "edit_template", "template": o.template, "old": o.old, "new": o.new})
    try:
        v = skills.new_version(skill, ops, a.note)
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    return ToolOutput(
        f"created DRAFT {a.slug}@{v.number}: {a.note}. It changes nothing until the user approves it in the "
        f"panel (Skills). To show them first, call use_template with version={v.number} and preview=true."
    )


CHAT_TOOLS = [
    ToolSpec(
        "list_slides",
        "All slides with live status (ok / needs_attention / failed).",
        NoArgs,
        list_slides,
    ),
    ToolSpec(
        "slide_card",
        "TEXT facts about one slide: copy, assets really used, layout, revisions, problems.",
        SceneArgs,
        slide_card,
    ),
    ToolSpec("read_slide", "The slide's HTML with line numbers.", SceneArgs, read_slide),
    ToolSpec(
        "view_slide",
        "SEE the slide's render (picture shown for this turn only).",
        SceneArgs,
        view_slide,
    ),
    ToolSpec(
        "look_slide",
        "Ask a vision model a question about the slide; text answer.",
        LookArgs,
        look_slide,
    ),
    ToolSpec("contact_sheet", "One overview picture of the whole deck.", NoArgs, deck_sheet),
    ToolSpec(
        "find_image",
        "Find a new photo for a scene (Firecrawl); returns an asset_id.",
        FindArgs,
        find_image,
    ),
    ToolSpec(
        "delegate_edit",
        "Have the editor change one slide. Give a precise instruction.",
        EditArgs,
        delegate_edit,
    ),
]


def run_turn(run_id, user_text: str, *, renderer=None, generate=None, user_message_id=None) -> str:
    """One chat turn. History is text only; tool traces go to the run timeline as events.

    The panel saves the user's message first (so it shows at once) and passes its id.
    """
    if renderer is None:
        from apps.workflows.graphs import slides as slides_graph

        renderer = slides_graph.RENDERER
    run = Run.objects.get(pk=run_id)
    prior = run.messages.all()
    if user_message_id:
        prior = prior.filter(id__lt=user_message_id)
    else:
        user_message_id = RunMessage.objects.create(run=run, role="user", content=user_text).pk
    history = [{"role": m.role, "content": m.content} for m in prior]
    Run.objects.filter(pk=run_id).update(busy=True)
    try:
        ctx = Ctx(
            run_id,
            "orchestrator",
            Workspace(
                runner.workspace_root(run_id),
                SCOPES["orchestrator"],
                settings.WORKSPACE_MAX_TEXT_BYTES,
            ),
            {"renderer": renderer, "generate": generate},
        )
        res = run_agent(
            ctx=ctx,
            profile="orchestrator",
            system=prompts.ORCHESTRATOR_CHAT,
            task=user_text,
            history=history,
            tools=CHAT_TOOLS,
            max_steps=16,
            generate=generate,
        )
        reply = res.text or f"(stopped: {res.stopped})"
    except Exception as exc:  # noqa: BLE001  (a failed turn must still answer, never hang the UI)
        reply = f"خطا در این نوبت: {type(exc).__name__}: {str(exc)[:300]}"
    finally:
        Run.objects.filter(pk=run_id).update(busy=False)
    RunMessage.objects.create(run=run, role="assistant", content=reply)
    return reply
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

### پنل
**`apps/panel/views.py`** (بخشی از فایل)

```python
@staff
@require_POST
def run_chat(request, pk):
    run = get_object_or_404(Run, pk=pk)
    text = request.POST.get("message", "").strip()
    if not text:
        return HttpResponse(status=204)
    if run.busy or run.status != Run.Status.DONE:
        return HttpResponse(
            '<div id="chat-slot" class="alert alert-warning">اجرا هنوز مشغول است.</div>', status=409
        )
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=pk).update(busy=True)  # set before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return render(
        request, "panel/_chat_post.html", {"run": run, "m": msg, "event_after": _last_event_id(run)}
    )


@staff
def run_chat_poll(request, pk):
    run = get_object_or_404(Run, pk=pk)
    after = int(request.GET.get("after", 0))
    new = list(run.messages.filter(id__gt=after))
    last = new[-1].id if new else after
    pending = run.busy or (new and new[-1].role == "user")
    return render(
        request,
        "panel/_chat_poll.html",
        {"run": run, "new": new, "after": last, "pending": pending},
    )
```

**`apps/panel/templates/panel/_chat_msg.html`**

```html
<div class="chat {% if m.role == 'user' %}chat-end{% else %}chat-start{% endif %}">
  <div class="chat-bubble {% if m.role == 'assistant' %}bg-base-200 text-base-content max-w-full{% endif %}">
    {% if m.role == 'assistant' %}<div class="markdown-body" data-md>{{ m.content }}</div>{% else %}<span class="whitespace-pre-wrap">{{ m.content }}</span>{% endif %}
  </div>
</div>
```

**`apps/panel/templates/panel/_chat_post.html`**

```html
{% include "panel/_chat_msg.html" %}
<div id="chat-slot" hx-get="{% url 'panel-run-chat-poll' run.pk %}?after={{ m.id }}" hx-trigger="every 1s" hx-swap="outerHTML"><span class="loading loading-dots"></span></div>
{# the run timeline starts polling again so the Orchestrator's tool calls and the editor's work show live #}
<div id="slot" hx-swap-oob="true" hx-get="{% url 'panel-run-events' run.pk %}?after={{ event_after }}" hx-trigger="every 1s" hx-swap="outerHTML"></div>
```

**`apps/panel/templates/panel/_chat_poll.html`**

```html
{% for m in new %}{% include "panel/_chat_msg.html" %}{% endfor %}
{% if pending %}<div id="chat-slot" hx-get="{% url 'panel-run-chat-poll' run.pk %}?after={{ after }}" hx-trigger="every 1s" hx-swap="outerHTML"><span class="loading loading-dots"></span></div>{% else %}<div id="chat-slot"></div>{% endif %}
```

### تست
**`tests/test_orchestrator_chat.py`**

```python
import json
import threading
from collections import defaultdict

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from PIL import Image
from pydantic import ValidationError

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner, tools_slides
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, RunMessage
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}

SCENARIO = {
    "canvas": {"width": 1080, "height": 1350},
    "design": {"name": "calm"},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "برج میلاد", "text": "نماد تهران"},
        {"id": "s2", "role": "body", "title": "ارتفاع", "text": "۴۳۵ متر"},
    ],
}


def slide_html(title_px):
    return (
        f'<html lang="fa" dir="rtl"><body><div class="slide layout-text-center">'
        f'<h1 style="font-size:{title_px}px">عنوان</h1>%s</div></body></html>'
    )


@pytest.fixture
def deck(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides", status="done", output={"scenario": SCENARIO, "slides": []}
    )
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(
        root, {"width": 1080, "height": 1350}
    )  # as a real run does at its start
    for sid, extra in [("s1", '<img src="../../assets/img_cafe0001.jpg">'), ("s2", "")]:
        (root / "slides" / "main").mkdir(parents=True, exist_ok=True)
        (root / "slides" / "main" / f"{sid}.html").write_text(slide_html(84) % extra)
        (root / "renders" / "main").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (135, 169), "#334455").save(root / "renders" / "main" / f"{sid}.png")
        RunEvent.objects.create(
            run=run,
            type="render",
            agent="builder",
            payload={
                "path": f"renders/main/{sid}.png",
                "issues": ["outside canvas: h1"] if sid == "s2" else [],
                "blocked": [],
            },
        )
    (root / "assets").mkdir()
    Image.new("RGB", (40, 30), "red").save(root / "assets" / "img_cafe0001.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_cafe0001",
        path="assets/img_cafe0001.jpg",
        sha256="s",
        mime="image/jpeg",
        width=1600,
        height=1200,
        size_bytes=1,
        source_url="http://x",
        caption="Milad",
        meta={"luminance": 0.4},
    )
    FileRevision.objects.create(
        run=run,
        path="slides/main/s1.html",
        agent="builder:s1",
        after_sha="a",
        content="x",
        diff="+<img src=...>",
    )
    # make the s1 png newer than its html so s1 counts as freshly rendered
    import os

    t = max(os.stat(root / "slides" / "main" / f"{x}.html").st_mtime_ns for x in ("s1", "s2"))
    os.utime(root / "renders" / "main" / "s1.png", ns=(t + 1000, t + 1000))
    os.utime(root / "renders" / "main" / "s2.png", ns=(t + 1000, t + 1000))
    ctx = Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {})
    return run, root, ctx


def test_cards_tell_the_orchestrator_what_a_slide_is_about_without_seeing_it(deck):
    run, root, ctx = deck
    lst = oc.list_slides(ctx, oc.NoArgs()).text
    assert (
        "s1 [hook] status=ok" in lst
        and "s2 [body] status=needs_attention" in lst
        and "outside canvas" in lst
    )
    card = json.loads(oc.slide_card(ctx, oc.SceneArgs(scene="s1")).text)
    assert card["title"] == "برج میلاد" and card["status"] == "ok" and card["revisions"] == 1
    assert (
        card["assets_used"][0]["asset_id"] == "img_cafe0001"
        and card["assets_used"][0]["luminance"] == 0.4
    )
    assert card["recent_changes"][0]["by"] == "builder:s1"
    card2 = json.loads(oc.slide_card(ctx, oc.SceneArgs(scene="s2")).text)
    assert card2["assets_used"] == [] and card2["problems"] == ["outside canvas: h1"]
    assert "font-size:84px" in oc.read_slide(ctx, oc.SceneArgs(scene="s2")).text
    out = oc.view_slide(ctx, oc.SceneArgs(scene="s2"))
    assert out.images and out.images[0].name == "s2.png"


def test_scene_ids_are_validated_and_unknown_scenes_rejected(deck):
    _, _, ctx = deck
    with pytest.raises(ValidationError):
        oc.SceneArgs(scene="../etc")
    with pytest.raises(ValidationError):
        oc.SceneArgs(scene="S 1")
    from apps.workflows.workspace import WorkspaceError

    with pytest.raises(WorkspaceError, match="unknown scene"):
        oc.slide_card(ctx, oc.SceneArgs(scene="s9"))


def test_stale_html_is_reported_live(deck):
    run, root, ctx = deck
    import os

    t = os.stat(root / "renders" / "main" / "s1.png").st_mtime_ns
    os.utime(
        root / "slides" / "main" / "s1.html", ns=(t + 5000, t + 5000)
    )  # edited after its render
    assert "edited after the last render" in oc.list_slides(ctx, oc.NoArgs()).text


def reply(text="", calls=None):
    am = {"role": "assistant", "content": text or None}
    if calls:
        am["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            }
            for c in calls
        ]
    return ChatResult(
        text=text,
        tool_calls=calls or [],
        usage=Usage(input_tokens=10, output_tokens=5),
        assistant_message=am,
    )


class FakeLLM:
    """Orchestrator: look (card+picture) -> delegate_edit -> verify (picture) -> answer.  Editor: edit -> render."""

    def __init__(self):
        self.n, self.lock = defaultdict(int), threading.Lock()
        self.orch_images, self.orch_history, self.orch_systems = [], [], []

    def __call__(self, profile, messages, *, tools=None, params=None, run_id=None, agent=""):
        with self.lock:
            n = self.n[agent]
            self.n[agent] += 1
        if agent == "orchestrator":
            imgs = sum(
                1
                for m in messages
                if isinstance(m["content"], list)
                for p in m["content"]
                if p["type"] == "image_url"
            )
            self.orch_images.append(imgs)
            self.orch_history.append(
                [
                    m["content"]
                    for m in messages
                    if m["role"] in ("user", "assistant") and isinstance(m["content"], str)
                ]
            )
            self.orch_systems.append(messages[0]["content"])
            if n == 0:
                return reply(
                    calls=[
                        ToolCall("1", "list_slides", {}),
                        ToolCall("2", "slide_card", {"scene": "s2"}),
                        ToolCall("3", "view_slide", {"scene": "s2"}),
                    ]
                )
            if n == 1:
                return reply(
                    calls=[
                        ToolCall(
                            "4",
                            "delegate_edit",
                            {
                                "scene": "s2",
                                "instruction": "reduce the h1 font-size from 84px to 64px; keep everything else",
                            },
                        )
                    ]
                )
            if n == 2:
                return reply(calls=[ToolCall("5", "view_slide", {"scene": "s2"})])
            if n == 3:
                return reply("عنوان اسلاید ۲ از ۸۴ به ۶۴ پیکسل کوچک شد و بررسی‌ها سبز است.")
            return reply("بله، قبلاً کوچکش کردم.")  # second turn
        if agent == "editor:s2":
            if n == 0:
                return reply(
                    calls=[
                        ToolCall(
                            "e1",
                            "fs_edit",
                            {
                                "path": "slides/main/s2.html",
                                "old_str": "font-size:84px",
                                "new_str": "font-size:64px",
                            },
                        )
                    ]
                )
            if n == 1:
                return reply(
                    calls=[ToolCall("e2", "render_slide", {"path": "slides/main/s2.html"})]
                )
            return reply("h1 font-size 84px -> 64px; checks pass")
        raise AssertionError(f"unexpected agent {agent}")


def ok_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#556677").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


def test_a_user_request_becomes_look_then_precise_delegation_then_verification(deck, monkeypatch):
    run, root, _ = deck
    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    answer = oc.run_turn(run.id, "عنوان اسلاید ۲ بزرگه، کوچیکش کن", renderer=ok_renderer)
    assert "کوچک شد" in answer
    # the Orchestrator saw the slide BEFORE deciding, and verified AFTER the edit
    assert (
        "view_slide"
        in [
            e.payload["tool"]
            for e in RunEvent.objects.filter(run=run, type="tool_call", agent="orchestrator")
        ][:3]
    )
    # pictures reach it one turn at a time: seen after view (1), stripped on the next call (0), seen again after verify (1)
    assert llm.orch_images == [0, 1, 0, 1]
    # the editor, not the Orchestrator, touched the file; the change is real and re-rendered
    assert "font-size:64px" in (root / "slides/main/s2.html").read_text()
    assert (
        FileRevision.objects.filter(run=run, path="slides/main/s2.html", agent="editor:s2").count()
        == 1
    )
    assert (
        "status=ok"
        in oc.list_slides(
            Ctx(run.id, "o", Workspace(root, SCOPES["orchestrator"]), {}), oc.NoArgs()
        ).text.split("\n")[1]
    )
    # conversation is persisted as plain text; the turn is not left busy
    assert [m.role for m in run.messages.all()] == ["user", "assistant"]
    run.refresh_from_db()
    assert run.busy is False
    assert "MUST look" in llm.orch_systems[0] and "precise" in llm.orch_systems[0].lower()
    # a follow-up turn gets the earlier conversation as history
    oc.run_turn(run.id, "و اسلاید اول؟", renderer=ok_renderer)
    assert "عنوان اسلاید ۲ بزرگه، کوچیکش کن" in llm.orch_history[-1]
    assert any("کوچک شد" in str(x) for x in llm.orch_history[-1])


def test_failed_turn_still_answers_and_clears_busy(deck, monkeypatch):
    run, _, _ = deck

    def boom(*a, **k):
        raise RuntimeError("provider exploded")

    monkeypatch.setattr("apps.llm.router.generate", boom)
    reply_text = oc.run_turn(run.id, "سلام", renderer=ok_renderer)
    assert "خطا" in reply_text and "provider exploded" in reply_text
    run.refresh_from_db()
    assert run.busy is False and run.messages.count() == 2


def test_panel_chat_flow(deck, monkeypatch):
    run, root, _ = deck
    monkeypatch.setattr("apps.llm.router.generate", FakeLLM())
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: oc.run_turn(
            rid, text, renderer=ok_renderer, user_message_id=user_message_id
        ),
    )
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert "گفتگو با Orchestrator" in page and 'hx-post="/panel/runs/' in page
    r = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "عنوان اسلاید ۲ را کوچک کن"}, **HX)
    html = r.content.decode()
    assert r.status_code == 200 and "عنوان اسلاید ۲ را کوچک کن" in html
    assert (
        'id="chat-slot"' in html and 'hx-swap-oob="true"' in html
    )  # chat poller + timeline poller restart
    first_id = RunMessage.objects.filter(run=run, role="user").first().id
    poll = c.get(f"/panel/runs/{run.pk}/chat/poll/?after={first_id}", **HX).content.decode()
    assert "کوچک شد" in poll and "hx-trigger" not in poll  # answered: the poller stops
    assert RunMessage.objects.filter(run=run, role="user").count() == 1  # no duplicate user bubble
    # not allowed while the run is unfinished
    run2 = Run.objects.create(workflow="slides", status="running")
    assert c.post(f"/panel/runs/{run2.pk}/chat/", {"message": "x"}, **HX).status_code == 409
```

## معیار پذیرش
- [ ] تست بالا سبز: Orchestrator **قبل** از تصمیم می‌بیند و **بعد** از ویرایش دوباره می‌بیند؛ تصویر فقط یک نوبت (`[0,1,0,1]`)؛ فایل را ویرایشگر عوض می‌کند، نه Orchestrator؛ مکالمه ذخیره می‌شود؛ نوبت خراب busy را پاک می‌کند.
- [ ] **روی ماشین خودت:** بعد از یک ساخت واقعی بگو «عنوان اسلاید ۲ بزرگه»؛ Orchestrator اسلاید را ببیند، یک دستور دقیق بدهد، و نتیجه را تایید کند.
- [ ] **روی ماشین خودت:** مدل Orchestrator واقعاً vision دارد (Sonnet/Gemini Flash پیش‌فرض‌اند)؛ اگر نداشت `look_slide` جایگزین است.

## دام‌ها
- `view_slide` فقط وقتی معنا دارد که مدل vision داشته باشد؛ در غیر این‌صورت از `look_slide` و `slide_card` استفاده می‌کند.
- ویرایش‌های موازیِ همان اسلاید (دو پیام پشت‌سرهم) را `Run.busy` رد می‌کند.
- مکالمه‌ی طولانی: فقط متن بین نوبت‌ها می‌ماند؛ اگر زیاد شد، خلاصه‌سازی تاریخچه لازم می‌شود (پیاده نشده).
