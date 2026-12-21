import base64
import json

import openai
from openai import OpenAI

from apps.llm.adapters import transcription
from apps.llm.adapters.base import clean_messages
from apps.llm.errors import LLMError
from apps.llm.types import ChatResult, ToolCall, Usage


def map_openai_error(exc: Exception) -> LLMError:
    if isinstance(exc, openai.APITimeoutError):  # subclass of APIConnectionError: check first
        return LLMError("timeout", str(exc))
    if isinstance(exc, openai.APIConnectionError):
        return LLMError("network", str(exc))
    if isinstance(exc, openai.APIStatusError):
        status = exc.status_code
        msg = str(getattr(exc, "message", exc))
        low = msg.lower()
        retry_after = None
        try:
            retry_after = float(exc.response.headers.get("retry-after"))
        except (TypeError, ValueError, AttributeError):
            pass
        if status in (401, 403):
            kind = "auth"
        elif status == 402 or (status == 429 and ("quota" in low or "insufficient" in low)):
            kind = "quota"
        elif status == 429:
            kind = "rate_limit"
        elif status in (503, 529):
            kind = "overloaded"
        elif status == 408:
            kind = "timeout"
        elif status >= 500:
            kind = "server"
        elif status in (400, 404, 422):
            kind = (
                "content_filter"
                if ("content" in low and ("filter" in low or "policy" in low))
                else "bad_request"
            )
        else:
            kind = "unknown"
        return LLMError(kind, msg, status=status, retry_after=retry_after)
    return LLMError("unknown", f"{type(exc).__name__}: {exc}")


class OpenAICompatAdapter:
    """Claude / DeepSeek / anything that speaks the OpenAI Chat Completions API."""

    def client(self, provider, api_key: str, timeout: float) -> OpenAI:
        return OpenAI(
            api_key=api_key, base_url=provider.base_url or None, timeout=timeout, max_retries=0
        )  # retries are OUR job (router)

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout) -> ChatResult:
        kwargs = {
            "model": model.model_id,
            "messages": clean_messages(messages, echo_reasoning=provider.echo_reasoning_content),
            **params,
        }
        if tools:
            kwargs["tools"] = tools
        client = self.client(provider, api_key, timeout)
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise map_openai_error(exc) from exc
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()

        choice = resp.choices[0]
        msg = choice.message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"__invalid_json__": tc.function.arguments}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))

        u = resp.usage
        usage = Usage()
        if u:
            usage.input_tokens = u.prompt_tokens or 0
            usage.output_tokens = u.completion_tokens or 0
            d = getattr(u, "completion_tokens_details", None)
            usage.reasoning_tokens = (getattr(d, "reasoning_tokens", 0) or 0) if d else 0
            p = getattr(u, "prompt_tokens_details", None)
            usage.cached_tokens = (getattr(p, "cached_tokens", 0) or 0) if p else 0
            usage.cached_tokens = (
                usage.cached_tokens or getattr(u, "prompt_cache_hit_tokens", 0) or 0
            )

        assistant = {"role": "assistant", "content": msg.content}
        # DeepSeek thinking mode: reasoning_content must be echoed back (see Provider flag)
        rc = getattr(msg, "reasoning_content", None)
        if rc:
            assistant["provider_data"] = {"reasoning_content": rc}
        if msg.tool_calls:
            assistant["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ]
        return ChatResult(
            text=msg.content or "",
            tool_calls=calls,
            usage=usage,
            finish_reason=choice.finish_reason or "",
            assistant_message=assistant,
            raw=resp.model_dump(mode="json"),
        )

    def transcribe(self, *, provider, api_key, model, messages, params, timeout) -> ChatResult:
        """POST {base_url}/audio/transcriptions (Whisper-style).

        The audio comes from the request's newest `input_audio` part; the rest of `messages` is ignored.
        """
        audio = transcription.find_audio(messages)
        if audio is None:
            raise LLMError("bad_request", "no input_audio part in the request")
        name = transcription.upload_name(audio.fmt)
        if name is None:
            raise LLMError(
                "bad_request",
                f"audio format {audio.fmt!r} is not accepted by the transcriptions endpoint",
            )
        kwargs = {"model": model.model_id, "file": (name, base64.b64decode(audio.b64)), **params}
        # structured.generate_model sets chat ceiling params (e.g. max_tokens) that
        # Transcriptions.create() rejects with TypeError.
        for chat_only in ("max_tokens", "max_completion_tokens", "top_p", "top_k"):
            kwargs.pop(chat_only, None)
        if audio.language:
            kwargs.setdefault("language", audio.language)  # an explicit param (step/model) wins
        client = self.client(provider, api_key, timeout)
        try:
            resp = client.audio.transcriptions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise map_openai_error(exc) from exc
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
        data = transcription.as_dict(resp)
        text = str(data.get("text") or "")
        return ChatResult(
            text=text,
            usage=Usage(),  # billed per second, not per token (duration stays in `raw`)
            finish_reason="stop",
            assistant_message={"role": "assistant", "content": text},
            json_text=transcription.to_transcript_json(data, audio.language),
            raw=data,
        )
