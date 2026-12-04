# فاز ۲ — Gateway مدل‌ها: آداپتر، چرخش کلید، fallback، توکن

**هدف:** `generate('web_cleaner', messages)` را صدا بزنی و خودش: کلید مناسب را انتخاب کند، روی خطا طبق قانون به کلید یا مدل بعدی برود، و هر تلاش را با توکن‌ها ثبت کند.
**پیش‌نیاز:** فاز ۱.

## رفتار (این‌ها مشخصات تست‌شده‌اند)
**انتخاب کلید** (داخل یک گام):
- فقط کلیدهای غیر `disabled` و بیرون از cooldown.
- `ordered`: ترتیب `StepKey`؛ اگر خالی بود، `ApiKey.priority`.
- `smart`: کمترین تماس در ۶۰ ثانیه‌ی اخیر، بعد کمترین `fail_count`، بعد قدیمی‌ترین `last_used_at`.
  - **چسبنده برای کش پرامپت:** اگر `run_id` و `agent` داده شود، کلیدی که موفق جواب داد برای همان `(run, agent, گام)` در تماس‌های بعدی اول می‌آید، تا وقتی که cooldown/غیرفعال نشده. چرا: کش پرامپت providerها (Gemini implicit، DeepSeek disk cache، Anthropic) به حساب/کلید وابسته است؛ اگر `smart` وسط یک حلقه‌ی ابزار بین دو کلید بچرخد، پیشوند طولانی (system prompt + تاریخچه) هر بار از نو با قیمت کامل حساب می‌شود. ایجنت‌های مختلف و اجراهای مختلف همچنان بین کلیدها پخش می‌شوند.

**واکنش به خطا** (پیش‌فرض سراسری؛ هر گام با `on_error` تغییرش می‌دهد؛ اولویت: کد HTTP دقیق ← نوع خطا ← پیش‌فرض):

| نوع | معنی | اکشن پیش‌فرض | اثر روی کلید |
| --- | --- | --- | --- |
| `rate_limit` (429) | سرعت | `next_key` | cooldown (`retry-after` یا ۳۰ ثانیه) |
| `quota` | سهمیه‌ی روزانه/اعتبار | `next_key` | cooldown ۳ ساعت |
| `overloaded` (503/529) | شلوغی | `next_model` | — |
| `server` (5xx) | خطای سرور | `retry_same` سپس `next_model` | — |
| `timeout` / `network` | شبکه | `retry_same` سپس `next_model` | — |
| `auth` (401/403) | کلید بد | `disable_key` | `disabled` |
| `content_filter` | فیلتر محتوا | `next_model` | — |
| `bad_request` (400) | درخواست غلط | `fail` (بلافاصله خطا) | — |

اکشن‌ها: `retry_same`، `next_key`، `next_model`، `disable_key`، `fail`. مثال قانون یک گام: `{"503": "next_model", "429": "next_key"}`.

**پارامترها:** `default_params` مدل ← `step.params` ← پارامتر تماس؛ بعد `blocked_params` حذف می‌شود.

**ثبت:** هر تلاش یک `LLMCall` است (موفق یا ناموفق) با اکشن گرفته‌شده. `request` بدون بایت تصویر/صوت و بدون `provider_data` ذخیره می‌شود (`redact`).

**نکته‌های مدل‌ها:**
- OpenAI SDK با `max_retries=0` ساخته می‌شود؛ تلاش مجدد کار روتر است.
- Gemini 3: امضای فکر (`thought_signature`) در `provider_data.gemini_parts` ذخیره و در نوبت بعد عیناً برگردانده می‌شود. اگر تاریخچه از provider دیگری آمده باشد، امضای ساختگیِ مستندات (`skip_thought_signature_validator`) روی اولین function call گذاشته می‌شود. یعنی fallback وسط حلقه‌ی ابزار از DeepSeek به Gemini ممکن است.
- DeepSeek thinking + tools: `reasoning_content` در `provider_data` می‌ماند و فقط برای providerهایی با `echo_reasoning_content=True` ارسال می‌شود.
- ورودی چندرسانه‌ای به صورت OpenAI-style: `image_url` (data URL) و `input_audio` (`{data, format}`)؛ آداپتر Gemini آن‌ها را به `Part.from_bytes` تبدیل می‌کند.

