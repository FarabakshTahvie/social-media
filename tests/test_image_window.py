import base64
import io

import pytest
from PIL import Image
from pydantic import BaseModel

from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Run
from apps.workflows.workspace import SCOPES, Workspace
from tests.agent_fakes import Script, say, tool

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


def png(tmp_path, name, size=(40, 50)):
    p = tmp_path / f"{name}.png"
    Image.new("RGB", size, "#223344").save(p)
    return p


def viewer(paths):
    it = iter(paths)
    return ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", [next(it)]))


def pics(messages):
    return sum(
        p.get("type") == "image_url"
        for m in messages
        if isinstance(m["content"], list)
        for p in m["content"]
    )


def removed(messages):
    return sum(
        p.get("text", "").startswith("[picture removed")
        for m in messages
        if isinstance(m["content"], list)
        for p in m["content"]
    )


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(
        run.id,
        "t",
        Workspace(tmp_path, SCOPES["orchestrator"]),
        {"generate": lambda *a, **k: say("notes")},
    )


def go(ctx, script, paths, images):
    return run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=[viewer(paths)],
        max_steps=12,
        generate=script,
        images=images,
    )


def test_old_pictures_go_in_one_batch_and_the_prefix_before_them_never_changes(ctx, tmp_path):
    script = Script(*[tool("show") for _ in range(5)], say("done"))
    go(ctx, script, [png(tmp_path, f"p{i}") for i in range(5)], (4, 99))
    assert [pics(s) for s in script.seen] == [0, 1, 2, 3, 4, 2]  # no eviction until the 5th view
    for k in range(4):  # append-only while nothing is evicted: the provider cache keeps hitting
        assert script.seen[k + 1][: len(script.seen[k])] == script.seen[k]
    first = next(i for i, m in enumerate(script.seen[4]) if isinstance(m["content"], list))
    assert script.seen[5][:first] == script.seen[4][:first]
    assert script.seen[5][first] != script.seen[4][first]
    assert removed(script.seen[5]) == 3


def test_a_big_view_is_never_evicted_by_the_window(ctx, tmp_path):
    paths = [png(tmp_path, f"p{i}") for i in range(3)]
    show3 = ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", paths))
    script = Script(tool("show"), say("done"))
    run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=[show3],
        generate=script,
        images=(2, 99),
    )
    assert pics(script.seen[1]) == 3  # the 3 new pictures are kept even though the window is 2


def test_the_view_budget_blocks_pictures_but_keeps_the_tool(ctx, tmp_path):
    script = Script(*[tool("show") for _ in range(3)], say("done"))
    go(ctx, script, [png(tmp_path, f"p{i}") for i in range(3)], (5, 2))
    assert all("show" in names for names in script.tools)  # the tool never leaves the list
    texts = [m["content"] for m in script.seen[-1] if m["role"] == "tool"]
    assert "IMAGE LIMIT" not in texts[1] and "IMAGE LIMIT" in texts[2]
    assert pics(script.seen[-1]) == 2


def test_direct_pictures_are_sent_small(ctx, tmp_path):
    script = Script(tool("show"), say("done"))
    go(ctx, script, [png(tmp_path, "big", (2000, 1000))], (5, 20))
    url = next(
        p["image_url"]["url"]
        for m in script.seen[1]
        if isinstance(m["content"], list)
        for p in m["content"]
        if p.get("type") == "image_url"
    )
    assert max(Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).size) == 768


def test_every_image_tool_gets_a_saved_vision_note(ctx, tmp_path):
    seen_agents = []

    def notes(profile, messages, *, run_id=None, agent=""):
        seen_agents.append(agent)
        return say("a blue rectangle, top left")

    ctx.extra["generate"] = notes
    script = Script(tool("show"), say("done"))
    go(ctx, script, [png(tmp_path, "p0")], (5, 20))
    tool_text = next(m["content"] for m in script.seen[1] if m["role"] == "tool")
    assert "VISION NOTES" in tool_text and "a blue rectangle" in tool_text
    assert seen_agents == ["t:notes"]
