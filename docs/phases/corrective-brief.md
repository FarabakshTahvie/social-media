# بریف اصلاحی — رفع خطای ساختاریافته‌ی سناریو، میکروفون در آزمایشگاه، و پرسش شفاف‌ساز Orchestrator در `plan`

**هدف:** سه مشکل/درخواست را رفع کن: (۱) `StructuredOutputError` که سناریو را می‌شکند، ریشه‌اش قطع‌شدن JSON به‌خاطر کمبود `max_tokens` است؛ (۲) آزمایشگاه مدل‌ها دکمه‌ی میکروفون ندارد و تست مدل‌های رونویسی (Whisper) را سخت می‌کند؛ (۳) Orchestrator در نود `plan` وقتی چیزی کم دارد (مثلاً کاربر گفته «طبق این سند» ولی سندی پیوست نیست) باید بتواند **یک‌بار** از کاربر بپرسد، بدون اینکه کل کار قبلی از بین برود، و کادر پیام برای دریافت پاسخ باز بماند.

**پیش‌نیاز:** فازهای ۰ تا ۲۳ سبز (طبق `STATUS.md`).

**وضعیت این سند:** پیش‌نویس مرجع؛ کد اجرا نشده. بخش «ابهام‌ها» را روی gateway/مرورگر واقعی خودت قطعی کن و نتیجه را در `STATUS.md` بنویس.

---

## قواعد کار (برای Claude Code؛ نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان/تغییر بده:**
   `apps/llm/structured.py`، `apps/llm/types.py` (فقط خواندن، تغییر نمی‌خواهد)، `apps/workflows/agent_loop.py`، `apps/workflows/graphs/slides.py` (فقط توابع `plan` و `scenario`)، `apps/workflows/prompts.py` (فقط `PLAN`)، `apps/panel/flow.py`، `apps/panel/views.py`، `apps/panel/labels.py`، `apps/panel/templates/panel/lab.html`. چیز دیگری را برای فهمیدن نگرد.
2. **دستورهای مجاز:** `make lint`، `make test`، `uv run pytest <فایل> -q`، `uv run python manage.py doctor`. **این بریف هیچ migration نمی‌خواهد** — اگر فکر کردی لازم است، از مسیر خارج شده‌ای (نه فیلد جدید روی مدلی، نه `choices` تازه؛ `RunEvent.type` از قبل رشته‌ی آزاد است).
3. **دست نزن به:** مدل‌ها (`apps/*/models.py`)، `settings.py`، `seed.py`، گراف‌های غیر از `slides.py`، پرامپت‌های غیر از `PLAN`، ابزارهای غیر از آنچه این سند می‌گوید، `panel.css`/`panel.js` و هیچ قالب HTML دیگری به‌جز `lab.html`. برای بخش ۳ هیچ تغییر CSS یا HTML در `run_detail.html`/`_composer.html`/`_strip.html` لازم نیست — دلیلش در بخش ۳ توضیح داده شده؛ اگر حس کردی باید آن‌ها را عوض کنی، یعنی طراحی را درست نخوانده‌ای.
4. **`ask_user` فقط برای نود `plan` است.** آن را به `build_slide`، `orchestrator_chat`، `skill_author`، `review` یا هیچ ایجنت دیگری اضافه نکن.
5. **`ask_user` حداکثر یک‌بار** در هر اجرای `plan` مجاز است. دور دوم فراخوانی `run_agent` اصلاً این ابزار را در فهرست ابزارهایش ندارد، پس نمی‌تواند دوباره بپرسد.
6. **در پاسخ به پرسش، فقط سند و صوت پذیرفته می‌شود** (نه عکس/لوگو). این محدودیت عمدی است تا از تکرار منطق پیچیده‌ی ثبت Asset در `init()` پرهیز شود؛ گسترشش نده.
7. تست فقط در فایل‌های بخش «تست‌ها». تست قدیمی‌ای که با پیام خطای تازه‌ی `run_chat` یا `run_resume` تداخل دارد **بازنویسی شود، حذف نشود**.
8. پایان کار: `make lint && make test && uv run python manage.py doctor`، سپس به‌روزرسانی `STATUS.md` و `CLAUDE.md` (قانون تازه‌ی بخش پایانی همین سند).

---

## بخش ۱ — رفع `StructuredOutputError` (ریشه: قطع‌شدن JSON، نه خرابی ساختار)

