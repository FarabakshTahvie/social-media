"""Main graph: research -> scenario -> (human approval) -> image finder (subgraph) -> parallel slide builders -> manifest."""

import json
import operator
from functools import wraps
from typing import Annotated, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.llm.structured import generate_model
from apps.workflows import image_finder, prompts, render, runner
from apps.workflows.agent_loop import Ctx, run_agent
from apps.workflows.contracts import ResearchBrief, ScenarioPackage
from apps.workflows.models import Asset
from apps.workflows.registry import register
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_media import LOOK_TOOL
from apps.workflows.tools_slides import (
    SLIDE_TOOLS,
    build_manifest,
    init_workspace,
    slide_status,
    write_design,
)
from apps.workflows.tools_web import WEB_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake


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
    canvas = state.get("canvas") or {"width": 1080, "height": 1350}
    init_workspace(runner.workspace_root(_run_id(config)), canvas)
    return {"canvas": canvas}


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


def prep_assets(state: State, config):
    """ScenarioPackage.asset_needs -> the image_finder input. No agent, no cost."""
    pkg = ScenarioPackage.model_validate(state["scenario"])
    # the approved DesignSpec becomes slide-kit/design.css: one visual contract for every builder
    write_design(
        runner.workspace_root(_run_id(config)), pkg.design.model_dump(), pkg.canvas.model_dump()
    )
    return {
        "needs": [
            {"key": n.scene_id, "query": n.query, "purpose": n.purpose} for n in pkg.asset_needs
        ]
    }


def dispatch(state: State):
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
                    "asset_ids": ids.get(s.id, []),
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
    ctx = _ctx(config, f"builder:{scene['id']}", "builder", renderer=RENDERER)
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
        system=prompts.builder_prompt(),
        task=task,
        tools=[*SLIDE_TOOLS, LOOK_TOOL],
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
    g.add_node("research", research)
    g.add_node("scenario", scenario)
    g.add_node("approval", approval, destinations=("scenario", "prep_assets"))
    g.add_node("prep_assets", prep_assets)
    g.add_node("image_finder", image_finder.build_graph())  # reusable subgraph
    g.add_node("dispatch", dispatch)
    g.add_node("build_slide", build_slide)
    g.add_node("assemble", assemble)
    g.add_edge(START, "init")
    g.add_edge("init", "research")
    g.add_edge("research", "scenario")
    g.add_edge("scenario", "approval")
    g.add_edge("prep_assets", "image_finder")
    g.add_edge("image_finder", "dispatch")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
