# فاز ۴ — اجرای LangGraph، رویدادها و تایم‌لاین زنده

**هدف:** یک «اجرا» (Run) با گراف LangGraph شروع شود، در پس‌زمینه برود، هر قدمش در پنل زنده دیده شود (تماس مدل، کلید، توکن، ابزار، فایل)، و بتواند روی `interrupt()` بایستد تا شما تایید کنید.
**پیش‌نیاز:** فازهای ۱ تا ۳. مدل‌های `workflows` در این فاز migrate می‌شوند.

## طراحی
- `Run`: وضعیت `queued/running/waiting_input/done/failed/cancelled`، ورودی، خروجی، خطا، سقف توکن. `thread_id` گراف = `str(run.id)`.
- `RunEvent`: خط زمانی append-only؛ پنل با `id > آخرین` می‌خواند. انواع: `run`, `node_end`, `custom`, `llm`, `tool_call`, `tool_result`, `file`, `render`, `asset`, `page`, `interrupt`, `error`. رویداد `llm` با `llm_call_id` به ردیف `LLMCall` (توکن و کلید) وصل است.
- `FileRevision`: هر نوشتن/ویرایش فایل با diff و متن کامل (برای نمایش و بازگشت).
- `Asset`: تصاویر (فاز ۵).
- **اجرا در thread**: `runner.start()`؛ چون state در `PostgresSaver` است، بعد از ری‌استارت هم با همان `thread_id` ادامه‌پذیر است.
- **تایید انسانی**: نود `approval` با `interrupt(payload)` می‌ایستد؛ پنل فرم تایید/رد (و ویرایش JSON سناریو) نشان می‌دهد؛ `Command(resume=...)` ادامه می‌دهد.
- **polling خودجایگزین**: به‌جای SSE، یک `div#slot` با `hx-trigger="every 1s" hx-swap="outerHTML"` هر بار رویدادهای جدید + poller بعدی را می‌گیرد؛ وقتی اجرا تمام یا متوقف شد، poller دیگر برنمی‌گردد. همزمان وضعیت و کارت مصرف با `hx-swap-oob` تازه می‌شوند.
- **نرم‌افزار گراف‌ها** با `registry.register("slug")`؛ `demo` همه‌ی الگوها را تمرین می‌کند (interrupt، resume، `Send` fan-out، reducer، رویداد custom).

## وظایف
1. مدل‌های `apps/workflows/models.py` (در این فاز `Asset` هم هست) و migrate.
2. `events.py`، `registry.py`، گراف `demo`، `runner.py`.
3. `apps/panel/api_runs.py` (DRF + سرو فایل‌های اجرا با همان قوانین Workspace) و مسیرهای `runs/…`.
4. قالب‌های اجراها: فهرست + شروع، جزئیات، تکه‌ی رویدادها، رویداد تکی (کارت‌های مخصوص هر نوع).
5. تست‌ها.

## کد مرجع
**`apps/workflows/models.py`**

