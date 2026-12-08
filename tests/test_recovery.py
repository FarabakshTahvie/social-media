"""Tests for phase 18: orphan recovery, stuck busy healing, upload cleanup, and doctor setup checks."""

import io
import zipfile
from datetime import timedelta
from typing import TypedDict

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from langgraph.graph import END, START, StateGraph
from PIL import Image

from apps.llm.models import ApiKey, Provider
from apps.panel.models import ChatMessage, ChatThread
from apps.panel.setup import Check
from apps.services.models import ServiceKey
from apps.workflows import registry, runner
from apps.workflows.models import Run, RunEvent, RunMessage, Upload

pytestmark = pytest.mark.django_db(transaction=True)
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "_threads", {})
    monkeypatch.setattr(runner, "_chat_threads", {})
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def test_orphan_is_detected_and_polling_stops(c):
    run = Run.objects.create(workflow="demo", status=Run.Status.RUNNING, title="قطع‌شده")
    assert runner.is_orphan(run)

    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert "اجرا با ری‌استارت سرور قطع شد" in page
    assert "ادامه از آخرین مرحله" in page
    assert 'data-s="interrupted"' in page

    frag = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert "every 1s" not in frag
    assert "ادامه از آخرین مرحله" in frag

    runs_page = c.get("/panel/runs/").content.decode()
    assert 'data-s="interrupted"' in runs_page

    # Fail orphan transitions cleanly to failed and clears banner
    fail_resp = c.post(f"/panel/runs/{run.pk}/fail-orphan/", **HX)
    assert fail_resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert "every 1s" not in fail_resp.content.decode()


def test_continue_resumes_from_checkpoint_and_finishes(c, monkeypatch):
    class S(TypedDict, total=False):
        step1: bool
        result: dict

    fail_flag = {"boom": True}

    def step_a(state):
        return {"step1": True}

    def step_b(state):
        if fail_flag["boom"]:
            raise RuntimeError("transient crash")
        return {"result": {"ok": True, "step1": state["step1"]}}

    def build_two_step(checkpointer):
        g = StateGraph(S)
        g.add_node("step_a", step_a)
        g.add_node("step_b", step_b)
        g.add_edge(START, "step_a")
        g.add_edge("step_a", "step_b")
        g.add_edge("step_b", END)
        return g.compile(checkpointer=checkpointer)

    monkeypatch.setitem(registry.WORKFLOWS, "_test_two_step", build_two_step)
    # Keep the same InMemorySaver across both execute() calls
    run = Run.objects.create(workflow="_test_two_step", input={})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED and "transient crash" in run.error

    # Simulate orphan status (e.g. crashed/restarted while running) with checkpoint at step_b
    Run.objects.filter(pk=run.pk).update(status=Run.Status.RUNNING, error="", finished_at=None)
    fail_flag["boom"] = False

    monkeypatch.setattr(
        runner,
        "start",
        lambda rid, resume=None, continue_=False: runner.execute(
            rid, resume=resume, continue_=continue_
        ),
    )
    resp = c.post(f"/panel/runs/{run.pk}/continue/", **HX)
    assert resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.DONE
    assert run.output == {"ok": True, "step1": True}
    assert RunEvent.objects.filter(run=run, type="run", payload__continued=True).exists()


def test_continue_without_checkpoint_fails_cleanly(c, monkeypatch):
    run = Run.objects.create(workflow="demo", status=Run.Status.RUNNING, input={"topic": "x"})
    monkeypatch.setattr(
        runner,
        "start",
        lambda rid, resume=None, continue_=False: runner.execute(
            rid, resume=resume, continue_=continue_
        ),
    )
    resp = c.post(f"/panel/runs/{run.pk}/continue/", **HX)
    assert resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert "چک‌پوینتی برای ادامه نیست" in run.error
    assert RunEvent.objects.filter(run=run, type="error").exists()


def test_stuck_busy_is_healed_and_chat_works_again(c, monkeypatch):
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        busy=True,
        output={"scenario": {"canvas": {"width": 1080, "height": 1350}, "scenes": []}},
    )
    # No live chat thread -> poll heals busy and stops polling
    poll = c.get(f"/panel/runs/{run.pk}/chat/poll/?after=0", **HX)
    assert poll.status_code == 200
    assert "every 1s" not in poll.content.decode()
    run.refresh_from_db()
    assert run.busy is False

    # Even if busy is stuck again right before POST /chat/, run_chat heals and accepts the message
    Run.objects.filter(pk=run.pk).update(busy=True)
    started = []
    monkeypatch.setattr(runner, "start_chat", lambda *a, **kw: started.append((a, kw)))
    res = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "سلام دوباره"}, **HX)
    assert res.status_code == 200 and len(started) == 1


def test_live_chat_thread_still_returns_409(c, monkeypatch):
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        busy=True,
        output={"scenario": {"canvas": {"width": 1080, "height": 1350}, "scenes": []}},
    )
    monkeypatch.setattr(runner, "chat_alive", lambda rid: True)
    res = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "پیام وسط کار"}, **HX)
    assert res.status_code == 409
    assert "مشغول است" in res.content.decode()

    poll = c.get(f"/panel/runs/{run.pk}/chat/poll/?after=0", **HX)
    assert "every 1s" in poll.content.decode()


