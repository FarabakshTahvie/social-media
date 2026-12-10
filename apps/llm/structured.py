"""Portable structured output: prompt for JSON, strip fences, validate, repair-retry.

Works on every provider (Gemini, DeepSeek, Claude via OpenAI SDK) because it does not rely on
provider-specific JSON modes.
"""

import json
import re

from pydantic import BaseModel, ValidationError

from apps.llm import router

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)
DEFAULT_MAX_TOKENS = 8000  # ceiling, not a target: prevents premature cutoff of a large schema
MAX_MAX_TOKENS = 16000
TRUNCATION_FINISH_REASONS = {
    "length",
    "max_tokens",
}  # Gemini sends "MAX_TOKENS"; compared lower-cased


class StructuredOutputError(Exception):
    pass


def extract_json(text: str):
    text = FENCE.sub("", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")  # tolerate prose around the object
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def _looks_truncated(text: str) -> bool:
    """Backup heuristic for gateways whose finish_reason isn't a reliable truncation signal."""
    t = FENCE.sub("", text.strip())
    return bool(t) and not t.rstrip().endswith(("}", "]"))


def generate_model[T: BaseModel](
    profile: str, messages: list[dict], schema: type[T], *, retries: int = 2, generate=None, **kw
) -> T:
    generate = generate or router.generate
    spec = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    msgs = [
        *messages,
        {
            "role": "user",
            "content": f"Reply with ONLY one JSON object matching this JSON Schema, no prose:\n{spec}",
        },
    ]
    params = dict(kw.pop("params", None) or {})
    params.setdefault("max_tokens", DEFAULT_MAX_TOKENS)
    last = ""
    for _ in range(retries + 1):
        res = generate(profile, msgs, params=params, **kw)
        # a transcription adapter already returns JSON; chat models return it as text
        last = getattr(res, "json_text", "") or res.text
        try:
            return schema.model_validate(extract_json(last))
        except (json.JSONDecodeError, ValidationError) as exc:
            truncated = (
                getattr(res, "finish_reason", "") or ""
            ).lower() in TRUNCATION_FINISH_REASONS or _looks_truncated(last)
            if truncated:
                params["max_tokens"] = min(int(params["max_tokens"] * 2), MAX_MAX_TOKENS)
                msgs = [
                    *msgs,
                    {"role": "assistant", "content": last},
                    {
                        "role": "user",
                        "content": "Your reply was cut off before the JSON finished (it hit the token "
                        "limit). Reply again with the FULL, valid JSON object from the start; you now "
                        "have more room, but keep any free-text fields concise.",
                    },
                ]
            else:
                msgs = [
                    *msgs,
                    {"role": "assistant", "content": last},
                    {
                        "role": "user",
                        "content": f"That was invalid: {str(exc)[:600]}\n"
                        "Fix it and reply with ONLY the corrected JSON.",
                    },
                ]
    raise StructuredOutputError(f"no valid JSON after {retries + 1} tries; last: {last[:300]}")