## reasoning effort (متن آزاد + قالب نگاشت)
مدل‌ها مقدارهای جدید (`xhigh`، `max`، …) اضافه می‌کنند و هر provider اسم پارامتر خودش را دارد؛ پس:
- **مقدار** = متن آزاد روی `ProfileStep.effort` (خالی = پیش‌فرض خود مدل؛ هیچ پارامتری فرستاده نمی‌شود). می‌شود در هر تماس با `generate(..., effort="high")` هم عوضش کرد.
- **نگاشت** = داده روی `LLMModel`: `effort_template` (پارامترها با جای‌گذار `{effort}`)، `effort_overrides` (برای یک مقدار خاص، مثلاً `none` ← خاموش کردن thinking)، `effort_choices` (فقط پیشنهاد UI؛ هر متنی پذیرفته می‌شود).
- مدلی که `effort_template` ندارد، effort را نادیده می‌گیرد (نه خطا)، و پنل هشدار می‌دهد.
- مقدارهای سید (بررسی‌شده با مستندات ۳۰ نوامبر ۲۰۲۶): Gemini `thinking_level` ∈ minimal/low/medium/high (پشتیبانی هر مدل فرق دارد)؛ DeepSeek `reasoning_effort` ∈ low/high/max و `none` ← `thinking: disabled`؛ Claude `low/medium/high/xhigh/max` که از طریق endpoint سازگار با OpenAI معمولاً `reasoning_effort` است **ولی به gateway شما بستگی دارد: قالب را ویرایش کن**.
- در سید effort عمداً خالی است تا روی endpointی که پارامتر را رد می‌کند چیزی نشکند. پیشنهاد بعد از تست: cleaner/ترنسکریپت کم، Builder متوسط، Orchestrator بالا.
- `LLMCall.effort` ثبت می‌شود و در چت، تایم‌لاین و جزئیات تماس دیده می‌شود. توکن‌های reasoning هم جدا شمرده می‌شوند.

## کش پرامپت و هزینه (مهم)
- کش providerها **پیشوندی** است: فقط ابتدای پرامپت که بایت‌به‌بایت با تماس قبل یکی باشد ارزان حساب می‌شود. پس تاریخچه باید append-only باشد: چیزی را وسط آن عوض یا حذف نکن.
- `LLMCall.cached_tokens` همین را اندازه می‌گیرد؛ در پنل (چت و تایم‌لاین) دیده می‌شود. اگر در حلقه‌ی ایجنت عدد cache از تماس دوم به بعد صفر بود، یا کلید عوض شده یا پیشوند تغییر کرده.
- Claude از طریق endpoint سازگار با OpenAI: بسته به `base_url` شما ممکن است کش اصلاً فعال نباشد (کش صریح Anthropic به `cache_control` نیاز دارد). این را روی endpoint خودت بسنج.
- fallback وسط حلقه (تغییر provider) ناگزیر کش را از دست می‌دهد؛ برای همین فقط روی خطا اتفاق می‌افتد.

## وظایف
1. `types.py`، `errors.py`.
2. آداپترها: `adapters/base.py`، `openai_compat.py`، `gemini.py`.
3. `router.py` (`generate`).
4. تست‌های روتر و آداپتر.

## کد مرجع
**`apps/llm/types.py`**

```python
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
```

**`apps/llm/errors.py`**