```python
import uuid

from django.db import models


class Run(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        WAITING = "waiting_input"  # paused on interrupt()
        DONE = "done"
        FAILED = "failed"
        CANCELLED = "cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.CharField(max_length=60)
    title = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.QUEUED)
    input = models.JSONField(default=dict)
    output = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    token_budget = models.PositiveIntegerField(null=True, blank=True)
    busy = models.BooleanField(default=False)  # an orchestrator chat turn is running
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def thread_id(self) -> str:  # LangGraph checkpointer thread
        return str(self.id)


class RunEvent(models.Model):
    """Append-only timeline. Order by id; the panel polls/streams `id > last_id`."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="events")
    type = models.CharField(
        max_length=30
    )  # node_start node_end llm tool_call tool_result file render asset interrupt error
    agent = models.CharField(max_length=60, blank=True)
    node = models.CharField(max_length=60, blank=True)
    payload = models.JSONField(default=dict)
    llm_call_id = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["run", "id"])]


class FileRevision(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="revisions")
    path = models.CharField(max_length=300)
    agent = models.CharField(max_length=60, blank=True)
    before_sha = models.CharField(max_length=64, blank=True)
    after_sha = models.CharField(max_length=64)
    content = models.TextField()  # full text after the change (rollback + diff view)
    diff = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Asset(models.Model):
    """An image inside a run's workspace. Agents exchange `asset_id`, never bytes."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="assets")
    asset_id = models.CharField(max_length=20)  # img_ab12cd34
    path = models.CharField(max_length=300)  # relative to the workspace root
    sha256 = models.CharField(max_length=64)
    mime = models.CharField(max_length=40)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    source_url = models.URLField(max_length=1000)
    page_url = models.URLField(max_length=1000, blank=True)
    query = models.CharField(max_length=300, blank=True)
    caption = models.TextField(blank=True)
    alt = models.CharField(max_length=300, blank=True)
    meta = models.JSONField(default=dict, blank=True)  # dominant color, luminance, ...
    found_by = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "asset_id"], name="uniq_run_asset")]

    def brief(self) -> dict:
        """What agents get to see about an image (text only)."""
        return {
            "asset_id": self.asset_id,
            "path": self.path,
            "width": self.width,
            "height": self.height,
            "aspect": round(self.width / self.height, 3),
            "caption": self.caption,
            "alt": self.alt,
            "page_url": self.page_url,
            **self.meta,
        }


class RunMessage(models.Model):
    """The user <-> Orchestrator conversation about a finished run. Text only: images never live here."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10)  # user | assistant
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Skill(models.Model):
    """A reusable, versioned style/template package (files live in MEDIA_ROOT/skills/<slug>/vN/)."""

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(
        blank=True
    )  # WHEN to use it: this is what the Orchestrator reads
    created_at = models.DateTimeField(auto_now_add=True)

    def current(self):
        return self.versions.filter(status="approved").order_by("-number").first()


class SkillVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        APPROVED = "approved"
        REJECTED = "rejected"

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    changelog = models.TextField(blank=True)
    manifest = models.JSONField(default=dict)
    source_run = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["skill", "number"], name="uniq_skill_version")
        ]
```

**`apps/workflows/events.py`**

```python
from apps.workflows.models import RunEvent


def emit(run_id, type: str, *, agent: str = "", node: str = "", llm_call_id=None, **payload):
    return RunEvent.objects.create(
        run_id=run_id, type=type, agent=agent, node=node, llm_call_id=llm_call_id, payload=payload
    )
```

**`apps/workflows/registry.py`**

```python
"""workflow slug -> function(checkpointer) returning a compiled graph."""

from collections.abc import Callable

WORKFLOWS: dict[str, Callable] = {}


def register(slug: str):
    def deco(fn):
        WORKFLOWS[slug] = fn
        return fn

    return deco


def build(slug: str, checkpointer):
    from apps.workflows import graphs  # noqa: F401  (importing registers the graphs)

    if slug not in WORKFLOWS:
        raise KeyError(f"unknown workflow {slug!r}; known: {sorted(WORKFLOWS)}")
    return WORKFLOWS[slug](checkpointer)
```

**`apps/workflows/graphs/demo.py`**

```python
"""Tiny graph that exercises the whole runtime: interrupt, resume, fan-out, custom events."""

import operator
from typing import Annotated, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.workflows.registry import register


class State(TypedDict, total=False):
    topic: str
    scenario: dict
    reports: Annotated[list[dict], operator.add]  # reducer: parallel branches append
    result: dict


def plan(state):
    get_stream_writer()({"msg": "planning"})  # shows up as a 'custom' event in the panel
    return {"scenario": {"scenes": [{"id": f"s{i}"} for i in range(1, 4)]}}


def approval(state) -> Command:
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if decision.get("approved"):
        return Command(
            goto="dispatch", update={"scenario": decision.get("scenario", state["scenario"])}
        )
    return Command(goto="plan")


def dispatch(state):
    return {}


def fan_out(state):
    return [Send("build_slide", {"scene": s}) for s in state["scenario"]["scenes"]]


def build_slide(payload):
    return {"reports": [{"file": f"slides/{payload['scene']['id']}.html"}]}


def assemble(state):
    return {"result": {"slides": sorted(r["file"] for r in state["reports"])}}


@register("demo")
def build(checkpointer):
    g = StateGraph(State)
    for name, fn in [
        ("plan", plan),
        ("approval", approval),
        ("dispatch", dispatch),
        ("build_slide", build_slide),
        ("assemble", assemble),
    ]:
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "approval")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
```

