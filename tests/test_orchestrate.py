import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.workflows import builders, orchestrate, runner
from apps.workflows import orchestrator_chat as oc
from apps.workflows.agent_loop import Ctx
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import AgentThread, Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace
from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_deck, say, tool

pytestmark = pytest.mark.django_db(transaction=True)

PLAN = dict(
    title="آزمایش",
    scenes=[
        {"id": "s1", "role": "hook", "text": "سلام"},
        {"id": "s2", "role": "cta", "text": "خداحافظ"},
    ],
)


@pytest.fixture(autouse=True)
def env(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)


def ctx_for(run, **extra):
    root = runner.workspace_root(run.id)
    return Ctx(
        run.id,
        "orchestrator",
        Workspace(root, SCOPES["orchestrator"]),
        {"renderer": fake_renderer, **extra},
    )


def spec(name):
    return {t.name: t for t in orchestrate.tools()}[name]


@pytest.mark.parametrize(
    "status,needle", [("none", "not approved"), ("pending", "waiting"), ("rejected", "rejected")]
)
def test_costly_tools_refuse_until_the_user_approved(status, needle):
    run = make_deck(2, approval=status)
    cases = {
        "build_slides": builders.BuildSlidesArgs(scenes=[builders.BuildItem(scene="s1")]),
        "ask_image_agent": orchestrate.AskImageArgs(request="x"),
        "instruct_builder": orchestrate.InstructArgs(scene="s1", instruction="x"),
    }
    for name, args in cases.items():
        out = spec(name).fn(ctx_for(run), args).text
        assert out.startswith("ERROR") and needle in out


def test_request_approval_needs_a_plan_and_sets_pending():
    s = spec("request_approval")
    assert s.pauses
    empty = Run.objects.create(workflow="slides", input={})
    assert s.fn(ctx_for(empty), s.args(message="x")).text.startswith("ERROR")
    run = make_deck(1, approval="none")
    assert s.fn(ctx_for(run), s.args(message="طرح آماده است")).text == "طرح آماده است"
    assert orchestrate.approval(run.id)["status"] == "pending"


def test_changing_the_plan_asks_again_only_while_nothing_is_built():
    run = make_deck(2)  # approved
    pkg = ScenarioPackage(title="t2", scenes=[{"id": "s1", "text": "a"}])
    out = spec("set_plan").fn(ctx_for(run), pkg)
    assert orchestrate.approval(run.id)["status"] == "none" and "request_approval" in out.text
    orchestrate.set_approval(run.id, "approved")
    html = runner.workspace_root(run.id) / "slides/main/s1.html"
    html.parent.mkdir(parents=True, exist_ok=True)
    html.write_text(HTML, encoding="utf-8")
    pkg_new_bg = ScenarioPackage(
        title="t2",
        scenes=[{"id": "s1", "text": "a"}],
        design={"palette": {"bg": "#112233"}},
    )
    out2 = spec("set_plan").fn(ctx_for(run), pkg_new_bg)
    assert orchestrate.approval(run.id)["status"] == "approved"
    assert "render_slide" not in out2.text and "instruct_builder" in out2.text


def test_the_users_edits_in_the_card_become_a_short_message_and_are_applied():
    run = make_deck(2)
    old = run.output["scenario"]
    new = ScenarioPackage.model_validate(old).model_dump()
    new["scenes"] = [new["scenes"][0]]
    new["design"]["palette"]["bg"] = "#112233"
    msg = orchestrate.approval_message(old, new)
    assert (
        "اسلاید s2 حذف شد" in msg
        and "رنگ bg از #0f172a به #112233" in msg
        and msg.startswith("سناریو و طرح را")
    )
    assert orchestrate.approval_message(old, old).startswith("سناریو و طرح را بدون تغییر")
    orchestrate.apply_plan(run.id, new)
    css = (runner.workspace_root(run.id) / "slide-kit/design.css").read_text(encoding="utf-8")
    assert "#112233" in css
    assert "فقط این را عوض کن: کوتاه‌تر" in orchestrate.rejection_message("کوتاه‌تر")