```python
class LLMError(Exception):
    """Normalized error raised by every adapter."""

    def __init__(
        self,
        kind: str,
        message: str = "",
        *,
        status: int | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message
        self.status = status
        self.retry_after = retry_after


class BudgetExceeded(Exception):
    """The run spent its token budget. Not an LLMError: no fallback should hide it."""


class AllAttemptsFailed(Exception):
    def __init__(self, attempts: list[dict]):
        super().__init__(f"all attempts failed ({len(attempts)})")
        self.attempts = attempts


# kinds: rate_limit quota overloaded server timeout network auth bad_request content_filter unknown
DEFAULT_ACTIONS = {
    "rate_limit": "next_key",
    "quota": "next_key",
    "overloaded": "next_model",
    "server": "retry_same",
    "timeout": "retry_same",
    "network": "retry_same",
    "auth": "disable_key",
    "bad_request": "fail",
    "content_filter": "next_model",
    "unknown": "next_model",
}
# cooldown seconds applied to a key when the provider says "slow down"
DEFAULT_COOLDOWNS = {"rate_limit": 30, "quota": 3 * 3600}


def decide_action(on_error: dict, err: LLMError) -> str:
    """Priority: exact HTTP status in on_error > kind in on_error > global default."""
    if err.status is not None and str(err.status) in on_error:
        return on_error[str(err.status)]
    if err.kind in on_error:
        return on_error[err.kind]
    return DEFAULT_ACTIONS.get(err.kind, "next_model")
```

**`apps/llm/adapters/base.py`**

```python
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


def clean_messages(messages: list[dict], *, echo_reasoning: bool = False) -> list[dict]:
    """Strip internal keys before sending to an OpenAI-style API.

    provider_data never leaves our process; reasoning_content is re-attached only for
    providers that require it (DeepSeek thinking mode + tool calls).
    """
    out = []
    for m in messages:
        pd = m.get("provider_data") or {}
        m2 = {k: v for k, v in m.items() if k != "provider_data"}
        if echo_reasoning and pd.get("reasoning_content"):
            m2["reasoning_content"] = pd["reasoning_content"]
        out.append(m2)
    return out
```

**`apps/llm/adapters/openai_compat.py`**

```python
import json

import openai
from openai import OpenAI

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
        try:
            resp = self.client(provider, api_key, timeout).chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            raise map_openai_error(exc) from exc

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
```

**`apps/llm/adapters/gemini.py`**

```python
import base64
import json
import re
import uuid

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from apps.llm.errors import LLMError
from apps.llm.types import ChatResult, ToolCall, Usage

SKIP_SIGNATURE = b"skip_thought_signature_validator"  # documented last-resort dummy signature


def map_gemini_error(exc: Exception) -> LLMError:
    if isinstance(exc, httpx.TimeoutException):
        return LLMError("timeout", str(exc))
    if isinstance(exc, httpx.TransportError):
        return LLMError("network", str(exc))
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
    def client(self, api_key: str, timeout: float) -> genai.Client:
        return genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout * 1000))
        )

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout) -> ChatResult:
        system, contents = to_gemini(messages)
        config = build_config(system, tools, params)
        try:
            resp = self.client(api_key, timeout).models.generate_content(
                model=model.model_id, contents=contents, config=config
            )
        except Exception as exc:  # noqa: BLE001
            raise map_gemini_error(exc) from exc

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
```

**`apps/llm/router.py`**