### تشخیص
در خطای شما، JSON دقیقاً وسط یک رشته (`"#0b4f9` بدون `"` و `}` بسته) قطع شده — یعنی مدل **خروجی را کامل ننوشته**، نه اینکه ساختار را اشتباه نوشته باشد. `ScenarioPackage` (با `design` کامل + تا ۱۲ صحنه) خروجی حجیمی می‌خواهد، و `generate_model` فعلاً هیچ `max_tokens` صریحی نمی‌فرستد، پس هرچه gateway پیش‌فرض بگذارد (معمولاً عددی کوچک) سقف می‌شود. حلقه‌ی ترمیم فعلی فقط می‌گوید «JSON را درست کن»، که برای کمبود بودجه‌ی توکن بی‌اثر است و هر ۳ بار دوباره قطع می‌شود — دقیقاً چیزی که دیدید.

### تغییر در `apps/llm/structured.py`
کل فایل را با این جایگزین کن (فقط `generate_model` و بالای فایل عوض می‌شود؛ `extract_json` و `StructuredOutputError` دست‌نخورده می‌مانند، فقط دو ثابت و یک تابع کمکی اضافه می‌شود):

```python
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
```

نکات:
- `max_tokens` روی هر دو خانواده‌ی آداپتر کار می‌کند: برای `openai_compat` مستقیم می‌رود، برای Gemini در `build_config` به `max_output_tokens` ترجمه می‌شود (کد موجود، دست نخورده).
- `params.setdefault(...)` یعنی اگر فراخوان‌کننده‌ای در آینده `params={"max_tokens": N}` بدهد، همان برنده است.
- این تغییر روی هر فراخوانی `generate_model` در کل پروژه اثر می‌گذارد (سناریو، `TranscriptDoc`، `PageDigest`، `QueryPlan`، `Pick`، `TemplateDraft`) — بی‌خطر است چون سقف بالاتر فقط جلوی قطع‌شدن زودهنگام را می‌گیرد، طول واقعی پاسخ را زیاد نمی‌کند.

### پیام خطای فارسی و قابل‌فهم در صورت شکست نهایی
در `apps/workflows/graphs/slides.py`، تابع `scenario()` را این‌طور تغییر بده (فقط فراخوانی `generate_model` را در `try/except` بگیر؛ بقیه‌ی تابع دست‌نخورده می‌ماند؛ `StructuredOutputError` از قبل import شده):

```python
    try:
        pkg = generate_model(
            "orchestrator",
            [
                {"role": "system", "content": prompts.SCENARIO + bundle.system},
                {"role": "user", "content": content},
            ],
            ScenarioPackage,
            run_id=rid,
            agent="orchestrator",
        )
    except StructuredOutputError as exc:
        raise RuntimeError(
            "ساخت سناریو با خروجی JSON طولانی مواجه شد و حتی بعد از افزایش سقف توکن کامل نشد؛ "
            "لطفاً موضوع یا ورودی را کوتاه‌تر کن و دوباره تلاش کن."
        ) from exc
```

### تست — `tests/test_structured_truncation.py` (فایل جدید)

```python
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
```

---

## بخش ۲ — میکروفون در آزمایشگاه مدل‌ها

زیرساخت ضبط صدا (`panel.js`: `startRec`/`stopRec`/`toWav16k`، تبدیل به WAV تک‌کاناله ۱۶kHz) و استایل دکمه (`panel.css`: `[data-rec]`...) از قبل عمومی و کامل است؛ فقط کافی‌ست دکمه در فرم `lab.html` نباشد. **هیچ JS/CSS جدیدی لازم نیست**، فقط یک تگ در قالب.

در `apps/panel/templates/panel/lab.html`، داخل `<form id="lab-form" ...>`، بلافاصله بعد از `</label>` (پایان دکمه‌ی پیوست/paperclip) و قبل از `<textarea id="lab-message" ...>` این را اضافه کن:

```html
        <button type="button" class="btn btn-ghost btn-square btn-sm" data-rec
                title="ضبط صدا (برای تست مدل‌های رونویسی مثل Whisper)" aria-label="ضبط صدا">
          {% icon "mic" "rec-mic size-4" %}{% icon "square" "rec-stop size-4" %}
        </button>
        <span data-rec-time class="num text-xs text-error self-center" hidden>0:00</span>
```

همین. `startRec` خودش `btn.closest("form")` و داخلش `[data-chat-upload]` را پیدا می‌کند (که در همین فرم با `data-form="lab-form"` از قبل هست)، فایل WAV را می‌سازد و از همان مسیر آپلود معمولی (`/panel/uploads/`) می‌فرستد؛ `capability_problem` در `apps/panel/chat.py` از قبل بررسی می‌کند که پروفایل انتخاب‌شده صوت می‌خواهد یا نه.

