"""Runs a workflow in a background thread; every step becomes a RunEvent for the panel."""

import threading
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from apps.workflows import registry
from apps.workflows.events import emit
from apps.workflows.models import Run

HEARTBEAT_EVERY_S = 15
HEARTBEAT_STALE_S = 90

_checkpointer = None
_lock = threading.Lock()
_threads: dict[str, threading.Thread] = {}
_chat_threads: dict[str, threading.Thread] = {}


def alive(run_id) -> bool:
    t = _threads.get(str(run_id))
    return bool(t and t.is_alive())


def chat_alive(run_id) -> bool:
    t = _chat_threads.get(str(run_id))
    return bool(t and t.is_alive())


def claim_for_worker(run_id) -> str:
    now = timezone.now()
    if Run.objects.filter(pk=run_id, status=Run.Status.QUEUED).update(
        status=Run.Status.RUNNING, heartbeat_at=now
    ):
        return "start"
    stale = now - timedelta(seconds=HEARTBEAT_STALE_S)
    if Run.objects.filter(
        Q(heartbeat_at__isnull=True) | Q(heartbeat_at__lt=stale),
        pk=run_id,
        status=Run.Status.RUNNING,
    ).update(heartbeat_at=now):
        return "continue"
    return "skip"


@contextmanager
def heartbeat(run_id, *, every_s: float = HEARTBEAT_EVERY_S):
    stop = threading.Event()

    def beat():
        try:
            while not stop.wait(every_s):
                try:
                    Run.objects.filter(pk=run_id).update(heartbeat_at=timezone.now())
                except Exception:  # noqa: BLE001
                    pass
        finally:
            connection.close()

    t = threading.Thread(target=beat, daemon=True, name=f"hb-{run_id}")
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join(5)


def is_orphan(run) -> bool:
    """Running/queued in DB without a live worker thread in this process (e.g. after server restart)."""
    if run.status not in (Run.Status.RUNNING, Run.Status.QUEUED):
        return False
    if run.workflow == "leads":
        if run.status == Run.Status.QUEUED:
            return False  # tick it re-enqueues
        stale = timezone.now() - timedelta(seconds=HEARTBEAT_STALE_S)
        return run.heartbeat_at is None or run.heartbeat_at < stale
    return not alive(run.id)  # slides etc.: unchanged


def heal_busy(run) -> bool:
    """Clear stale Run.busy when no chat thread is alive. Returns True if healed."""
    if run.busy and not chat_alive(run.id):
        Run.objects.filter(pk=run.pk).update(busy=False)
        run.busy = False
        return True
    return False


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


def _scrub_error(exc: Exception) -> str:
    from apps.workflows.guards import failure_text  # lazy: guards imports the models

    return failure_text(exc, "run", limit=2000)


def execute(run_id, resume=None, *, continue_: bool = False) -> None:
    """Start (resume=None), resume an interrupt (resume=<value>), or continue from checkpoint (continue_=True)."""
    run = Run.objects.get(pk=run_id)
    graph = registry.build(run.workflow, get_checkpointer())
    cfg = {"configurable": {"thread_id": run.thread_id, "run_id": str(run.id)}}
    if continue_:
        state = graph.get_state(cfg)
        if not state or not state.next:
            _set(
                run,
                Run.Status.FAILED,
                error="چک‌پوینتی برای ادامه نیست (با حافظه‌ی موقت شروع شده یا پاک شده)",
                finished_at=timezone.now(),
            )
            emit(run.id, "error", error="no checkpoint to continue from")
            return
    _set(run, Run.Status.RUNNING)
    emit(run.id, "run", status="running", resumed=resume is not None, continued=continue_)
    try:
        inp = None if continue_ else (Command(resume=resume) if resume is not None else run.input)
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
        if Run.objects.filter(pk=run.pk, status=Run.Status.CANCELLED).exists():
            emit(run.id, "run", status="cancelled")
            return
        _set(run, Run.Status.DONE, output=final.get("result", {}), finished_at=timezone.now())
        emit(run.id, "run", status="done")
    except Exception as exc:  # noqa: BLE001
        err_msg = _scrub_error(exc)
        _set(
            run,
            Run.Status.FAILED,
            error=err_msg,
            finished_at=timezone.now(),
        )
        emit(run.id, "error", error=err_msg)


def _wrap(fn, reg: dict, key: str, *a, **kw):
    try:
        fn(*a, **kw)
    finally:
        reg.pop(key, None)


def start(run_id, resume=None, *, continue_: bool = False) -> threading.Thread:
    t = threading.Thread(
        target=_wrap,
        args=(execute, _threads, str(run_id), run_id, resume),
        kwargs={"continue_": continue_},
        daemon=True,
        name=f"run-{run_id}",
    )
    _threads[str(run_id)] = t
    t.start()
    return t


def start_chat(run_id, text: str, user_message_id=None) -> threading.Thread:
    from apps.workflows import orchestrator_chat

    t = threading.Thread(
        target=_wrap,
        args=(orchestrator_chat.run_turn, _chat_threads, str(run_id), run_id, text),
        kwargs={"user_message_id": user_message_id},
        daemon=True,
        name=f"chat-{run_id}",
    )
    _chat_threads[str(run_id)] = t
    t.start()
    return t
