import pytest
from django.contrib.auth.models import User

from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client, db):
    user = User.objects.create_user("staff", password="x", is_staff=True)
    client.force_login(user)
    return client


def test_chat_post_during_ask_user_resumes_with_answer(
    staff_client, monkeypatch, tmp_path, settings
):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", input={"topic": "x"}, status=Run.Status.WAITING)
    RunEvent.objects.create(
        run=run,
        type="interrupt",
        payload={"payload": [{"kind": "ask_user", "question": "فایل کو؟"}]},
    )
    started = {}

    def fake_start(run_id, resume=None, **kw):
        started["resume"] = resume

    monkeypatch.setattr("apps.panel.views.runner.start", fake_start)
    resp = staff_client.post(
        f"/panel/runs/{run.pk}/chat/", {"message": "الان فرستادم"}, HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.RUNNING
    assert started["resume"] == {"text": "الان فرستادم", "uploads": []}
    assert RunEvent.objects.filter(run=run, type="user_answer").exists()


def test_chat_post_during_scenario_approval_is_rejected(staff_client, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", input={"topic": "x"}, status=Run.Status.WAITING)
    RunEvent.objects.create(
        run=run,
        type="interrupt",
        payload={"payload": [{"kind": "approve_scenario", "scenario": {}}]},
    )
    resp = staff_client.post(
        f"/panel/runs/{run.pk}/chat/", {"message": "..."}, HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 409
