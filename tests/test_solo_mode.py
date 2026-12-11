import itertools
import json

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from apps.llm.models import ApiKey, Profile, Provider
from apps.llm.types import ChatResult, ToolCall, Usage
from apps.panel import flow, labels
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner, skill_runtime, solo
from apps.workflows.agent_loop import Ctx
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Run, RunEvent, RunMessage
from apps.workflows.render import RenderReport
from apps.workflows.tools_slides import init_workspace
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db(transaction=True)

HTML = (
    '<!doctype html><html lang="fa" dir="rtl"><head>'
    '<link rel="stylesheet" href="../../slide-kit/base.css">'
    '<link rel="stylesheet" href="../../slide-kit/design.css"></head>'
    '<body><div class="slide layout-hero-top"><h1>سلام</h1></div></body></html>'
)
IDS = itertools.count(1)


def tool(tool_name, **args):
    cid = f"c{next(IDS)}"
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=cid, name=tool_name, arguments=args)],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": cid,
                    "type": "function",
                    "function": {"name": tool_name, "arguments": json.dumps(args)},
                }
            ],
        },
    )


def say(text):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    def __init__(self, *results):
        self.results, self.calls = list(results), []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.calls.append(
            {
                "profile": profile,
                "agent": agent,
                "params": params,
                "messages": list(messages),
                "tools": {t["function"]["name"] for t in tools or []},
            }
        )
        return self.results.pop(0)


def fake_renderer(root, html_rel, out_rel, *, width, height, **kw):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", [], [])


@pytest.fixture(autouse=True)
def env(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)


def solo_run():
    return Run.objects.create(
        workflow="slides",
        input={
            "topic": "x",
            "agent_mode": "solo",
            "canvas_mode": "auto",
            "files": [],
            "refs": [],
        },
    )


def build_one_slide(monkeypatch):
    script = Script(
        tool("fs_write", path="slides/main/s1.html", content=HTML),  # refused: no plan yet
        tool("set_plan", title="آزمایش", scenes=[{"id": "s1", "role": "hook", "text": "سلام"}]),
        tool("fs_write", path="slides/main/s1.html", content=HTML),
        tool("render_slide", path="slides/main/s1.html"),
        say("یک اسلاید ساختم."),
    )
    monkeypatch.setattr("apps.llm.router.generate", script)
    run = solo_run()
    runner.execute(run.id)
    run.refresh_from_db()
    return run, script


def test_solo_run_is_built_by_one_agent_and_leaves_the_chat_open(monkeypatch):
    run, script = build_one_slide(monkeypatch)
    assert run.status == Run.Status.DONE, run.error
    assert run.output["slides"] == ["renders/main/s1.png"]
    assert run.output["failed"] == [] and run.output["attention"] == []
    assert run.output["scenario"]["scenes"][0]["id"] == "s1"
    assert run.messages.get().content == "یک اسلاید ساختم."
    assert flow.composer_state(run, orphan=False) == "idle"
    assert {c["agent"] for c in script.calls} == {solo.SOLO_AGENT}
    assert {c["profile"] for c in script.calls} == {solo.SOLO_PROFILE}
    assert script.calls[0]["params"] == {"max_tokens": solo.MAX_TOKENS}
    names = script.calls[0]["tools"]
    assert {
        "set_plan",
        "fs_write",
        "fs_edit",
        "render_slide",
        "find_image",
        "web_search",
        "read_document",
        "look_slide",
    } <= names
    assert not names & {"delegate_edit", "web_research", "ask_user"}
    first = RunEvent.objects.filter(run=run, type="tool_result").order_by("id").first()
    assert not first.payload["ok"] and "set_plan" in first.payload["text"]
    assert not RunEvent.objects.filter(run=run, type="interrupt").exists()


def test_a_later_message_goes_to_the_same_agent_with_history_and_plan(monkeypatch):
    run, _ = build_one_slide(monkeypatch)
    script = Script(
        tool("fs_edit", path="slides/main/s1.html", old_str="سلام", new_str="درود"),
        tool("render_slide", path="slides/main/s1.html"),
        say("عنوان عوض شد."),
    )
    monkeypatch.setattr("apps.llm.router.generate", script)
    msg = RunMessage.objects.create(run=run, role="user", content="عنوان را عوض کن")
    assert oc.run_turn(run.id, msg.content, user_message_id=msg.pk) == "عنوان عوض شد."
    sent = script.calls[0]["messages"]
    assert sent[0]["role"] == "system" and sent[-1]["role"] == "user"
    assert sent[1]["content"].startswith("USER MESSAGE: x")  # the first task is still in the thread
    assert any(m["role"] == "tool" for m in sent)  # and so are the tool results of the first build
    assert (
        sent[-1]["content"].startswith("عنوان را عوض کن")
        and "CURRENT PLAN" not in sent[-1]["content"]
    )
    assert {c["agent"] for c in script.calls} == {solo.SOLO_AGENT}
    html = runner.workspace_root(run.id) / "slides/main/s1.html"
    assert "درود" in html.read_text(encoding="utf-8")
    run.refresh_from_db()
    assert run.busy is False and run.output["slides"] == ["renders/main/s1.png"]


