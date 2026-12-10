"""Main graph: plan -> scenario -> (human approval) -> image finder (subgraph) -> parallel slide builders -> manifest."""

import json
import operator
from functools import wraps
from typing import Annotated, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.llm.structured import generate_model
from apps.workflows import documents, image_finder, prompts, render, runner, skill_runtime
from apps.workflows.agent_loop import Ctx, run_agent
from apps.workflows.assets import register_upload
from apps.workflows.contracts import CANVAS_PRESETS, Canvas, ScenarioPackage, snap_canvas
from apps.workflows.events import step
from apps.workflows.models import Asset, Upload
from apps.workflows.registry import register
from apps.workflows.tools_inputs import INPUT_TOOLS
from apps.workflows.tools_media import LOOK_TOOL
from apps.workflows.tools_slides import (
    SLIDE_TOOLS,
    build_manifest,
    init_workspace,
    slide_status,
    write_design,
)
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake
PLAN_PROFILE = "orchestrator"


class State(TypedDict, total=False):
    topic: str
    canvas: dict
    canvas_mode: str  # "auto" | "fixed"
    refs: list[dict]  # [{"upload": uuid, "role": "logo"|"photo", "name": ...}]
    files: list[dict]  # [{"upload": uuid, "kind": ..., "name": ...}]
    inputs: list[dict]  # [{"id": str, "kind": str, "name": str, "chars"?: int, "error"?: str}]
    user_assets: list[dict]  # [{asset_id, role, name, aspect}] text only
    notes: str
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


def _run_id(config) -> str:
    return config["configurable"]["run_id"]


def _ctx(config, agent: str, scope: str, **extra) -> Ctx:
    rid = _run_id(config)
    return Ctx(
        rid,
        agent,
        Workspace(runner.workspace_root(rid), SCOPES[scope], settings.WORKSPACE_MAX_TEXT_BYTES),
        extra,
    )


@node
def init(state: State, config):
    rid = _run_id(config)
    root = runner.workspace_root(rid)
    mode = "auto" if state.get("canvas_mode") == "auto" or not state.get("canvas") else "fixed"
    canvas = state.get("canvas") or {"width": 1080, "height": 1350}  # در auto فقط جای‌نگهدار تا تایید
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
    if len(topic.encode()) > 4000:  # پیام بلند مثل سند رفتار می‌کند تا پرامپت را پر نکند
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
    lines.append("USER IMAGES/LOGOS: " + json.dumps(state.get("user_assets", []), ensure_ascii=False))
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


@node
def scenario(state: State, config):
    rid = _run_id(config)
    step(rid, "نوشتن سناریو")
    bundle = skill_runtime.for_run(rid, "scenario")
    note = (
        f"\n\nREVISION REQUEST FROM THE USER: {state['feedback']}" if state.get("feedback") else ""
    )
    ua = state.get("user_assets", [])
    known = {a["asset_id"] for a in ua}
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
        f"{json.dumps(ua, ensure_ascii=False)}\nNOTES FROM PLANNING (the ONLY factual source):\n{state.get('notes', '')}{note}"
    )
    pkg = generate_model(
        "orchestrator",
        [
            {"role": "system", "content": prompts.SCENARIO + bundle.system},
            {"role": "user", "content": content},
        ],
        ScenarioPackage,
        run_id=rid,
        agent="orchestrator",
    )
    pkg.canvas = Canvas(**state["canvas"]) if mode != "auto" else snap_canvas(pkg.canvas)
    for s in pkg.scenes:
        s.asset_ids = [a for a in s.asset_ids if a in known]
    pkg.design.logo_asset_ids = [a for a in pkg.design.logo_asset_ids if a in known]
    return {"scenario": pkg.model_dump(), "feedback": ""}


def approval(state: State):
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if not decision.get("approved"):
        return Command(
            goto="scenario", update={"feedback": decision.get("feedback", "Please rewrite.")}
        )
    if "scenario" in decision:  # the user edited it in the panel: re-validate before trusting it
        try:
            pkg = ScenarioPackage.model_validate(decision["scenario"])
        except ValueError as exc:
            return Command(
                goto="scenario", update={"feedback": f"Your edit was invalid: {str(exc)[:300]}"}
            )
        known = {a["asset_id"] for a in state.get("user_assets", [])}
        bad = pkg.check_assets(known)
        if bad:
            return Command(
                goto="scenario",
                update={"feedback": f"Your edit referenced unknown assets: {bad[:5]}"},
            )
        return Command(goto="prep_assets", update={"scenario": pkg.model_dump()})
    return Command(goto="prep_assets")


