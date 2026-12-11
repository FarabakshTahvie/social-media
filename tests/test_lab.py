"""Tests for phase 15: Model Lab history, sticky key, attachments, stale cache modal, and project chat attachments."""

import io
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from PIL import Image

from apps.llm import router
from apps.llm.models import ApiKey, LLMCall, Profile, Provider
from apps.llm.types import ChatResult, Usage
from apps.panel.models import ChatMessage, ChatThread
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner, tools_slides
from apps.workflows.models import Asset, Run, RunMessage, Upload
from apps.workflows.render import RenderReport

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def _png_bytes(color="#cc5522"):
    buf = io.BytesIO()
    Image.new("RGB", (80, 60), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def c(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


@pytest.fixture
def fake_adapter(monkeypatch):
    calls = []

    class Fake:
        def __init__(self, *, text="پاسخ مدل", in_tok=20, out_tok=10):
            self.text = text
            self.in_tok = in_tok
            self.out_tok = out_tok

        def chat(self, *, provider, api_key, model, messages, tools, params, timeout):
            calls.append(
                {
                    "provider": provider.slug,
                    "api_key": api_key,
                    "model": model.slug,
                    "messages": messages,
                }
            )
            return ChatResult(
                text=self.text,
                usage=Usage(input_tokens=self.in_tok, output_tokens=self.out_tok),
            )

    fake = Fake()
    monkeypatch.setitem(router.ADAPTERS, "gemini", fake)
    monkeypatch.setitem(router.ADAPTERS, "openai_compat", fake)
    return fake, calls


def _new_thread(c, profile="chat"):
    r = c.post("/panel/lab/new/", {"profile": profile}, **HX)
    assert r.status_code == 204
    return r["HX-Redirect"]


def test_thread_history_survives_reload_and_orders_messages(c, fake_adapter):
    _, calls = fake_adapter
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    url = _new_thread(c, "chat")
    c.post(f"{url}send/", {"message": "سلام اول"}, **HX)
    c.post(f"{url}send/", {"message": "پرسش دوم"}, **HX)

    page = c.get(url).content.decode()
    assert "سلام اول" in page and "پرسش دوم" in page
    assert page.index("سلام اول") < page.index("پرسش دوم")
    # Second request sends full prior history in order
    assert [m["content"] for m in calls[1]["messages"]] == [
        "سلام اول",
        "پاسخ مدل",
        "پرسش دوم",
    ]
    # Rename & delete work
    thread = ChatThread.objects.get()
    rn = c.post(f"/panel/lab/{thread.pk}/rename/", {"title": "عنوان جدید"}, **HX)
    assert rn.status_code == 200 and "عنوان جدید" in rn.content.decode()
    dl = c.post(f"/panel/lab/{thread.pk}/delete/", **HX)
    assert dl.status_code == 204 and not ChatThread.objects.exists()


def test_lab_uses_one_key_per_thread_across_turns(c, fake_adapter):
    _, calls = fake_adapter
    g = Provider.objects.get(slug="gemini")
    ApiKey.objects.create(provider=g, label="g1", secret="sec-one")
    ApiKey.objects.create(provider=g, label="g2", secret="sec-two")
    url = _new_thread(c, "chat")
    for i in range(4):
        r = c.post(f"{url}send/", {"message": f"msg {i}"}, **HX)
        assert r.status_code == 200
    assert len({x["api_key"] for x in calls}) == 1
    assert LLMCall.objects.filter(agent="lab", ok=True).count() == 4


def test_attachment_goes_as_image_part_every_turn_with_identical_bytes(c, fake_adapter):
    _, calls = fake_adapter
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    up_r = c.post(
        "/panel/uploads/",
        {
            "file": SimpleUploadedFile("pic.png", _png_bytes(), content_type="image/png"),
            "field": "upload",
        },
        **HX,
    )
    assert up_r.status_code == 200
    uid = str(Upload.objects.get().pk)

    url = _new_thread(c, "vision")
    r1 = c.post(f"{url}send/", {"message": "این چیه؟", "upload": [uid]}, **HX)
    assert r1.status_code == 200
    r2 = c.post(f"{url}send/", {"message": "رنگش چیه؟"}, **HX)
    assert r2.status_code == 200

    first_msg_turn1 = calls[0]["messages"][0]
    first_msg_turn2 = calls[1]["messages"][0]
    assert first_msg_turn1["content"][1]["type"] == "image_url"
    assert first_msg_turn1["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert first_msg_turn1 == first_msg_turn2


def test_image_to_non_vision_first_step_is_blocked_before_calling(c, fake_adapter):
    _, calls = fake_adapter
    # Create a text-only model + profile
    p = Provider.objects.get(slug="deepseek")
    from apps.llm.models import LLMModel, ProfileStep

    m = LLMModel.objects.create(
        provider=p,
        slug="text-only-m",
        display_name="TextOnly",
        model_id="text-only",
        supports_vision=False,
    )
    prof = Profile.objects.create(slug="textonly", name="TextOnly")
    ProfileStep.objects.create(profile=prof, order=1, model=m)
    ApiKey.objects.create(provider=p, label="d1", secret="s1")

    up_r = c.post(
        "/panel/uploads/",
        {
            "file": SimpleUploadedFile("pic.png", _png_bytes(), content_type="image/png"),
            "field": "upload",
        },
        **HX,
    )
    assert up_r.status_code == 200
    uid = str(Upload.objects.get().pk)
    url = _new_thread(c, "textonly")
    r = c.post(f"{url}send/", {"message": "ببین", "upload": [uid]}, **HX)
    assert r.status_code == 422 and "HX-Trigger" in r
    assert len(calls) == 0


def test_audio_needs_gemini_first_step(c, fake_adapter):
    _, calls = fake_adapter
    ApiKey.objects.create(provider=Provider.objects.get(slug="claude"), label="c1", secret="s1")
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s2")
    up_r = c.post(
        "/panel/uploads/",
        {
            "file": SimpleUploadedFile("clip.mp3", b"ID3fakeaudio", content_type="audio/mpeg"),
            "field": "upload",
        },
        **HX,
    )
    assert up_r.status_code == 200
    uid = str(Upload.objects.get().pk)

    # First step of search_agent is Claude (non-Gemini) -> blocked before call
    url_bad = _new_thread(c, "search_agent")
    r_bad = c.post(f"{url_bad}send/", {"message": "پیاده کن", "upload": [uid]}, **HX)
    assert r_bad.status_code == 422 and "Gemini" in r_bad["HX-Trigger"]
    assert len(calls) == 0

    # First step of transcript is Gemini -> allowed and sends input_audio
    url_ok = _new_thread(c, "transcript")
    r_ok = c.post(f"{url_ok}send/", {"message": "پیاده کن", "upload": [uid]}, **HX)
    assert r_ok.status_code == 200
    assert calls[0]["messages"][0]["content"][1]["type"] == "input_audio"


def test_attachment_cap_is_six_per_thread(c, fake_adapter):
    _, calls = fake_adapter
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    uids = []
    for i in range(7):
        c.post(
            "/panel/uploads/",
            {
                "file": SimpleUploadedFile(f"p{i}.png", _png_bytes(), content_type="image/png"),
                "field": "upload",
            },
            **HX,
        )
    uids = [str(u.pk) for u in Upload.objects.all()]
    url = _new_thread(c, "vision")
    r1 = c.post(f"{url}send/", {"message": "6 تا", "upload": uids[:6]}, **HX)
    assert r1.status_code == 200
    r2 = c.post(f"{url}send/", {"message": "هفتمی", "upload": [uids[6]]}, **HX)
    assert r2.status_code == 422 and "HX-Trigger" in r2
    assert len(calls) == 1


def test_stale_thread_shows_modal_and_does_not_call_the_model(c, fake_adapter, settings):
    fake, calls = fake_adapter
    fake.in_tok, fake.out_tok = 3200, 100
    settings.CACHE_WARN_MIN_TOKENS = 3000
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    url = _new_thread(c, "chat")
    assert c.post(f"{url}send/", {"message": "نوبت اول"}, **HX).status_code == 200

    # Age the last successful LLMCall beyond provider TTL
    call_row = LLMCall.objects.get()
    LLMCall.objects.filter(pk=call_row.pk).update(
        created_at=timezone.now() - timedelta(seconds=1000)
    )

    r = c.post(f"{url}send/", {"message": "نوبت دوم"}, **HX)
    assert r.status_code == 200
    assert r["HX-Retarget"] == "#modal-slot"
    assert "stale-modal" in r.content.decode()
    assert len(calls) == 1  # model NOT called again yet


def test_confirm_stale_proceeds(c, fake_adapter, settings):
    fake, calls = fake_adapter
    fake.in_tok, fake.out_tok = 3200, 100
    settings.CACHE_WARN_MIN_TOKENS = 3000
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    url = _new_thread(c, "chat")
    c.post(f"{url}send/", {"message": "اول"}, **HX)
    LLMCall.objects.update(created_at=timezone.now() - timedelta(seconds=1000))

    r = c.post(f"{url}send/", {"message": "دوم", "confirm_stale": "1"}, **HX)
    assert r.status_code == 200 and "HX-Retarget" not in r
    assert len(calls) == 2


def test_small_context_never_warns(c, fake_adapter, settings):
    fake, calls = fake_adapter
    fake.in_tok, fake.out_tok = 100, 50
    settings.CACHE_WARN_MIN_TOKENS = 3000
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    url = _new_thread(c, "chat")
    c.post(f"{url}send/", {"message": "سلام"}, **HX)
    LLMCall.objects.update(created_at=timezone.now() - timedelta(seconds=1000))

    r = c.post(f"{url}send/", {"message": "خب؟"}, **HX)
    assert r.status_code == 200 and "stale-modal" not in r.content.decode()
    assert len(calls) == 2


def test_error_turn_is_saved_and_not_sent_to_the_model_next_time(c, monkeypatch):
    # Turn 1: no keys -> fails and saves error ChatMessage
    url = _new_thread(c, "chat")
    r1 = c.post(f"{url}send/", {"message": "تلاش اول"}, **HX)
    assert r1.status_code == 200 and "پاسخ ناموفق بود" in r1.content.decode()
    assert ChatMessage.objects.filter(role="assistant").exclude(error="").count() == 1
    assert "پاسخ ناموفق بود" in c.get(url).content.decode()

    # Now add a key + fake adapter and send turn 2
    sent = []

    class Fake:
        def chat(self, *, messages, **kw):
            sent.append(messages)
            return ChatResult(text="خوبم", usage=Usage(input_tokens=5, output_tokens=3))

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s1")
    r2 = c.post(f"{url}send/", {"message": "تلاش دوم"}, **HX)
    assert r2.status_code == 200
    # Failed empty-content assistant message is NOT included in messages sent to model
    assert all(m["content"] != "" for m in sent[0])
    assert [m["role"] for m in sent[0]] == ["user", "user"]


def test_project_chat_has_the_same_modal(c, settings, monkeypatch):
    settings.CACHE_WARN_MIN_TOKENS = 3000
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": {"canvas": {"width": 1080, "height": 1350}, "scenes": []}},
    )
    m = Profile.objects.get(slug="orchestrator").steps.first().model
    old_call = LLMCall.objects.create(
        run_id=run.pk,
        agent="orchestrator",
        profile="orchestrator",
        model=m,
        ok=True,
        input_tokens=3500,
        output_tokens=200,
    )
    LLMCall.objects.filter(pk=old_call.pk).update(
        created_at=timezone.now() - timedelta(seconds=1000)
    )
    started = []
    monkeypatch.setattr(runner, "start_chat", lambda *a, **kw: started.append((a, kw)))

    r = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "تغییر بده"}, **HX)
    assert r.status_code == 200
    assert r["HX-Retarget"] == "#modal-slot"
    assert "stale-modal" in r.content.decode()
    assert started == []  # did NOT start chat yet

    r2 = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "تغییر بده", "confirm_stale": "1"}, **HX)
    assert r2.status_code == 200 and len(started) == 1