### تست — افزودن یک مورد به `tests/test_lab.py` (اگر فایل موجود است؛ اگر الگوی فیکسچر فرق دارد، با همان الگو هماهنگ کن)

```python
def test_lab_page_has_a_mic_button(staff_client):
    resp = staff_client.get("/panel/lab/?new=1")
    assert "data-rec" in resp.content.decode()
    assert 'data-lucide="mic"' in resp.content.decode()
```

---

## بخش ۳ — Orchestrator می‌تواند در `plan` یک‌بار سوال بپرسد

### چرا اینجا و فقط یک‌بار
`interrupt()` در LangGraph کل تابع نود را، از ابتدا، دوباره اجرا می‌کند وقتی resume می‌شود (این رفتار استاندارد و از قبل در `approval()` همین پروژه استفاده شده). یعنی اگر بخواهیم Orchestrator وسط کلی کار (خواندن چند سند، چند جستجوی وب) سوال بپرسد، همه‌ی آن کار روی resume دوباره اجرا می‌شود — گران و غیرقطعی. چون دقیقاً سناریوی خود شما («یادم رفته سند را پیوست کنم») **همان اول کار** پیش می‌آید، طراحی زیر عمداً محدود است: فقط نود `plan` (اولین نود بعد از `init`)، فقط یک سوال، و اگر مدل زود بپرسد (قبل از کار سنگین) هزینه‌ی تکرار ناچیز است. این محدودیت را در قانون ۴ و ۵ بالا رعایت کن.

### ۳.۱ مکانیزم عمومی «توقف ابزار» در `apps/workflows/agent_loop.py`

`run_agent` الان هر ابزار خطا بدهد را می‌بلعد و به شکل متن `ERROR: ...` به مدل برمی‌گرداند، پس نمی‌شود از داخل یک ابزار مستقیم `interrupt()` زد. به‌جایش یک پرچم عمومی `pauses` روی `ToolSpec` اضافه می‌کنیم: وقتی ابزاری با `pauses=True` موفق اجرا شود، `run_agent` همان نوبت را تمام می‌کند (بقیه‌ی tool_callهای همان نوبت هم پردازش می‌شوند تا پیام‌ها کامل بمانند) و بدون صدا زدن دوباره‌ی مدل برمی‌گردد.

در بالای فایل، import را عوض کن:
```python
from pydantic import BaseModel, Field, ValidationError
```

`ToolSpec` و `AgentResult` را این‌طور تغییر بده (فقط فیلد اضافه می‌شود، امضای قبلی دست‌نخورده):

```python
@dataclass
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable
    pauses: bool = False  # True: run_agent stops right after this tool succeeds, mid-turn

    def schema(self) -> dict: ...  # بدون تغییر


@dataclass
class AgentResult:
    text: str
    steps: int
    stopped: str  # 'final' | 'max_steps' | 'ask_user'
    tokens: dict[str, int] = field(default_factory=dict)
    question: str = ""  # only set when stopped == 'ask_user': the pausing tool's own output text
```

داخل حلقه‌ی اجرای ابزارها در `run_agent` (همان بلوک `for tc in res.tool_calls:`)، بعد از `messages.append({...})` که نتیجه‌ی ابزار را اضافه می‌کند، یک پرچم اضافه کن و بعد از پایان حلقه چک کن:

```python
paused_question = None
for tc in res.tool_calls:
    raw = dict(tc.arguments or {})
    why = str(raw.pop("why", "") or "").strip()[:300]
    emit(ctx.run_id, "tool_call", agent=ctx.agent, tool=tc.name, why=why, args=raw)
    spec = tool_map.get(tc.name)
    if spec is None:
        out_text = f"ERROR: unknown tool {tc.name}"
        ok = False
    else:
        try:
            parsed = spec.args.model_validate(raw)
            result = spec.fn(ctx, parsed)
            if not isinstance(result, ToolOutput):
                result = ToolOutput(str(result))
            out_text = result.text
            ok = not out_text.startswith("ERROR:")
            if result.images:
                pending_images.extend(result.images)
        except (ValidationError, WorkspaceError) as exc:
            out_text = f"ERROR: {exc}"
            ok = False
        except Exception as exc:  # noqa: BLE001
            out_text = f"ERROR: {type(exc).__name__}: {exc}"
            ok = False

    emit(
        ctx.run_id,
        "tool_result",
        agent=ctx.agent,
        tool=tc.name,
        ok=ok,
        text=out_text[:4000],
    )
    messages.append({"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": out_text})
    if ok and spec is not None and spec.pauses:
        paused_question = out_text

if paused_question is not None:
    return AgentResult(
        text=paused_question,
        steps=step,
        stopped="ask_user",
        tokens=totals,
        question=paused_question,
    )
```