**`apps/workflows/runner.py`**

```python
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
```

**`apps/panel/api_runs.py`**

```python
import mimetypes

from django.http import FileResponse, Http404
from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from apps.llm.models import LLMCall
from apps.workflows import runner
from apps.workflows.models import Asset, FileRevision, Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError


class RunSerializer(serializers.ModelSerializer):
    class Meta:
        model = Run
        fields = [
            "id",
            "workflow",
            "title",
            "status",
            "input",
            "output",
            "error",
            "token_budget",
            "created_at",
            "finished_at",
        ]
        read_only_fields = ["status", "output", "error", "created_at", "finished_at"]


class RunViewSet(viewsets.ModelViewSet):
    queryset = Run.objects.all()
    serializer_class = RunSerializer
    http_method_names = ["get", "post", "head", "options"]

    def perform_create(self, serializer):
        run = serializer.save()
        runner.start(run.id)

    @action(detail=True, methods=["get"])
    def events(self, request, pk=None):
        """Poll with ?after=<last event id>. LLM details are merged in by llm_call_id."""
        after = int(request.query_params.get("after", 0))
        evs = list(RunEvent.objects.filter(run_id=pk, id__gt=after)[:500])
        calls = {
            c.pk: c
            for c in LLMCall.objects.filter(
                pk__in=[e.llm_call_id for e in evs if e.llm_call_id]
            ).select_related("model", "key")
        }
        out = []
        for e in evs:
            row = {
                "id": e.id,
                "type": e.type,
                "agent": e.agent,
                "node": e.node,
                "payload": e.payload,
                "at": e.created_at,
            }
            c = calls.get(e.llm_call_id)
            if c:
                row["llm"] = {
                    "id": c.pk,
                    "model": c.model.display_name if c.model else "",
                    "key": c.key.label if c.key else "",
                    "attempt": c.attempt,
                    "in": c.input_tokens,
                    "out": c.output_tokens,
                    "reasoning": c.reasoning_tokens,
                    "cached": c.cached_tokens,
                    "latency_ms": c.latency_ms,
                    "cost_usd": float(c.cost_usd or 0),
                }
            out.append(row)
        run = Run.objects.get(pk=pk)
        return Response({"status": run.status, "events": out})

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        run = self.get_object()
        if run.status != Run.Status.WAITING:
            return Response({"error": f"run is {run.status}, not waiting_input"}, status=409)
        runner.start(run.id, resume=request.data.get("value", {}))
        return Response({"ok": True})

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        Run.objects.filter(pk=pk).exclude(status__in=["done", "failed"]).update(status="cancelled")
        return Response({"ok": True})

    @action(detail=True, methods=["get"])
    def files(self, request, pk=None):
        latest = {}
        for r in FileRevision.objects.filter(run_id=pk):
            latest[r.path] = r
        return Response(
            [
                {
                    "path": p,
                    "revisions": FileRevision.objects.filter(run_id=pk, path=p).count(),
                    "agent": r.agent,
                    "content": r.content,
                }
                for p, r in latest.items()
            ]
        )

    @action(detail=True, methods=["get"])
    def assets(self, request, pk=None):
        return Response(
            [
                {**a.brief(), "url": f"/panel/media/{pk}/{a.path}"}
                for a in Asset.objects.filter(run_id=pk)
            ]
        )


@api_view(["GET"])
def media(request, run_id, path):
    """Serve images/renders/files of one run. Same path rules as the agents' Workspace."""
    ws = Workspace(runner.workspace_root(run_id), SCOPES["orchestrator"])
    try:
        real, _ = ws.resolve(path)
    except WorkspaceError as exc:
        raise Http404(str(exc)) from exc
    if not real.is_file():
        raise Http404
    return FileResponse(
        open(real, "rb"),
        content_type=mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
```

