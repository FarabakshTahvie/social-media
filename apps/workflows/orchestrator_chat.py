"""The Orchestrator after the build: it talks to the user, LOOKS at slides, and delegates edits.

It never writes files. Its eyes: text cards (always), the HTML, and pictures (one turn at a time).
Its hands: delegate_edit (an editor agent runs on the existing slide) and find_image (image_finder).
"""

import json
import re
from pathlib import Path
from typing import Annotated

from django.conf import settings
from pydantic import BaseModel, Field, model_validator

from apps.workflows import image_finder, prompts, runner, skill_runtime, skills
from apps.workflows.agent_loop import IMAGES_ORCHESTRATOR, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.events import step
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, RunMessage, Skill, Upload
from apps.workflows.skill_author import SkillInterview
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL, ask_vision
from apps.workflows.tools_slides import SLIDE_TOOLS, contact_sheet, slide_status
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

DECK = "main"
SCENE_ID = Field(pattern=r"^[a-z0-9_-]{1,24}$", description="scene id such as s2")
IMG_REF = re.compile(r"img_[0-9a-f]{8}|img_\w+")
SceneId = Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,24}$", description="scene id such as s2")]


class SceneArgs(BaseModel):
    scene: str = SCENE_ID


class _SeveralScenes(BaseModel):
    """Also accepts the old single-scene shape: models and old histories still send {"scene": "s2"}."""

    @model_validator(mode="before")
    @classmethod
    def _old_shape(cls, data):
        if isinstance(data, dict) and "scenes" not in data and "scene" in data:
            data = {**{k: v for k, v in data.items() if k != "scene"}, "scenes": [data["scene"]]}
        return data


class ViewSlideArgs(_SeveralScenes):
    scenes: list[SceneId] = Field(
        min_length=1, max_length=4, description="Slides to see together, at most 4"
    )


class LookSlideArgs(_SeveralScenes):
    scenes: list[SceneId] = Field(
        min_length=1, max_length=8, description="Slides to ask about, at most 8"
    )
    question: str = Field(description="ONE concrete question, asked about every listed slide")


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


SLIDES_SYSTEM = (
    "You look at rendered slides. Every image is announced by a line 'image: <scene id>'. "
    "Answer the question for EACH slide separately: one short line per slide that starts with its "
    "scene id and a colon. Be concrete (place, color, size, text). If the thing asked about is not "
    "there, say 'absent' for that slide. Never guess and never judge taste."
)
DESCRIBE_SLIDES = (
    "Describe each slide with FACTS only, two short lines: every visible element with its place "
    "(top/middle/bottom, left/right/center) and color, any line, divider, dot row, icon or logo, "
    "and the headline text if readable. No opinions and no advice."
)


def _renders(ctx: Ctx, scenes: list[str]) -> tuple[list[tuple[str, Path]], list[str]]:
    """([(scene, png)] for slides that have a render, [scene ids that have none])."""
    have: list[tuple[str, Path]] = []
    missing: list[str] = []
    for sid in scenes:
        png = ctx.workspace.root / _paths(sid)[1]
        if png.exists():
            have.append((sid, png))
        else:
            missing.append(sid)
    return have, missing


def _checked(ctx: Ctx, scenes: list[str]) -> list[str]:
    run = Run.objects.get(pk=ctx.run_id)
    unique = list(dict.fromkeys(scenes))
    for sid in unique:
        _require(run, sid)
    return unique


def view_slide(ctx: Ctx, a: ViewSlideArgs) -> ToolOutput:
    """Pictures for ONE turn (up to 4 slides together) plus a SAVED text description of each."""
    have, missing = _renders(ctx, _checked(ctx, a.scenes))
    if not have:
        return ToolOutput(f"ERROR: no render yet for {', '.join(missing)}")
    lines = [
        f"picture of {', '.join(s for s, _ in have)} (attached to your next message)",
        "The pictures stay visible for a while and are then removed from memory: in your next "
        "message write what you see, one line per slide, before any tool call.",
    ]
    if missing:
        lines.append(f"no render yet: {', '.join(missing)}")
    try:
        notes = ask_vision(
            ctx, have, DESCRIBE_SLIDES, system=SLIDES_SYSTEM, suffix="notes", labels=True
        )
    except Exception:  # noqa: BLE001  (the description is a bonus: it must never break a view)
        notes = ""
    if notes:
        lines.append("VISION NOTES (saved text, they stay in the conversation):\n" + notes)
    return ToolOutput("\n".join(lines), [png for _, png in have])


