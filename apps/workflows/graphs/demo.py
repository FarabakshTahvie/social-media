"""Tiny graph that exercises the whole runtime: interrupt, resume, fan-out, custom events."""

import operator
from typing import Annotated, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.workflows.registry import register


class State(TypedDict, total=False):
    topic: str
    scenario: dict
    reports: Annotated[list[dict], operator.add]  # reducer: parallel branches append
    result: dict


def plan(state):
    get_stream_writer()({"msg": "planning"})  # shows up as a 'custom' event in the panel
    return {"scenario": {"scenes": [{"id": f"s{i}"} for i in range(1, 4)]}}


def approval(state) -> Command:
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if decision.get("approved"):
        return Command(
            goto="dispatch", update={"scenario": decision.get("scenario", state["scenario"])}
        )
    return Command(goto="plan")


def dispatch(state):
    return {}


def fan_out(state):
    return [Send("build_slide", {"scene": s}) for s in state["scenario"]["scenes"]]


def build_slide(payload):
    return {"reports": [{"file": f"slides/{payload['scene']['id']}.html"}]}


def assemble(state):
    return {"result": {"slides": sorted(r["file"] for r in state["reports"])}}


@register("demo")
def build(checkpointer):
    g = StateGraph(State)
    for name, fn in [
        ("plan", plan),
        ("approval", approval),
        ("dispatch", dispatch),
        ("build_slide", build_slide),
        ("assemble", assemble),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "approval")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
