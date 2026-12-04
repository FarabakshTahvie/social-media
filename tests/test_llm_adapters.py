import base64
import json
from types import SimpleNamespace

import httpx
import openai
import pytest
from google.genai import errors as gerrors
from google.genai import types

from apps.llm.adapters import gemini as gm
from apps.llm.adapters.base import clean_messages
from apps.llm.adapters.openai_compat import OpenAICompatAdapter, map_openai_error
from apps.llm.errors import LLMError, decide_action


def _status_err(cls, status, msg="x", headers=None):
    req = httpx.Request("POST", "http://x")
    return cls(msg, response=httpx.Response(status, request=req, headers=headers or {}), body=None)


def test_openai_error_mapping():
    e = map_openai_error(_status_err(openai.RateLimitError, 429, headers={"retry-after": "7"}))
    assert (e.kind, e.status, e.retry_after) == ("rate_limit", 429, 7.0)
    assert (
        map_openai_error(_status_err(openai.RateLimitError, 429, "You exceeded your quota")).kind
        == "quota"
    )
    assert map_openai_error(_status_err(openai.AuthenticationError, 401)).kind == "auth"
    assert map_openai_error(_status_err(openai.InternalServerError, 503)).kind == "overloaded"
    assert map_openai_error(_status_err(openai.InternalServerError, 500)).kind == "server"
    assert map_openai_error(_status_err(openai.BadRequestError, 400)).kind == "bad_request"
    req = httpx.Request("POST", "http://x")
    assert map_openai_error(openai.APITimeoutError(request=req)).kind == "timeout"
    assert map_openai_error(openai.APIConnectionError(request=req)).kind == "network"


def test_decide_action_priority():
    err = LLMError("overloaded", "x", status=503)
    assert decide_action({}, err) == "next_model"
    assert decide_action({"overloaded": "retry_same"}, err) == "retry_same"
    assert decide_action({"overloaded": "retry_same", "503": "next_key"}, err) == "next_key"


def test_openai_adapter_parses_tool_calls_and_usage(monkeypatch):
    resp = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="tool_calls",
                message=SimpleNamespace(
                    content=None,
                    reasoning_content="thinking...",
                    tool_calls=[
                        SimpleNamespace(
                            id="c1",
                            function=SimpleNamespace(
                                name="fs_read", arguments='{"path": "a.html"}'
                            ),
                        )
                    ],
                ),
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=11,
            completion_tokens=7,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=3),
            prompt_tokens_details=SimpleNamespace(cached_tokens=5),
        ),
        model_dump=lambda mode: {"ok": True},
    )
    captured = {}

    def create(**kw):
        captured.update(kw)
        return resp

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(OpenAICompatAdapter, "client", lambda self, *a: client)
    provider = SimpleNamespace(echo_reasoning_content=True, base_url="")
    model = SimpleNamespace(model_id="deepseek-flash")
    history = [
        {"role": "assistant", "content": None, "provider_data": {"reasoning_content": "old"}}
    ]
    r = OpenAICompatAdapter().chat(
        provider=provider,
        api_key="k",
        model=model,
        messages=history,
        tools=[{"type": "function", "function": {"name": "fs_read"}}],
        params={"max_tokens": 50},
        timeout=5,
    )
    assert r.tool_calls[0].name == "fs_read" and r.tool_calls[0].arguments == {"path": "a.html"}
    assert (
        r.usage.input_tokens,
        r.usage.output_tokens,
        r.usage.reasoning_tokens,
        r.usage.cached_tokens,
    ) == (11, 7, 3, 5)
    assert captured["messages"][0]["reasoning_content"] == "old"  # echoed for DeepSeek
    assert "provider_data" not in captured["messages"][0]
    assert r.assistant_message["provider_data"]["reasoning_content"] == "thinking..."
    assert "provider_data" not in clean_messages([r.assistant_message])[0]


def test_gemini_error_mapping():
    daily = gerrors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "status": "RESOURCE_EXHAUSTED",
                "message": "quota",
                "details": [{"violations": [{"quotaId": "GenerateRequestsPerDay"}]}],
            }
        },
    )
    assert gm.map_gemini_error(daily).kind == "quota"
    rpm = gerrors.ClientError(
        429,
        {
            "error": {
                "code": 429,
                "message": "slow",
                "details": [
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "17s"}
                ],
            }
        },
    )
    e = gm.map_gemini_error(rpm)
    assert (e.kind, e.retry_after) == ("rate_limit", 17.0)
    assert (
        gm.map_gemini_error(gerrors.ServerError(503, {"error": {"message": "overloaded"}})).kind
        == "overloaded"
    )
    assert gm.map_gemini_error(gerrors.ClientError(403, {"error": {"message": "k"}})).kind == "auth"
    assert gm.map_gemini_error(httpx.ReadTimeout("t")).kind == "timeout"