def test_project_chat_attachment_becomes_asset_and_history_stays_text(c, tmp_path, monkeypatch):
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": {"canvas": {"width": 1080, "height": 1350}, "scenes": []}},
    )
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(root, {"width": 1080, "height": 1350})
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40"><rect width="120" height="40"/></svg>'
    up_r = c.post(
        "/panel/uploads/",
        {
            "file": SimpleUploadedFile("acme.svg", svg, content_type="image/svg+xml"),
            "field": "upload",
        },
        **HX,
    )
    assert up_r.status_code == 200
    uid = str(Upload.objects.get().pk)

    logged_messages = []

    def fake_gen(profile, messages, **kw):
        logged_messages.append(list(messages))
        return ChatResult(text="لوگو اضافه شد", usage=Usage(input_tokens=10, output_tokens=5))

    def fake_renderer(r, html_rel, out_rel, *, width, height):
        out = r / out_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10), "#112233").save(out)
        return RenderReport(out_rel, width, height, 10, "sha", issues=[])

    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: oc.run_turn(
            rid, text, renderer=fake_renderer, generate=fake_gen, user_message_id=user_message_id
        ),
    )

    r = c.post(
        f"/panel/runs/{run.pk}/chat/",
        {"message": "این لوگو را بگذار", "upload": [uid]},
        **HX,
    )
    assert r.status_code == 200
    asset = Asset.objects.get(run=run)
    msg = RunMessage.objects.get(run=run, role="user")
    assert msg.attachments == [asset.asset_id]
    # Prompt sent to Orchestrator contains ATTACHED: img_... line, and NO base64/image bytes
    user_sent = logged_messages[0][-1]["content"]
    assert f"ATTACHED: {asset.asset_id}" in user_sent
    assert "data:image" not in str(logged_messages)
    # Next turn rebuilds the exact same ATTACHED line in history
    c.post(f"/panel/runs/{run.pk}/chat/", {"message": "خوب شد؟"}, **HX)
    assert logged_messages[1][1]["content"] == user_sent
    # And CHAT_TOOLS includes look + view_image
    tool_names = {t.name for t in oc.CHAT_TOOLS}
    assert {"look", "view_image"} <= tool_names


def test_playground_redirects_to_lab(c):
    r = c.get("/panel/playground/")
    assert r.status_code == 302 and r["Location"] == "/panel/lab/"


def test_lab_page_has_a_mic_button(c):
    thread = ChatThread.objects.create(profile="transcript")
    body = c.get(f"/panel/lab/{thread.pk}/").content.decode()
    assert "data-rec" in body
    assert 'data-lucide="mic"' in body
