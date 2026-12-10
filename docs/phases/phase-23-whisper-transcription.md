# فاز ۲۳ — رونویسی با API اختصاصی (Whisper و مشابه: `POST /v1/audio/transcriptions`)

**هدف:** علاوه بر حالت فعلی (مدل چندرسانه‌ای مثل Gemini که صوت را داخل پیام چت می‌گیرد)، بشود مدل‌های رونویسی با endpoint اختصاصی (`whisper-1`، `gpt-4o-transcribe`، Groq و هر gateway سازگار با OpenAI) را هم در پروفایل `transcript` گذاشت؛ به‌عنوان گام اول، گام fallback، یا تنها گام. بقیه‌ی سیستم (`transcribe_audio`، ابزار `transcribe_audio` در Orchestrator، گراف `transcript`) بدون تغییر کار می‌کند.
**پیش‌نیاز:** فازهای ۰ تا ۲۲ سبز.
**وضعیت سند:** پیش‌نویس مرجع، اجرا نشده. بخش «ابهام‌ها» را روی gateway خودت قطعی کن و نتیجه را در `STATUS.md` بنویس.

## چرا تا امروز نمی‌شد

- `transcribe_audio` ← `generate_model("transcript")` ← `router.generate` ← `OpenAICompatAdapter.chat` ← `chat.completions.create`. در این مسیر صوت فقط به‌شکل part `input_audio` داخل پیام چت می‌رود؛ این را فقط مدل‌های چندرسانه‌ای می‌فهمند.
- Whisper یک endpoint دیگر است: آپلود فایل به‌صورت multipart روی `{base_url}/audio/transcriptions` و پاسخ `verbose_json` (متن + سگمنت‌های زمان‌دار). روی `/chat/completions` به‌جای آن خطای 400 می‌گیری.

## قواعد سخت کار (برای Claude Code؛ نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/llm/{models,admin,router,types,structured,keytest,seed}.py`، `apps/llm/adapters/{base,openai_compat}.py`، `apps/workflows/transcript.py`، `apps/panel/{chat,labels}.py`. فقط اگر تستی شکست خورد، تست مربوط را هم بخوان: `tests/{test_llm_router,test_llm_adapters,test_transcript,test_lab,test_settings_pages}.py`. چیز دیگری نخوان؛ `adapters/gemini.py` و `seed_models.py` تغییری نمی‌خواهند.
2. **دستورهای مجاز:** `uv run python manage.py makemigrations llm` (فقط **یک** migration تازه؛ اگر چیز دیگری ساخت از مسیر خارج شده‌ای)، `uv run python manage.py migrate`، `uv run python manage.py seed_models`، `make lint`، `make test`، `uv run pytest <فایل> -q`، `uv run python manage.py doctor`. `uv add` و هر تماس شبکه‌ای ممنوع است (SDK `openai` همین حالا `client.audio.transcriptions` را دارد).
3. **دست نزن به:** `adapters/gemini.py`، `apps/workflows/tools_inputs.py`، `graphs/`، قالب‌ها، `panel.js`/`panel.css`، `views.py`، `urls.py`، `settings.py`، `pyproject.toml`، `PROFILES` در `seed.py` (پروفایل `transcript` همان تک‌گام Gemini می‌ماند؛ تست فاز ۱ آن را گارد می‌کند)، `contracts.py`.
4. **ممنوع:** تابع یا endpoint جدید در روتر (`router.transcribe` نداریم؛ همه‌چیز از `router.generate`)؛ `import openai` بیرون از آداپتر و `keytest`؛ `async`؛ فیلد تازه‌ای جز `LLMModel.api`؛ تغییر `ProfileStep`؛ UI تازه برای انتخاب موتور رونویسی (انتخاب با ترتیب گام‌های پروفایل در `/panel/models/` انجام می‌شود)؛ پردازش یا تبدیل صوت در سمت سرور (ffmpeg و مشابه).
5. **تست:** فقط دو فایل بخش «تست‌ها» را بنویس. تست قدیمی که با این فاز تداخل دارد **بازنویسی شود، حذف نشود.**
6. **ابهام:** حدس نزن؛ با تست یا gateway واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قاعده‌ی ۲۵ پایین)، `docs/README.md`، `docs/architecture-agents.md` (یک بند کوتاه) و commit با پیام `phase-23: ...`.

## تصمیم‌ها

