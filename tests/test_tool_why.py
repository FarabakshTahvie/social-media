import pytest
from pydantic import BaseModel, ConfigDict

from apps.llm.types import ChatResult, ToolCall
from apps.workflows import orchestrator_chat
from apps.workflows.agent_loop import AgentResult, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.graphs import slides
from apps.workflows.models import Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # اگر why جدا نشود اعتبارسنجی می‌شکند
    path: str


def test_schema_injects_why_first_without_touching_the_model():
    p = ToolSpec("t", "d", Strict, lambda c, a: ToolOutput("ok")).schema()["function"]["parameters"]
    assert list(p["properties"])[0] == "why"
    assert p["required"][0] == "why" and "path" in p["required"]
    assert "why" not in Strict.model_json_schema()["properties"]
    nested = ToolSpec("c", "d", orchestrator_chat.CreateSkillArgs, lambda c, a: None).schema()
    assert "$defs" in nested["function"]["parameters"]


@pytest.mark.django_db
def test_why_is_stripped_logged_and_system_rule_added(tmp_path):
    run = Run.objects.create(workflow="slides")
    seen, systems = [], []
    replies = iter(
        [
            ChatResult(tool_calls=[ToolCall("c1", "t", {"why": "خواندن طراحی", "path": "x"})]),
            ChatResult(text="پایان"),
        ]
    )

    def gen(profile, messages, **kw):
        systems.append(messages[0]["content"])
        return next(replies)

    def fn(ctx, a):
        seen.append(a.path)
        return ToolOutput("done")

    ctx = Ctx(run.id, "builder:s1", Workspace(tmp_path, SCOPES["builder"]), {})
    res = run_agent(
        ctx=ctx,
        profile="builder",
        system="S",
        task="T",
        tools=[ToolSpec("t", "d", Strict, fn)],
        generate=gen,
    )
    assert seen == ["x"] and res.stopped == "final"
    assert "`why`" in systems[0]
    ev = RunEvent.objects.get(run=run, type="tool_call")
    assert ev.payload["why"] == "خواندن طراحی" and "why" not in ev.payload["args"]


@pytest.mark.django_db
def test_finalize_turn_runs_without_tools_on_flat_history(tmp_path):
    run = Run.objects.create(workflow="slides")
    final_call = {}

    def gen(profile, messages, tools=None, **kw):
        if tools is None:
            final_call["messages"] = messages
            return ChatResult(text="NOTES")
        return ChatResult(
            tool_calls=[ToolCall("c", "t", {"why": "w", "path": "p"})],
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c", "type": "function", "function": {"name": "t", "arguments": "{}"}}
                ],
            },
        )

    ctx = Ctx(run.id, "orchestrator:plan", Workspace(tmp_path, SCOPES["orchestrator"]), {})
    res = run_agent(
        ctx=ctx,
        profile="orchestrator",
        system="S",
        task="T",
        max_steps=2,
        tools=[ToolSpec("t", "d", Strict, lambda c, a: ToolOutput("r"))],
        generate=gen,
        finalize="write notes",
    )
    msgs = final_call["messages"]
    assert res.text == "NOTES" and res.stopped == "max_steps"
    assert all(m["role"] != "tool" and "tool_calls" not in m for m in msgs)
    assert msgs[-1]["content"] == "write notes"


@pytest.mark.django_db(transaction=True)
def test_plan_never_returns_empty_notes(monkeypatch):
    run = Run.objects.create(workflow="slides")
    got = {}

    def fake(**kw):
        got.update(kw)
        return AgentResult(text="", steps=24, stopped="max_steps")

    monkeypatch.setattr(slides, "run_agent", fake)
    out = slides.plan(
        {"topic": "x", "inputs": [], "user_assets": [], "canvas_mode": "auto"},
        {"configurable": {"run_id": str(run.id)}},
    )
    assert out["notes"].startswith("(no notes")
    assert got["max_steps"] == 24 and got["finalize"]
