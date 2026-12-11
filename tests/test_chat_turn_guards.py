import pytest

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.panel import labels
from apps.workflows import orchestrate, prompts
from apps.workflows import orchestrator_chat as oc
from apps.workflows.models import Run, RunMessage

pytestmark = pytest.mark.django_db

SUMMARY = "دو اسلاید را دیدم؛ هنوز خط طلایی پیدا نشد؛ لطفاً بگو دقیقاً کدام قسمت است."


def test_a_chat_turn_that_runs_out_of_steps_still_answers_the_user(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(orchestrate, "MAX_STEPS", 3)
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        output={
            "scenario": {"scenes": [{"id": "s1", "role": "hook", "title": "الف", "text": "متن"}]}
        },
    )
    seen = []

    def fake(profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""):
        seen.append(tools is None)
        if tools is None:  # the finalize turn
            return ChatResult(
                text=SUMMARY,
                usage=Usage(1, 1),
                finish_reason="stop",
                assistant_message={"role": "assistant", "content": SUMMARY},
            )
        n = len(seen)
        return ChatResult(
            text="",
            tool_calls=[ToolCall(id=f"c{n}", name="list_slides", arguments={})],
            usage=Usage(1, 1),
            finish_reason="tool_calls",
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"c{n}",
                        "type": "function",
                        "function": {"name": "list_slides", "arguments": "{}"},
                    }
                ],
            },
        )

    reply = oc.run_turn(run.id, "خط طلایی را پیدا کن", renderer=lambda *a, **k: None, generate=fake)
    assert reply == SUMMARY
    assert len(seen) == 4 and seen.count(True) == 1  # 3 steps + one finalize turn
    assert RunMessage.objects.filter(run=run, role="assistant").last().content == SUMMARY
    run.refresh_from_db()
    assert run.busy is False


def test_prompt_teaches_the_memory_rules_without_reopening_code_access():
    p = prompts.ORCHESTRATOR
    for needle in ("NOT MEMORY", "look_slide", "STOP and ask", "system fault"):
        assert needle in p
    assert "read_slide" not in p


def test_slide_tools_take_several_scenes_and_read_slide_stays_hidden():
    tools = {t.name: t for t in oc.CHAT_TOOLS}
    for name in ("view_slide", "look_slide"):
        props = tools[name].schema()["function"]["parameters"]["properties"]
        assert props["scenes"]["type"] == "array" and "scene" not in props
    assert "read_slide" not in tools


def test_labels_for_the_new_vision_calls():
    assert labels.agent_label("orchestrator:notes") == "ارکستراتور · یادداشت بصری"
    assert labels.agent_label("orchestrator:look") == "ارکستراتور · پرسش بصری"
