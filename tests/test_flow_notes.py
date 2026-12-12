from html.parser import HTMLParser

import pytest
from django.template.loader import render_to_string

from apps.panel.flow import build_flow
from apps.workflows.models import Run, RunEvent, RunMessage

pytestmark = pytest.mark.django_db

REPORT = "اسلایدها آماده است و هیچ مشکلی ندارد. " * 12  # longer than the old 240-character limit


class Depth(HTMLParser):
    """How many <details> are open around the first text that contains `needle`."""

    def __init__(self, needle):
        super().__init__(convert_charrefs=True)
        self.needle, self.depth, self.at = needle, 0, None

    def handle_starttag(self, tag, attrs):
        self.depth += tag == "details"

    def handle_endtag(self, tag):
        self.depth -= tag == "details"

    def handle_data(self, data):
        if self.at is None and self.needle in data:
            self.at = self.depth


def ev(run, type, agent="", **payload):
    return RunEvent.objects.create(run=run, type=type, agent=agent, payload=payload)


def acts(run, agent, why):
    ev(run, "tool_call", agent, tool="list_slides", why=why, args={})
    ev(run, "tool_result", agent, tool="list_slides", ok=True, text="x")


def new_run():
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    ev(run, "step", label="گفتگو با Orchestrator")
    return run


def notes(flow):
    return [i for ph in flow.phases for ln in ph.lane_list for i in ln.items if i.kind == "note"]


def lanes_html(run):
    flow = build_flow(run)
    return render_to_string(
        "panel/_flow_lanes.html",
        {"run": run, "phase": flow.phases[-1], "flow": flow, "active": False},
    )


def test_the_final_reply_is_shown_once_as_the_message_not_as_a_second_note():
    run = new_run()
    acts(run, "orchestrator", "بررسی")
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    RunMessage.objects.create(run=run, role="assistant", content=REPORT)
    flow = build_flow(run)
    assert notes(flow) == []
    assert [b.text for b in flow.items if b.kind == "bubble" and b.role == "assistant"] == [REPORT]


def test_a_note_that_is_not_the_reply_stays_and_an_empty_lane_disappears():
    run = new_run()
    acts(run, "builder:s1", "ساخت")
    ev(run, "llm", "builder:s1", text="ساخته شد؛ چک‌ها سبز.", tool_calls=[])
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    RunMessage.objects.create(run=run, role="assistant", content=REPORT)
    flow = build_flow(run)
    assert [n.text for n in notes(flow)] == ["ساخته شد؛ چک‌ها سبز."]
    assert [ln.agent for ln in flow.phases[0].lane_list] == [
        "builder:s1"
    ]  # the orchestrator lane had nothing else


def test_a_long_report_is_open_and_complete_in_a_single_lane():
    run = new_run()
    acts(run, "orchestrator", "بررسی")
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    html = lanes_html(run)
    assert html.count("اسلایدها آماده است") == 12 and "data-md" in html
    p = Depth("اسلایدها آماده است")
    p.feed(html)
    assert p.at == 0  # not inside any <details>


def test_in_a_team_phase_the_reports_of_builders_stay_visible_outside_the_closed_lane():
    run = new_run()
    acts(run, "orchestrator", "هماهنگی")
    acts(run, "builder:s1", "ساخت")
    ev(run, "llm", "builder:s1", text="گزارش سازنده: عنوان بزرگ شد.", tool_calls=[])
    ev(run, "llm", "image", text="گزارش تصویر: یک عکس مناسب پیدا شد.", tool_calls=[])
    html = lanes_html(run)
    for needle in ("گزارش سازنده", "گزارش تصویر"):
        p = Depth(needle)
        p.feed(html)
        assert p.at == 0, needle
    assert html.count("<details") >= 2  # the actions are still folded away