def test_blind_qa_reports_findings_and_emits_a_qa_event():
    run = make_deck(2)
    root = runner.workspace_root(run.id)
    for sid in ("s1", "s2"):
        (root / "slides/main").mkdir(parents=True, exist_ok=True)
        (root / "slides/main" / f"{sid}.html").write_text(HTML, encoding="utf-8")
        fake_renderer(
            root, f"slides/main/{sid}.html", f"renders/main/{sid}.png", width=1080, height=1350
        )
    report = (
        '{"consistent": false, "summary": "s2 ناهماهنگ است", '
        '"findings": [{"scene_id": "s2", "severity": "blocker", "issue": "رنگ پس‌زمینه فرق دارد", "fix": "bg = var(--bg)"}]}'
    )
    out = spec("blind_qa").fn(ctx_for(run, generate=ByAgent({}, vision=report)), oc.NoArgs()).text
    assert "consistent: False" in out and "s2 [blocker]" in out and "can be wrong" in out
    assert RunEvent.objects.filter(run=run, type="qa", agent="qa").exists()


def test_cancel_during_a_chat_turn_stops_before_the_next_model_call_and_reopens_the_chat(
    monkeypatch,
):
    run = make_deck(1)
    calls = []

    def fake(profile, messages, **kw):
        calls.append(1)
        Run.objects.filter(pk=run.pk).update(status=Run.Status.CANCELLED)
        return tool("list_slides")

    monkeypatch.setattr("apps.llm.router.generate", fake)
    reply = oc.run_turn(run.id, "سلام", renderer=fake_renderer)
    run.refresh_from_db()
    assert len(calls) == 1 and reply == "کار متوقف شد."
    assert run.status == Run.Status.DONE and run.busy is False


def test_team_run_plans_waits_for_the_card_then_builds_in_the_same_conversation(
    monkeypatch, client
):
    orch = Script(
        tool("set_plan", **PLAN),
        tool("request_approval", message="طرح آماده است؛ بررسی کن."),
        tool("build_slides", scenes=[{"scene": "s1"}, {"scene": "s2"}]),
        say("دو اسلاید ساختم."),
    )

    def builder(sid):
        p = f"slides/main/{sid}.html"
        return Script(
            tool("fs_write", path=p, content=HTML), tool("render_slide", path=p), say("ساخته شد.")
        )

    fake = ByAgent({"orchestrator": orch, "builder:s1": builder("s1"), "builder:s2": builder("s2")})
    monkeypatch.setattr("apps.llm.router.generate", fake)
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda run_id, text, user_message_id=None: oc.run_turn(
            run_id, text, user_message_id=user_message_id
        ),
    )
    run = Run.objects.create(
        workflow="slides", input={"topic": "x", "canvas_mode": "auto", "files": [], "refs": []}
    )

    runner.execute(run.id)  # turn 1: plan, then stop at the card
    run.refresh_from_db()
    assert run.status == Run.Status.DONE and orchestrate.approval(run.id)["status"] == "pending"
    assert run.messages.get().content == "طرح آماده است؛ بررسی کن."
    assert not (runner.workspace_root(run.id) / "slides/main/s1.html").exists()

    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    res = client.post(
        reverse("panel-run-resume", args=[run.pk]), {"decision": "approve"}, HTTP_HX_REQUEST="true"
    )
    assert res.status_code == 200  # turn 2 ran inside the view (start_chat is synchronous here)

    run.refresh_from_db()
    assert orchestrate.approval(run.id)["status"] == "approved"
    assert set(AgentThread.objects.filter(run=run).values_list("key", flat=True)) == {
        "orchestrator",
        "builder:s1",
        "builder:s2",
    }
    assert orch.seen[2][1]["content"].startswith(
        "USER MESSAGE: x"
    )  # the SAME conversation: turn 1 is still there
    assert orch.seen[2][-1]["content"].startswith("سناریو و طرح را")
    assert [m.role for m in run.messages.all()] == ["assistant", "user", "assistant"]
    built = RunEvent.objects.filter(run=run, type="tool_result", payload__tool="build_slides").get()
    assert "BUILT WITHOUT ANY IMAGE FROM YOU: s1, s2" in built.payload["text"]
    assert run.output["slides"] == ["renders/main/s1.png", "renders/main/s2.png"]
