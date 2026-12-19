"""Run timeline -> flow: phases (by `step` events) > lanes (one per agent) > actions.

Rows are compact: title (the model's `why`), status, thumbnail. Args/results/diffs load lazily
(action_detail) when the user opens a row.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from apps.llm.models import LLMCall
from apps.panel import labels
from apps.workflows.models import Run, RunEvent

CHILD_TYPES = {"file", "render", "page", "asset"}
HIDDEN = {"run", "node_start", "node_end", "custom", "interrupt", "llm_internal"}
FINDER = "image_finder"


@dataclass
class Action:
    id: int
    agent: str
    tool: str
    title: str
    ok: bool | None = None  # None = هنوز اجرا می‌شود
    thumb: str = ""
    files: list[str] = field(default_factory=list)
    asset_id: str = ""
    at: datetime | None = None
    kind: str = "action"


@dataclass
class Note:
    id: int
    text: str
    kind: str = "note"


@dataclass
class QA:
    id: int
    payload: dict
    kind: str = "qa"


@dataclass
class Lane:
    agent: str
    label: str
    items: list = field(default_factory=list)

    @property
    def actions(self) -> list:
        return [i for i in self.items if i.kind == "action"]

    @property
    def running(self) -> bool:
        return any(i.ok is None for i in self.actions)


@dataclass
class Phase:
    id: int
    label: str
    at: datetime | None = None
    end: datetime | None = None
    lanes: dict[str, Lane] = field(default_factory=dict)
    kind: str = "phase"

    @property
    def lane_list(self) -> list[Lane]:
        return list(self.lanes.values())

    @property
    def single(self) -> bool:
        return len(self.lanes) <= 1

    @property
    def n_actions(self) -> int:
        return sum(len(lane.actions) for lane in self.lanes.values())

    @property
    def running(self) -> bool:
        return any(lane.running for lane in self.lanes.values())

    @property
    def seconds(self) -> int:
        return int((self.end - self.at).total_seconds()) if self.at and self.end else 0


@dataclass
class Bubble:
    id: str
    role: str
    text: str
    chips: list[str] = field(default_factory=list)
    at: datetime | None = None
    kind: str = "bubble"


@dataclass
class Failure:
    id: int
    text: str
    kind: str = "error"


@dataclass
class Flow:
    items: list = field(default_factory=list)
    phase_label: str = ""
    goal: str = ""

    @property
    def phases(self) -> list[Phase]:
        return [i for i in self.items if i.kind == "phase"]

    @property
    def last_phase_id(self) -> int:
        ph = self.phases
        return ph[-1].id if ph else 0


def build_flow(
    run: Run,
    *,
    assets: dict[str, str] | None = None,
    names: dict[str, str] | None = None,
) -> Flow:
    assets, names = assets or {}, names or {}
    flow = Flow()
    if run.workflow == "slides":
        inp = run.input or {}
        chips = [x["name"] for x in (*inp.get("files", []), *inp.get("refs", [])) if x.get("name")]
        flow.items.append(Bubble("topic", "user", inp.get("topic", ""), chips, run.created_at))

    rows = [(e.created_at, 0, e.id, e) for e in RunEvent.objects.filter(run=run).order_by("id")]
    rows += [(m.created_at, 1, m.id, m) for m in run.messages.all()]
    rows.sort(key=lambda r: r[:3])

    phase: Phase | None = None
    open_: dict[str, Action] = {}
    last_action: Action | None = None
    last_note: tuple[Phase, str, Note] | None = None

    def new_phase(label: str, ev_id: int, at: datetime) -> Phase:
        nonlocal phase, last_action
        phase = Phase(id=ev_id, label=label, at=at, end=at)
        flow.items.append(phase)
        open_.clear()
        last_action = None
        return phase

    def lane(agent: str, at: datetime) -> Lane:
        ph = phase or new_phase("ادامه", 0, at)
        key = agent or "-"
        if key not in ph.lanes:
            ph.lanes[key] = Lane(key, labels.agent_label(agent) if agent else "")
        return ph.lanes[key]

    for at, kind, _, obj in rows:
        if kind == 1:  # RunMessage: فاز جاری بسته می‌شود
            if obj.role == "assistant" and last_note:
                ph, key, note = last_note
                ln = ph.lanes.get(key)
                if ln and note in ln.items and obj.content.strip().startswith(note.text.strip()):
                    ln.items.remove(note)  # the same text is shown below as the reply itself
                    if not ln.items:
                        del ph.lanes[key]
            last_note = None
            phase, last_action = None, None
            open_.clear()
            chips = [names.get(str(x), str(x)) for x in (obj.attachments or [])]
            flow.items.append(Bubble(f"m{obj.id}", obj.role, obj.content, chips, at))
            continue
        e, p, t = obj, obj.payload or {}, obj.type
        if phase:
            phase.end = at
        if t == "step":
            new_phase(p.get("label", ""), e.id, at)
        elif t == "log":
            lane(e.agent, at).items.append(Note(e.id, p.get("text", "")))
        elif t == "error":
            flow.items.append(Failure(e.id, p.get("error", "")))
        elif t == "llm":  # پاسخ بدون ابزار = گزارش یا جواب نهایی ایجنت
            text = (p.get("text") or "").strip()
            if text and not p.get("tool_calls"):
                ln = lane(e.agent, at)
                note = Note(e.id, text)
                ln.items.append(note)
                last_note = (phase, ln.agent, note)
        elif t == "tool_call":
            args = p.get("args") or {}
            if p.get("tool") == "ask_user":
                flow.items.append(
                    Bubble(f"ask{e.id}", "assistant", args.get("question", ""), [], at)
                )
                continue
            a = Action(
                e.id,
                e.agent,
                p.get("tool", ""),
                labels.action_title(p.get("tool", ""), args, p.get("why", "")),
                at=at,
            )
            lane(e.agent, at).items.append(a)
            open_[e.agent] = last_action = a
        elif t == "tool_result":
            if p.get("tool") == "ask_user":
                continue
            a = open_.pop(e.agent, None)
            if a:
                a.ok = bool(p.get("ok"))
        elif t == "find":  # خط لوله‌ی تصویر: یک سطر، نه ابزار
            aid = p.get("asset_id") or ""
            a = Action(
                e.id,
                FINDER,
                "image_finder",
                f"جست‌وجوی تصویر برای «{p.get('key', '')}»",
                ok=p.get("status") == "ok",
                thumb=assets.get(aid, ""),
                asset_id=aid,
                at=at,
            )
            lane(FINDER, at).items.append(a)
            last_action = a
        elif t == "qa":
            lane(e.agent or "qa", at).items.append(QA(e.id, p))
        elif t == "skill_try":
            lane(e.agent, at).items.append(
                Note(e.id, f"تلاش {p.get('attempt')}: اختلاف {p.get('distance')}")
            )
        elif t == "skill_saved":
            lane(e.agent, at).items.append(Note(e.id, "اسکیل ذخیره شد"))
        elif t == "user_answer":
            flow.items.append(Bubble(f"ans{e.id}", "user", p.get("text", ""), [], at))
        elif t in CHILD_TYPES and e.agent != FINDER:
            a = open_.get(e.agent)
            if a and t == "file":
                a.files.append(p.get("path", ""))
            elif a and t in ("render", "asset"):
                a.thumb = p.get("path") or a.thumb
        # بقیه (HIDDEN و ناشناخته): نمایش داده نمی‌شوند

    flow.phase_label = flow.phases[-1].label if flow.phases else ""
    flow.goal = last_action.title if last_action else ""
    return flow


def composer_state(run: Run, *, orphan: bool) -> str:
    """orphan | waiting | running | idle | closed | failed | cancelled"""
    S = Run.Status
    if orphan:
        return "orphan"
    if run.status == S.WAITING:
        return "waiting"
    if run.status in (S.QUEUED, S.RUNNING) or run.busy:  # busy = نوبت چت در حال اجراست
        return "running"
    if run.status == S.DONE:
        return "idle" if run.workflow in ("slides", "resume", "landing") else "closed"
    return "failed" if run.status == S.FAILED else "cancelled"


def action_detail(run: Run, ev: RunEvent) -> dict:
    """جزئیات یک سطر (بارگذاری تنبل): ورودی، نتیجه، فرزندها (diff/رندر/تصویر) و تماس مدل."""
    p = ev.payload or {}
    if ev.type == "find":
        return {"find": p}
    result, children = None, []
    later = RunEvent.objects.filter(run=run, agent=ev.agent, id__gt=ev.id).order_by("id")[:80]
    for e in later:
        if e.type == "tool_result":
            result = e.payload or {}
            break
        if e.type == "tool_call":
            break
        if e.type in CHILD_TYPES and e.agent != FINDER:
            children.append(e)
    llm = (
        RunEvent.objects.filter(run=run, agent=ev.agent, type="llm", id__lt=ev.id)
        .order_by("-id")
        .first()
    )
    call = None
    if llm and llm.llm_call_id:
        call = LLMCall.objects.select_related("model", "key").filter(pk=llm.llm_call_id).first()
    return {
        "args": p.get("args"),
        "result": result,
        "children": children,
        "say": ((llm.payload or {}).get("text") or "") if llm else "",
        "call": call,
    }
