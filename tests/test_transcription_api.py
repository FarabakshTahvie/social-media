import base64
import io
import json
import wave
from types import SimpleNamespace

import httpx
import openai
import pytest
from pydantic import BaseModel

from apps.llm.adapters import transcription
from apps.llm.adapters.base import clean_messages
from apps.llm.adapters.openai_compat import OpenAICompatAdapter
from apps.llm.errors import LLMError
from apps.llm.structured import generate_model
from apps.llm.types import ChatResult
from apps.workflows.transcript import TranscriptDoc

AUDIO_B64 = base64.b64encode(b"ID3fake").decode()


def audio_msg(fmt="mp3", lang="fa", data=b"ID3fake"):
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": "go"},
            {
                "type": "input_audio",
                "input_audio": {
                    "data": base64.b64encode(data).decode(),
                    "format": fmt,
                    "language": lang,
                },
            },
        ],
    }


class FakeTranscriptions:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.kwargs = resp, exc, None

    def create(self, **kw):
        self.kwargs = kw
        if self.exc:
            raise self.exc
        return self.resp


def run(tr, msgs, params):
    adapter = OpenAICompatAdapter()
    adapter.client = lambda provider, api_key, timeout: SimpleNamespace(
        audio=SimpleNamespace(transcriptions=tr), close=lambda: None
    )
    return adapter.transcribe(
        provider=SimpleNamespace(base_url="https://gw.example/v1"),
        api_key="k",
        model=SimpleNamespace(model_id="whisper-1"),
        messages=msgs,
        params=params,
        timeout=30,
    )


VERBOSE = {
    "language": "persian",
    "duration": 3.2,
    "text": "سلام دنیا",
    "segments": [
        {"start": 0.0, "end": 1.5, "text": " سلام "},
        {"start": 1.5, "end": 3.0, "text": "  "},
        {"start": 3.0, "end": 3.2, "text": "دنیا"},
    ],
}


def test_find_audio_takes_the_newest_part_and_validates_language():
    msgs = [
        audio_msg(data=b"old"),
        {"role": "assistant", "content": "x"},
        audio_msg(data=b"new", lang="Persian"),
    ]
    a = transcription.find_audio(msgs)
    assert base64.b64decode(a.b64) == b"new" and a.language == ""  # not an ISO code
    assert transcription.find_audio([{"role": "user", "content": "text only"}]) is None
    assert transcription.find_audio([audio_msg(lang="FA")]).language == "fa"


def test_upload_name_maps_formats_and_refuses_aac():
    assert transcription.upload_name("mp3") == "audio.mp3"
    assert transcription.upload_name("mp4") == "audio.m4a"
    assert transcription.upload_name("AAC") is None
    assert transcription.upload_name("") is None


def test_to_transcript_json_matches_the_transcript_contract():
    doc = json.loads(transcription.to_transcript_json(VERBOSE, "fa"))
    assert doc["language"] == "fa" and [s["text"] for s in doc["segments"]] == ["سلام", "دنیا"]
    assert doc["segments"][0]["end"] == 1.5
    assert TranscriptDoc.model_validate(doc).text == "سلام\nدنیا"
    plain = json.loads(transcription.to_transcript_json({"text": "فقط متن"}, ""))
    assert plain == {"language": "fa", "segments": [{"text": "فقط متن"}]}
    assert json.loads(transcription.to_transcript_json({"text": ""}, "fa"))["segments"] == []


def test_as_dict_and_silent_wav():
    assert transcription.as_dict("hello") == {"text": "hello"}
    assert transcription.as_dict({"text": "a"}) == {"text": "a"}
    obj = SimpleNamespace(model_dump=lambda mode="json": {"text": "b"})
    assert transcription.as_dict(obj) == {"text": "b"}
    raw = base64.b64decode(transcription.silent_wav_b64())
    with wave.open(io.BytesIO(raw)) as w:
        assert (w.getnchannels(), w.getframerate(), w.getnframes()) == (1, 16000, 16000)


def test_clean_messages_drops_the_language_hint_without_mutating_the_input():
    msg = audio_msg()
    part = clean_messages([msg])[0]["content"][1]
    assert part["input_audio"] == {"data": AUDIO_B64, "format": "mp3"}
    assert msg["content"][1]["input_audio"]["language"] == "fa"


def test_adapter_uploads_the_file_and_returns_text_plus_transcript_json():
    resp = SimpleNamespace(model_dump=lambda mode="json": VERBOSE)
    tr = FakeTranscriptions(resp)
    params = {"response_format": "verbose_json", "timestamp_granularities": ["segment"]}
    res = run(tr, [audio_msg("mp4")], params)
    kw = tr.kwargs
    assert kw["model"] == "whisper-1" and kw["language"] == "fa"
    assert kw["file"] == ("audio.m4a", b"ID3fake")
    assert kw["response_format"] == "verbose_json" and kw["timestamp_granularities"] == ["segment"]
    assert res.text == "سلام دنیا" and res.usage.input_tokens == 0 and res.raw["duration"] == 3.2
    assert [s["text"] for s in json.loads(res.json_text)["segments"]] == ["سلام", "دنیا"]
    run(tr, [audio_msg()], {"language": "en"})  # an explicit param beats the hint
    assert tr.kwargs["language"] == "en"


def test_adapter_errors_are_normalised_and_never_call_the_api_for_bad_input():
    tr = FakeTranscriptions(
        exc=openai.APIConnectionError(
            request=httpx.Request("POST", "https://gw.example/v1/audio/transcriptions")
        )
    )
    with pytest.raises(LLMError) as e:
        run(tr, [audio_msg()], {})
    assert e.value.kind == "network"
    tr = FakeTranscriptions()
    with pytest.raises(LLMError) as e:
        run(tr, [audio_msg("aac")], {})
    assert e.value.kind == "bad_request" and tr.kwargs is None
    with pytest.raises(LLMError):
        run(tr, [{"role": "user", "content": "no audio"}], {})
    assert tr.kwargs is None


def test_adapter_drops_chat_only_params_like_max_tokens():
    resp = SimpleNamespace(model_dump=lambda mode="json": VERBOSE)
    tr = FakeTranscriptions(resp)
    run(
        tr,
        [audio_msg("webm")],
        {"max_tokens": 8000, "max_completion_tokens": 4000, "top_p": 0.9, "response_format": "json"},
    )
    assert tr.kwargs["response_format"] == "json"
    for bad in ("max_tokens", "max_completion_tokens", "top_p", "top_k"):
        assert bad not in tr.kwargs


def test_generate_model_prefers_json_text():
    class A(BaseModel):
        a: int

    def gen(profile, msgs, **kw):
        return ChatResult(text="not json at all", json_text='{"a": 3}')

    assert generate_model("p", [{"role": "user", "content": "x"}], A, generate=gen).a == 3