1. **فیلد `LLMModel.api`** (`chat` پیش‌فرض | `transcriptions`) تعیین می‌کند آداپتر کدام متد را صدا بزند. همه‌ی مدل‌های موجود `chat` می‌مانند.
2. **یک مسیر واحد:** `router.generate` برای گام `transcriptions` به‌جای `adapter.chat` متد `adapter.transcribe` را صدا می‌زند؛ چرخش کلید، fallback، ثبت `LLMCall`، `scrub` و بودجه دقیقاً مثل قبل کار می‌کنند.
3. **ورودی همان پیام قبلی است:** `transcribe_audio` تغییری جز یک کلید راهنما (`language`) ندارد. آداپتر رونویسی آخرین part `input_audio` را از `messages` پیدا می‌کند و بقیه‌ی پیام (دستورهای متنی، schema) را نادیده می‌گیرد.
4. **زبان** از `input_audio.language` می‌آید (کد دو یا سه‌حرفی مثل `fa`؛ غیر آن حذف می‌شود و Whisper خودش تشخیص می‌دهد). Gemini آن را نمی‌خواند و `clean_messages` قبل از ارسال به API چت آن را حذف می‌کند.
5. **گام رونویسی هرگز خطا نمی‌دهد وقتی نمی‌تواند سرویس بدهد؛ رد می‌شود** (مثل `no_usable_key`): بدون بخش صوتی ← `needs_audio`، قالب `aac` ← `unsupported_audio_format`، آداپتری که `transcribe` ندارد ← `unsupported_api`. چون `bad_request` در روتر یعنی «فوراً شکست»، استفاده از آن، fallback به Gemini را می‌کشت.
6. **خروجی دو شکل دارد:** `ChatResult.text` متن ساده‌ی رونویسی است (برای آزمایشگاه)، و فیلد جدید `ChatResult.json_text` همان رونویسی به شکل JSON `TranscriptDoc` است. `generate_model` اگر `json_text` بود آن را می‌خواند؛ پس گام Whisper در زنجیره‌ی `transcript` بی‌هیچ شاخه‌ای در `transcribe_audio` کار می‌کند.
7. **پارامترهای هر مدل داده است نه کد:** `whisper-1` با `default_params={"response_format": "verbose_json", "timestamp_granularities": ["segment"]}` سگمنت زمان‌دار می‌دهد؛ `gpt-4o-transcribe` فقط `{"response_format": "json"}` را قبول می‌کند و یک سگمنت بی‌زمان می‌دهد.
8. **توکن و هزینه:** Whisper با ثانیه حساب می‌شود نه توکن. `Usage()` صفر می‌ماند، `cost_usd` خالی است و مدت صوت در `LLMCall.response` (`duration`) می‌ماند.
9. **تست کلید:** برای مدل `transcriptions` با یک WAV ساکت یک‌ثانیه‌ای (ساخته‌شده در حافظه) انجام می‌شود.

## ۱. مدل داده: `LLMModel.api`

**`apps/llm/models.py`** — در کلاس `LLMModel`، درست بعد از خط `class LLMModel(models.Model):` (همان‌طور که `Provider` کلاس `Kind` دارد):

```python
    class Api(models.TextChoices):
        CHAT = "chat", "Chat (messages, tools)"
        TRANSCRIPTIONS = "transcriptions", "Audio transcriptions (POST /audio/transcriptions)"
```

و بعد از فیلد `model_id`:

```python
    api = models.CharField(
        max_length=20,
        choices=Api.choices,
        default=Api.CHAT,
        help_text="chat = the normal chat API; transcriptions = Whisper-style upload endpoint.",
    )
```

سپس `uv run python manage.py makemigrations llm` و `migrate`.

**`apps/llm/admin.py`** — `LLMModelAdmin.list_display`:

```python
    list_display = ("slug", "provider", "model_id", "api", "supports_vision", "is_active")
```

## ۲. توابع خالص رونویسی: `apps/llm/adapters/transcription.py` (جدید)