def prep_assets(state: State, config):
    """ScenarioPackage.asset_needs -> the image_finder input. No agent, no cost."""
    rid = _run_id(config)
    step(rid, "پیدا کردن تصاویر")
    pkg = ScenarioPackage.model_validate(state["scenario"])
    root = runner.workspace_root(rid)
    canvas = pkg.canvas.model_dump()
    (root / "canvas.json").write_text(json.dumps(canvas))
    # the approved DesignSpec becomes slide-kit/design.css: one visual contract for every builder
    write_design(root, pkg.design.model_dump(), canvas)
    have = {s.id for s in pkg.scenes if s.asset_ids}
    needs = [
        {"key": n.scene_id, "query": n.query, "purpose": n.purpose}
        for n in pkg.asset_needs
        if n.scene_id not in have
    ]
    return {"canvas": canvas, "needs": needs}


def dispatch(state: State, config):
    step(_run_id(config), "ساخت اسلایدها")
    return {}


def fan_out(state: State):
    pkg = ScenarioPackage.model_validate(state["scenario"])
    ids = state.get("assets", {})
    return [
        Send(
            "build_slide",
            {
                "scene": s.model_dump()
                | {
                    "asset_ids": list(dict.fromkeys([*s.asset_ids, *ids.get(s.id, [])])),
                    "layout": f"layout-{pkg.design.layout_for(s.role)}",
                },
                "design": pkg.design.model_dump(),
                "canvas": state["canvas"],
                "deck": "main",
            },
        )
        for s in pkg.scenes
    ]


@node
def build_slide(payload: dict, config):
    scene, rid = payload["scene"], _run_id(config)
    bundle = skill_runtime.for_run(rid, "builder")
    ctx = _ctx(
        config, f"builder:{scene['id']}", "builder", renderer=RENDERER, skills=bundle.allowed
    )
    briefs = [a.brief() for a in Asset.objects.filter(run_id=rid, asset_id__in=scene["asset_ids"])]
    task = (
        f"Canvas {payload['canvas']['width']}x{payload['canvas']['height']}. Write "
        f"slides/{payload['deck']}/{scene['id']}.html\nSCENE: {json.dumps(scene, ensure_ascii=False)}\n"
        f"ASSETS: {json.dumps(briefs, ensure_ascii=False)}\n"
        f"DESIGN (shared by every slide; use ONLY these tokens/classes): "
        f"{json.dumps(payload['design'], ensure_ascii=False)}"
    )
    res = run_agent(
        ctx=ctx,
        profile="builder",
        system=prompts.builder_prompt() + bundle.system,
        task=task,
        tools=[*SLIDE_TOOLS, LOOK_TOOL, *bundle.tools],
        max_steps=14,
    )
    html_rel = f"slides/{payload['deck']}/{scene['id']}.html"
    png = ctx.workspace.root / "renders" / payload["deck"] / f"{scene['id']}.png"
    status, problems = slide_status(
        png=png if png.exists() else None,
        html=ctx.workspace.root / html_rel,
        stopped=res.stopped,
        last_render=ctx.extra.get("renders", {}).get(html_rel),
    )
    return {
        "reports": [
            {
                "scene": scene["id"],
                "status": status,
                "problems": problems,
                "ok": status == "ok",
                "steps": res.steps,
                "stopped": res.stopped,
                "tokens": res.tokens,
            }
        ]
    }


@node
def assemble(state: State, config):
    rid = _run_id(config)
    manifest = build_manifest(rid, runner.workspace_root(rid))
    reports = sorted(state.get("reports", []), key=lambda r: r["scene"])
    return {
        "result": {
            "slides": [r["file"] for r in manifest["renders"]],
            "reports": reports,
            "failed": [r["scene"] for r in reports if r["status"] == "failed"],
            "attention": [r["scene"] for r in reports if r["status"] == "needs_attention"],
            "images": state.get("find_reports", []),
            "scenario": state.get(
                "scenario"
            ),  # the Orchestrator needs it after the build (chat/edits)
        }
    }


@register("slides")
def build(checkpointer):
    g = StateGraph(State)
    g.add_node("init", init)
    g.add_node("plan", plan)
    g.add_node("scenario", scenario)
    g.add_node("approval", approval, destinations=("scenario", "prep_assets"))
    g.add_node("prep_assets", prep_assets)
    g.add_node("image_finder", image_finder.build_graph())  # reusable subgraph
    g.add_node("dispatch", dispatch)
    g.add_node("build_slide", build_slide)
    g.add_node("assemble", assemble)
    g.add_edge(START, "init")
    g.add_edge("init", "plan")
    g.add_edge("plan", "scenario")
    g.add_edge("scenario", "approval")
    g.add_edge("prep_assets", "image_finder")
    g.add_edge("image_finder", "dispatch")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