### قالب‌ها
**`apps/panel/templates/panel/runs.html`**

```html
{% extends "panel/base.html" %}
{% block title %}اجراها{% endblock %}
{% block content %}
<div class="card bg-base-100 shadow mb-4"><div class="card-body">
  <h2 class="card-title">اجرای جدید</h2>
  <form class="grid md:grid-cols-4 gap-2" hx-post="{% url 'panel-run-create' %}" hx-target="#run-msg" hx-disabled-elt="find button">
    <select name="workflow" class="select select-bordered ltr">{% for w in workflows %}<option>{{ w }}</option>{% endfor %}</select>
    <input name="title" class="input input-bordered" placeholder="عنوان (اختیاری)">
    <input name="token_budget" type="number" class="input input-bordered" placeholder="سقف توکن (اختیاری)">
    <button class="btn btn-primary">شروع</button>
    <textarea name="input" class="textarea textarea-bordered md:col-span-4 ltr font-mono" rows="4">{"topic": "نمونه"}</textarea>
  </form>
  <div id="run-msg"></div>
</div></div>
<div class="card bg-base-100 shadow"><div class="card-body">
  <table class="table"><thead><tr><th>عنوان</th><th>workflow</th><th>وضعیت</th><th>زمان</th></tr></thead>
  <tbody>{% for r in runs %}<tr class="hover"><td><a class="link" href="{% url 'panel-run' r.pk %}">{{ r.title|default:r.pk|truncatechars:40 }}</a></td>
    <td class="ltr">{{ r.workflow }}</td><td><span class="badge">{{ r.status }}</span></td><td class="text-xs">{{ r.created_at|date:"m/d H:i" }}</td></tr>{% endfor %}</tbody></table>
</div></div>
{% endblock %}
```

**`apps/panel/templates/panel/run_detail.html`**

```html
{% extends "panel/base.html" %}
{% block title %}اجرا {{ run.workflow }}
<div class="card bg-base-100 shadow mt-6"><div class="card-body gap-3">
  <h2 class="card-title">گفتگو با Orchestrator</h2>
  <p class="text-sm opacity-70">می‌گویید «اسلاید ۳ عنوانش را کوچک‌تر کن»؛ Orchestrator خودش اسلاید را می‌بیند و به ویرایشگر دستور دقیق می‌دهد.</p>
  <div id="chat-log" class="space-y-3">
    {% for m in messages %}{% include "panel/_chat_msg.html" %}{% endfor %}
    <div id="chat-slot"></div>
  </div>
  {% if can_chat %}
  <form class="flex gap-2" hx-post="{% url 'panel-run-chat' run.pk %}" hx-target="#chat-slot" hx-swap="outerHTML" hx-disabled-elt="find button"
        hx-on::after-request="if(event.detail.successful) this.querySelector('textarea').value=''">
    <textarea name="message" class="textarea textarea-bordered flex-1" rows="2" placeholder="مثلاً: عنوان اسلاید ۲ بزرگ است، کوچکش کن" required></textarea>
    <button class="btn btn-primary">ارسال</button>
  </form>
  {% else %}<div class="alert alert-info text-sm">گفتگو بعد از پایان موفق ساخت فعال می‌شود.</div>{% endif %}
</div></div>
{% endblock %}
{% block content %}
<div class="flex flex-wrap items-center gap-3 mb-3">
  <h1 class="text-xl font-bold ltr">{{ run.workflow }}</h1><span class="opacity-70">{{ run.title }}</span>
  <span id="run-status" class="badge badge-lg">{{ run.status }}</span>
  <button class="btn btn-sm btn-error btn-outline mr-auto" hx-post="{% url 'panel-run-cancel' run.pk %}" hx-confirm="اجرا لغو شود؟" hx-swap="none">لغو</button>
</div>
<div id="run-usage" class="stats shadow bg-base-100 w-full mb-4 ltr">
  <div class="stat py-2"><div class="stat-title">LLM calls</div><div class="stat-value text-2xl">{{ usage.calls }}</div></div>
  <div class="stat py-2"><div class="stat-title">input tokens</div><div class="stat-value text-2xl">{{ usage.input }}</div></div>
  <div class="stat py-2"><div class="stat-title">output tokens</div><div class="stat-value text-2xl">{{ usage.output }}</div><div class="stat-desc">reasoning {{ usage.reasoning }} · cached {{ usage.cached }}</div></div>
  <div class="stat py-2"><div class="stat-title">cost (est.)</div><div class="stat-value text-2xl">${{ usage.cost_usd|floatformat:4 }}</div></div>
</div>
{% if run.error %}<div class="alert alert-error mb-3 ltr">{{ run.error }}</div>{% endif %}
<div id="timeline" class="space-y-2">
  <!-- Self-replacing poller: each response = new events + the next poller (or nothing when the run ended). -->
  <div id="slot" hx-get="{% url 'panel-run-events' run.pk %}?after=0" hx-trigger="load" hx-swap="outerHTML"></div>
</div>
{% endblock %}
```