(این بلوک جایگزین حلقه‌ی فعلی `for tc in res.tool_calls:` تا انتهای `messages.append(...)` می‌شود؛ بقیه‌ی `run_agent` — شمارش قدم‌ها، `finalize` در انتهای تابع — دست‌نخورده می‌ماند.)

در انتهای فایل (بعد از تعریف `run_agent`، یا هرجای مناسب بعد از `ToolOutput`/`ToolSpec`)، ابزار عمومی را تعریف کن:

```python
class AskUserArgs(BaseModel):
    question: str = Field(description="One short, specific question for the user, in Persian.")


def _ask_user(ctx: Ctx, a: AskUserArgs) -> ToolOutput:
    return ToolOutput(a.question)


ASK_USER_TOOL = ToolSpec(
    "ask_user",
    "Ask the user ONE short, specific question when you cannot proceed without information only "
    "they have (e.g. a file they mentioned but did not attach). Stops your turn until they answer. "
    "Use it rarely and only when genuinely blocked; decide smaller things yourself instead of asking.",
    AskUserArgs,
    _ask_user,
    pauses=True,
)
```

### ۳.۲ نود `plan` در `apps/workflows/graphs/slides.py`

importها را عوض کن:
```python
from apps.workflows.agent_loop import ASK_USER_TOOL, Ctx, ToolSpec, run_agent

...
from apps.workflows.tools_inputs import INPUT_TOOLS, inputs_dir
```

تابع `plan` را کامل با این جایگزین کن:

```python
@node
def plan(state: State, config):
    rid = _run_id(config)
    step(rid, "خواندن ورودی‌ها و برنامه‌ریزی")
    bundle = skill_runtime.for_run(rid, "orchestrator_plan")
    inputs = {i["id"]: i["kind"] for i in state.get("inputs", [])}
    ctx = _ctx(config, "orchestrator:plan", "orchestrator", skills=bundle.allowed, inputs=inputs)
    base_tools = [*INPUT_TOOLS, LOOK_TOOL, *bundle.tools]
    finalize_msg = "Stop calling tools. Write the final NOTES now from what you already read. Plain text, no JSON."
    res = run_agent(
        ctx=ctx,
        profile=PLAN_PROFILE,
        system=prompts.PLAN + bundle.system,
        task=plan_task(state),
        tools=[ASK_USER_TOOL, *base_tools],
        max_steps=24,
        finalize=finalize_msg,
    )
    if res.stopped == "ask_user":
        answer = interrupt({"kind": "ask_user", "question": res.question})
        if not isinstance(answer, dict):
            answer = {"text": str(answer or ""), "uploads": []}
        lines = [f"The user answered: {answer.get('text') or '(no text, only attachments)'}"]
        for uid in answer.get("uploads", []):
            up = Upload.objects.filter(pk=uid).first()
            if not up:
                continue
            if up.kind == Upload.Kind.DOCUMENT:
                try:
                    text = documents.extract_text(up)
                except documents.DocumentError as exc:
                    lines.append(f"Attached document {up.original_name!r} could not be read: {exc}")
                    continue
                d = inputs_dir(rid)
                d.mkdir(parents=True, exist_ok=True)
                (d / f"{up.pk}.txt").write_text(text, encoding="utf-8")
                ctx.extra["inputs"][str(up.pk)] = "document"
                lines.append(
                    f"New input: id={up.pk} kind=document name={up.original_name!r} (use read_document)"
                )
            elif up.kind == Upload.Kind.AUDIO:
                ctx.extra["inputs"][str(up.pk)] = "audio"
                lines.append(
                    f"New input: id={up.pk} kind=audio name={up.original_name!r} (use transcribe_audio first)"
                )
        res = run_agent(
            ctx=ctx,
            profile=PLAN_PROFILE,
            system=prompts.PLAN + bundle.system,
            task=plan_task(state),
            history=[
                {"role": "assistant", "content": res.question},
                {"role": "user", "content": "\n".join(lines)},
            ],
            tools=base_tools,  # no ASK_USER_TOOL here: it must proceed now, not ask again
            max_steps=24,
            finalize=finalize_msg,
        )
    notes = (res.text or "").strip()[:20000]
    return {
        "notes": notes
        or "(no notes were produced: write only from the USER MESSAGE and do not invent facts)"
    }
```

`Upload`، `documents`، `interrupt` از قبل در این فایل import شده‌اند؛ چیز تازه‌ای لازم نیست به‌جز دو خط بالا.

