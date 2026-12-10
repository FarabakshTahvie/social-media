from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    reasoning_tokens: int = 0
    cached_tokens: int = 0


@dataclass
class ChatResult:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)
    finish_reason: str = ""
    # OpenAI-style assistant message, ready to append to the history.
    # Provider-specific data (e.g. Gemini thought signatures) lives in 'provider_data'.
    assistant_message: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    call_id: int | None = None  # LLMCall.id of the successful attempt
    json_text: str = (
        ""  # JSON made by the adapter itself (transcription endpoints); generate_model prefers it
    )