**`apps/panel/templates/panel/_events.html`**

```html
{% for e in events %}{% include "panel/_event.html" %}{% endfor %}
<span id="run-status" class="badge badge-lg {% if run.status == 'done' %}badge-success{% elif run.status == 'failed' %}badge-error{% elif run.status == 'waiting_input' %}badge-warning{% endif %}" hx-swap-oob="true">{{ run.status }}</span>
<div id="run-usage" class="stats shadow bg-base-100 w-full mb-4 ltr" hx-swap-oob="true">
  <div class="stat py-2"><div class="stat-title">LLM calls</div><div class="stat-value text-2xl">{{ usage.calls }}</div></div>
  <div class="stat py-2"><div class="stat-title">input tokens</div><div class="stat-value text-2xl">{{ usage.input }}</div></div>
  <div class="stat py-2"><div class="stat-title">output tokens</div><div class="stat-value text-2xl">{{ usage.output }}</div><div class="stat-desc">reasoning {{ usage.reasoning }} · cached {{ usage.cached }}</div></div>
  <div class="stat py-2"><div class="stat-title">cost (est.)</div><div class="stat-value text-2xl">${{ usage.cost_usd|floatformat:4 }}</div></div>
</div>
{% if polling %}
<div id="slot" hx-get="{% url 'panel-run-events' run.pk %}?after={{ after }}" hx-trigger="every 1s" hx-swap="outerHTML"></div>
{% elif interrupt %}
<div id="slot" class="card bg-warning/10 border border-warning">
  <form class="card-body gap-2" hx-post="{% url 'panel-run-resume' run.pk %}" hx-target="#slot" hx-swap="outerHTML" hx-disabled-elt="find button">
    <h3 class="font-bold">منتظر تایید شماست</h3>
    {% if interrupt_images %}<div class="grid grid-cols-2 md:grid-cols-4 gap-2">{% for i in interrupt_images %}
      <figure><img class="rounded border" src="/panel/media/{{ i.run_id }}/{{ i.path }}" loading="lazy" alt="{{ i.caption }}"><figcaption class="text-xs ltr">{{ i.caption }}</figcaption></figure>{% endfor %}</div>{% endif %}
    <pre class="ltr text-xs overflow-auto max-h-72"><code class="language-json">{{ interrupt_json }}</code></pre>
    <input type="hidden" name="after" value="{{ after }}">
    {% if interrupt_kind == "approve_scenario" %}<textarea name="scenario" class="textarea textarea-bordered ltr font-mono text-xs" rows="5" placeholder="(اختیاری) سناریوی ویرایش‌شده به‌صورت JSON؛ خالی = همان سناریوی بالا"></textarea>{% endif %}
    <div class="flex gap-2">
      <button name="decision" value="approve" class="btn btn-success">تایید و ادامه</button>
      <button name="decision" value="reject" class="btn btn-outline">رد (برنامه‌ریزی دوباره)</button>
    </div>
  </form>
</div>
{% else %}<div id="slot"></div>{% endif %}
```

