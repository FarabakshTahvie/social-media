import json

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from PIL import Image
from pydantic import ValidationError

from apps.llm.types import ChatResult, Usage
from apps.workflows import orchestrate, runner, tools_slides
from apps.workflows import orchestrator_chat as oc
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, FileRevision, Run, RunEvent, RunMessage
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}

SCENARIO = {
    "canvas": {"width": 1080, "height": 1350},
    "design": {"name": "calm"},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "برج میلاد", "text": "نماد تهران"},
        {"id": "s2", "role": "body", "title": "ارتفاع", "text": "۴۳۵ متر"},
    ],
}


def slide_html(title_px):
    return (
        f'<html lang="fa" dir="rtl"><body><div class="slide layout-text-center">'
        f'<h1 style="font-size:{title_px}px">عنوان</h1>%s</div></body></html>'
    )


@pytest.fixture
def deck(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides", status="done", output={"scenario": SCENARIO, "slides": []}
    )
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(
        root, {"width": 1080, "height": 1350}
    )  # as a real run does at its start
    for sid, extra in [("s1", '<img src="../../assets/img_cafe0001.jpg">'), ("s2", "")]:
        (root / "slides" / "main").mkdir(parents=True, exist_ok=True)
        (root / "slides" / "main" / f"{sid}.html").write_text(slide_html(84) % extra)
        (root / "renders" / "main").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (135, 169), "#334455").save(root / "renders" / "main" / f"{sid}.png")
        RunEvent.objects.create(
            run=run,
            type="render",
            agent="builder",
            payload={
                "path": f"renders/main/{sid}.png",
                "issues": ["outside canvas: h1"] if sid == "s2" else [],
                "blocked": [],
            },
        )
    (root / "assets").mkdir()
    Image.new("RGB", (40, 30), "red").save(root / "assets" / "img_cafe0001.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_cafe0001",
        path="assets/img_cafe0001.jpg",
        sha256="s",
        mime="image/jpeg",
        width=1600,
        height=1200,
        size_bytes=1,
        source_url="http://x",
        caption="Milad",
        meta={"luminance": 0.4},
    )
    FileRevision.objects.create(
        run=run,
        path="slides/main/s1.html",
        agent="builder:s1",
        after_sha="a",
        content="x",
        diff="+<img src=...>",
    )
    # make the s1 png newer than its html so s1 counts as freshly rendered
    import os

    t = max(os.stat(root / "slides" / "main" / f"{x}.html").st_mtime_ns for x in ("s1", "s2"))
    os.utime(root / "renders" / "main" / "s1.png", ns=(t + 1000, t + 1000))
    os.utime(root / "renders" / "main" / "s2.png", ns=(t + 1000, t + 1000))
    ctx = Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {})
    return run, root, ctx


def test_cards_tell_the_orchestrator_what_a_slide_is_about_without_seeing_it(deck):
    run, root, ctx = deck
    lst = oc.list_slides(ctx, oc.NoArgs()).text
    assert (
        "s1 [hook] status=ok" in lst
        and "s2 [body] status=needs_attention" in lst
        and "outside canvas" in lst
    )
    card = json.loads(oc.slide_card(ctx, oc.SceneArgs(scene="s1")).text)
    assert card["title"] == "برج میلاد" and card["status"] == "ok" and card["revisions"] == 1
    assert (
        card["assets_used"][0]["asset_id"] == "img_cafe0001"
        and card["assets_used"][0]["luminance"] == 0.4
    )
    assert card["recent_changes"][0]["by"] == "builder:s1"
    card2 = json.loads(oc.slide_card(ctx, oc.SceneArgs(scene="s2")).text)
    assert card2["assets_used"] == [] and card2["problems"] == ["outside canvas: h1"]
    assert "font-size:84px" in oc.read_slide(ctx, oc.SceneArgs(scene="s2")).text
    out = oc.view_slide(ctx, oc.ViewSlideArgs(scenes=["s2"]))
    assert out.images and out.images[0].name == "s2.png"


def test_scene_ids_are_validated_and_unknown_scenes_rejected(deck):
    _, _, ctx = deck
    with pytest.raises(ValidationError):
        oc.SceneArgs(scene="../etc")
    with pytest.raises(ValidationError):
        oc.SceneArgs(scene="S 1")
    from apps.workflows.workspace import WorkspaceError

    with pytest.raises(WorkspaceError, match="unknown scene"):
        oc.slide_card(ctx, oc.SceneArgs(scene="s9"))


def test_stale_html_is_reported_live(deck):
    run, root, ctx = deck
    import os

    t = os.stat(root / "renders" / "main" / "s1.png").st_mtime_ns
    os.utime(
        root / "slides" / "main" / "s1.html", ns=(t + 5000, t + 5000)
    )  # edited after its render
    assert "edited after the last render" in oc.list_slides(ctx, oc.NoArgs()).text


def reply(text="", calls=None):
    am = {"role": "assistant", "content": text or None}
    if calls:
        am["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            }
            for c in calls
        ]
    return ChatResult(
        text=text,
        tool_calls=calls or [],
        usage=Usage(input_tokens=10, output_tokens=5),
        assistant_message=am,
    )


def ok_renderer(root, html_rel, out_rel, *, width, height, **kw):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#556677").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


def test_failed_turn_still_answers_and_clears_busy(deck, monkeypatch):
    run, _, _ = deck

    def boom(*a, **k):
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(orchestrate, "turn", boom)
    reply_text = oc.run_turn(run.id, "سلام", renderer=ok_renderer)
    assert "خطا" in reply_text and "provider exploded" in reply_text
    run.refresh_from_db()
    assert run.busy is False and run.messages.count() == 2


def test_panel_chat_flow(deck, monkeypatch):
    run, root, _ = deck
    monkeypatch.setattr(
        orchestrate,
        "turn",
        lambda *a, **k: type("R", (), {"text": "انجام شد.", "stopped": "final"})(),
    )
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: oc.run_turn(
            rid, text, renderer=ok_renderer, user_message_id=user_message_id
        ),
    )
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert 'id="composer"' in page and 'hx-post="/panel/runs/' in page
    v = page.split('id="flow" class="flow" data-v="')[1].split('"')[0]
    tv = page.split('id="tree" class="tree" data-tv="')[1].split('"')[0]
    r = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "عنوان اسلاید ۲ را کوچک کن"}, **HX)
    html = r.content.decode()
    assert r.status_code == 200
    # the chat turn is a phase in the flow: its start label is there, and no composer form is swapped
    assert "گفتگو با Orchestrator" in html and 'id="composer"' not in html
    assert RunMessage.objects.filter(run=run, role="user").count() == 1  # no duplicate user bubble
    # the poller sees the new phase once the version moves and answers 204 when nothing changed
    frag = c.get(f"/panel/runs/{run.pk}/flow/", {"v": v, "tv": tv, "ap": ""}, **HX).content.decode()
    assert "گفتگو با Orchestrator" in frag and 'id="flow"' in frag and 'hx-swap-oob="true"' in frag
    v2 = frag.split('id="flow" class="flow" data-v="')[1].split('"')[0]
    assert c.get(
        f"/panel/runs/{run.pk}/flow/", {"v": v2, "tv": tv, "ap": ""}, **HX
    ).status_code in (
        204,
        200,
    )
    # not allowed while the run is unfinished
    run2 = Run.objects.create(workflow="slides", status="running")
    assert c.post(f"/panel/runs/{run2.pk}/chat/", {"message": "x"}, **HX).status_code == 409