def look_slide(ctx: Ctx, a: LookSlideArgs) -> ToolOutput:
    """ONE vision call about many slides; the answer is saved text, one line per slide."""
    scenes = _checked(ctx, a.scenes)
    have, missing = _renders(ctx, scenes)
    if not have:
        return ToolOutput(f"ERROR: no render yet for {', '.join(missing)}")
    answer = ask_vision(ctx, have, a.question, system=SLIDES_SYSTEM, suffix="look", labels=True)
    if not answer:
        return ToolOutput(
            "ERROR: the vision model returned an empty answer; ask it again more simply"
        )
    tail = f"\n(no render yet: {', '.join(missing)})" if missing else ""
    return ToolOutput(answer + tail)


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
    bundle = skill_runtime.for_run(ctx.run_id, "editor")
    editor = Ctx(
        ctx.run_id,
        f"editor:{a.scene}",
        Workspace(
            runner.workspace_root(ctx.run_id), SCOPES["builder"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {
            "renderer": ctx.extra["renderer"],
            "generate": ctx.extra.get("generate"),
            "skills": bundle.allowed,
        },
    )
    design = (((run.output or {}).get("scenario")) or {}).get("design", {})
    res = run_agent(
        ctx=editor,
        profile="builder",
        system=prompts.EDITOR + bundle.system,
        task=(
            f"Edit {html_rel}\nSCENE: {json.dumps(sc, ensure_ascii=False)}\n"
            f"DESIGN: {json.dumps(design, ensure_ascii=False)}\nINSTRUCTION: {a.instruction}"
        ),
        tools=[*SLIDE_TOOLS, LOOK_TOOL, *bundle.tools],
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
    for sk in Skill.objects.filter(kind=Skill.Kind.TEMPLATE):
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
                    for t in (v.manifest.get("templates", []) if v else [])
                ],
                "assets": sorted(v.manifest.get("assets", {})) if v else [],
            }
        )
    return ToolOutput(json.dumps(rows, ensure_ascii=False, indent=1) if rows else "no skills yet")


def read_skill(ctx: Ctx, a: SkillArgs) -> ToolOutput:
    try:
        v = skills.resolve(a.slug, a.version)
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    if v.skill.kind != Skill.Kind.TEMPLATE:
        return ToolOutput("ERROR: این اسکیل راهنماست؛ از skill_read استفاده کن")
    d = skills.version_dir(a.slug, v.number)
    data = {
        t["name"]: json.loads((d / "data" / f"{t['name']}.json").read_text(encoding="utf-8"))
        for t in v.manifest.get("templates", [])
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
        if v.skill.kind != Skill.Kind.TEMPLATE:
            return ToolOutput("ERROR: این اسکیل راهنماست؛ از skill_read استفاده کن")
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
        workflow="skill_author",
        title=f"skill: {a.name}",
        input={"request": req},
        skills=list(run.skills or []),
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


CHAT_INPUT_TOOLS = [t for t in INPUT_TOOLS if t.name != "web_research"]
# read_slide stays defined but is NOT given to the Orchestrator: the editor reads code, the Orchestrator looks.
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
    ToolSpec(
        "view_slide",
        "SEE the renders of up to 4 slides together (pictures stay visible for a while; a saved text "
        "description of each is returned too).",
        ViewSlideArgs,
        view_slide,
    ),
    ToolSpec(
        "look_slide",
        "Ask a vision model ONE question about up to 8 slides at once; returns one saved text line "
        "per slide. The best way to FIND something among slides.",
        LookSlideArgs,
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
    ToolSpec("list_skills", "All saved skills/templates.", NoArgs, list_skills),
    ToolSpec(
        "read_skill",
        "Read a skill's SKILL.md and default slot data before using it.",
        SkillArgs,
        read_skill,
    ),
    ToolSpec(
        "use_template",
        "Build a slide from a skill's template + data, then render and check it.",
        UseTemplateArgs,
        use_template,
    ),
    ToolSpec(
        "create_skill",
        "Save good slides as a versioned skill. MUST interview the user first.",
        CreateSkillArgs,
        create_skill_tool,
    ),
    ToolSpec(
        "propose_skill_upgrade",
        "Create a DRAFT new version of a skill (e.g. add a logo); user approves in panel.",
        UpgradeArgs,
        propose_skill_upgrade,
    ),
    *CHAT_INPUT_TOOLS,
    LOOK_TOOL,
    VIEW_TOOL,
]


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


FINALIZE_CHAT = (
    "Stop calling tools now. Reply to the user in their language, in two to four short sentences: "
    "what you checked, what you found, what you changed, and what is still open or what you need "
    "from them. No technical terms."
)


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
                images=IMAGES_ORCHESTRATOR,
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
