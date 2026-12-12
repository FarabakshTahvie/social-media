import logging

import pytest

from apps.llm.models import ApiKey, Provider
from apps.workflows import guards, solo
from tests.agent_fakes import Script, fake_renderer, make_deck, say

pytestmark = pytest.mark.django_db


def test_failure_text_names_the_project_line_and_hides_stored_keys(caplog):
    caplog.set_level(logging.ERROR)
    ApiKey.objects.create(
        provider=Provider.objects.create(slug="p", name="p", kind="openai_compat"),
        label="k",
        secret="«redacted:sk-…»",
    )

    def where_it_fails():
        raise RuntimeError("provider said «redacted:sk-…» is bad")

    try:
        where_it_fails()
    except RuntimeError as exc:
        text = guards.failure_text(exc, "t")
    assert text.splitlines()[0].startswith("RuntimeError:")
    assert "tests/test_failure_reports.py" in text and "in where_it_fails" in text
    assert "«redacted:sk-…»" not in text and "«redacted:sk-…»" not in caplog.text
    assert "Traceback" in caplog.text  # the console shows the whole path


def test_a_finished_turn_is_not_lost_when_the_bookkeeping_after_it_fails(monkeypatch, caplog):
    caplog.set_level(logging.ERROR)
    run = make_deck(1)  # output holds a plan and an approved state

    def boom(run_id):
        raise UnicodeEncodeError("charmap", "x", 0, 1, "character maps to <undefined>")

    monkeypatch.setattr(solo, "_snapshot", boom)
    res = solo.chat_turn(run, "سلام", renderer=fake_renderer, generate=Script(say("کار تمام شد")))
    assert res.text == "کار تمام شد"
    run.refresh_from_db()
    assert run.output["approval"]["status"] == "approved" and run.output["scenario"]["scenes"]
    assert "UnicodeEncodeError" in caplog.text and "snapshot of run" in caplog.text
    assert solo.safe_snapshot(run.id)["scenario"][
        "scenes"
    ]  # still never raises, still returns the saved plan