```python
"""Helpers for transcription endpoints (POST {base_url}/audio/transcriptions, Whisper-style).

Pure functions: no Django, no network. The adapter and the router share them, so "can this request
go to a transcription model?" is answered in one place.
"""

import base64
import io
import json
import re
import wave
from dataclasses import dataclass

LANG_RE = re.compile(r"^[a-z]{2,3}$")

# `input_audio.format` (what transcript.FORMATS produces) -> extension the endpoint accepts.
# "aac" is deliberately missing: the endpoint rejects raw AAC, so such a step is skipped.
UPLOAD_EXT = {
    "mp3": "mp3",
    "wav": "wav",
    "mp4": "m4a",
    "m4a": "m4a",
    "ogg": "ogg",
    "flac": "flac",
    "webm": "webm",
    "mpeg": "mpeg",
    "mpga": "mpga",
}


@dataclass(frozen=True)
class Audio:
    b64: str
    fmt: str
    language: str = ""


def find_audio(messages: list[dict]) -> Audio | None:
    """The NEWEST `input_audio` part of the request (a transcription model is one-shot)."""
    for m in reversed(messages):
        content = m.get("content")
        if not isinstance(content, list):
            continue
        for part in reversed(content):
            if isinstance(part, dict) and part.get("type") == "input_audio":
                a = part.get("input_audio") or {}
                if not a.get("data"):
                    continue
                lang = str(a.get("language") or "").lower()
                return Audio(
                    b64=a["data"],
                    fmt=str(a.get("format") or "mp3").lower(),
                    language=lang if LANG_RE.match(lang) else "",
                )
    return None


def upload_name(fmt: str) -> str | None:
    """File name sent in the multipart upload, or None when the endpoint cannot take this format."""
    ext = UPLOAD_EXT.get((fmt or "").lower())
    return f"audio.{ext}" if ext else None


def as_dict(resp) -> dict:
    """SDK answer (pydantic object, plain str for response_format=text, or dict) -> dict."""
    if isinstance(resp, str):
        return {"text": resp}
    dump = getattr(resp, "model_dump", None)
    if callable(dump):
        return dump(mode="json")
    return dict(resp)


def to_transcript_json(data: dict, language: str = "") -> str:
    """Endpoint answer -> JSON text in the shape of workflows.transcript.TranscriptDoc."""
    segments = []
    for s in data.get("segments") or []:
        text = str(s.get("text") or "").strip()
        if text:
            segments.append({"start": s.get("start"), "end": s.get("end"), "text": text})
    if not segments:  # response_format=json/text: one segment without timing
        text = str(data.get("text") or "").strip()
        if text:
            segments = [{"text": text}]
    lang = language or str(data.get("language") or "fa")
    return json.dumps({"language": lang, "segments": segments}, ensure_ascii=False)


def silent_wav_b64(seconds: int = 1, rate: int = 16000) -> str:
    """A valid silent mono 16-bit WAV, for key tests (no file needed)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * rate * seconds)
    return base64.b64encode(buf.getvalue()).decode()
```

## ۳. `ChatResult.json_text` و `generate_model`

**`apps/llm/types.py`** — در `ChatResult` بعد از `call_id`:

```python
json_text: str = (
    ""  # JSON made by the adapter itself (transcription endpoints); generate_model prefers it
)
```

**`apps/llm/structured.py`** — حلقه‌ی `generate_model` را این‌طور عوض کن (بقیه‌ی تابع دست‌نخورده):

```python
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
```

## ۴. آداپتر OpenAI-compat: `transcribe` و پاک‌سازی راهنمای زبان

**`apps/llm/adapters/base.py`** — تابع کمکی تازه و تغییر `clean_messages`:

```python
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
```

**`apps/llm/adapters/openai_compat.py`** — importها: `import base64` و `from apps.llm.adapters import transcription`. متد تازه در `OpenAICompatAdapter`، بعد از `chat`:

```python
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
```

## ۵. روتر

**`apps/llm/router.py`**

importها:

```python
from apps.llm.adapters import transcription
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile
```

دو تابع تازه، درست قبل از `generate`:

```python
def _transcription_skip(step, messages) -> str:
    """ "" = this transcription step can serve the request; otherwise the reason it is skipped."""
    if not hasattr(ADAPTERS[step.model.provider.kind], "transcribe"):
        return "unsupported_api"
    audio = transcription.find_audio(messages)
    if audio is None:
        return "needs_audio"
    if transcription.upload_name(audio.fmt) is None:
        return "unsupported_audio_format"
    return ""


def _call_adapter(step, key, messages, tools, params) -> ChatResult:
    adapter = ADAPTERS[step.model.provider.kind]
    common = dict(
        provider=step.model.provider,
        api_key=key.secret,
        model=step.model,
        messages=messages,
        params=params,
        timeout=step.timeout_s,
    )
    if step.model.api == LLMModel.Api.TRANSCRIPTIONS:
        return adapter.transcribe(**common)
    return adapter.chat(tools=tools, **common)
```

