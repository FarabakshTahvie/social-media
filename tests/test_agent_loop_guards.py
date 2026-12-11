import pytest
from PIL import Image
from pydantic import BaseModel

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


def call(n, name):
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=f"c{n}", name=name, arguments={})],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": "{}"}}
            ],
        },
    )


def done(text="done"):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    def __init__(self, *results):
        self.results, self.seen = list(results), []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.seen.append(list(messages))
        return self.results.pop(0)


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(run.id, "t", Workspace(tmp_path, SCOPES["orchestrator"]), {})


def go(ctx, script, *tools):
    return run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=list(tools),
        max_steps=10,
        generate=script,
    )


def results(ctx):
    return list(RunEvent.objects.filter(run_id=ctx.run_id, type="tool_result").order_by("id"))


def test_a_tool_with_a_system_fault_is_switched_off_after_two_in_a_row(ctx):
    ran = []

    def boom(c, a):
        ran.append(1)
        raise TypeError("'NoneType' object is not callable")

    script = Script(*[call(i, "boom") for i in range(4)], done())
    res = go(ctx, script, ToolSpec("boom", "d", NoArgs, boom))
    assert res.stopped == "final"
    assert len(ran) == 2  # the third and fourth call never ran
    rows = results(ctx)
    assert len(rows) == 4 and all(not r.payload["ok"] for r in rows)
    assert "TypeError" in rows[0].payload["text"] and "system fault" in rows[0].payload["text"]
    assert "switched off" in rows[2].payload["text"]
    assert "switched off" in rows[3].payload["text"]


def test_expected_tool_errors_never_switch_a_tool_off(ctx):
    ran = []

    def bad_path(c, a):
        ran.append(1)
        raise WorkspaceError("not found")

    go(
        ctx,
        Script(*[call(i, "bad") for i in range(4)], done()),
        ToolSpec("bad", "d", NoArgs, bad_path),
    )
    assert len(ran) == 4


def test_a_success_clears_the_fault_streak(ctx):
    outcomes = iter(["boom", "ok", "boom", "boom"])
    ran = []

    def flaky(c, a):
        ran.append(1)
        if next(outcomes) == "boom":
            raise RuntimeError("x")
        return ToolOutput("fine")

    go(
        ctx,
        Script(*[call(i, "flaky") for i in range(4)], done()),
        ToolSpec("flaky", "d", NoArgs, flaky),
    )
    assert len(ran) == 4  # without the reset the fourth call would be refused
    assert not any("switched off" in r.payload["text"] for r in results(ctx))


def test_image_turn_demands_notes_and_the_picture_is_gone_next_turn(ctx, tmp_path):
    img = tmp_path / "renders" / "s2.png"
    img.parent.mkdir(parents=True)
    Image.new("RGB", (40, 50), "#123456").save(img)

    def show(c, a):
        return ToolOutput("showing", [img])

    def plain(c, a):
        return ToolOutput("ok")

    script = Script(call(1, "show"), call(2, "plain"), done())
    go(ctx, script, ToolSpec("show", "d", NoArgs, show), ToolSpec("plain", "d", NoArgs, plain))

    image_turn = script.seen[1][-1]
    assert image_turn["role"] == "user" and isinstance(image_turn["content"], list)
    rule = image_turn["content"][0]["text"]
    assert rule.startswith("Attached images (this turn only)") and "BEFORE any tool call" in rule
    assert {"type": "text", "text": "image: s2"} in image_turn["content"]
    assert sum(p["type"] == "image_url" for p in image_turn["content"]) == 1

    after = script.seen[2]
    assert {"role": "user", "content": "[تصویر حذف شد]"} in after
    assert not any(
        isinstance(m.get("content"), list)
        and any(p.get("type") == "image_url" for p in m["content"])
        for m in after
    )