**`apps/panel/templates/panel/_event.html`**

```html
{% load panel_extras %}
{% if e.type == "llm" %}
<div class="card bg-base-100 shadow-sm border-s-4 border-primary"><div class="card-body p-3 gap-1">
  <div class="flex flex-wrap items-center gap-2 text-xs ltr">
    <span class="badge badge-primary">{{ e.agent|default:"llm" }}</span>
    {% if e.llm %}<span class="badge badge-outline">{{ e.llm.model.display_name }}</span><span>key: {{ e.llm.key.label }}</span><span>attempt {{ e.llm.attempt }}</span>{% if e.llm.effort %}<span class="badge badge-ghost">effort {{ e.llm.effort }}</span>{% endif %}
      <span>in {{ e.llm.input_tokens }} · out {{ e.llm.output_tokens }} · reasoning {{ e.llm.reasoning_tokens }} · cached {{ e.llm.cached_tokens }}</span><span>{{ e.llm.latency_ms }}ms</span>
      <button class="btn btn-xs btn-ghost" hx-get="{% url 'panel-call' e.llm.pk %}" hx-target="#modal-slot">جزئیات</button>{% endif %}
  </div>
  {% if e.payload.text %}<div class="markdown-body text-sm" data-md>{{ e.payload.text }}</div>{% endif %}
  {% if e.payload.tool_calls %}<div class="text-xs ltr opacity-70">→ tools: {{ e.payload.tool_calls|join:", " }}</div>{% endif %}
</div></div>
{% elif e.type == "tool_call" %}
<details class="collapse collapse-arrow bg-base-100 border border-base-300"><summary class="collapse-title text-sm py-2 min-h-0 ltr">🔧 {{ e.payload.tool }}</summary>
  <div class="collapse-content"><pre class="ltr text-xs"><code class="language-json">{{ e.payload.args|pretty }}</code></pre></div></details>
{% elif e.type == "tool_result" %}
<details class="collapse collapse-arrow bg-base-100 border {% if e.payload.ok %}border-base-300{% else %}border-error{% endif %}"><summary class="collapse-title text-sm py-2 min-h-0 ltr">{% if e.payload.ok %}✓{% else %}✗{% endif %} {{ e.payload.tool }} result</summary>
  <div class="collapse-content"><pre class="ltr text-xs whitespace-pre-wrap">{{ e.payload.text }}</pre></div></details>
{% elif e.type == "file" %}
<details class="collapse collapse-arrow bg-base-100 border border-base-300"><summary class="collapse-title text-sm py-2 min-h-0 ltr">📄 {{ e.payload.kind }} {{ e.payload.path }} ({{ e.payload.bytes }} B)</summary>
  <div class="collapse-content"><pre class="ltr text-xs"><code class="language-diff">{{ e.payload.diff }}</code></pre></div></details>
{% elif e.type == "render" %}
<div class="card bg-base-100 shadow-sm"><div class="card-body p-3">
  <div class="text-sm ltr">🖼 render {{ e.payload.path }}</div>
  <img class="max-h-96 rounded self-start" src="/panel/media/{{ run.pk }}/{{ e.payload.path }}" loading="lazy" alt="{{ e.payload.path }}">
  {% for i in e.payload.issues %}<div class="text-warning text-xs ltr">⚠ {{ i }}</div>{% endfor %}</div></div>
{% elif e.type == "asset" %}
<div class="card bg-base-100 shadow-sm"><div class="card-body p-3 flex-row gap-3 items-center">
  <img class="h-24 rounded" src="/panel/media/{{ run.pk }}/{{ e.payload.path }}" loading="lazy" alt="{{ e.payload.asset_id }}">
  <div class="text-xs ltr">{% if e.payload.chosen %}<span class="badge badge-success badge-sm">انتخاب‌شده</span> {% endif %}<b>{{ e.payload.asset_id }}</b> {{ e.payload.width }}×{{ e.payload.height }} · lum {{ e.payload.luminance }} · {{ e.payload.dominant_hex }}<br>{{ e.payload.caption }}<br><a class="link" href="{{ e.payload.page_url }}" target="_blank" rel="noopener noreferrer">source</a></div></div></div>
{% elif e.type == "find" %}
<div class="card bg-base-100 shadow-sm border-s-4 {% if e.payload.status == 'ok' %}border-success{% else %}border-warning{% endif %}"><div class="card-body p-3 gap-1 text-xs ltr">
  <div><b>🔎 image finder · {{ e.payload.key }}</b> <span class="badge badge-sm">{{ e.payload.status }}</span>
    {% if e.payload.verified %}<span class="badge badge-sm badge-success">vision ✓</span>{% endif %}</div>
  <div>queries: {{ e.payload.queries|join:" | " }}</div>
  <div>candidates {{ e.payload.candidates }} → downloaded {{ e.payload.downloaded }}{% if e.payload.asset_id %} → <b>{{ e.payload.asset_id }}</b>{% endif %}</div>
  {% if e.payload.reason %}<div class="opacity-70">{{ e.payload.reason }}</div>{% endif %}
  {% for pr in e.payload.problems %}<div class="text-warning">⚠ {{ pr }}</div>{% endfor %}
</div></div>
{% elif e.type == "error" %}<div class="alert alert-error ltr text-sm">{{ e.payload.error }}</div>
{% elif e.type == "interrupt" %}<div class="alert alert-warning text-sm">⏸ نیاز به تایید</div>
{% else %}<div class="text-xs opacity-70 ltr">• {{ e.type }}{% if e.payload.node or e.node %} {{ e.payload.node|default:e.node }}{% endif %}{% if e.payload.status %} {{ e.payload.status }}{% endif %}{% if e.payload.msg %} {{ e.payload.msg }}{% endif %}</div>
{% endif %}
```