در `generate`، دو تغییر دقیق:

۱) اول حلقه‌ی `for step in steps:` و **قبل از** خط `keys = _candidate_keys(...)`:

```python
        if step.model.api == LLMModel.Api.TRANSCRIPTIONS:
            why_skip = _transcription_skip(step, messages)
            if why_skip:
                attempts.append({"step": step.order, "model": step.model.slug, "skipped": why_skip})
                continue
```

۲) داخل `try:` تماس آداپتر، عبارت `result = ADAPTERS[step.model.provider.kind].chat(...)` (همه‌ی آرگومان‌هایش) با این یک خط جایگزین شود:

```python
                result = _call_adapter(step, key, messages, tools, final_params)
```

## ۶. تست کلید: `apps/llm/keytest.py` (جایگزین کامل)

```python
from apps.llm import router
from apps.llm.adapters import transcription
from apps.llm.errors import LLMError
from apps.llm.models import LLMModel


def test_key(key) -> dict:
    """One tiny real call with THIS key on the provider's first active model."""
    model = key.provider.models.filter(is_active=True).first()
    if not model:
        return {"ok": False, "error": "provider has no active model"}
    adapter = router.ADAPTERS[key.provider.kind]
    try:
        if model.api == LLMModel.Api.TRANSCRIPTIONS:
            if not hasattr(adapter, "transcribe"):
                return {"ok": False, "error": "this provider kind has no transcription endpoint"}
            res = adapter.transcribe(
                provider=key.provider,
                api_key=key.secret,
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "input_audio",
                                "input_audio": {
                                    "data": transcription.silent_wav_b64(),
                                    "format": "wav",
                                },
                            }
                        ],
                    }
                ],
                params=dict(model.default_params),
                timeout=30,
            )
        else:
            res = adapter.chat(
                provider=key.provider,
                api_key=key.secret,
                model=model,
                messages=[{"role": "user", "content": "Reply with the single word OK"}],
                tools=None,
                params={},
                timeout=30,
            )
    except LLMError as e:
        msg = router.scrub(e.message, key.secret)
        return {"ok": False, "kind": e.kind, "status": e.status, "error": msg[:300]}
    return {
        "ok": True,
        "model": model.model_id,
        "reply": res.text[:50],
        "tokens": res.usage.input_tokens + res.usage.output_tokens,
    }
```

## ۷. راهنمای زبان در `transcribe_audio`

**`apps/workflows/transcript.py`** — فقط part `input_audio` در `transcribe_audio`؛ کلید `language` اضافه شود (Gemini آن را نمی‌خواند، آداپتر چت آن را پاک می‌کند، آداپتر رونویسی از آن زبان را می‌گیرد):

```python
(
    {
        "type": "input_audio",
        "input_audio": {
            "data": base64.b64encode(data).decode(),
            "format": fmt,
            "language": language_hint,  # hint for transcription endpoints (Whisper)
        },
    },
)
```

هیچ تغییر دیگری در این فایل نیست (prompt و `generate_model` همان‌اند).

## ۸. سید، برچسب و آزمایشگاه

**`apps/llm/seed.py`** — به `PROVIDERS` (provider پروفایل‌ها دست نمی‌خورد؛ `seed_models` هرگز provider موجود را بازنویسی نمی‌کند):

```python
(
    dict(
        slug="whisper",
        name="Whisper (GapGPT)",
        kind="openai_compat",
        base_url="https://api.gapgpt.ir/v1",
    ),
)
```

و به `MODELS`:

```python
(
    dict(
        slug="whisper-1",
        provider="whisper",
        display_name="Whisper",
        model_id="whisper-1",
        api="transcriptions",
        supports_tools=False,
        supports_json=False,
        default_params={
            "response_format": "verbose_json",
            "timestamp_granularities": ["segment"],
        },
    ),
)
```

`PROFILES` **دست نخورد**: بعد از `seed_models` مدل فقط موجود می‌شود و گام آن را کاربر از پنل اضافه می‌کند (بخش ۹).

**`apps/panel/labels.py`** — فقط توضیح `PROFILE_LABELS["transcript"]`:

```python
    "transcript": (
        "تبدیل صوت به متن",
        "مدل چندرسانه‌ای (Gemini) یا Whisper با endpoint رونویسی",
    ),
```

