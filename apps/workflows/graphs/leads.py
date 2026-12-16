from functools import wraps
from typing import TypedDict

from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph

from apps.leads import pipeline
from apps.llm.errors import BudgetExceeded
from apps.workflows.events import step
from apps.workflows.guards import RunCancelled
from apps.workflows.registry import register


class State(TypedDict, total=False):
    campaign_id: int
    window_start: str
    started_at: float
    cells: list[int]
    planned_queries: list[dict]
    stats: dict
    result: dict


def node(label: str):
    def deco(fn):
        @wraps(fn)
        def wrapper(state: State, config) -> dict:
            close_old_connections()
            rid = config["configurable"]["run_id"]
            if (state.get("stats") or {}).get("stopped"):
                return {}
            step(rid, label)
            try:
                out = fn(state, rid)
                return out or {}
            except RunCancelled:
                return {}
            except TimeoutError:
                stats = dict(state.get("stats") or {})
                stats["stopped"] = "time"
                res = pipeline.finalize({**state, "stats": stats}, rid)
                return {**res, "stats": stats}
            except BudgetExceeded:
                stats = dict(state.get("stats") or {})
                stats["stopped"] = "budget"
                res = pipeline.finalize({**state, "stats": stats}, rid)
                return {**res, "stats": stats}
            finally:
                close_old_connections()

        del wrapper.__wrapped__
        return wrapper

    return deco


@node("شروع اجرا")
def init_node(state: State, rid) -> dict:
    return pipeline.init_state(state, rid)


@node("برنامه‌ریزی جستجو")
def plan_node(state: State, rid) -> dict:
    return pipeline.plan(state, rid)


@node("گردآوری صفحه‌ها")
def collect_node(state: State, rid) -> dict:
    return pipeline.collect(state, rid)


@node("پردازش صفحه‌ها")
def process_node(state: State, rid) -> dict:
    from apps.leads.models import Campaign

    campaign = Campaign.objects.get(pk=state["campaign_id"])
    return pipeline.process_pages(state, rid, budget=campaign.max_pages)


@node("تکمیل اطلاعات (Enrich)")
def enrich_node(state: State, rid) -> dict:
    return pipeline.enrich(state, rid)


@node("جمع‌بندی و ثبت پوشش")
def finalize_node(state: State, rid) -> dict:
    return pipeline.finalize(state, rid)


@register("leads")
def build(checkpointer):
    g = StateGraph(State)
    g.add_node("init", init_node)
    g.add_node("plan", plan_node)
    g.add_node("collect", collect_node)
    g.add_node("process", process_node)
    g.add_node("enrich", enrich_node)
    g.add_node("finalize", finalize_node)

    g.add_edge(START, "init")
    g.add_edge("init", "plan")
    g.add_edge("plan", "collect")
    g.add_edge("collect", "process")

    def after_process(state: State) -> str:
        return "finalize" if (state.get("stats") or {}).get("stopped") else "enrich"

    def after_enrich(state: State) -> str:
        return END if (state.get("stats") or {}).get("stopped") else "finalize"

    g.add_conditional_edges("process", after_process, ["enrich", "finalize"])
    g.add_conditional_edges("enrich", after_enrich, ["finalize", END])
    g.add_edge("finalize", END)
    return g.compile(checkpointer=checkpointer)