```python
"""Profile router: model fallback + key rotation + usage logging.

generate('web_cleaner', messages) walks the profile's steps in order. Inside a step it walks
the usable keys. Every attempt is one LLMCall row.
"""

import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.llm.adapters.gemini import GeminiAdapter
from apps.llm.adapters.openai_compat import OpenAICompatAdapter
from apps.llm.errors import (
    DEFAULT_COOLDOWNS,
    AllAttemptsFailed,
    BudgetExceeded,
    LLMError,
    decide_action,
)
from apps.llm.models import ApiKey, LLMCall, Profile
from apps.llm.types import ChatResult

ADAPTERS = {"openai_compat": OpenAICompatAdapter(), "gemini": GeminiAdapter()}
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
sleep = time.sleep  # tests replace this


# Provider-side prompt caches are per account/key. In a multi-turn agent loop the long shared prefix
# is only cheap if the SAME key serves every turn, so 'smart' keys are sticky per (run, agent, step).
_STICKY: dict[tuple, int] = {}


def _candidate_keys(step, profile, sticky_id: int | None = None) -> list[ApiKey]:
    now = timezone.now()
    explicit = list(step.stepkey_set.order_by("order").values_list("key_id", flat=True))
    qs = ApiKey.objects.filter(provider=step.model.provider).exclude(status=ApiKey.Status.DISABLED)
    if explicit:
        qs = qs.filter(pk__in=explicit)
    qs = qs.filter(Q(cooldown_until__isnull=True) | Q(cooldown_until__lte=now))
    keys = list(
        qs.annotate(
            recent=Count("calls", filter=Q(calls__created_at__gte=now - timedelta(seconds=60)))
        )
    )
    if profile.key_strategy == "smart":
        keys.sort(key=lambda k: (k.recent, k.fail_count, k.last_used_at or EPOCH))
        if sticky_id is not None:  # stay on the key that served this agent (keeps its prompt cache)
            keys.sort(key=lambda k: k.pk != sticky_id)  # stable: only moves the sticky key to front
    elif explicit:
        keys.sort(key=lambda k: explicit.index(k.pk))
    else:
        keys.sort(key=lambda k: (k.priority, k.pk))
    return keys


def _subst(value, effort: str):
    if isinstance(value, str):
        return value.replace("{effort}", effort)
    if isinstance(value, dict):
        return {k: _subst(v, effort) for k, v in value.items()}
    if isinstance(value, list):
        return [_subst(v, effort) for v in value]
    return value


def effort_params(model, effort: str) -> dict:
    """Free-text effort -> provider params, using the model's own template (data, not code)."""
    if not effort:
        return {}
    if effort in model.effort_overrides:
        return dict(model.effort_overrides[effort])
    return _subst(model.effort_template, effort) if model.effort_template else {}


def _merge(a: dict, b: dict) -> dict:
    """Shallow merge, except extra_body which is merged one level deeper."""
    out = {**a, **b}
    if isinstance(a.get("extra_body"), dict) and isinstance(b.get("extra_body"), dict):
        out["extra_body"] = {**a["extra_body"], **b["extra_body"]}
    return out


def _final_params(step, extra: dict | None, effort: str = "") -> dict:
    eff = effort_params(step.model, effort if effort else step.effort)
    params = _merge(_merge(step.model.default_params, eff), _merge(step.params, extra or {}))
    for blocked in step.model.blocked_params:
        params.pop(blocked, None)
    return params


def _cost(model, usage):
    if model.price_in_per_m is None or model.price_out_per_m is None:
        return None
    return (
        Decimal(usage.input_tokens) * model.price_in_per_m
        + Decimal(usage.output_tokens + usage.reasoning_tokens) * model.price_out_per_m
    ) / Decimal(1_000_000)


def redact(messages: list[dict]) -> list[dict]:
    """Request copy that is safe to store: no image bytes, no provider_data, capped strings."""

    def cap(s):
        return s if len(s) <= 50_000 else s[:50_000] + f"…[+{len(s) - 50_000} chars]"

    out = []
    for m in messages:
        m2 = {k: v for k, v in m.items() if k != "provider_data"}
        c = m2.get("content")
        if isinstance(c, str):
            m2["content"] = cap(c)
        elif isinstance(c, list):
            items = []
            for it in c:
                if it.get("type") == "image_url":
                    items.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"[image {len(it['image_url']['url'])} chars]"},
                        }
                    )
                elif it.get("type") == "input_audio":
                    items.append(
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": f"[audio {len(it['input_audio']['data'])} chars]",
                                "format": it["input_audio"].get("format"),
                            },
                        }
                    )
                else:
                    items.append(it)
            m2["content"] = items
        out.append(m2)
    return out


def _apply_key_effects(key: ApiKey, err: LLMError, action: str):
    key.last_error = f"{err.kind}: {err.message}"[:500]
    key.fail_count += 1
    if action == "disable_key":
        key.status = ApiKey.Status.DISABLED
    elif err.kind in DEFAULT_COOLDOWNS:
        seconds = err.retry_after or DEFAULT_COOLDOWNS[err.kind]
        key.status = ApiKey.Status.COOLDOWN
        key.cooldown_until = timezone.now() + timedelta(seconds=seconds)
    key.save()


def enforce_budget(run_id) -> None:
    """Stop BEFORE a call when the run already spent its token budget (input+output+reasoning)."""
    from apps.workflows.models import Run  # lazy: llm must not hard-depend on workflows

    budget = Run.objects.filter(pk=run_id).values_list("token_budget", flat=True).first()
    if not budget:
        return
    used = (
        LLMCall.objects.filter(run_id=run_id).aggregate(
            t=Sum("input_tokens") + Sum("output_tokens") + Sum("reasoning_tokens")
        )["t"]
        or 0
    )
    if used >= budget:
        raise BudgetExceeded(f"token budget exhausted: {used} of {budget}")


def generate(
    profile_slug: str,
    messages: list[dict],
    *,
    tools: list[dict] | None = None,
    params: dict | None = None,
    run_id=None,
    agent: str = "",
    effort: str = "",
) -> ChatResult:
    if run_id:
        enforce_budget(run_id)
    profile = Profile.objects.get(slug=profile_slug, is_active=True)
    steps = profile.steps.select_related("model__provider").filter(
        model__is_active=True, model__provider__is_active=True
    )
    attempts: list[dict] = []
    n = 0
    safe_request = redact(messages)

    for step in steps:
        sticky_key = (str(run_id), agent, step.order) if run_id and agent else None
        keys = _candidate_keys(step, profile, _STICKY.get(sticky_key))
        if not keys:
            attempts.append(
                {"step": step.order, "model": step.model.slug, "skipped": "no_usable_key"}
            )
            continue
        final_params = _final_params(step, params, effort)
        used_effort = effort or step.effort
        same, i = 0, 0
        while i < len(keys):
            if n >= profile.max_attempts:
                raise AllAttemptsFailed(attempts)
            key, n = keys[i], n + 1
            started = time.monotonic()
            base = dict(
                run_id=run_id,
                agent=agent,
                profile=profile.slug,
                step_order=step.order,
                model=step.model,
                key=key,
                attempt=n,
                params=final_params,
                effort=used_effort,
                request={"messages": safe_request, "tools": tools},
            )
            try:
                result = ADAPTERS[step.model.provider.kind].chat(
                    provider=step.model.provider,
                    api_key=key.secret,
                    model=step.model,
                    messages=messages,
                    tools=tools,
                    params=final_params,
                    timeout=step.timeout_s,
                )
            except LLMError as err:
                action = decide_action(step.on_error, err)
                if action == "retry_same" and same >= step.max_retries_same:
                    action = "next_model"
                LLMCall.objects.create(
                    **base,
                    ok=False,
                    error_kind=err.kind,
                    http_status=err.status,
                    error_message=err.message[:2000],
                    action=action,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
                attempts.append(
                    {
                        "step": step.order,
                        "model": step.model.slug,
                        "key": key.label,
                        "kind": err.kind,
                        "status": err.status,
                        "action": action,
                    }
                )
                if action == "fail":
                    raise
                _apply_key_effects(key, err, action)
                if action == "retry_same":
                    same += 1
                    sleep(min(2**same, 10))
                    continue
                if action in ("next_key", "disable_key"):
                    i, same = i + 1, 0
                    continue
                break  # next_model
            else:
                u = result.usage
                call = LLMCall.objects.create(
                    **base,
                    ok=True,
                    input_tokens=u.input_tokens,
                    output_tokens=u.output_tokens,
                    reasoning_tokens=u.reasoning_tokens,
                    cached_tokens=u.cached_tokens,
                    cost_usd=_cost(step.model, u),
                    response=result.raw,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
                if sticky_key:
                    _STICKY[sticky_key] = key.pk
                key.last_used_at = timezone.now()
                key.fail_count = 0
                if key.status == ApiKey.Status.COOLDOWN:
                    key.status = ApiKey.Status.OK
                key.save()
                result.call_id = call.pk
                return result
    raise AllAttemptsFailed(attempts)
```

