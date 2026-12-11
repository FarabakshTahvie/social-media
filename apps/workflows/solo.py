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
from apps.workflows.agent_loop import IMAGES_SOLO, AgentResult, Ctx, ToolOutput, ToolSpec, run_agent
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
        images=IMAGES_SOLO,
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
