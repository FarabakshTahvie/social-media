import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.llm.errors import LLMError
from apps.workflows import views as wv
from apps.workflows.transcript import Segment, TranscriptDoc

pytestmark = pytest.mark.django_db
URL = "/api/transcribe/"
TOKEN = "t0ken-for-tests"


@pytest.fixture
def seen(settings, tmp_path, monkeypatch):
    settings.TRANSCRIBE_API_TOKEN = TOKEN
    settings.MEDIA_ROOT = tmp_path
    got = {}

    def fake(path, *, run_id=None, language_hint="fa"):
        got.update(path=path, lang=language_hint, existed=path.exists())
        return TranscriptDoc(
            language=language_hint, segments=[Segment(start=0, end=1, text="سلام")]
        )

    monkeypatch.setattr(wv, "transcribe_audio", fake)
    return got


def post(client, token=TOKEN, name="a.mp3", **data):
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.post(URL, {"file": SimpleUploadedFile(name, b"ID3fake"), **data}, **headers)


def test_token_is_required_and_no_token_means_no_endpoint(seen, client, settings):
    assert post(client, token=None).status_code == 401
    assert post(client, token="wrong").status_code == 401
    settings.TRANSCRIBE_API_TOKEN = ""
    assert post(client).status_code == 404
    assert seen == {}  # the model was never reached


def test_transcribes_and_always_removes_the_temp_file(seen, client):
    r = post(client, language="en")
    assert r.status_code == 200
    assert r.json()["text"] == "سلام" and r.json()["language"] == "en"
    assert r.json()["segments"][0]["text"] == "سلام"
    assert seen["existed"] and seen["lang"] == "en" and not seen["path"].exists()


def test_bad_input_and_provider_failure(seen, client, monkeypatch):
    assert post(client, name="a.txt").status_code == 400
    assert post(client, language="persian!").status_code == 400
    assert client.post(URL, {}, HTTP_AUTHORIZATION=f"Bearer {TOKEN}").status_code == 400
    paths = []

    def boom(path, **kw):
        paths.append(path)
        raise LLMError("auth", "bad key")

    monkeypatch.setattr(wv, "transcribe_audio", boom)
    r = post(client)
    assert r.status_code == 502 and r.json()["error"] == "transcription failed"
    assert not paths[0].exists()


def test_transcribe_api_accepts_webm(seen, client):
    r = post(client, name="voice.webm")
    assert r.status_code == 200
    assert r.json()["text"] == "سلام"
    assert seen["path"].suffix == ".webm" and not seen["path"].exists()


def test_router_selects_whisper_step_for_webm(monkeypatch):
    import tempfile
    from pathlib import Path

    from django.core.management import call_command

    from apps.llm import router
    from apps.llm.models import ApiKey, Provider
    from apps.llm.types import ChatResult, Usage
    from apps.workflows.transcript import transcribe_audio

    call_command("seed_models")
    whisper = Provider.objects.get(slug="whisper")
    ApiKey.objects.create(provider=whisper, label="wk", secret="sk-whisper-test-123456")

    seen_models = []

    class FakeAdapter:
        def transcribe(self, *, provider, api_key, model, messages, params, timeout=120):
            seen_models.append(model.slug)
            return ChatResult(
                text="سلام وبم",
                json_text='{"language": "fa", "segments": [{"text": "سلام وبم"}]}',
                usage=Usage(),
                raw={"duration": 1.0},
            )

        def chat(self, *args, **kwargs):
            raise AssertionError("should not fall back to chat for webm")

    monkeypatch.setitem(router.ADAPTERS, "openai_compat", FakeAdapter())

    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tf:
        tf.write(b"\x1a\x45\xdf\xa3fakewebm")
        p = Path(tf.name)
    try:
        doc = transcribe_audio(p, language_hint="fa")
    finally:
        p.unlink(missing_ok=True)
    assert seen_models == ["whisper-1"]
    assert doc.text == "سلام وبم"