### تست‌ها (مشخصات اجرایی رفتار)
**`tests/test_llm_router.py`**

```python
import pytest
from django.core.management import call_command

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.models import ApiKey, LLMCall, Profile, Provider
from apps.llm.types import ChatResult, Usage

pytestmark = pytest.mark.django_db


class Scripted:
    """Fake adapter: outcomes keyed by (model_id, key_label) -> list consumed in order."""

    def __init__(self, script):
        self.script, self.calls = script, []

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout):
        # Fernet is non-deterministic: you can never filter(secret=...) in SQL
        label = next(
            k.label for k in ApiKey.objects.filter(provider=provider) if k.secret == api_key
        )
        self.calls.append((model.model_id, label, dict(params)))
        outcome = self.script[(model.model_id, label)].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return ChatResult(text=outcome, usage=Usage(input_tokens=10, output_tokens=5))


@pytest.fixture
def setup(monkeypatch):
    call_command("seed_models")
    monkeypatch.setattr(router, "sleep", lambda s: None)
    g = Provider.objects.get(slug="gemini")
    d = Provider.objects.get(slug="deepseek")
    for label, prio in [("g1", 1), ("g2", 2)]:
        ApiKey.objects.create(provider=g, label=label, secret=f"secret-{label}", priority=prio)
    ApiKey.objects.create(provider=d, label="d1", secret="secret-d1")
    Profile.objects.filter(slug="web_cleaner").update(key_strategy="ordered")

    def install(script):
        fake = Scripted(script)
        monkeypatch.setitem(router.ADAPTERS, "gemini", fake)
        monkeypatch.setitem(router.ADAPTERS, "openai_compat", fake)
        return fake

    return install


M35, M31, DS = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "deepseek-flash"


def test_rate_limit_rotates_key_and_sets_cooldown(setup):
    fake = setup(
        {
            (M35, "g1"): [LLMError("rate_limit", "slow", status=429, retry_after=9)],
            (M35, "g2"): ["ok"],
        }
    )
    r = router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert r.text == "ok"
    assert [c[:2] for c in fake.calls] == [(M35, "g1"), (M35, "g2")]
    g1 = ApiKey.objects.get(label="g1")
    assert g1.status == "cooldown" and g1.cooldown_until is not None
    assert LLMCall.objects.filter(ok=False, error_kind="rate_limit", action="next_key").count() == 1


def test_503_goes_to_next_model(setup):
    fake = setup(
        {(M35, "g1"): [LLMError("overloaded", "busy", status=503)], (M31, "g1"): ["from-31"]}
    )
    r = router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert r.text == "from-31"
    assert [c[0] for c in fake.calls] == [M35, M31]


def test_per_step_override_beats_default(setup):
    # default for 429 is next_key; override says next_model
    step = Profile.objects.get(slug="web_cleaner").steps.get(order=1)
    step.on_error = {"429": "next_model"}
    step.save()
    fake = setup(
        {(M35, "g1"): [LLMError("rate_limit", "x", status=429)], (M31, "g2"): ["ok"]}
    )  # g1 is cooling down, so g2 serves the next model
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert [c[0] for c in fake.calls] == [M35, M31]


def test_server_error_retries_same_then_next_model(setup):
    fake = setup({(M35, "g1"): [LLMError("server", "x", status=500)] * 2, (M31, "g1"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert [c[:2] for c in fake.calls] == [(M35, "g1"), (M35, "g1"), (M31, "g1")]


def test_auth_disables_key(setup):
    setup({(M35, "g1"): [LLMError("auth", "bad key", status=401)], (M35, "g2"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert ApiKey.objects.get(label="g1").status == "disabled"


def test_bad_request_fails_fast(setup):
    setup({(M35, "g1"): [LLMError("bad_request", "nope", status=400)]})
    with pytest.raises(LLMError):
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert LLMCall.objects.count() == 1


def test_step_without_keys_is_skipped_and_all_fail_raises(setup):
    ApiKey.objects.filter(provider__slug="gemini").update(status="disabled")
    fake = setup({(DS, "d1"): [LLMError("overloaded", "x", status=503)]})
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert any(a.get("skipped") == "no_usable_key" for a in e.value.attempts)
    assert [c[0] for c in fake.calls] == [DS]


def test_blocked_params_are_stripped_and_tokens_logged(setup):
    fake = setup({(M35, "g1"): ["ok"]})
    router.generate(
        "web_cleaner",
        [{"role": "user", "content": "hi"}],
        params={"temperature": 0.2, "max_tokens": 100},
        run_id=None,
        agent="t",
    )
    assert fake.calls[0][2] == {"max_tokens": 100}  # temperature blocked for 3.5
    c = LLMCall.objects.get()
    assert (c.input_tokens, c.output_tokens, c.ok, c.agent) == (10, 5, True, "t")


def test_smart_strategy_prefers_least_recently_used(setup):
    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup({(M35, "g1"): ["a", "a"], (M35, "g2"): ["b", "b"]})
    for _ in range(2):
        router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert {c[1] for c in fake.calls} == {"g1", "g2"}  # alternated, not always g1


def test_secret_is_encrypted_at_rest():
    from django.db import connection

    p = Provider.objects.create(slug="x", name="x", kind="gemini")
    k = ApiKey.objects.create(provider=p, label="k", secret="AIzaSECRET123456")
    with connection.cursor() as cur:
        cur.execute("select secret from llm_apikey where id=%s", [k.pk])
        raw = cur.fetchone()[0]
    assert raw != "AIzaSECRET123456" and "SECRET" not in raw
    assert ApiKey.objects.get(pk=k.pk).secret == "AIzaSECRET123456"
    assert ApiKey.objects.get(pk=k.pk).masked == "AIza…56"


def test_smart_keys_are_sticky_per_run_and_agent_for_prompt_caching(setup):
    import uuid

    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup({(M35, "g1"): ["a"] * 6, (M35, "g2"): ["b"] * 6})
    run = uuid.uuid4()
    msgs = [{"role": "user", "content": "hi"}]
    for _ in range(4):
        router.generate("web_cleaner", msgs, run_id=run, agent="builder:s1")
    assert (
        len({c[1] for c in fake.calls}) == 1
    )  # one key for the whole loop => its cache keeps hitting
    first = fake.calls[0][1]
    router.generate("web_cleaner", msgs, run_id=run, agent="builder:s2")
    assert fake.calls[-1][1] != first  # a different agent is spread to the least-used key


def test_sticky_key_is_dropped_when_it_goes_into_cooldown(setup):
    import uuid

    Profile.objects.filter(slug="web_cleaner").update(key_strategy="smart")
    fake = setup(
        {(M35, "g1"): ["a", LLMError("rate_limit", "x", status=429)], (M35, "g2"): ["b"] * 3}
    )
    run = uuid.uuid4()
    msgs = [{"role": "user", "content": "hi"}]
    router.generate("web_cleaner", msgs, run_id=run, agent="x")
    stuck = fake.calls[0][1]
    router.generate("web_cleaner", msgs, run_id=run, agent="x")  # sticky key rate-limits -> rotates
    assert fake.calls[-1][1] != stuck
    router.generate("web_cleaner", msgs, run_id=run, agent="x")
    assert fake.calls[-1][1] == fake.calls[-2][1]  # and sticks to the new one


# ------------------------------------------------------------------ reasoning effort
def _step(slug, effort=""):
    from apps.llm.models import ProfileStep

    step = ProfileStep.objects.filter(model__slug=slug).first()
    step.effort = effort
    step.save()
    return ProfileStep.objects.select_related("model").get(pk=step.pk)


def test_effort_is_free_text_and_translated_per_model_template(setup):
    call_command("seed_models")
    g = _step("gemini-3-5-flash-lite", "high")
    assert router._final_params(g, None) == {"thinking_level": "high"}
    # any text is accepted: xhigh / max are just strings that the model's template carries through
    assert router._final_params(_step("claude-haiku-5-5", "xhigh"), None) == {
        "reasoning_effort": "xhigh"
    }
    ds = _step("deepseek-flash", "max")
    assert router._final_params(ds, None) == {
        "reasoning_effort": "max",
        "extra_body": {"thinking": {"type": "enabled"}},
    }
    # a value-specific override (DeepSeek 'none' = thinking off) replaces the template
    off = _step("deepseek-flash", "none")
    assert router._final_params(off, None) == {"extra_body": {"thinking": {"type": "disabled"}}}


def test_empty_effort_sends_nothing_and_unknown_knob_is_ignored(setup):
    call_command("seed_models")
    assert router._final_params(_step("gemini-3-5-flash-lite", ""), None) == {}
    step = _step("gemini-3-1-flash-lite", "high")
    step.model.effort_template = {}
    assert (
        router._final_params(step, None) == {}
    )  # model without a template: effort is ignored, not an error


def test_explicit_params_and_per_call_effort_win_and_extra_body_merges(setup):
    call_command("seed_models")
    ds = _step("deepseek-flash", "high")
    merged = router._final_params(ds, {"extra_body": {"foo": 1}, "max_tokens": 50}, effort="max")
    assert merged["reasoning_effort"] == "max" and merged["max_tokens"] == 50
    assert merged["extra_body"] == {"thinking": {"type": "enabled"}, "foo": 1}
    g = _step("gemini-3-5-flash-lite", "low")
    assert router._final_params(g, {"temperature": 0.3}) == {
        "thinking_level": "low"
    }  # blocked param stripped


def test_effort_reaches_the_adapter_and_is_logged(setup):
    p = Profile.objects.get(slug="web_cleaner")
    s = p.steps.get(order=1)
    s.effort = "high"
    s.save()
    fake = setup({(M35, "g1"): ["ok"]})
    router.generate("web_cleaner", [{"role": "user", "content": "hi"}])
    assert fake.calls[0][2] == {"thinking_level": "high"}
    assert LLMCall.objects.get().effort == "high"
```

