import json

import pytest
from PIL import Image
from pydantic import BaseModel

from apps.workflows import threads
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import AgentThread, Run
from apps.workflows.workspace import SCOPES, Workspace
from tests.agent_fakes import Script, say, tool

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(
        run.id,
        "t",
        Workspace(tmp_path, SCOPES["orchestrator"]),
        {"generate": lambda *a, **k: say("n")},
    )


def go(ctx, script, task="go", tools=(), **kw):
    return run_agent(
        ctx=ctx, profile="x", system="s", task=task, tools=list(tools), generate=script, **kw
    )


def test_a_thread_is_saved_and_continued_by_the_next_call(ctx):
    go(ctx, Script(say("a")), "one", thread="t")
    second = Script(say("b"))
    go(ctx, second, "two", thread="t")
    assert [m["content"] for m in second.seen[0]] == ["s", "one", "a", "two"]
    assert [m["content"] for m in threads.load(ctx.run_id, "t")] == ["one", "a", "two", "b"]


def test_dangling_tool_calls_are_repaired_on_load(ctx):
    threads.save(
        ctx.run_id,
        "t",
        [
            {"role": "user", "content": "go"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}
                ],
            },
        ],
    )
    last = threads.load(ctx.run_id, "t")[-1]
    assert last["role"] == "tool" and last["tool_call_id"] == "c1"
    assert last["content"].startswith("ERROR: interrupted")


def test_every_step_is_saved_so_a_crash_loses_nothing(ctx):
    ping = ToolSpec("ping", "d", NoArgs, lambda c, a: ToolOutput("pong"))
    with pytest.raises(RuntimeError):
        go(ctx, Script(tool("ping"), RuntimeError("provider down")), tools=[ping], thread="t")
    assert [m["role"] for m in threads.load(ctx.run_id, "t")] == ["user", "assistant", "tool"]


def test_pixels_are_never_stored(ctx, tmp_path):
    img = tmp_path / "s2.png"
    Image.new("RGB", (40, 50), "#123456").save(img)
    show = ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", [img]))
    go(ctx, Script(tool("show"), say("done")), tools=[show], thread="t")
    raw = AgentThread.objects.get(run_id=ctx.run_id, key="t").messages
    assert "data:image" not in json.dumps(raw)
    assert "[picture removed" in json.dumps(raw)


def test_history_and_thread_are_exclusive(ctx):
    with pytest.raises(ValueError):
        go(ctx, Script(say("x")), thread="t", history=[{"role": "user", "content": "h"}])


def test_a_failed_first_call_does_not_leave_two_user_messages_in_a_row(ctx):
    with pytest.raises(RuntimeError):
        go(ctx, Script(RuntimeError("down")), "one", thread="t")
    ok = Script(say("a"))
    go(ctx, ok, "two", thread="t")
    assert [m["role"] for m in ok.seen[0]] == ["system", "user"]
    assert "one" in ok.seen[0][1]["content"] and "two" in ok.seen[0][1]["content"]
