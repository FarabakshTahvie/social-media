import pytest
from pydantic import BaseModel

from apps.llm.structured import StructuredOutputError, generate_model
from apps.llm.types import ChatResult, Usage


class Small(BaseModel):
    title: str
    value: int


def _res(text, finish_reason="stop"):
    return ChatResult(text=text, usage=Usage(10, 10), finish_reason=finish_reason)


def test_truncated_response_bumps_max_tokens_and_succeeds():
    calls = []

    def fake_generate(profile, messages, **kw):
        calls.append(dict(kw.get("params") or {}))
        if len(calls) == 1:
            return _res('{"title": "incomplete", "value": 4', finish_reason="length")
        return _res('{"title": "done", "value": 4}', finish_reason="stop")

    out = generate_model("x", [{"role": "user", "content": "go"}], Small, generate=fake_generate)
    assert out == Small(title="done", value=4)
    assert calls[1]["max_tokens"] > calls[0]["max_tokens"]


def test_gemini_style_uppercase_finish_reason_is_recognized():
    calls = []

    def fake_generate(profile, messages, **kw):
        calls.append(1)
        if len(calls) == 1:
            return _res('{"title": "x"', finish_reason="MAX_TOKENS")
        return _res('{"title": "x", "value": 1}', finish_reason="STOP")

    out = generate_model("x", [{"role": "user", "content": "go"}], Small, generate=fake_generate)
    assert out.value == 1


def test_non_truncated_bad_json_uses_the_normal_repair_message():
    seen = []

    def fake_generate(profile, messages, **kw):
        seen.append(messages)
        if len(seen) == 1:
            return _res('{"title": "x", "value": "not a number"}', finish_reason="stop")
        return _res('{"title": "x", "value": 1}', finish_reason="stop")

    out = generate_model("x", [{"role": "user", "content": "go"}], Small, generate=fake_generate)
    assert out.value == 1
    assert "That was invalid" in seen[1][-1]["content"]


def test_exhausted_retries_raise_structured_output_error():
    def fake_generate(profile, messages, **kw):
        return _res('{"title": "incomplete"', finish_reason="length")

    with pytest.raises(StructuredOutputError):
        generate_model(
            "x", [{"role": "user", "content": "go"}], Small, generate=fake_generate, retries=1
        )