**`apps/panel/chat.py`** — `capability_problem` را کامل با این جایگزین کن (پیام‌های قبلی کلمه‌به‌کلمه می‌مانند؛ مدل رونویسی فقط صوت می‌خواند و تاریخچه‌ی قدیمی را دوباره رونویسی نمی‌کند، پس هر پیامش باید صوت داشته باشد):

```python
def capability_problem(profile_slug: str, uploads: list[Upload]) -> str | None:
    """If the first active step can't take the message, block before calling (bad_request=fail)."""
    if any(u.kind == "document" for u in uploads):
        return "سند در آزمایشگاه پشتیبانی نمی‌شود؛ متن آن را در پیام بچسبان"
    profile = Profile.objects.filter(slug=profile_slug, is_active=True).first()
    if not profile:
        return "این پروفایل وجود ندارد یا غیرفعال است" if uploads else None
    step = (
        profile.steps.select_related("model__provider")
        .filter(model__is_active=True, model__provider__is_active=True)
        .first()
    )
    if not step:
        return "این پروفایل هیچ مدل فعالی ندارد" if uploads else None
    transcribes = step.model.api == "transcriptions"
    if transcribes:
        if not any(u.kind == "audio" for u in uploads):
            return "این مدل فقط صوت را رونویسی می‌کند؛ یک فایل صوتی پیوست کن"
    elif not uploads:
        return None
    if any(u.kind in ("image", "logo") for u in uploads) and not step.model.supports_vision:
        return (
            f"مدل اول این پروفایل ({step.model.display_name}) تصویر را نمی‌فهمد؛ "
            "پروفایل vision یا chat را انتخاب کن"
        )
    if (
        any(u.kind == "audio" for u in uploads)
        and step.model.provider.kind != "gemini"
        and not transcribes
    ):
        return "فایل صوتی فعلاً فقط با مدل‌های Gemini پشتیبانی می‌شود (پروفایل transcript)"
    return None
```

## ۹. نحوه‌ی استفاده (بدون هیچ کد تازه‌ای)

1. `uv run python manage.py migrate` و `uv run python manage.py seed_models` (مدل `Whisper` و provider `whisper` ساخته می‌شوند).
2. `/panel/keys/`: برای provider «Whisper» کلید بگذار. اگر gateway تو آدرس دیگری دارد، همان‌جا `base_url` را عوض کن (باید طوری باشد که `{base_url}/audio/transcriptions` درست شود؛ مثلاً `https://host/v1`). دکمه‌ی «تست» باید `OK` بدهد.
3. `/panel/models/` ← پروفایل «تبدیل صوت به متن»:
   - **Whisper به‌عنوان fallback Gemini:** «افزودن گام» ← Whisper.
   - **Whisper اول:** همان گام را با پیکان بالا ببر.
   - **فقط Whisper:** گام Gemini را حذف کن.
4. `timeout_s` گام Whisper را برای صوت‌های چند دقیقه‌ای روی ۳۰۰ بگذار (پیش‌فرض ۱۲۰).
5. مدل‌های دیگر از ادمین (`/admin/llm/llmmodel/add/`): `api=transcriptions` و:
   - `gpt-4o-transcribe` / `gpt-4o-mini-transcribe`: `default_params={"response_format": "json"}` (`verbose_json` را قبول نمی‌کنند؛ خروجی یک سگمنت بی‌زمان است).
   - Groq یا هر gateway دیگر: یک provider `openai_compat` با `base_url` خودش و `model_id` مثل `whisper-large-v3`.
6. پارامترهای اختیاری Whisper (مثل `prompt` برای واژگان تخصصی یا `temperature`) را در `ProfileStep.params` از ادمین بگذار.

## ابهام‌ها (روی gateway خودت قطعی کن و در `STATUS.md` بنویس)

1. آیا gateway مقدار `response_format=verbose_json` و `timestamp_granularities` را می‌پذیرد؟ اگر 400 داد، `default_params` مدل را در ادمین به `{"response_format": "json"}` تغییر بده؛ منطق را عوض نکن.
2. سقف حجم فایل در gateway (OpenAI: ۲۵MB). سقف آپلود پروژه ۱۸MB است و ضبط مرورگر (WAV تا ۹ دقیقه) زیر آن می‌ماند؛ اگر gateway سقف کمتری دارد، `REC_MAX_S` در `panel.js` را خودت بعداً کم کن (در این فاز دست نزن).
3. آیا `language="fa"` پذیرفته می‌شود؟ اگر نه، `ProfileStep.params={"language": ""}` را تست کن یا از ادمین آن گام را بی‌زبان بگذار.
4. کیفیت واقعی فارسی Whisper در برابر Gemini را روی یک صوت واقعی خودت بسنج.

