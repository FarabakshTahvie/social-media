import base64
import json
import re
import uuid

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from apps.llm.errors import LLMError
from apps.llm.types import ChatResult, ToolCall, Usage

SKIP_SIGNATURE = b"skip_thought_signature_validator"  # documented last-resort dummy signature

_NET_MODULES = {"httpx", "httpx2", "httpcore", "httpcore2"}


def _transport_kind(exc: BaseException) -> str | None:
    cur: BaseException | None = exc
    for _ in range(4):  # walk __cause__ / __context__ chain
        if cur is None:
            break
        if type(cur).__module__.split(".")[0] in _NET_MODULES:
            name = type(cur).__name__
            if "Status" in name:
                return None
            return "timeout" if "Timeout" in name else "network"
        cur = cur.__cause__ or cur.__context__
    return None


def map_gemini_error(exc: Exception) -> LLMError:
    kind = _transport_kind(exc)
    if kind:
        return LLMError(kind, f"{type(exc).__name__}: {exc}")
    if isinstance(exc, genai_errors.APIError):
        code = exc.code
        msg = str(exc.message or exc)
        blob = json.dumps(exc.details, default=str) if exc.details else msg
        retry_after = None
        m = re.search(r'"retryDelay":\s*"([\d.]+)s"', blob)
        if m:
            retry_after = float(m.group(1))
        if code == 429:
            daily = "PerDay" in blob or "per day" in blob.lower()
            return LLMError(
                "quota" if daily else "rate_limit", msg, status=429, retry_after=retry_after
            )
        if code in (401, 403):
            return LLMError("auth", msg, status=code)
        if code == 503:
            return LLMError("overloaded", msg, status=code, retry_after=retry_after)
        if code == 408 or code == 504:
            return LLMError("timeout", msg, status=code)
        if code >= 500:
            return LLMError("server", msg, status=code)
        if code in (400, 404):
            return LLMError("bad_request", msg, status=code)
        return LLMError("unknown", msg, status=code)
    return LLMError("unknown", f"{type(exc).__name__}: {exc}")


def _user_parts(content) -> list[types.Part]:
    if isinstance(content, str):
        return [types.Part(text=content)]
    parts = []
    for item in content:
        if item["type"] == "text":
            parts.append(types.Part(text=item["text"]))
        elif item["type"] == "image_url":
            url = item["image_url"]["url"]
            m = re.match(r"data:(.+?);base64,(.*)", url, re.S)
            if not m:
                raise LLMError("bad_request", "only data: URLs are supported for images")
            parts.append(
                types.Part.from_bytes(data=base64.b64decode(m.group(2)), mime_type=m.group(1))
            )
        elif item["type"] == "input_audio":  # OpenAI-style audio part
            a = item["input_audio"]
            parts.append(
                types.Part.from_bytes(
                    data=base64.b64decode(a["data"]), mime_type=f"audio/{a.get('format', 'mp3')}"
                )
            )
    return parts


