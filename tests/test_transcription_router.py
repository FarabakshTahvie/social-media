import base64
import json
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from apps.llm import router
from apps.llm.adapters import transcription
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key as llm_test_key
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, Provider
from apps.llm.types import ChatResult, Usage
from apps.panel import chat
from apps.workflows.models import Upload
from apps.workflows.transcript import transcribe_audio

pytestmark = pytest.mark.django_db

AUDIO_B64 = base64.b64encode(b"ID3fake").decode()
DEFAULT_PARAMS = {"response_format": "verbose_json", "timestamp_granularities": ["segment"]}


def audio_msg(fmt="mp3", lang="fa"):
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": "go"},
            {
                "type": "input_audio",
                "input_audio": {"data": AUDIO_B64, "format": fmt, "language": lang},
            },
        ],
    }


class FakeGemini:
    """Chat adapter of the `gemini` provider."""

    def __init__(self, outcome):
        self.outcome, self.calls = outcome, 0

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return ChatResult(text=self.outcome, usage=Usage(10, 5))


class FakeWhisper:
    """Adapter of the `whisper` provider (kind openai_compat)."""

    def __init__(self):
        self.seen = []

    def chat(self, **kw):
        raise AssertionError("a transcriptions model must never use the chat API")

    def transcribe(self, *, provider, api_key, model, messages, params, timeout):
        self.seen.append({"model": model.model_id, "messages": messages, "params": params})
        return ChatResult(
            text="سلام",
            json_text=json.dumps(
                {"language": "fa", "segments": [{"text": "سلام"}]}, ensure_ascii=False
            ),
            usage=Usage(),
        )


@pytest.fixture
def env(monkeypatch):
    call_command("seed_models")
    monkeypatch.setattr(router, "sleep", lambda s: None)
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g1", secret="gemini-secret-0001"
    )
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="whisper"), label="w1", secret="whisper-secret-0001"
    )
    whisper, gemini = FakeWhisper(), FakeGemini("unused")
    monkeypatch.setitem(router.ADAPTERS, "openai_compat", whisper)
    monkeypatch.setitem(router.ADAPTERS, "gemini", gemini)
    w = LLMModel.objects.get(slug="whisper-1")
    g = LLMModel.objects.get(slug="gemini-3-5-flash-lite")
    tr = Profile.objects.get(slug="transcript")
    ProfileStep.objects.filter(profile=tr).delete()
    ProfileStep.objects.create(profile=tr, order=1, model=g)
    ProfileStep.objects.create(profile=tr, order=2, model=w)
    only = Profile.objects.create(slug="w_only", name="w")
    ProfileStep.objects.create(profile=only, order=1, model=w)
    return SimpleNamespace(whisper=whisper, gemini=gemini)


def test_whisper_serves_audio_after_gemini_fails(env):
    env.gemini.outcome = LLMError("overloaded", "busy", status=503)
    res = router.generate("transcript", [audio_msg()])
    assert json.loads(res.json_text)["segments"][0]["text"] == "سلام"
    assert env.gemini.calls == 1 and len(env.whisper.seen) == 1
    assert env.whisper.seen[0]["params"] == DEFAULT_PARAMS
    calls = list(LLMCall.objects.order_by("id"))
    assert [c.ok for c in calls] == [False, True]
    assert calls[1].model.slug == "whisper-1" and calls[1].key.label == "w1"
    assert calls[1].input_tokens == 0 and calls[1].cost_usd is None
    assert AUDIO_B64 not in json.dumps(calls[1].request)  # audio bytes never stored


def test_chat_requests_never_touch_the_transcription_step(env):
    env.gemini.outcome = "plain answer"
    res = router.generate("transcript", [{"role": "user", "content": "hi"}])
    assert res.text == "plain answer" and env.whisper.seen == []


def test_transcription_step_is_skipped_not_failed(env):
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("w_only", [{"role": "user", "content": "hello"}])
    assert e.value.attempts == [{"step": 1, "model": "whisper-1", "skipped": "needs_audio"}]
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("w_only", [audio_msg("aac")])
    assert e.value.attempts[0]["skipped"] == "unsupported_audio_format"
    assert env.whisper.seen == [] and LLMCall.objects.count() == 0
    # a provider kind without a transcribe() method is skipped too
    LLMModel.objects.filter(slug="gemini-3-1-flash-lite").update(api="transcriptions")
    p = Profile.objects.create(slug="g_api", name="g")
    ProfileStep.objects.create(
        profile=p, order=1, model=LLMModel.objects.get(slug="gemini-3-1-flash-lite")
    )
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("g_api", [audio_msg()])
    assert e.value.attempts[0]["skipped"] == "unsupported_api"


def test_transcribe_audio_uses_gemini_first_then_falls_back_with_language_hint(env, tmp_path):
    f = tmp_path / "a.mp3"
    f.write_bytes(b"ID3fake")
    env.gemini.outcome = json.dumps(
        {"language": "fa", "segments": [{"text": "از جمنای"}]}, ensure_ascii=False
    )
    assert [s.text for s in transcribe_audio(f, language_hint="fa").segments] == ["از جمنای"]
    assert env.whisper.seen == []
    env.gemini.outcome = LLMError("overloaded", "busy", status=503)
    doc = transcribe_audio(f, language_hint="fa")
    assert [s.text for s in doc.segments] == ["سلام"]
    sent = transcription.find_audio(env.whisper.seen[0]["messages"])
    assert sent.language == "fa" and sent.fmt == "mp3"


def test_key_test_sends_a_silent_wav_to_transcription_models(env):
    res = llm_test_key(ApiKey.objects.get(label="w1"))
    assert res["ok"] is True and res["model"] == "whisper-1" and res["tokens"] == 0
    sent = transcription.find_audio(env.whisper.seen[0]["messages"])
    assert sent.fmt == "wav" and sent.language == ""
    assert env.whisper.seen[0]["params"] == DEFAULT_PARAMS


def test_lab_needs_audio_for_transcription_models_and_keeps_old_rules(env):
    audio = Upload(kind=Upload.Kind.AUDIO, original_name="a.wav")
    image = Upload(kind=Upload.Kind.IMAGE, original_name="p.png")
    assert chat.capability_problem("w_only", [audio]) is None
    assert "صوت" in chat.capability_problem("w_only", [])
    assert chat.capability_problem("w_only", [audio, image]) is not None  # whisper has no vision
    assert chat.capability_problem("chat", []) is None
    assert chat.capability_problem("transcript", [audio]) is None  # Gemini first, as before