## تست‌ها (فقط این دو فایل)

### ۱. `tests/test_transcription_api.py` (بدون دیتابیس)

```python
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


def test_generate_model_prefers_json_text():
    class A(BaseModel):
        a: int

    def gen(profile, msgs, **kw):
        return ChatResult(text="not json at all", json_text='{"a": 3}')

    assert generate_model("p", [{"role": "user", "content": "x"}], A, generate=gen).a == 3
```

### ۲. `tests/test_transcription_router.py` (با دیتابیس)

```python
import base64
import json
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from apps.llm import router
from apps.llm.adapters import transcription
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key as llm_test_key
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, Provider
from apps.llm.types import ChatResult, Usage
from apps.panel import chat
from apps.workflows.models import Upload
from apps.workflows.transcript import transcribe_audio

pytestmark = pytest.mark.django_db

AUDIO_B64 = base64.b64encode(b"ID3fake").decode()
DEFAULT_PARAMS = {"response_format": "verbose_json", "timestamp_granularities": ["segment"]}


def audio_msg(fmt="mp3", lang="fa"):
    return {
        "role": "user",
        "content": [
            {"type": "text", "text": "go"},
            {
                "type": "input_audio",
                "input_audio": {"data": AUDIO_B64, "format": fmt, "language": lang},
            },
        ],
    }


class FakeGemini:
    """Chat adapter of the `gemini` provider."""

    def __init__(self, outcome):
        self.outcome, self.calls = outcome, 0

    def chat(self, *, provider, api_key, model, messages, tools, params, timeout):
        self.calls += 1
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return ChatResult(text=self.outcome, usage=Usage(10, 5))


class FakeWhisper:
    """Adapter of the `whisper` provider (kind openai_compat)."""

    def __init__(self):
        self.seen = []

    def chat(self, **kw):
        raise AssertionError("a transcriptions model must never use the chat API")

    def transcribe(self, *, provider, api_key, model, messages, params, timeout):
        self.seen.append({"model": model.model_id, "messages": messages, "params": params})
        return ChatResult(
            text="سلام",
            json_text=json.dumps(
                {"language": "fa", "segments": [{"text": "سلام"}]}, ensure_ascii=False
            ),
            usage=Usage(),
        )


@pytest.fixture
def env(monkeypatch):
    call_command("seed_models")
    monkeypatch.setattr(router, "sleep", lambda s: None)
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g1", secret="gemini-secret-0001"
    )
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="whisper"), label="w1", secret="whisper-secret-0001"
    )
    whisper, gemini = FakeWhisper(), FakeGemini("unused")
    monkeypatch.setitem(router.ADAPTERS, "openai_compat", whisper)
    monkeypatch.setitem(router.ADAPTERS, "gemini", gemini)
    w = LLMModel.objects.get(slug="whisper-1")
    ProfileStep.objects.create(profile=Profile.objects.get(slug="transcript"), order=2, model=w)
    only = Profile.objects.create(slug="w_only", name="w")
    ProfileStep.objects.create(profile=only, order=1, model=w)
    return SimpleNamespace(whisper=whisper, gemini=gemini)


def test_whisper_serves_audio_after_gemini_fails(env):
    env.gemini.outcome = LLMError("overloaded", "busy", status=503)
    res = router.generate("transcript", [audio_msg()])
    assert json.loads(res.json_text)["segments"][0]["text"] == "سلام"
    assert env.gemini.calls == 1 and len(env.whisper.seen) == 1
    assert env.whisper.seen[0]["params"] == DEFAULT_PARAMS
    calls = list(LLMCall.objects.order_by("id"))
    assert [c.ok for c in calls] == [False, True]
    assert calls[1].model.slug == "whisper-1" and calls[1].key.label == "w1"
    assert calls[1].input_tokens == 0 and calls[1].cost_usd is None
    assert AUDIO_B64 not in json.dumps(calls[1].request)  # audio bytes never stored


def test_chat_requests_never_touch_the_transcription_step(env):
    env.gemini.outcome = "plain answer"
    res = router.generate("transcript", [{"role": "user", "content": "hi"}])
    assert res.text == "plain answer" and env.whisper.seen == []


def test_transcription_step_is_skipped_not_failed(env):
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("w_only", [{"role": "user", "content": "hello"}])
    assert e.value.attempts == [{"step": 1, "model": "whisper-1", "skipped": "needs_audio"}]
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("w_only", [audio_msg("aac")])
    assert e.value.attempts[0]["skipped"] == "unsupported_audio_format"
    assert env.whisper.seen == [] and LLMCall.objects.count() == 0
    # a provider kind without a transcribe() method is skipped too
    LLMModel.objects.filter(slug="gemini-3-1-flash-lite").update(api="transcriptions")
    p = Profile.objects.create(slug="g_api", name="g")
    ProfileStep.objects.create(
        profile=p, order=1, model=LLMModel.objects.get(slug="gemini-3-1-flash-lite")
    )
    with pytest.raises(AllAttemptsFailed) as e:
        router.generate("g_api", [audio_msg()])
    assert e.value.attempts[0]["skipped"] == "unsupported_api"


def test_transcribe_audio_uses_gemini_first_then_falls_back_with_language_hint(env, tmp_path):
    f = tmp_path / "a.mp3"
    f.write_bytes(b"ID3fake")
    env.gemini.outcome = json.dumps(
        {"language": "fa", "segments": [{"text": "از جمنای"}]}, ensure_ascii=False
    )
    assert [s.text for s in transcribe_audio(f, language_hint="fa").segments] == ["از جمنای"]
    assert env.whisper.seen == []
    env.gemini.outcome = LLMError("overloaded", "busy", status=503)
    doc = transcribe_audio(f, language_hint="fa")
    assert [s.text for s in doc.segments] == ["سلام"]
    sent = transcription.find_audio(env.whisper.seen[0]["messages"])
    assert sent.language == "fa" and sent.fmt == "mp3"


def test_key_test_sends_a_silent_wav_to_transcription_models(env):
    res = llm_test_key(ApiKey.objects.get(label="w1"))
    assert res["ok"] is True and res["model"] == "whisper-1" and res["tokens"] == 0
    sent = transcription.find_audio(env.whisper.seen[0]["messages"])
    assert sent.fmt == "wav" and sent.language == ""
    assert env.whisper.seen[0]["params"] == DEFAULT_PARAMS


def test_lab_needs_audio_for_transcription_models_and_keeps_old_rules(env):
    audio = Upload(kind=Upload.Kind.AUDIO, original_name="a.wav")
    image = Upload(kind=Upload.Kind.IMAGE, original_name="p.png")
    assert chat.capability_problem("w_only", [audio]) is None
    assert "صوت" in chat.capability_problem("w_only", [])
    assert chat.capability_problem("w_only", [audio, image]) is not None  # whisper has no vision
    assert chat.capability_problem("chat", []) is None
    assert chat.capability_problem("transcript", [audio]) is None  # Gemini first, as before
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ دقیقاً **یک** migration تازه (`llm`) ساخته شده؛ تست فاز ۱ (`transcript` تک‌گام Gemini) و `test_transcript.py` بدون تغییر سبزند.
- [ ] **روی ماشین خودت:** `migrate` + `seed_models`؛ کلید provider «Whisper» را در `/panel/keys/` بگذار و «تست» `OK` بدهد.
- [ ] **روی ماشین خودت:** در `/panel/models/` گام Whisper را به پروفایل «تبدیل صوت به متن» اضافه و اول کن؛ در `/panel/lab/` با پروفایل `transcript` یک mp3 یا wav پیوست کن؛ متن ساده برگردد و در «جزئیات» تماس، مدل Whisper و `duration` دیده شود. بدون پیوست صوتی، پیام «این مدل فقط صوت را رونویسی می‌کند» بیاید.
- [ ] **روی ماشین خودت:** از `/panel/` یک صدای ضبط‌شده با میکروفون بده؛ در روند کار `transcribe_audio` اجرا شود و سناریو از متن رونویسی ساخته شود.
- [ ] **روی ماشین خودت:** ترتیب را برگردان (Gemini اول، Whisper دوم) و کلید Gemini را موقتاً غیرفعال کن؛ رونویسی با Whisper انجام شود و اجرا نشکند.
- [ ] **روی ماشین خودت:** یک فایل `.aac` آپلود کن؛ گام Whisper رد شود (نه خطا) و Gemini جواب بدهد.
- [ ] `CLAUDE.md` قاعده‌ی ۲۵ را دارد؛ `STATUS.md` و `docs/README.md` به‌روزند.

## دام‌ها

- Whisper توکن ندارد: در صفحه‌ی مصرف توکن‌های آن صفر و هزینه‌اش خالی می‌ماند؛ فقط تعداد فراخوانی و تاخیر دیده می‌شود. چون توکن صفر است، سقف توکن هر پروژه (`token_budget`) هم آن را نمی‌شمارد.
- Whisper روی سکوت یا نویز گاهی جمله‌ی ساختگی می‌نویسد (مثلاً «ممنون که تماشا کردید»)؛ این رفتار مدل است. اگر پیش آمد، صوت را کوتاه‌تر یا تمیزتر بده.
- Whisper گوینده‌ها را جدا نمی‌کند؛ `speaker` همیشه خالی است. اگر جداسازی گوینده لازم است، Gemini را اول بگذار.
- `.aac` به endpoint رونویسی فرستاده نمی‌شود (گام رد می‌شود)؛ ضبط مرورگر در پروژه WAV است و مشکلی ندارد.
- در آزمایشگاه، مدل رونویسی تک‌نوبتی است: هر پیام باید صوت داشته باشد و فقط جدیدترین صوت رونویسی می‌شود (تاریخچه‌ی قبلی دوباره رونویسی نمی‌شود). اگر وسط زنجیره‌ی `transcript` از Gemini به Whisper fallback شود، پاسخ آزمایشگاه متن ساده است نه JSON.
- اگر بخواهی از خود `gpt-4o-transcribe` استفاده کنی و `default_params` را روی `verbose_json` نگذاشته باشی، سگمنت زمان‌دار نداری؛ رونویسی یک سگمنت بی‌زمان می‌شود.
- صدای طولانی با `timeout_s=120` ممکن است timeout شود؛ مقدار گام را در پنل بالا ببر (پیشنهاد ۳۰۰).
- مقدار `language` فقط راهنماست و اگر `ProfileStep.params` یا `default_params` مدل خودش `language` داشته باشد، آن برنده است.

## به‌روزرسانی اسناد

- **`CLAUDE.md`** — قاعده‌ی تازه:
  - **۲۵. رونویسی با API اختصاصی (Whisper و مشابه):** فقط با `LLMModel.api="transcriptions"` و از همان `router.generate` (گامش در پروفایل `transcript` کنار مدل‌های چندرسانه‌ای می‌نشیند)؛ آداپتر از `adapters/transcription.py` استفاده می‌کند. گام رونویسی که نمی‌تواند سرویس بدهد (بدون صوت، قالب `aac`، آداپتر بدون `transcribe`) **رد (skip)** می‌شود، نه خطا. زبان از `input_audio.language` می‌آید و `clean_messages` آن را از API چت حذف می‌کند. `ChatResult.json_text` را فقط آداپتر رونویسی پر می‌کند.

  و در «دام‌های شناخته‌شده»: *Whisper با ثانیه حساب می‌شود؛ توکن و هزینه‌اش صفر ثبت می‌شود. `gpt-4o-transcribe` فقط `response_format=json` می‌پذیرد.*
- **`STATUS.md`** — ردیف فاز ۲۳ (☑، با یادداشت: `LLMModel.api`، `adapters/transcription.py`، `OpenAICompatAdapter.transcribe`، `ChatResult.json_text`، skip گام رونویسی در روتر، تست کلید با WAV ساکت، تعداد تست‌ها)، «فاز جاری» و «سشن بعدی از اینجا شروع کند» و یک مورد «روی ماشین خودت (فاز ۲۳)»: *Whisper واقعی با gateway خودت را تست کن (`verbose_json`، `language=fa`، سقف حجم، کیفیت فارسی) و نتیجه‌ی ابهام‌ها را اینجا بنویس.*
- **`docs/README.md`** — ردیف جدول فازها:

  | ۲۳ | رونویسی با API اختصاصی (Whisper) | `LLMModel.api`، متد `transcribe` آداپتر، گام رونویسی در پروفایل `transcript` کنار مدل چندرسانه‌ای | [phase-23](phases/phase-23-whisper-transcription.md) |

- **`docs/architecture-agents.md`** — یک بند کوتاه (§۱۱.۷): مدل‌های `api="transcriptions"` از همان `router.generate` می‌گذرند؛ روتر برای آن‌ها `adapter.transcribe` را صدا می‌زند و گام‌های بدون صوت یا با قالب ناسازگار را رد می‌کند؛ خروجی به‌صورت `text` ساده و `json_text` (شکل `TranscriptDoc`) برمی‌گردد و `generate_model` همان را می‌خواند.