### ۳.۳ پرامپت — در `apps/workflows/prompts.py`، داخل `PLAN`

این خط را به `PLAN` اضافه کن (قبل از خط «Every tool call has a `why` field...»):

```
- If the user's message clearly refers to a document, recording, or image ("based on this file...",
  "according to the attached...") that is NOT listed in INPUTS, call `ask_user` ONCE with one short,
  specific Persian question (e.g. "فایلی که گفتی پیدا نکردم؛ می‌شه دوباره پیوستش کنی؟"), then wait for
  the answer. Use ask_user only when you are genuinely blocked without it; for anything you can
  reasonably decide yourself (style, tone, which fact to emphasize), decide and continue, do not ask.
  You can call ask_user at most once; after you get an answer, proceed with whatever you now have.
```

### ۳.۴ نمایش در جریان کار — `apps/panel/flow.py`

در حلقه‌ی `build_flow`، شاخه‌های `tool_call` و `tool_result` را این‌طور تغییر بده، و یک شاخه‌ی تازه اضافه کن:

```python
        elif t == "tool_call":
            args = p.get("args") or {}
            if p.get("tool") == "ask_user":
                flow.items.append(Bubble(f"ask{e.id}", "assistant", args.get("question", ""), [], at))
                continue
            a = Action(
                e.id,
                e.agent,
                p.get("tool", ""),
                labels.action_title(p.get("tool", ""), args, p.get("why", "")),
                at=at,
            )
            lane(e.agent, at).items.append(a)
            open_[e.agent] = last_action = a
        elif t == "tool_result":
            if p.get("tool") == "ask_user":
                continue
            a = open_.pop(e.agent, None)
            if a:
                a.ok = bool(p.get("ok"))
```

و یک شاخه‌ی تازه کنار بقیه (مثلاً بعد از `elif t == "skill_saved":`) اضافه کن:

```python
        elif t == "user_answer":
            flow.items.append(Bubble(f"ans{e.id}", "user", p.get("text", ""), [], at))
```

(این `continue`ها داخل همان حلقه‌ی اصلی `for at, kind, _, obj in rows:` هستند، دقیقاً مثل شاخه‌ی `kind == 1` که از قبل `continue` دارد.)

### ۳.۵ مسیرها در `apps/panel/views.py` — بدون هیچ URL یا قالب تازه

**چرا هیچ تغییر HTML لازم نیست:** فرم `#composer` در `run_detail.html` همیشه (فارغ از state) با `mode="chat"` رندر می‌شود و همیشه به `panel-run-chat` پست می‌کند؛ نمایش/پنهانی‌اش فقط با CSS و `data-state` روی `#strip` کنترل می‌شود. پس کافی‌ست: (الف) وقتی پرسش در انتظار پاسخ است، `state` را طوری محاسبه کنیم که همان مکانیزم موجودِ «idle» (کادر پیام باز، نوار وضعیت مخفی) فعال شود، و (ب) خود `run_chat` تشخیص بدهد که این پیام در واقع پاسخ به یک سوال است، نه چت عادی بعد از ساخت. قانون پروژه («فرم ورودی و کارت تایید هرگز در پولینگ جایگزین نمی‌شوند») هم همین‌طور کامل رعایت می‌شود چون فرم اصلاً هیچ‌وقت swap نمی‌شود.

**`_approval_ctx`** — بلافاصله بعد از خط `kind = payload.get("kind", "")` این را اضافه کن:

```python
    if kind == "ask_user":
        # The question is already shown as a chat bubble in the flow (flow.py);
        # no approval card for this kind, the composer handles the free-text reply.
        return {"interrupt_kind": kind}
```

**`_workspace_ctx`** — خط محاسبه‌ی `state` را این‌طور عوض کن:

```python
def _workspace_ctx(run, *, orphan: bool, v: str, tv: str, tree: bool = True) -> dict:
    approval_ctx = _approval_ctx(run)
    state = flow_mod.composer_state(run, orphan=orphan)
    if approval_ctx.get("interrupt_kind") == "ask_user":
        state = "idle"  # same CSS path as post-build idle chat: strip hidden, composer shown
    ctx = {
        "run": run,
        "orphan": orphan,
        "flow": _flow_for(run),
        "state": state,
        "v": v,
        "tv": tv,
        "active": state == "running",
        "cancellable": run.status in (Run.Status.QUEUED, Run.Status.RUNNING) and not orphan,
        "has_composer": run.workflow == "slides"
        and run.status not in (Run.Status.FAILED, Run.Status.CANCELLED),
        "status_key": "interrupted" if orphan else run.status,
        **_telemetry_ctx(run),
        **approval_ctx,
    }
    if tree:
        ctx["tree"] = tree_mod.build_tree(run)
    return ctx
```