### تست
**`tests/test_runner.py`**

```python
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
```

(در `apps/workflows/graphs/__init__.py` در این فاز فقط `from apps.workflows.graphs import demo` بگذار؛ بقیه‌ی import ها با فازهای بعد اضافه می‌شوند.)

## معیار پذیرش
- [ ] `test_runner.py` و تست `runs` در `test_panel_htmx.py` سبز.
- [ ] اجرای `demo` از پنل: تایم‌لاین زنده پر می‌شود، روی تایید می‌ایستد، با «تایید» تمام می‌شود، و poller بعد از پایان قطع می‌شود.
- [ ] **روی ماشین خودت (Postgres):** وسط اجرا سرور را بکش و دوباره بالا بیاور؛ run در `waiting_input` با `resume` ادامه پیدا کند (چک‌پوینت‌ها واقعاً در Postgres‌اند).
- [ ] `GET /panel/media/<run>/../../etc/passwd` برابر 404 است.

## دام‌ها
- `PostgresSaver` فقط با کانکشن `autocommit=True` و `row_factory=dict_row` درست `setup()` می‌شود (در `runner.get_checkpointer` رعایت شده).
- گره‌های موازی (`Send`) در threadهای جدا اجرا می‌شوند؛ هر گره باید `close_old_connections()` بزند وگرنه کانکشن Postgres نشت می‌کند (دکوراتور `node` در فاز ۷). تست‌های موازی باید `django_db(transaction=True)` باشند. روی SQLite، نوشتن هم‌زمان threadها با cache مشترک در حافظه «table is locked» می‌دهد (تست‌ها ناپایدار می‌شوند)؛ تنظیمات فاز ۰ برای SQLite فایل + WAL + busy-timeout می‌گذارد. روی Postgres این مشکل نیست.
- `interrupt()` گره را از اول اجرا می‌کند؛ پس قبل از `interrupt` هیچ کار پرهزینه یا غیرتکراری نکن.
