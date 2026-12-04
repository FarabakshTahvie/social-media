"""The Orchestrator after the build: it talks to the user, LOOKS at slides, and delegates edits.

It never writes files. Its eyes: text cards (always), the HTML, and pictures (one turn at a time).
Its hands: delegate_edit (an editor agent runs on the existing slide) and find_image (image_finder).
"""

import json
import re

from django.conf import settings
from pydantic import BaseModel, Field

from apps.workflows import image_finder, prompts, runner
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, RunMessage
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
