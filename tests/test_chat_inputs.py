import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.panel import chat
from apps.workflows import orchestrator_chat, runner, tools_inputs, uploads
from apps.workflows.models import Run, RunMessage

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"


@pytest.fixture
def staff(client, django_user_model):
    u = django_user_model.objects.create_user(
        "owner", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client


def _png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), "#336699").save(buf, "PNG")
    return buf.getvalue()


def _run():
    return Run.objects.create(
        workflow="slides",
        status="done",
        input={"topic": "t", "files": [], "refs": []},
        output={"scenario": {"scenes": []}},
    )


def test_chat_accepts_document_audio_and_image(staff, monkeypatch):
    run, started = _run(), []
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: started.append(user_message_id),
    )
    doc = uploads.store_upload(
        SimpleUploadedFile("brief.txt", "این متن سند پروژه است و باید خوانده شود".encode())
    )
    aud = uploads.store_upload(SimpleUploadedFile("voice.wav", b"RIFF0000WAVEfmt "))
    img = uploads.store_upload(SimpleUploadedFile("p.png", _png_bytes()))
    r = staff.post(
        reverse("panel-run-chat", args=[run.pk]),
        {"message": "از سند استفاده کن", "upload": [str(doc.pk), str(aud.pk), str(img.pk)]},
    )
    assert r.status_code == 200 and started
    msg = RunMessage.objects.get(run=run, role="user")
    assert msg.attachments[:2] == [str(doc.pk), str(aud.pk)] and msg.attachments[2].startswith(
        "img_"
    )
    assert (
        (tools_inputs.inputs_dir(run.id) / f"{doc.pk}.txt").read_text("utf-8").startswith("این متن")
    )
    assert tools_inputs.run_inputs(run.id) == {str(doc.pk): "document", str(aud.pk): "audio"}
    text = orchestrator_chat._format_user_message(msg.content, msg.attachments, run.id)
    assert "read_document" in text and "transcribe_audio" in text and "ATTACHED: img_" in text


def test_unreadable_document_is_422_without_message(staff, monkeypatch):
    run = _run()
    monkeypatch.setattr(runner, "start_chat", lambda *a, **k: pytest.fail("must not start"))
    bad = uploads.store_upload(SimpleUploadedFile("x.txt", "کوتاه".encode()))
    r = staff.post(reverse("panel-run-chat", args=[run.pk]), {"upload": [str(bad.pk)]})
    assert r.status_code == 422 and not RunMessage.objects.filter(run=run).exists()
    run.refresh_from_db()
    assert not run.busy


def test_chat_tools_and_lab_rules():
    names = {t.name for t in orchestrator_chat.CHAT_TOOLS}
    assert {"read_document", "transcribe_audio"} <= names and "web_research" not in names
    doc = uploads.store_upload(SimpleUploadedFile("a.md", "# سند آزمایشی برای آزمایشگاه".encode()))
    assert "سند" in chat.capability_problem("chat", [doc])