**`run_chat`** — یک شاخه‌ی تازه درست بعد از `if not text and not ids: return HttpResponse(status=204)` و **قبل از** `if run.busy or run.status != Run.Status.DONE:`:

```python
if run.status == Run.Status.WAITING:
    ev = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
    payload = ((ev.payload.get("payload") or [{}])[0]) if ev else {}
    if payload.get("kind") != "ask_user":
        return toast(
            HttpResponse(status=409),
            "این اجرا منتظر تایید سناریو است؛ از کارت بالا استفاده کن",
            "warning",
        )
    ups = list(Upload.objects.filter(pk__in=ids))
    bad = [u.original_name for u in ups if u.kind in (Upload.Kind.IMAGE, Upload.Kind.LOGO)]
    if bad:
        return toast(
            HttpResponse(status=422),
            f"در پاسخ به این پرسش فقط سند یا صوت را می‌توان پیوست کرد: {', '.join(bad)}",
            "error",
        )
    emit(
        run.id,
        "user_answer",
        agent="orchestrator:plan",
        text=text,
        attachments=[str(u.pk) for u in ups],
    )
    Run.objects.filter(pk=run.pk, status=Run.Status.WAITING).update(status=Run.Status.RUNNING)
    runner.start(run.id, resume={"text": text, "uploads": [str(u.pk) for u in ups]})
    return _flow_response(request, run, force=True)
```

بالای فایل یک import اضافه کن: `from apps.workflows.events import emit`.

**`run_resume`** — بلافاصله بعد از `kind = payload.get("kind", "")` یک نگهبان متقارن اضافه کن (برای وقتی کسی اشتباهی فرم تایید سناریو را هنگام پرسش آزاد بفرستد):

```python
if kind == "ask_user":
    return toast(
        HttpResponse(status=409),
        "این اجرا منتظر پاسخ به یک پرسش است؛ از کادر پیام استفاده کن",
        "warning",
    )
```

### ۳.۶ برچسب فارسی (اختیاری ولی ارزان) — `apps/panel/labels.py`

به `TOOL_FA` یک ردیف اضافه کن: `"ask_user": "پرسش از کاربر",`

### تست‌ها

**`tests/test_agent_loop_ask_user.py`** (جدید)

```python
import pytest

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows.agent_loop import ASK_USER_TOOL, Ctx, run_agent
from apps.workflows.models import Run
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


def test_pausing_tool_stops_run_agent_and_returns_the_question(tmp_path):
    run = Run.objects.create(workflow="slides", input={})
    ws = Workspace(tmp_path, SCOPES["orchestrator"])
    ctx = Ctx(run_id=run.id, agent="t", workspace=ws, extra={})
    calls = {"n": 0}

    def fake_generate(
        profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        calls["n"] += 1
        return ChatResult(
            text="",
            tool_calls=[ToolCall(id="c1", name="ask_user", arguments={"question": "کدام فایل؟"})],
            usage=Usage(1, 1),
            finish_reason="tool_calls",
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {"name": "ask_user", "arguments": '{"question": "کدام فایل؟"}'},
                    }
                ],
            },
        )

    res = run_agent(
        ctx=ctx,
        profile="x",
        system="sys",
        task="go",
        tools=[ASK_USER_TOOL],
        max_steps=5,
        generate=fake_generate,
    )
    assert res.stopped == "ask_user"
    assert res.question == "کدام فایل؟"
    assert calls["n"] == 1  # stopped immediately, no further LLM turn
```

**`tests/test_flow_ask_user.py`** (جدید)

```python
import pytest

from apps.panel.flow import build_flow
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


def test_ask_user_becomes_a_bubble_not_an_action():
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    RunEvent.objects.create(run=run, type="step", payload={"label": "برنامه‌ریزی"})
    RunEvent.objects.create(
        run=run,
        type="tool_call",
        agent="orchestrator:plan",
        payload={"tool": "ask_user", "why": "", "args": {"question": "فایل کو؟"}},
    )
    RunEvent.objects.create(
        run=run,
        type="tool_result",
        agent="orchestrator:plan",
        payload={"tool": "ask_user", "ok": True, "text": "فایل کو؟"},
    )
    RunEvent.objects.create(
        run=run, type="user_answer", agent="orchestrator:plan", payload={"text": "الان فرستادم"}
    )

    flow = build_flow(run)
    bubbles = [it for it in flow.items if it.kind == "bubble"]
    assert any(b.role == "assistant" and b.text == "فایل کو؟" for b in bubbles)
    assert any(b.role == "user" and b.text == "الان فرستادم" for b in bubbles)
    for phase in flow.phases:
        for lane in phase.lane_list:
            assert all(a.tool != "ask_user" for a in lane.actions)
```