**`tests/test_llm_adapters.py`**

```python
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
```

## معیار پذیرش
- [ ] هر دو فایل تست سبز (از جمله «کلید چسبنده» و «رها شدن کلید چسبنده بعد از cooldown»).
- [ ] **روی ماشین خودت:** با یک کلید Gemini واقعی، `generate('transcript', [{'role':'user','content':'سلام'}])` جواب بدهد و یک ردیف `LLMCall` با توکن‌های غیرصفر ثبت شود.
- [ ] **روی ماشین خودت:** یک حلقه‌ی ایجنت چندنوبتی با Gemini یا DeepSeek اجرا کن و `cached_tokens` را در تایم‌لاین ببین؛ از نوبت دوم باید غیرصفر شود.
- [ ] **روی ماشین خودت:** یک کلید عمداً غلط بگذار؛ کلید `disabled` شود و تماس با کلید بعدی ادامه یابد.
- [ ] **روی ماشین خودت:** `base_url` و کلید Claude را بگذار و یک تماس بزن؛ اگر endpoint شما پارامتر ناشناسی را رد کرد، همان را در `LLMModel.blocked_params` بگذار.

## دام‌ها
- نام فیلد مصرف در SDK جدید Gemini: `candidates_token_count` و `thoughts_token_count` (در پاسخ)؛ در تست‌ها ثابت شده‌اند.
- کولداون کلید بین گام‌ها مشترک است: کلیدی که برای یک مدل 429 گرفت، مدل بعدیِ همان provider را هم از آن کلید نمی‌گیرد.
- `max_attempts` پروفایل سقف کل تلاش‌هاست؛ بعد از آن `AllAttemptsFailed` با فهرست تلاش‌ها پرتاب می‌شود.

## یادداشت
`enforce_budget` (سقف توکن هر Run) داخل `router.py` هست و فقط وقتی `run_id` داده شود، با import تنبل از `apps.workflows.models.Run` کار می‌کند؛ تا فاز ۴ که `Run` وجود ندارد، تماس‌ها بدون `run_id` هستند و این مسیر اجرا نمی‌شود. تست و جزئیاتش در فاز ۹ است.
