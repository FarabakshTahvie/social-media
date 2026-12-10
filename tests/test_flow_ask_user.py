import pytest

from apps.panel.flow import build_flow
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


def test_ask_user_becomes_a_bubble_not_an_action():
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    RunEvent.objects.create(run=run, type="step", payload={"label": "برنامه‌ریزی"})
    RunEvent.objects.create(
        run=run,
        type="tool_call",
        agent="orchestrator:plan",
        payload={"tool": "ask_user", "why": "", "args": {"question": "فایل کو؟"}},
    )
    RunEvent.objects.create(
        run=run,
        type="tool_result",
        agent="orchestrator:plan",
        payload={"tool": "ask_user", "ok": True, "text": "فایل کو؟"},
    )
    RunEvent.objects.create(
        run=run, type="user_answer", agent="orchestrator:plan", payload={"text": "الان فرستادم"}
    )

    flow = build_flow(run)
    bubbles = [it for it in flow.items if it.kind == "bubble"]
    assert any(b.role == "assistant" and b.text == "فایل کو؟" for b in bubbles)
    assert any(b.role == "user" and b.text == "الان فرستادم" for b in bubbles)
    for phase in flow.phases:
        for lane in phase.lane_list:
            assert all(a.tool != "ask_user" for a in lane.actions)