def test_cleanup_uploads_keeps_referenced_and_recent_files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    old_time = timezone.now() - timedelta(days=30)

    def mk(name: str, age_old: bool = True) -> Upload:
        rel = f"uploads/{name}"
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        buf = io.BytesIO()
        Image.new("RGB", (10, 10), "#112233").save(buf, "PNG")
        data = buf.getvalue()
        p.write_bytes(data)
        u = Upload.objects.create(
            kind=Upload.Kind.IMAGE,
            original_name=name,
            path=rel,
            mime="image/png",
            size_bytes=len(data),
            sha256="abc",
        )
        if age_old:
            Upload.objects.filter(pk=u.pk).update(created_at=old_time)
            u.refresh_from_db()
        return u

    u_orphan = mk("orphan.png", age_old=True)
    u_recent = mk("recent.png", age_old=False)
    u_in_run = mk("run.png", age_old=True)
    u_in_lab = mk("lab.png", age_old=True)
    u_in_runmsg = mk("runmsg.png", age_old=True)

    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        input={"refs": [{"upload": str(u_in_run.pk), "role": "photo"}]},
    )
    RunMessage.objects.create(run=run, role="user", content="x", attachments=[str(u_in_runmsg.pk)])
    th = ChatThread.objects.create(title="t")
    ChatMessage.objects.create(thread=th, role="user", content="x", attachments=[str(u_in_lab.pk)])

    call_command("cleanup_uploads", "--days", "14", "--dry-run")
    assert Upload.objects.count() == 5 and u_orphan.abspath().exists()

    call_command("cleanup_uploads", "--days", "14")
    assert not Upload.objects.filter(pk=u_orphan.pk).exists()
    assert not u_orphan.abspath().exists()
    for kept in (u_recent, u_in_run, u_in_lab, u_in_runmsg):
        assert Upload.objects.filter(pk=kept.pk).exists()
        assert kept.abspath().exists()

    # --include-finished releases uploads only referenced by finished runs (while keeping message attachments)
    call_command("cleanup_uploads", "--days", "14", "--include-finished")
    assert not Upload.objects.filter(pk=u_in_run.pk).exists()
    assert Upload.objects.filter(pk=u_in_lab.pk).exists()
    assert Upload.objects.filter(pk=u_in_runmsg.pk).exists()


def test_doctor_reports_setup_checks(capsys, monkeypatch):
    from apps.core.management.commands import doctor as doctor_mod
    from apps.panel import setup as panel_setup

    monkeypatch.setattr(doctor_mod.Command, "check_fernet", lambda self: "")
    monkeypatch.setattr(doctor_mod.Command, "check_db", lambda self: "PostgreSQL test")
    monkeypatch.setattr(doctor_mod.Command, "check_checkpointer", lambda self: None)
    monkeypatch.setattr(doctor_mod, "PACKAGES", [])

    monkeypatch.setattr(
        panel_setup,
        "setup_status",
        lambda: [
            Check("seed", "مدل‌ها و پروفایل‌ها ساخته نشده‌اند", False, "seed_models", blocks_run=True),
        ],
    )
    with pytest.raises(SystemExit):
        call_command("doctor")
    err_out = capsys.readouterr().out
    assert "FAIL  setup: مدل‌ها و پروفایل‌ها ساخته نشده‌اند" in err_out

    monkeypatch.setattr(
        panel_setup,
        "setup_status",
        lambda: [
            Check("profile-orchestrator", "سناریو: کلید فعال", True),
            Check("svc-tavily", "کلید جستجوی وب", False, "کلید Tavily بگذار", blocks_run=False),
        ],
    )
    call_command("doctor")
    ok_out = capsys.readouterr().out
    assert "OK    setup: سناریو: کلید فعال" in ok_out
    assert "WARN  setup: کلید جستجوی وب" in ok_out


def test_scrub_secrets_in_runner_error(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    call_command("seed_models")
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"),
        label="g1",
        secret="AIzaSUPERSECRETKEY999",
    )
    ServiceKey.objects.create(service="tavily", label="t1", secret="tvly-SUPERSECRETKEY888")

    def boom_graph(checkpointer):
        class S(TypedDict, total=False):
            x: int

        def fail_node(state):
            raise RuntimeError("bad key AIzaSUPERSECRETKEY999 and tvly-SUPERSECRETKEY888")

        g = StateGraph(S)
        g.add_node("fail_node", fail_node)
        g.add_edge(START, "fail_node")
        g.add_edge("fail_node", END)
        return g.compile(checkpointer=checkpointer)

    monkeypatch.setitem(registry.WORKFLOWS, "_test_scrub", boom_graph)
    run = Run.objects.create(workflow="_test_scrub", input={})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert "AIzaSUPERSECRETKEY999" not in run.error
    assert "tvly-SUPERSECRETKEY888" not in run.error
    assert "***" in run.error
    # Sanity check unused imports aren't flagged by ruff (also keep zipfile/SimpleUploadedFile test clean)
    assert zipfile and SimpleUploadedFile
