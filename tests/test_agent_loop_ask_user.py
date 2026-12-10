import pytest

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows.agent_loop import ASK_USER_TOOL, Ctx, run_agent
from apps.workflows.models import Run
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


def test_pausing_tool_stops_run_agent_and_returns_the_question(tmp_path):
    run = Run.objects.create(workflow="slides", input={})
    ws = Workspace(tmp_path, SCOPES["orchestrator"])
    ctx = Ctx(run_id=run.id, agent="t", workspace=ws, extra={})
    calls = {"n": 0}

    def fake_generate(
        profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        calls["n"] += 1
        return ChatResult(
            text="",
            tool_calls=[ToolCall(id="c1", name="ask_user", arguments={"question": "کدام فایل؟"})],
            usage=Usage(1, 1),
            finish_reason="tool_calls",
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {"name": "ask_user", "arguments": '{"question": "کدام فایل؟"}'},
                    }
                ],
            },
        )

    res = run_agent(
        ctx=ctx,
        profile="x",
        system="sys",
        task="go",
        tools=[ASK_USER_TOOL],
        max_steps=5,
        generate=fake_generate,
    )
    assert res.stopped == "ask_user"
    assert res.question == "کدام فایل؟"
    assert calls["n"] == 1  # stopped immediately, no further LLM turn