**`tests/test_run_chat_ask_user.py`** (جدید؛ اگر پروژه فیکسچر `staff_client` آماده دارد از همان استفاده کن، وگرنه این الگو را به کار ببر)

```python
import pytest
from django.contrib.auth.models import User

from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff_client(client, db):
    user = User.objects.create_user("staff", password="x", is_staff=True)
    client.force_login(user)
    return client


def test_chat_post_during_ask_user_resumes_with_answer(
    staff_client, monkeypatch, tmp_path, settings
):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", input={"topic": "x"}, status=Run.Status.WAITING)
    RunEvent.objects.create(
        run=run,
        type="interrupt",
        payload={"payload": [{"kind": "ask_user", "question": "فایل کو؟"}]},
    )
    started = {}

    def fake_start(run_id, resume=None, **kw):
        started["resume"] = resume

    monkeypatch.setattr("apps.panel.views.runner.start", fake_start)
    resp = staff_client.post(
        f"/panel/runs/{run.pk}/chat/", {"message": "الان فرستادم"}, HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.RUNNING
    assert started["resume"] == {"text": "الان فرستادم", "uploads": []}
    assert RunEvent.objects.filter(run=run, type="user_answer").exists()


def test_chat_post_during_scenario_approval_is_rejected(staff_client, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", input={"topic": "x"}, status=Run.Status.WAITING)
    RunEvent.objects.create(
        run=run,
        type="interrupt",
        payload={"payload": [{"kind": "approve_scenario", "scenario": {}}]},
    )
    resp = staff_client.post(
        f"/panel/runs/{run.pk}/chat/", {"message": "..."}, HTTP_HX_REQUEST="true"
    )
    assert resp.status_code == 409
```

اگر این دو تست به‌خاطر `_flow_response`/`tree_mod.build_tree` به چیزی در فایل‌سیستم نیاز داشتند که با `tmp_path`/`MEDIA_ROOT` حل نشد، همان الگوی فیکسچرِ از قبل در `test_studio.py`/`test_recovery.py` موجود را کپی کن، آن را از نو اختراع نکن.

**نکته (نه الزام سفت):** اگر وقت ماند، یک تست کامل end-to-end روی کل گراف (با الگوی `FakeLLM`/`checkpointer=memory` که در `test_e2e_slides.py` هست) خوب است که واقعاً مسیر `plan → ask_user → resume → scenario` را سر تا ته اجرا کند؛ ولی سه تست بالا برای اثبات صحت مکانیزم کافی و الزامی‌اند.

---

## جدول خلاصه‌ی تست‌ها

| فایل | چه چیزی را اثبات می‌کند |
| --- | --- |
| `tests/test_structured_truncation.py` | قطع‌شدن JSON تشخیص داده می‌شود، `max_tokens` در تلاش بعدی بالا می‌رود، خطای معمولی هنوز با پیام ترمیم قبلی کار می‌کند، شکست نهایی هنوز `StructuredOutputError` می‌دهد |
| افزوده به `tests/test_lab.py` | دکمه‌ی میکروفون در صفحه‌ی آزمایشگاه هست |
| `tests/test_agent_loop_ask_user.py` | ابزار `pauses=True` بلافاصله `run_agent` را با `stopped="ask_user"` متوقف می‌کند |
| `tests/test_flow_ask_user.py` | سوال/پاسخ به‌جای Action، به‌صورت حباب چت نمایش داده می‌شوند |
| `tests/test_run_chat_ask_user.py` | `run_chat` هنگام `ask_user` پاسخ را resume می‌کند؛ هنگام `approve_scenario` رد می‌کند |

