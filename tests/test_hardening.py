import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.llm import router
from apps.llm.errors import BudgetExceeded
from apps.llm.models import ApiKey, LLMCall, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows import runner
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db(transaction=True)


class Fake:
    def chat(self, **kw):
        return ChatResult(text="ok", usage=Usage(input_tokens=60, output_tokens=40))


@pytest.fixture
def setup(monkeypatch):
    call_command("seed_models")
    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g1", secret="AIzaTOPSECRET0001"
    )


def test_token_budget_stops_the_run_before_the_next_call(setup):
    run = Run.objects.create(workflow="t", token_budget=150)
    msgs = [{"role": "user", "content": "hi"}]
    router.generate("chat", msgs, run_id=run.id)  # 100 used
    router.generate("chat", msgs, run_id=run.id)  # 200 used (the budget is checked before a call)
    with pytest.raises(BudgetExceeded, match="200 of 150"):
        router.generate("chat", msgs, run_id=run.id)
    assert LLMCall.objects.count() == 2  # the third call never reached the provider


def test_runner_records_budget_exceeded_as_failed_run(setup, settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    run = Run.objects.create(workflow="slides", token_budget=150, input={"topic": "x"})
    # Make research exceed 150 tokens across calls: 1st call returns tool_call, 2nd returns final,
    # 3rd (generate_model for ResearchBrief) hits BudgetExceeded.
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="claude"), label="c1", secret="sk-ant-TOPSECRET0001"
    )
    from apps.llm.types import ToolCall

    n = {"i": 0}

    class ResearchFake:
        def chat(self, **kw):
            n["i"] += 1
            if n["i"] == 1:
                tc = ToolCall(id="c1", name="fs_list", arguments={})
                return ChatResult(
                    text="",
                    tool_calls=[tc],
                    usage=Usage(input_tokens=60, output_tokens=40),
                    assistant_message={
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "c1",
                                "type": "function",
                                "function": {"name": "fs_list", "arguments": "{}"},
                            }
                        ],
                    },
                )
            return ChatResult(text="notes", usage=Usage(input_tokens=60, output_tokens=40))

    monkeypatch.setitem(router.ADAPTERS, "openai_compat", ResearchFake())
    monkeypatch.setattr(slides_graph, "RENDERER", lambda *a, **k: None)
    # Use memory checkpointer cleanly and verify runner catches BudgetExceeded without fallback hiding it
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.FAILED
    assert "BudgetExceeded: token budget exhausted: 200 of 150" in run.error
    assert RunEvent.objects.filter(run=run, type="error").exists()


def test_cancel_stops_running_graph(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    run = Run.objects.create(workflow="demo", input={"topic": "x"})
    # Cancel during execution by marking status='cancelled' when the first chunk arrives.
    orig_emit = runner.emit

    def cancel_on_custom(rid, typ, **payload):
        orig_emit(rid, typ, **payload)
        if typ == "custom":
            Run.objects.filter(pk=rid).update(status=Run.Status.CANCELLED)

    monkeypatch.setattr(runner, "emit", cancel_on_custom)
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.CANCELLED
    assert RunEvent.objects.filter(run=run, type="run", payload__status="cancelled").exists()


def test_no_budget_means_unlimited(setup):
    run = Run.objects.create(workflow="t")
    for _ in range(3):
        router.generate("chat", [{"role": "user", "content": "hi"}], run_id=run.id)


def test_secret_never_lands_in_logs(setup):
    router.generate("chat", [{"role": "user", "content": "hi"}], agent="x")
    blob = json.dumps(list(LLMCall.objects.values()), default=str)
    blob += json.dumps(list(RunEvent.objects.values()), default=str)
    assert "TOPSECRET" not in blob


def test_cleanup_deletes_only_old_finished_workspaces(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    old = Run.objects.create(workflow="t", status="done")
    new = Run.objects.create(workflow="t", status="done")
    live = Run.objects.create(workflow="t", status="running")
    Run.objects.filter(pk__in=[old.pk, live.pk]).update(
        created_at=timezone.now() - timedelta(days=40)
    )
    for r in (old, new, live):
        (runner.workspace_root(r.id) / "assets").mkdir(parents=True)
        (runner.workspace_root(r.id) / "assets" / "a.jpg").write_bytes(b"x" * 10)
    call_command("cleanup_runs", "--days", "30", "--dry-run")
    assert runner.workspace_root(old.id).exists()
    call_command("cleanup_runs", "--days", "30")
    assert not runner.workspace_root(old.id).exists()
    assert runner.workspace_root(new.id).exists() and runner.workspace_root(live.id).exists()
    assert Run.objects.count() == 3  # rows (and their events) are kept
