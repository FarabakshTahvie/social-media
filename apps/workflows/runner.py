"""Runs a workflow in a background thread; every step becomes a RunEvent for the panel."""

import threading
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from apps.workflows import registry
from apps.workflows.events import emit
from apps.workflows.models import Run

_checkpointer = None
_lock = threading.Lock()


def workspace_root(run_id) -> Path:
    return Path(settings.MEDIA_ROOT) / "jobs" / str(run_id)


def get_checkpointer():
    """One shared checkpointer per process. Postgres in real use, memory in tests."""
    global _checkpointer
    with _lock:
        if _checkpointer is None:
            if settings.LANGGRAPH_CHECKPOINTER == "memory":
                _checkpointer = InMemorySaver()
            else:
                from langgraph.checkpoint.postgres import PostgresSaver
                from psycopg.rows import dict_row
                from psycopg_pool import ConnectionPool

                pool = ConnectionPool(
                    conninfo=settings.LANGGRAPH_CHECKPOINT_URL,
                    max_size=10,
                    open=True,
                    kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
                )
                _checkpointer = PostgresSaver(pool)
                _checkpointer.setup()  # creates the checkpoint tables (idempotent)
        return _checkpointer


def _set(run: Run, status: str, **fields):
    Run.objects.filter(pk=run.pk).update(status=status, **fields)


def execute(run_id, resume=None) -> None:
    """Start (resume=None) or continue (resume=<value>) a run until it ends or pauses."""
    run = Run.objects.get(pk=run_id)
    graph = registry.build(run.workflow, get_checkpointer())
    cfg = {"configurable": {"thread_id": run.thread_id, "run_id": str(run.id)}}
    _set(run, Run.Status.RUNNING)
    emit(run.id, "run", status="running", resumed=resume is not None)
    try:
        inp = Command(resume=resume) if resume is not None else run.input
        for mode, chunk in graph.stream(inp, cfg, stream_mode=["updates", "custom"]):
            if Run.objects.filter(pk=run.pk, status=Run.Status.CANCELLED).exists():
                emit(run.id, "run", status="cancelled")
                return
            if mode == "custom":
                emit(run.id, "custom", **(chunk if isinstance(chunk, dict) else {"value": chunk}))
                continue
            for node, update in chunk.items():
                if node == "__interrupt__":
                    emit(run.id, "interrupt", payload=[i.value for i in update])
                    _set(run, Run.Status.WAITING)
                    return
                emit(run.id, "node_end", node=node, keys=sorted((update or {}).keys()))
        final = graph.get_state(cfg).values
        _set(run, Run.Status.DONE, output=final.get("result", {}), finished_at=timezone.now())
        emit(run.id, "run", status="done")
    except Exception as exc:  # noqa: BLE001
        _set(
            run,
            Run.Status.FAILED,
            error=f"{type(exc).__name__}: {exc}"[:2000],
            finished_at=timezone.now(),
        )
        emit(run.id, "error", error=f"{type(exc).__name__}: {exc}"[:2000])


def start(run_id, resume=None) -> threading.Thread:
    t = threading.Thread(target=execute, args=(run_id, resume), daemon=True, name=f"run-{run_id}")
    t.start()
    return t


def start_chat(run_id, text: str, user_message_id=None) -> threading.Thread:
    from apps.workflows import orchestrator_chat

    t = threading.Thread(
        target=orchestrator_chat.run_turn,
        args=(run_id, text),
        kwargs={"user_message_id": user_message_id},
        daemon=True,
        name=f"chat-{run_id}",
    )
    t.start()
    return t
