import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.panel import flow
from apps.workflows import orchestrate, runner, threads
from apps.workflows.models import Run, RunMessage
from tests.agent_fakes import make_deck

pytestmark = pytest.mark.django_db


@pytest.fixture
def c(client, tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    client.started = []
    monkeypatch.setattr(
        runner, "start_chat", lambda run_id, text, user_message_id=None: client.started.append(text)
    )
    return client


HX = {"HTTP_HX_REQUEST": "true"}


def test_a_pending_plan_shows_the_card_and_keeps_the_composer_open(c):
    run = make_deck(2, approval="pending")
    html = c.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert "data-approval-card" in html and 'id="composer"' in html
    assert (
        flow.composer_state(
            Run.objects.create(workflow="slides", status=Run.Status.DONE), orphan=False
        )
        == "idle"
    )


def test_approving_with_edits_saves_the_plan_rewrites_the_design_and_tells_the_orchestrator(c):
    run = make_deck(2, approval="pending")
    res = c.post(
        reverse("panel-run-resume", args=[run.pk]),
        {"decision": "approve", "del-s2": "1", "pal-bg": "#112233"},
        **HX,
    )
    assert res.status_code == 200
    run.refresh_from_db()
    assert run.output["approval"]["status"] == "approved"
    assert [s["id"] for s in run.output["scenario"]["scenes"]] == ["s1"]
    assert "#112233" in (runner.workspace_root(run.id) / "slide-kit/design.css").read_text(
        encoding="utf-8"
    )
    msg = RunMessage.objects.get(run=run, role="user")
    assert "اسلاید s2 حذف شد" in msg.content and c.started == [msg.content]


def test_rejecting_keeps_the_plan_and_sends_only_the_feedback(c):
    run = make_deck(2, approval="pending")
    c.post(
        reverse("panel-run-resume", args=[run.pk]),
        {"decision": "reject", "feedback": "کوتاه‌تر"},
        **HX,
    )
    run.refresh_from_db()
    assert run.output["approval"] == {"status": "rejected", "feedback": "کوتاه‌تر"}
    assert len(run.output["scenario"]["scenes"]) == 2 and "عیناً" in c.started[0]


def test_answering_without_a_pending_card_or_with_a_broken_plan_is_refused(c):
    done = make_deck(1, approval="approved")
    assert (
        c.post(
            reverse("panel-run-resume", args=[done.pk]), {"decision": "approve"}, **HX
        ).status_code
        == 409
    )
    run = make_deck(1, approval="pending")
    assert (
        c.post(
            reverse("panel-run-resume", args=[run.pk]),
            {"decision": "approve", "scenario": "{oops"},
            **HX,
        ).status_code
        == 409
    )
    assert orchestrate.approval(run.id)["status"] == "pending" and c.started == []


@pytest.mark.parametrize("status", [Run.Status.FAILED, Run.Status.CANCELLED])
def test_continue_reopens_a_failed_or_cancelled_project_as_a_chat_turn(c, status):
    run = make_deck(1)
    Run.objects.filter(pk=run.pk).update(status=status, error="شبکه قطع شد")
    url = reverse("panel-run-continue", args=[run.pk])
    assert c.post(url, **HX).status_code == 409  # no conversation to continue yet
    threads.save(run.id, orchestrate.THREAD, [{"role": "user", "content": "x"}])
    assert c.post(url, **HX).status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.DONE and c.started == ["ادامه بده"]


def test_cancel_works_during_a_chat_turn_but_not_on_an_idle_project(c):
    run = make_deck(1)
    url = reverse("panel-run-cancel", args=[run.pk])
    c.post(url)
    assert Run.objects.get(pk=run.pk).status == Run.Status.DONE
    Run.objects.filter(pk=run.pk).update(busy=True)
    c.post(url)
    assert Run.objects.get(pk=run.pk).status == Run.Status.CANCELLED