---

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ هیچ migration تازه ساخته نشده.
- [ ] **روی ماشین خودت:** همان پروژه‌ی سند+صوتی که خطا داد را دوباره بساز؛ سناریو این‌بار بدون `StructuredOutputError` کامل شود (یا اگر هنوز قطع شد، ببین با چند بار retry/افزایش سقف درست می‌شود و نتیجه را در `STATUS.md` بنویس).
- [ ] **روی ماشین خودت:** در `/panel/lab/` دکمه‌ی میکروفون کنار گیره‌ی پیوست دیده می‌شود؛ ضبط یک جمله‌ی کوتاه، فایل WAV می‌سازد و با پروفایل `transcript` (یا گام Whisper) رونویسی درست می‌دهد.
- [ ] **روی ماشین خودت:** یک پروژه بساز و در موضوع بنویس «طبق سندی که فرستادم فلان کار رو بکن» **بدون** پیوست کردن سندی؛ Orchestrator باید در جریان کار یک حباب سوال فارسی نشان بدهد (مثلاً «فایلی که گفتی پیدا نکردم…»)، کادر پیام باز/فعال باشد، و بعد از تایپ پاسخ و ارسال، اجرا ادامه پیدا کند و سناریو را بسازد.
- [ ] **روی ماشین خودت:** در همان لحظه‌ی پرسش، یک فایل سند را به‌عنوان پاسخ پیوست کن؛ Orchestrator باید بتواند با `read_document` محتوایش را بخواند. پیوست عکس/لوگو در همان لحظه باید رد شود با پیام فارسی روشن.
- [ ] کارت تایید سناریو (برای `approve_scenario`) هیچ تغییری در ظاهر و رفتار نکرده باشد.

---

## دام‌ها و محدودیت‌های آگاهانه

- روی resume، کل نود `plan` از اول اجرا می‌شود؛ یعنی هر `read_document`/`web_research`ی که **قبل از** پرسیدن سوال انجام شده بود، دوباره اجرا می‌شود (هزینه و یک دور دیگر از سهمیه‌ی ۳ تایی `web_research`). برای همین پرامپت صریح می‌گوید «فقط وقتی واقعاً گیر کردی و زود» بپرس. این را نشکن.
- به همین دلیل، در جریان کار یک سربرگ فاز «خواندن ورودی‌ها و برنامه‌ریزی» تکراری (یک‌بار قبل از سوال، یک‌بار بعد از پاسخ) دیده می‌شود — ظاهری است و عمدی، رفعش نیاز به مهندسی مجدد چک‌پوینت دارد که خارج از دامنه‌ی این بریف است.
- placeholder کادر پیام هنگام پاسخ به سوال هنوز متن حالت «چت بعد از ساخت» را نشان می‌دهد (مثلاً «عنوان اسلاید ۲ را کوتاه‌تر کن»)؛ چون سوال خودش به‌صورت حباب بالای کادر دیده می‌شود، این فقط یک ناهماهنگی ظاهری جزئی است، نه باگ — عمداً برایش هیچ تغییر HTML نخواستیم (قانون ۳).
- `max_tokens` بالاتر فقط سقف است، نه هدف؛ روی هزینه‌ی تماس‌های کوچک (`QueryPlan`، `Pick`) اثر محسوسی ندارد.

---

## ابهام‌ها (روی ماشین/گیت‌وی واقعی قطعی کن) وظیفه کاربر

۱. آیا gateway واقعی (GapGPT) با `max_tokens: 8000` دیگر JSON سناریو را قطع نمی‌کند؟ اگر باز هم قطع شد، ببین بعد از چند retry (و رسیدن به سقف ۱۶۰۰۰) حل می‌شود؛ نتیجه را بنویس.
۲. آیا `finish_reason` واقعی Claude (از طریق این gateway) وقتی قطع می‌شود دقیقاً `"length"` است؟ یک تماس واقعی را از `LLMCall.response` بررسی کن.
۳. آیا مدل Orchestrator (Claude/Gemini) واقعاً طبق پرامپت تازه فقط **یک‌بار** سوال می‌پرسد و برای چیزهای جزئی سوال نمی‌کند؟ چند سناریوی مختلف امتحان کن.

---

## به‌روزرسانی اسناد (الزامی، پایان کار)

در `CLAUDE.md` قانون تازه اضافه کن:

**۲۶. پرسش شفاف‌ساز Orchestrator:** فقط نود `plan` می‌تواند با ابزار `ask_user` (`agent_loop.ASK_USER_TOOL`, `ToolSpec.pauses`) حداکثر یک‌بار از کاربر بپرسد؛ پاسخ فقط سند/صوت می‌پذیرد نه عکس/لوگو. خروجی ساختاریافته (`generate_model`) همیشه یک `max_tokens` پیش‌فرض (۸۰۰۰، تا سقف ۱۶۰۰۰) می‌فرستد و قطع‌شدن را از خرابی JSON جدا تشخیص می‌دهد.

در `STATUS.md`: یک ردیف برای این بریف (با شماره‌ی فاز بعدی موجود) و موارد «روی ماشین خودت» بالا را به فهرست باز اضافه کن.