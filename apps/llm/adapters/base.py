from typing import Protocol

from apps.llm.types import ChatResult


class Adapter(Protocol):
    def chat(
        self,
        *,
        provider,
        api_key: str,
        model,
        messages: list[dict],
        tools: list[dict] | None,
        params: dict,
        timeout: float,
    ) -> ChatResult: ...


def _drop_audio_hints(content):
    """`language` is only a hint for transcription endpoints; chat APIs must never see it."""
    if not isinstance(content, list):
        return content
    out = []
    for part in content:
        if isinstance(part, dict) and part.get("type") == "input_audio":
            audio = {k: v for k, v in (part.get("input_audio") or {}).items() if k != "language"}
            out.append({**part, "input_audio": audio})
        else:
            out.append(part)
    return out


def clean_messages(messages: list[dict], *, echo_reasoning: bool = False) -> list[dict]:
    """Strip internal keys before sending to an OpenAI-style API.

    provider_data never leaves our process; reasoning_content is re-attached only for
    providers that require it (DeepSeek thinking mode + tool calls).
    """
    out = []
    for m in messages:
        pd = m.get("provider_data") or {}
        m2 = {k: v for k, v in m.items() if k != "provider_data"}
        if "content" in m2:
            m2["content"] = _drop_audio_hints(m2["content"])
        if echo_reasoning and pd.get("reasoning_content"):
            m2["reasoning_content"] = pd["reasoning_content"]
        out.append(m2)
    return out
