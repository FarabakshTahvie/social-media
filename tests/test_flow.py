import pytest

from apps.panel import flow as F
from apps.workflows.events import emit, step
from apps.workflows.models import Run, RunMessage


@pytest.mark.django_db
def test_phases_lanes_actions_and_goal():
    run = Run.objects.create(workflow="slides", input={"topic": "قهوه", "files": [], "refs": []})
    step(run.id, "خواندن ورودی‌ها و برنامه‌ریزی")
    a = emit(
        run.id,
        "tool_call",
        agent="orchestrator:plan",
        tool="read_document",
        why="خواندن سند برای یافتن عددها",
        args={"id": "u1"},
    )
    emit(
        run.id, "tool_result", agent="orchestrator:plan", tool="read_document", ok=True, text="..."
    )
    step(run.id, "ساخت اسلایدها")
    emit(
        run.id,
        "tool_call",
        agent="builder:s1",
        tool="fs_write",
        why="",
        args={"path": "slides/main/s1.html"},
    )
    emit(
        run.id,
        "file",
        agent="builder:s1",
        path="slides/main/s1.html",
        kind="write",
        bytes=10,
        diff="+",
    )
    emit(
        run.id, "tool_call", agent="builder:s2", tool="render_slide", why="رندر اسلاید دوم", args={}
    )
    emit(run.id, "find", agent="image_finder", key="s1", status="ok", asset_id="img_aaaa0000")

    f = F.build_flow(run, assets={"img_aaaa0000": "assets/img_aaaa0000.jpg"})
    assert [i.kind for i in f.items][:3] == ["bubble", "phase", "phase"]
    p1, p2 = f.phases
    act = p1.lanes["orchestrator:plan"].actions[0]
    assert act.title == "خواندن سند برای یافتن عددها" and act.ok is True and act.id == a.id
    assert not p2.single and p2.running
    b1 = p2.lanes["builder:s1"].actions[0]
    assert (
        b1.title.startswith("نوشتن فایل") and b1.files == ["slides/main/s1.html"] and b1.ok is None
    )
    assert p2.lanes["image_finder"].actions[0].thumb == "assets/img_aaaa0000.jpg"
    assert f.phase_label == "ساخت اسلایدها" and f.goal.startswith("جست‌وجوی تصویر")


@pytest.mark.django_db
def test_message_closes_phase_and_detail_is_lazy():
    run = Run.objects.create(workflow="slides", status="done", output={"scenario": {"scenes": []}})
    step(run.id, "گفتگو با Orchestrator")
    c = emit(
        run.id,
        "tool_call",
        agent="orchestrator",
        tool="delegate_edit",
        why="کوچک کردن تیتر",
        args={"scene": "s2"},
    )
    emit(
        run.id,
        "file",
        agent="orchestrator",
        path="slides/main/s2.html",
        kind="edit",
        bytes=5,
        diff="-a\n+b",
    )
    emit(run.id, "tool_result", agent="orchestrator", tool="delegate_edit", ok=True, text="ok")
    emit(run.id, "tool_call", agent="orchestrator", tool="view_slide", why="دیدن نتیجه", args={})
    RunMessage.objects.create(run=run, role="assistant", content="تیتر کوچک شد")
    f = F.build_flow(run)
    assert f.items[-1].kind == "bubble" and f.items[-1].role == "assistant"
    d = F.action_detail(run, run.events.get(pk=c.pk))
    assert d["args"] == {"scene": "s2"} and d["result"]["ok"] is True
    assert [e.type for e in d["children"]] == ["file"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status,busy,orphan,output,expected",
    [
        ("running", False, True, {}, "orphan"),
        ("waiting_input", False, False, {}, "waiting"),
        ("running", False, False, {}, "running"),
        ("done", True, False, {"scenario": {}}, "running"),
        ("done", False, False, {"scenario": {}}, "idle"),
        ("done", False, False, {}, "closed"),
        ("failed", False, False, {}, "failed"),
        ("cancelled", False, False, {}, "cancelled"),
    ],
)
def test_composer_state(status, busy, orphan, output, expected):
    run = Run.objects.create(workflow="slides", status=status, busy=busy, output=output)
    assert F.composer_state(run, orphan=orphan) == expected
