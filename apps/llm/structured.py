"""Portable structured output: prompt for JSON, strip fences, validate, repair-retry.

Works on every provider (Gemini, DeepSeek, Claude via OpenAI SDK) because it does not rely on
provider-specific JSON modes.
"""

import json
import re

from pydantic import BaseModel, ValidationError

from apps.llm import router

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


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
    last = ""
    for _ in range(retries + 1):
        res = generate(profile, msgs, **kw)
        # a transcription adapter already returns JSON; chat models return it as text
        last = getattr(res, "json_text", "") or res.text
        try:
            return schema.model_validate(extract_json(last))
        except (json.JSONDecodeError, ValidationError) as exc:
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