def to_gemini(messages: list[dict]) -> tuple[str | None, list[types.Content]]:
    """OpenAI-style history -> (system_instruction, contents)."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system") or None
    contents: list[types.Content] = []
    pending: list[types.Part] = []  # consecutive tool/user messages merge into one user turn
    call_names: dict[str, str] = {}

    def flush():
        nonlocal pending
        if pending:
            contents.append(types.Content(role="user", parts=pending))
            pending = []

    for m in messages:
        role = m["role"]
        if role == "system":
            continue
        if role == "tool":
            name = call_names.get(m["tool_call_id"], m.get("name", "tool"))
            pending.append(
                types.Part.from_function_response(name=name, response={"result": m["content"]})
            )
        elif role == "user":
            pending.extend(_user_parts(m["content"]))
        elif role == "assistant":
            flush()
            saved = (m.get("provider_data") or {}).get("gemini_parts")
            parts: list[types.Part] = []
            if saved:  # exact round trip: keeps thought signatures where they were received
                for p in saved:
                    part = types.Part(text=p.get("text"), thought=p.get("thought") or None)
                    if p.get("fc"):
                        part = types.Part(
                            function_call=types.FunctionCall(
                                name=p["fc"]["name"], args=p["fc"]["args"], id=p["fc"].get("id")
                            )
                        )
                    if p.get("sig"):
                        part.thought_signature = base64.b64decode(p["sig"])
                    parts.append(part)
            else:  # history produced by another provider
                if m.get("content"):
                    parts.append(types.Part(text=m["content"]))
                for i, tc in enumerate(m.get("tool_calls") or []):
                    part = types.Part(
                        function_call=types.FunctionCall(
                            name=tc["function"]["name"],
                            args=json.loads(tc["function"]["arguments"] or "{}"),
                        )
                    )
                    if i == 0:
                        part.thought_signature = SKIP_SIGNATURE
                    parts.append(part)
            for tc in m.get("tool_calls") or []:
                call_names[tc["id"]] = tc["function"]["name"]
            contents.append(types.Content(role="model", parts=parts))
    flush()
    return system, contents


def to_gemini_tools(tools: list[dict] | None) -> list[types.Tool] | None:
    if not tools:
        return None
    decls = [
        types.FunctionDeclaration(
            name=t["function"]["name"],
            description=t["function"].get("description", ""),
            parameters_json_schema=t["function"].get("parameters"),
        )
        for t in tools
    ]
    return [types.Tool(function_declarations=decls)]


def build_config(system, tools, params: dict) -> types.GenerateContentConfig:
    p = dict(params)
    if "max_tokens" in p:
        p["max_output_tokens"] = p.pop("max_tokens")
    level = p.pop("thinking_level", None)
    if level:
        p["thinking_config"] = types.ThinkingConfig(thinking_level=level)
    try:
        return types.GenerateContentConfig(
            system_instruction=system, tools=to_gemini_tools(tools), **p
        )
    except Exception as exc:  # pydantic: unknown / invalid param
        raise LLMError("bad_request", f"invalid Gemini params: {exc}") from exc


class GeminiAdapter:
    def client(self, provider, api_key: str, timeout: float) -> genai.Client:
        base = ((provider.base_url if provider else "") or "").strip().rstrip("/") or None
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(base_url=base, timeout=int(timeout * 1000)),
        )

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout) -> ChatResult:
        system, contents = to_gemini(messages)
        config = build_config(system, tools, params)
        client = self.client(provider, api_key, timeout)
        try:
            resp = client.models.generate_content(
                model=model.model_id, contents=contents, config=config
            )
        except Exception as exc:  # noqa: BLE001
            raise map_gemini_error(exc) from exc
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()

        if resp.prompt_feedback and resp.prompt_feedback.block_reason:
            raise LLMError("content_filter", f"blocked: {resp.prompt_feedback.block_reason}")
        if not resp.candidates or not resp.candidates[0].content:
            fr = resp.candidates[0].finish_reason if resp.candidates else "NO_CANDIDATES"
            raise LLMError("content_filter", f"empty response: {fr}")

        cand = resp.candidates[0]
        text, calls, saved = [], [], []
        for part in cand.content.parts or []:
            rec: dict = {}
            if part.function_call:
                fc = part.function_call
                cid = fc.id or f"call_{uuid.uuid4().hex[:12]}"
                calls.append(ToolCall(id=cid, name=fc.name, arguments=dict(fc.args or {})))
                rec["fc"] = {"name": fc.name, "args": dict(fc.args or {}), "id": cid}
            elif part.text is not None:
                rec["text"] = part.text
                rec["thought"] = bool(part.thought)
                if not part.thought:
                    text.append(part.text)
            if part.thought_signature:
                rec["sig"] = base64.b64encode(part.thought_signature).decode()
            if rec:
                saved.append(rec)

        um = resp.usage_metadata
        usage = Usage(
            input_tokens=(um.prompt_token_count or 0) if um else 0,
            output_tokens=(um.candidates_token_count or 0) if um else 0,
            reasoning_tokens=(um.thoughts_token_count or 0) if um else 0,
            cached_tokens=(um.cached_content_token_count or 0) if um else 0,
        )
        assistant = {
            "role": "assistant",
            "content": "".join(text) or None,
            "provider_data": {"gemini_parts": saved},
        }
        if calls:
            assistant["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in calls
            ]
        return ChatResult(
            text="".join(text),
            tool_calls=calls,
            usage=usage,
            finish_reason=str(cand.finish_reason or ""),
            assistant_message=assistant,
            raw=resp.model_dump(mode="json", exclude_none=True),
        )