def test_set_plan_keeps_omitted_design_and_canvas_and_respects_a_fixed_canvas():
    run = Run.objects.create(workflow="slides", input={"agent_mode": "solo"})
    root = runner.workspace_root(run.id)
    init_workspace(root, {"width": 1080, "height": 1350})
    ctx = Ctx(run.id, "chat", Workspace(root, SCOPES["solo"]), {})
    scenes = [{"id": "s1", "text": "a"}]

    def saved():
        return Run.objects.get(pk=run.pk).output["scenario"]

    solo.set_plan(
        ctx,
        ScenarioPackage(
            title="t",
            scenes=scenes,
            canvas={"width": 1080, "height": 1080},
            design={"font_h1": 72},
        ),
    )
    solo.set_plan(ctx, ScenarioPackage(title="t2", scenes=scenes))
    assert saved()["canvas"] == {"width": 1080, "height": 1080}
    assert saved()["design"]["font_h1"] == 72
    ctx.extra["canvas_fixed"] = {"width": 1920, "height": 1080}
    solo.set_plan(
        ctx,
        ScenarioPackage(title="t3", scenes=scenes, canvas={"width": 1080, "height": 1920}),
    )
    assert saved()["canvas"] == {"width": 1920, "height": 1080}
    assert json.loads((root / "canvas.json").read_text()) == saved()["canvas"]
    assert "--fs-h1: 72px" in (root / "slide-kit/design.css").read_text(encoding="utf-8")


def test_cancel_stops_the_loop_before_the_next_model_call(monkeypatch):
    run = solo_run()
    calls = []

    def fake(profile, messages, **kw):
        calls.append(1)
        Run.objects.filter(pk=run.pk).update(status=Run.Status.CANCELLED)
        return tool("list_slides")

    monkeypatch.setattr("apps.llm.router.generate", fake)
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.CANCELLED and len(calls) == 1


def test_web_tools_are_capped_per_message(monkeypatch):
    monkeypatch.setattr("apps.services.clients.tavily_search", lambda *a, **k: [])
    spec = {t.name: t for t in solo.solo_tools()}["web_search"]
    ctx = Ctx(None, "chat", None, {})
    for _ in range(solo.MAX_WEB_CALLS):
        assert spec.fn(ctx, spec.args(query="q")).text == "no results"
    assert spec.fn(ctx, spec.args(query="q")).text.startswith("ERROR")


def test_new_project_form_stores_the_mode_and_needs_a_key_for_solo(client, monkeypatch):
    call_command("seed_models")
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    monkeypatch.setattr(runner, "start", lambda *a, **k: None)
    assert 'name="agent_mode"' in client.get(reverse("panel-home")).content.decode()

    url = reverse("panel-run-create")
    res = client.post(url, {"topic": "x", "agent_mode": "solo"}, HTTP_HX_REQUEST="true")
    assert "ایجنت Chat" in res.content.decode() and not Run.objects.exists()

    ApiKey.objects.create(
        provider=Provider.objects.get(slug="claude"), label="c", secret="sk-ant-test-123456"
    )
    res = client.post(url, {"topic": "x", "agent_mode": "solo"}, HTTP_HX_REQUEST="true")
    assert res.status_code == 204 and Run.objects.get().is_solo

    client.post(url, {"topic": "y"}, HTTP_HX_REQUEST="true")
    assert "agent_mode" not in Run.objects.get(title="y").input


def test_profile_role_labels_and_routing():
    call_command("seed_models")
    steps = Profile.objects.get(slug=solo.SOLO_PROFILE).steps.order_by("order")
    assert [s.model.slug for s in steps] == ["claude-sonnet-5-5", "gemini-3-6-flash"]
    assert "solo" in skill_runtime.ROLES
    assert labels.agent_label("chat:look") == "ایجنت Chat · پرسش بصری"
    assert slides_graph.route_agents({}) == "orchestrate"
    assert slides_graph.route_agents({"agent_mode": "solo"}) == "solo"
