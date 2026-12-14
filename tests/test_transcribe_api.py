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
