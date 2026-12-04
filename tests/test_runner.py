import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.workflows import runner
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def memory_checkpointer(settings, monkeypatch, tmp_path):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    # run inline instead of a thread so the test is deterministic
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))


def test_pause_resume_finish():
    run = Run.objects.create(workflow="demo", input={"topic": "x"})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == "waiting_input"
    types = list(RunEvent.objects.filter(run=run).values_list("type", flat=True))
    assert "interrupt" in types and "custom" in types
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done" and run.output == {
        "slides": ["slides/s1.html", "slides/s2.html", "slides/s3.html"]
    }


def test_unknown_workflow_fails_cleanly():
    run = Run.objects.create(workflow="nope")
    with pytest.raises(KeyError):  # build() fails before the try block: surfaced to the API layer
        runner.execute(run.id)


def test_runs_api_flow():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = APIClient()
    c.force_authenticate(u)
    r = c.post("/panel/api/runs/", {"workflow": "demo", "input": {"topic": "t"}}, format="json")
    assert r.status_code == 201
    rid = r.json()["id"]
    ev = c.get(f"/panel/api/runs/{rid}/events/").json()
    assert ev["status"] == "waiting_input"
    last = ev["events"][-1]["id"]
    assert (
        c.post(
            f"/panel/api/runs/{rid}/resume/", {"value": {"approved": True}}, format="json"
        ).status_code
        == 200
    )
    ev2 = c.get(f"/panel/api/runs/{rid}/events/?after={last}").json()
    assert ev2["status"] == "done" and all(e["id"] > last for e in ev2["events"])
    assert c.post(f"/panel/api/runs/{rid}/resume/", {"value": {}}, format="json").status_code == 409
    assert c.get(f"/panel/media/{rid}/../../etc/passwd").status_code == 404
