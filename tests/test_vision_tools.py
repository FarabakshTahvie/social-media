import pytest
from PIL import Image
from pydantic import ValidationError

from apps.llm.types import ChatResult, Usage
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Run
from apps.workflows.tools_media import LookArgs, look
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


def make_png(path, color="#223344"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (135, 169), color).save(path)
    return path


class Vision:
    """Fake generate: records every call and answers with a fixed text."""

    def __init__(self, text="s1: gold line on the right. s2: absent"):
        self.text, self.calls = text, []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.calls.append({"profile": profile, "messages": messages, "agent": agent})
        return ChatResult(text=self.text, usage=Usage(1, 1))


@pytest.fixture
def deck(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        output={
            "scenario": {
                "scenes": [
                    {"id": "s1", "role": "hook", "title": "الف", "text": "متن"},
                    {"id": "s2", "role": "body", "title": "ب", "text": "متن"},
                    {"id": "s3", "role": "cta", "title": "ج", "text": "متن"},
                ]
            }
        },
    )
    root = runner.workspace_root(run.id)
    make_png(root / "renders/main/s1.png")
    make_png(root / "renders/main/s2.png", "#445566")

    def ctx(**extra):
        return Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), extra)

    return ctx


def test_look_survives_a_generate_hook_that_is_present_but_none(deck, monkeypatch):
    fake = Vision("ok")
    monkeypatch.setattr("apps.llm.router.generate", fake)  # the real default must be used
    out = look(deck(generate=None), LookArgs(target="renders/main/s1.png", question="q?"))
    assert out.text == "ok"
    assert fake.calls[0]["profile"] == "vision"


def test_look_slide_also_survives_a_none_hook(deck, monkeypatch):
    fake = Vision("s1: fine")
    monkeypatch.setattr("apps.llm.router.generate", fake)
    out = oc.look_slide(deck(generate=None), oc.LookSlideArgs(scenes=["s1"], question="q"))
    assert out.text == "s1: fine"


def test_look_slide_asks_one_question_about_many_slides_in_a_single_call(deck):
    fake = Vision()
    out = oc.look_slide(
        deck(generate=fake),
        oc.LookSlideArgs(scenes=["s1", "s2", "s3"], question="is there a gold line?"),
    )
    assert len(fake.calls) == 1
    parts = fake.calls[0]["messages"][1]["content"]
    assert [p["text"] for p in parts if p["type"] == "text"] == [
        "is there a gold line?",
        "image: s1",
        "image: s2",
    ]
    assert [p["image_url"]["url"][:15] for p in parts if p["type"] == "image_url"] == [
        "data:image/jpeg"
    ] * 2
    assert "s1: gold line" in out.text and "no render yet: s3" in out.text
    assert fake.calls[0]["agent"] == "orchestrator:look"


def test_look_slide_unknown_scene_and_no_render(deck):
    fake = Vision()
    with pytest.raises(WorkspaceError):
        oc.look_slide(deck(generate=fake), oc.LookSlideArgs(scenes=["s9"], question="q"))
    out = oc.look_slide(deck(generate=fake), oc.LookSlideArgs(scenes=["s3"], question="q"))
    assert out.text.startswith("ERROR") and not fake.calls


def test_view_slide_attaches_pictures_and_also_saves_a_text_description(deck):
    fake = Vision("s1: heading top right; s2: one photo")
    ctx = deck(generate=fake)
    out = oc.view_slide(ctx, oc.ViewSlideArgs(scenes=["s1", "s2"]))
    base = ctx.workspace.root
    assert out.images == [base / "renders/main/s1.png", base / "renders/main/s2.png"]
    assert "picture of s1, s2 (attached to your next message)" in out.text
    assert "write what you see" in out.text
    assert "VISION NOTES" in out.text and "heading top right" in out.text
    assert fake.calls[0]["agent"] == "orchestrator:notes"


def test_a_failing_vision_model_never_breaks_view_slide(deck):
    def boom(*a, **k):
        raise RuntimeError("vision down")

    out = oc.view_slide(deck(generate=boom), oc.ViewSlideArgs(scenes=["s1"]))
    assert len(out.images) == 1 and "VISION NOTES" not in out.text
    assert oc.view_slide(deck(generate=boom), oc.ViewSlideArgs(scenes=["s3"])).text.startswith(
        "ERROR"
    )


def test_args_accept_the_old_single_scene_shape_and_reject_junk():
    assert oc.LookSlideArgs.model_validate({"scene": "s2", "question": "q"}).scenes == ["s2"]
    assert oc.ViewSlideArgs.model_validate({"scene": "s2"}).scenes == ["s2"]
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=["../etc"])
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=["a", "b", "c", "d", "e"])
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=[])
    with pytest.raises(ValidationError):
        oc.LookSlideArgs(scenes=[f"s{i}" for i in range(9)], question="q")
