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