def test_gemini_history_conversion_and_signature_roundtrip():
    sig = base64.b64encode(b"SIG123").decode()
    img = "data:image/png;base64," + base64.b64encode(b"\x89PNG").decode()
    history = [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {"name": "fs_read", "arguments": '{"path":"a"}'},
                }
            ],
            "provider_data": {
                "gemini_parts": [
                    {"fc": {"name": "fs_read", "args": {"path": "a"}, "id": "c1"}, "sig": sig}
                ]
            },
        },
        {"role": "tool", "tool_call_id": "c1", "content": "file text"},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "look"},
                {"type": "image_url", "image_url": {"url": img}},
            ],
        },
    ]
    system, contents = gm.to_gemini(history)
    assert system == "be brief"
    assert [c.role for c in contents] == ["user", "model", "user"]  # tool + image merged
    assert contents[1].parts[0].thought_signature == b"SIG123"
    tail = contents[2].parts
    assert (
        tail[0].function_response.name == "fs_read" and tail[2].inline_data.mime_type == "image/png"
    )


def test_gemini_foreign_history_gets_skip_signature():
    history = [
        {"role": "user", "content": "hi"},
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": "x", "type": "function", "function": {"name": "t", "arguments": "{}"}}
            ],
        },
        {"role": "tool", "tool_call_id": "x", "content": "r"},
    ]
    _, contents = gm.to_gemini(history)
    assert contents[1].parts[0].thought_signature == gm.SKIP_SIGNATURE


def test_gemini_chat_parses_response(monkeypatch):
    resp = types.GenerateContentResponse.model_validate(
        {
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [
                            {
                                "function_call": {"name": "fs_write", "args": {"path": "x"}},
                                "thought_signature": b"S",
                            }
                        ],
                    },
                    "finish_reason": "STOP",
                }
            ],
            "usage_metadata": {
                "prompt_token_count": 10,
                "candidates_token_count": 3,
                "thoughts_token_count": 2,
                "cached_content_token_count": 1,
            },
        }
    )
    seen = {}

    def gen(model, contents, config):
        seen["config"] = config
        return resp

    fake = SimpleNamespace(models=SimpleNamespace(generate_content=gen))
    monkeypatch.setattr(gm.GeminiAdapter, "client", lambda self, *a: fake)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "fs_write",
                "description": "d",
                "parameters": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
        }
    ]
    r = gm.GeminiAdapter().chat(
        provider=None,
        api_key="k",
        model=SimpleNamespace(model_id="m"),
        messages=[{"role": "user", "content": "go"}],
        tools=tools,
        params={"max_tokens": 99, "thinking_level": "minimal"},
        timeout=5,
    )
    assert r.tool_calls[0].name == "fs_write" and r.tool_calls[0].arguments == {"path": "x"}
    assert (
        r.usage.input_tokens,
        r.usage.output_tokens,
        r.usage.reasoning_tokens,
        r.usage.cached_tokens,
    ) == (10, 3, 2, 1)
    assert json.loads(r.assistant_message["tool_calls"][0]["function"]["arguments"]) == {
        "path": "x"
    }
    assert r.assistant_message["provider_data"]["gemini_parts"][0]["sig"]
    assert seen["config"].max_output_tokens == 99
    # the saved parts must survive a second conversion (signature preserved)
    _, contents = gm.to_gemini([{"role": "user", "content": "go"}, r.assistant_message])
    assert contents[1].parts[0].thought_signature == b"S"


def test_gemini_block_reason_is_content_filter(monkeypatch):
    resp = types.GenerateContentResponse.model_validate(
        {"prompt_feedback": {"block_reason": "SAFETY"}}
    )
    fake = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: resp))
    monkeypatch.setattr(gm.GeminiAdapter, "client", lambda self, *a: fake)
    with pytest.raises(LLMError) as e:
        gm.GeminiAdapter().chat(
            provider=None,
            api_key="k",
            model=SimpleNamespace(model_id="m"),
            messages=[{"role": "user", "content": "x"}],
            tools=None,
            params={},
            timeout=5,
        )
    assert e.value.kind == "content_filter"


def test_audio_part_and_redaction():
    from apps.llm.router import redact

    b64 = base64.b64encode(b"ID3fakeaudio").decode()
    msg = {
        "role": "user",
        "content": [
            {"type": "text", "text": "transcribe"},
            {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
        ],
    }
    _, contents = gm.to_gemini([msg])
    assert contents[0].parts[1].inline_data.mime_type == "audio/mp3"
    red = redact([msg])[0]["content"][1]["input_audio"]
    assert red["data"].startswith("[audio") and b64 not in str(red)
