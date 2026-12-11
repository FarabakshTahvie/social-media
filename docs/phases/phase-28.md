# فاز ۲۸ — زیرساخت: رشته‌ی پایدار، پنجره‌ی تصویر، هزینه‌ی cache‌دار

**هدف:** چهار ابزار پایه برای معماری جدید، بدون عوض‌کردن رفتار هیچ حالتی به‌جز پنجره‌ی تصویر:

- هر ایجنت بتواند گفتگوی پایدار داشته باشد (`AgentThread` و `run_agent(thread=)`).
- تصویرِ دیده‌شده در حافظه‌ی همان اجرا بماند و با پنجره‌ی لغزان دسته‌ای حذف شود.
- هر ابزار تصویرساز یادداشت متنی vision بدهد.
- هزینه‌ی cache جدا حساب شود.

**پیش‌نیاز:** فازهای ۰ تا ۲۷ سبز.
**وضعیت سند:** مرجع، اجرا نشده. اگر کد با کد واقعی نخواند، رفتار توصیف‌شده و تست‌ها معیارند.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/llm/{models,router}.py`
   - `apps/panel/usage.py`، `apps/panel/templates/panel/_usage.html`
   - `apps/workflows/{models,agent_loop,tools_media,orchestrator_chat,prompts,solo}.py`
   - `apps/workflows/graphs/slides.py` (فقط نود `review`)
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - از تست‌ها فقط آن‌هایی که شکست خوردند.
2. **دستورهای مجاز:** `uv run python manage.py makemigrations llm workflows`، `migrate`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`. `uv add` و هر تماس شبکه‌ای ممنوع است. دقیقاً **دو** migration تازه (یکی `llm`، یکی `workflows`).
3. **دست نزن به:** `router.generate` (جز `_cost`)، آداپترها، `contracts.py`، `runner.py`، `render*.py`، `image_finder.py`، `skills*.py`، `flow.py`، `views.py`، قالب‌ها (جز `_usage.html`)، `panel.js`/`panel.css`، نودهای گراف جز `review`، `delegate_edit` و `ask_user`. رفتار فعلی `pauses` و `ASK_USER_TOOL` همین‌طور بماند، چون فاز ۲۹ آن‌ها را برمی‌دارد.
4. **ممنوع:**
   - ذخیره‌ی پیکسل در DB، thread ذخیره‌شده، `RunEvent` یا state گراف.
   - حذف ابزار از لیست `tools` وسط کار (کش را می‌شکند؛ فقط متن rate-limit بده).
   - تغییر وسط‌تاریخچه جز حذف دسته‌ایِ پنجره.
   - `async` و کتابخانه‌ی تازه.
5. **تست:** فقط سه فایل بخش تست‌ها. تست قدیمی که با رفتار تازه‌ی تصویر تداخل دارد **بازنویسی شود، حذف نشود** (فهرست در بخش ۹).
6. **ابهام:** حدس نزن. با تست یا اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۱۰) و commit با پیام `phase-28: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| کش و حذف عکس | حذف عکس وسط تاریخچه کش را **از همان پیام به بعد** می‌شکند. پس حذف دسته‌ای است: وقتی تعداد از پنجره گذشت، قدیمی‌ترها تا نصف پنجره حذف می‌شوند. تصویرهای تازه هرگز حذف نمی‌شوند. |
| پنجره | تعداد تصویرِ هم‌زمان در کانتکست: سازنده ۵، Orchestrator ۱۰، تک‌نفره ۱۰. |
| بودجه‌ی دیدن | سقف کل تصویر در یک فراخوانی `run_agent`: سازنده ۲۰، Orchestrator و تک‌نفره ۴۰. بعد از سقف، ابزار در لیست می‌ماند و فقط متن «IMAGE LIMIT» می‌دهد (ضدحلقه). |
| اندازه | تصویر نگاه مستقیم ۷۶۸ پیکسل. `look` و یادداشت vision روی ۱۲۸۰ می‌مانند. |
| جایگزین | یک متن ثابت. حافظه‌ی ایجنت همان یادداشت متنی است. |
| یادداشت خودکار | هر ابزاری که تصویر بدهد و خودش یادداشت نداده باشد، در `run_agent` یک یادداشت vision می‌گیرد. |
| رشته‌ی پایدار | `AgentThread(run, key)` پیام‌های بعد از system را به‌صورت JSON نگه می‌دارد، **بدون پیکسل**. ذخیره فقط در مرز هر قدم انجام می‌شود، پس `tool_call` بی‌جواب ذخیره نمی‌شود. `repair` فقط محافظ است. |
| هزینه | `LLMModel.price_cached_per_m`؛ خالی یعنی مثل قیمت ورودی (رفتار فعلی). |

## بخش ۱ — هزینه‌ی cache‌دار

### `apps/llm/models.py`

در `LLMModel` بلافاصله بعد از `price_out_per_m`:

```python
    price_cached_per_m = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Price of an input token served from the provider cache; empty = same as price_in_per_m.",
    )
```

### `apps/llm/router.py` — تابع `_cost` را کامل با این جایگزین کن

```python
def _cost(model, usage):
    if model.price_in_per_m is None or model.price_out_per_m is None:
        return None
    cached = min(
        usage.cached_tokens, usage.input_tokens
    )  # input_tokens already includes the cached part
    cached_price = (
        model.price_cached_per_m if model.price_cached_per_m is not None else model.price_in_per_m
    )
    return (
        Decimal(usage.input_tokens - cached) * model.price_in_per_m
        + Decimal(cached) * cached_price
        + Decimal(usage.output_tokens + usage.reasoning_tokens) * model.price_out_per_m
    ) / Decimal(1_000_000)
```

### `apps/panel/usage.py`

در دیکشنری برگشتیِ `summarize` یک کلید اضافه کن:

```python
        "unpriced": qs.filter(ok=True, cost_usd__isnull=True).count(),
```

### `apps/panel/templates/panel/_usage.html`

بلوک چهارم (هزینه‌ی تخمینی) را این‌طور کن:

```html
  <div>
    <div class="text-xs text-3">هزینه‌ی تخمینی</div>
    <div class="num w-fit text-xl">${{ u.total.cost_usd|floatformat:4 }}</div>
    {% if u.unpriced %}<div class="text-xs text-warning"><span class="num">{{ u.unpriced }}</span> تماس بدون قیمت در این جمع نیست</div>{% endif %}
  </div>
```

## بخش ۲ — مدل `AgentThread`

### `apps/workflows/models.py` — انتهای فایل

```python
class AgentThread(models.Model):
    """The conversation of one persistent agent of a run: key = orchestrator | builder:<scene> | image | chat.

    Text only (OpenAI-style messages, provider_data included). Pictures are never stored.
    """

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="threads")
    key = models.CharField(max_length=60)
    messages = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "key"], name="uniq_run_thread")]
```

سپس `uv run python manage.py makemigrations llm workflows` و `migrate`.

## بخش ۳ — فایل تازه: `apps/workflows/threads.py`

```python
"""Persistent conversations of agents. Text only: pixels are never stored."""

from apps.workflows.models import AgentThread

IMAGE_PLACEHOLDER = (
    "[picture removed from memory; your own notes about it stay above. "
    "Call the viewing tool again to see it]"
)
INTERRUPTED = (
    "ERROR: interrupted before this tool finished; check the current state before you repeat it."
)


def strip_images(messages: list[dict]) -> list[dict]:
    """Copy of the messages where every picture is the fixed placeholder (what is saved)."""
    out = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list) and any(
            isinstance(p, dict) and p.get("type") == "image_url" for p in c
        ):
            m = {
                **m,
                "content": [
                    {"type": "text", "text": IMAGE_PLACEHOLDER}
                    if isinstance(p, dict) and p.get("type") == "image_url"
                    else p
                    for p in c
                ],
            }
        out.append(m)
    return out


def _interrupted(call_id: str, name: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "name": name, "content": INTERRUPTED}


def repair(messages: list[dict]) -> list[dict]:
    """Every assistant tool_call must have its tool message, or most providers reject the history."""
    out: list[dict] = []
    pending: list[tuple[str, str]] = []  # (tool_call_id, name) still waiting for a result
    for m in messages:
        if pending and m.get("role") != "tool":
            out += [_interrupted(i, n) for i, n in pending]
            pending = []
        out.append(m)
        if m.get("role") == "assistant" and m.get("tool_calls"):
            pending = [(tc["id"], tc["function"]["name"]) for tc in m["tool_calls"]]
        elif m.get("role") == "tool":
            pending = [(i, n) for i, n in pending if i != m.get("tool_call_id")]
    out += [_interrupted(i, n) for i, n in pending]
    return out


def load(run_id, key: str) -> list[dict]:
    row = AgentThread.objects.filter(run_id=run_id, key=key).first()
    return repair(list(row.messages)) if row else []


def save(run_id, key: str, messages: list[dict]) -> None:
    AgentThread.objects.update_or_create(
        run_id=run_id, key=key, defaults={"messages": strip_images(messages)}
    )


def exists(run_id, key: str) -> bool:
    return AgentThread.objects.filter(run_id=run_id, key=key).exists()
```

## بخش ۴ — `apps/workflows/agent_loop.py` (جایگزین کامل)

تغییرها نسبت به فاز ۲۶: پارامترهای `thread` و `images`، پنجره‌ی تصویر، بودجه‌ی دیدن، یادداشت خودکار و ذخیره‌ی هر قدم. بقیه عیناً همان است. `ASK_USER_TOOL` و `pauses` هنوز می‌مانند.

```python
"""Tool loop for agents: routes every turn through apps.llm.router.generate.

Supports:
  * typed tool arguments via Pydantic (ToolSpec)
  * tool errors returned as text to the model (never crashing the loop)
  * system faults (unexpected exceptions) switch a tool off after FAULT_LIMIT in a row
  * persistent conversations (thread=...), see apps/workflows/threads.py
  * pictures returned by tools stay in the conversation inside a sliding window and are removed in
    batches (every changed message breaks the provider's prompt cache from that message on)
  * RunEvent logging (llm, tool_call, tool_result)
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from apps.llm import router
from apps.workflows import threads
from apps.workflows.assets import image_data_url
from apps.workflows.events import emit
from apps.workflows.workspace import Workspace, WorkspaceError

WHY_DESC = "One short Persian sentence for the user: what you are doing now and why."
WHY_RULE = (
    "\n\nEvery tool call must include `why`: one short Persian sentence (under 15 words) "
    "telling the user what you are doing and why."
)
FAULT_LIMIT = 2  # system faults in a row before a tool is switched off for the rest of the task
VIEW_SIDE = 768  # pictures a model looks at directly are sent this small (about half the tokens)
# (window = pictures visible at once, budget = pictures shown per run_agent call)
IMAGES_ORCHESTRATOR = (10, 40)
IMAGES_BUILDER = (5, 20)
IMAGES_SOLO = (10, 40)
IMAGE_TURN_RULE = (
    "Attached images. They stay visible for a while and are removed from memory later, so BEFORE any "
    "tool call write in plain text what you see: one short line per image (its name, then the "
    "elements, positions and problems that matter, or 'nothing wrong'). That text is your memory; "
    "the picture is not. Then continue the task."
)
IMAGE_LIMIT_TEXT = (
    "(IMAGE LIMIT: {n} pictures were already shown in this task, so no more are attached. "
    "Use the VISION NOTES above, or ask a text question with look or look_slide.)"
)


@dataclass
class Ctx:
    run_id: object
    agent: str
    workspace: Workspace
    extra: dict = field(default_factory=dict)


@dataclass
class ToolOutput:
    text: str
    images: list[Path] = field(default_factory=list)


@dataclass
class ToolSpec:
    name: str
    description: str
    args: type[BaseModel]
    fn: Callable
    pauses: bool = False  # True: run_agent stops right after this tool succeeds, mid-turn

    def schema(self) -> dict:
        params = copy.deepcopy(self.args.model_json_schema())
        props = params.get("properties") or {}
        params["type"] = "object"
        params["properties"] = {"why": {"type": "string", "description": WHY_DESC}, **props}
        params["required"] = ["why", *[r for r in params.get("required", []) if r != "why"]]
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": params,
            },
        }


@dataclass
class AgentResult:
    text: str
    steps: int
    stopped: str  # 'final' | 'max_steps' | 'ask_user'
    tokens: dict[str, int] = field(default_factory=dict)
    question: str = ""  # only set when stopped == 'ask_user': the pausing tool's own output text


def _image_slots(messages: list[dict]) -> list[tuple[int, int]]:
    """(message index, part index) of every picture, oldest first."""
    out = []
    for mi, m in enumerate(messages):
        c = m.get("content")
        if isinstance(c, list):
            out += [
                (mi, pi)
                for pi, p in enumerate(c)
                if isinstance(p, dict) and p.get("type") == "image_url"
            ]
    return out


def evict_images(messages: list[dict], window: int, protect: int = 0) -> int:
    """Keep at most `window` pictures. When there are more, drop the OLDEST ones down to half the
    window, never the `protect` newest: one batch every few views instead of one change per step."""
    slots = _image_slots(messages)
    if len(slots) <= window:
        return 0
    keep = max(window // 2, protect)
    dropped = slots[: max(0, len(slots) - keep)]
    for mi, pi in dropped:
        parts = list(messages[mi]["content"])
        parts[pi] = {"type": "text", "text": threads.IMAGE_PLACEHOLDER}
        messages[mi] = {**messages[mi], "content": parts}
    return len(dropped)


def _flatten_tools(messages: list[dict]) -> list[dict]:
    """History without tool_calls / tool messages, so a tools=None call is valid on every provider."""
    out: list[dict] = []
    for m in messages:
        if m["role"] == "tool":
            out.append(
                {"role": "user", "content": f"[result of {m.get('name', 'tool')}]\n{m['content']}"}
            )
        elif m["role"] == "assistant":
            text = m.get("content") or ""
            if m.get("tool_calls"):
                names = ", ".join(tc["function"]["name"] for tc in m["tool_calls"])
                text = (text + "\n" if text else "") + f"[called: {names}]"
            out.append({"role": "assistant", "content": text})  # provider_data هم حذف می‌شود
        else:
            out.append(m)
    return out


def _fault_text(exc: Exception) -> str:
    return (
        f"ERROR: {type(exc).__name__}: {exc}\n"
        "(system fault: this is not a mistake in your arguments. Do not repeat the same call; "
        "use another tool, or tell the user what you could not check.)"
    )


def _switched_off_text(name: str) -> str:
    return (
        f"ERROR: {name} is switched off for the rest of this task after {FAULT_LIMIT} system faults "
        "in a row. Do not call it again; use another tool, or tell the user what you could not check."
    )


def _auto_notes(ctx: Ctx, paths: list[Path], hint: str) -> str:
    """A saved text description of pictures a tool just returned. Never breaks the loop."""
    try:
        from apps.workflows.tools_media import (
            describe_images,
        )  # lazy: tools_media imports this module

        return describe_images(ctx, paths, hint)
    except Exception:  # noqa: BLE001
        return ""


def run_agent(
    *,
    ctx: Ctx,
    profile: str,
    system: str,
    task: str,
    tools: list[ToolSpec],
    history: list[dict] | None = None,
    thread: str = "",
    max_steps: int = 12,
    generate=None,
    effort: str = "",
    finalize: str = "",
    images: tuple[int, int] = IMAGES_BUILDER,
) -> AgentResult:
    if thread and history:
        raise ValueError("pass either history or thread, not both")
    generate = generate or ctx.extra.get("generate") or router.generate
    window, budget = images
    tool_map = {t.name: t for t in tools}
    tool_schemas = [t.schema() for t in tools] or None
    prior = threads.load(ctx.run_id, thread) if thread else list(history or [])
    messages: list[dict] = [
        {"role": "system", "content": system + (WHY_RULE if tools else "")},
        *prior,
        {"role": "user", "content": task},
    ]

    def save():
        if thread:
            threads.save(ctx.run_id, thread, messages[1:])

    save()  # the task is kept even if the very first model call fails

    totals = {"input": 0, "output": 0, "reasoning": 0, "cached": 0}
    pending_images: list[Path] = []
    faults: dict[str, int] = {}  # tool name -> system faults in a row
    views = 0  # pictures shown so far in this call
    last_text = ""

    for step in range(1, max_steps + 1):
        res = generate(
            profile,
            messages,
            tools=tool_schemas,
            run_id=ctx.run_id,
            agent=ctx.agent,
            effort=effort,
        )
        u = res.usage
        totals["input"] += u.input_tokens
        totals["output"] += u.output_tokens
        totals["reasoning"] += u.reasoning_tokens
        totals["cached"] += u.cached_tokens

        last_text = res.text or ""
        emit(
            ctx.run_id,
            "llm",
            agent=ctx.agent,
            llm_call_id=res.call_id,
            text=last_text[:4000],
            tool_calls=[c.name for c in res.tool_calls],
        )
        messages.append(res.assistant_message or {"role": "assistant", "content": res.text or None})

        if not res.tool_calls:
            save()
            return AgentResult(text=last_text, steps=step, stopped="final", tokens=totals)

        paused_question = None
        for tc in res.tool_calls:
            raw = dict(tc.arguments or {})
            why = str(raw.pop("why", "") or "").strip()[:300]
            emit(ctx.run_id, "tool_call", agent=ctx.agent, tool=tc.name, why=why, args=raw)
            spec = tool_map.get(tc.name)
            if spec is None:
                out_text, ok = f"ERROR: unknown tool {tc.name}", False
            elif faults.get(tc.name, 0) >= FAULT_LIMIT:
                out_text, ok = _switched_off_text(tc.name), False
            else:
                try:
                    parsed = spec.args.model_validate(raw)
                    result = spec.fn(ctx, parsed)
                    if not isinstance(result, ToolOutput):
                        result = ToolOutput(str(result))
                    out_text = result.text
                    ok = not out_text.startswith("ERROR:")
                    shown = list(dict.fromkeys(result.images))
                    if shown and views + len(shown) > budget:
                        shown = shown[: max(0, budget - views)]
                        out_text += "\n" + IMAGE_LIMIT_TEXT.format(n=budget)
                    elif shown and "VISION NOTES" not in out_text:
                        notes = _auto_notes(ctx, shown, out_text)
                        if notes:
                            out_text += (
                                "\nVISION NOTES (saved text, they stay in the conversation):\n"
                                + notes
                            )
                    views += len(shown)
                    pending_images.extend(shown)
                    faults.pop(tc.name, None)  # a clean run ends the streak
                except (ValidationError, WorkspaceError) as exc:
                    out_text, ok = f"ERROR: {exc}", False
                except Exception as exc:  # noqa: BLE001
                    faults[tc.name] = faults.get(tc.name, 0) + 1
                    out_text, ok = _fault_text(exc), False

            emit(
                ctx.run_id,
                "tool_result",
                agent=ctx.agent,
                tool=tc.name,
                ok=ok,
                text=out_text[:4000],
            )
            messages.append(
                {"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": out_text}
            )
            if ok and spec is not None and spec.pauses:
                paused_question = out_text

        if paused_question is not None:
            save()
            return AgentResult(
                text=paused_question,
                steps=step,
                stopped="ask_user",
                tokens=totals,
                question=paused_question,
            )

        if pending_images:
            parts: list[dict] = [{"type": "text", "text": IMAGE_TURN_RULE}]
            for p in pending_images:
                parts.append({"type": "text", "text": f"image: {p.stem}"})
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": image_data_url(p, max_side=VIEW_SIDE)},
                    }
                )
            messages.append({"role": "user", "content": parts})
            evict_images(messages, window, protect=len(pending_images))
            pending_images = []
        save()

    if finalize:  # سقف قدم‌ها تمام شد: یک نوبت بدون ابزار برای نوشتن جواب نهایی
        res = generate(
            profile,
            [*_flatten_tools(messages), {"role": "user", "content": finalize}],
            tools=None,
            run_id=ctx.run_id,
            agent=ctx.agent,
            effort=effort,
        )
        u = res.usage
        totals["input"] += u.input_tokens
        totals["output"] += u.output_tokens
        totals["reasoning"] += u.reasoning_tokens
        totals["cached"] += u.cached_tokens
        last_text = res.text or last_text
        emit(
            ctx.run_id,
            "llm",
            agent=ctx.agent,
            llm_call_id=res.call_id,
            text=last_text[:4000],
            tool_calls=[],
        )
        messages.append({"role": "assistant", "content": last_text})
        save()
    return AgentResult(text=last_text, steps=max_steps, stopped="max_steps", tokens=totals)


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

## بخش ۵ — `apps/workflows/tools_media.py` (اضافه‌ها)

بعد از تابع `ask_vision` و قبل از `look` اضافه کن:

```python
IMAGES_SYSTEM = (
    "You look at images. Every image is announced by a line 'image: <name>'. Answer with one short "
    "block per image that starts with its name and a colon. Be concrete (place, color, size, "
    "readable text). Never judge taste."
)
DESCRIBE_IMAGES = (
    "Describe each image with FACTS only, two short lines: every visible element with its place "
    "(top/middle/bottom, left/right/center) and color, and any readable text. No opinions, no advice."
)


def describe_images(ctx: Ctx, paths: list[Path], hint: str = "") -> str:
    """The saved text memory of pictures a tool returned (used by run_agent for every image tool)."""
    images = [(p.stem, p) for p in dict.fromkeys(paths)]
    question = (hint[:300] + "\n" if hint else "") + DESCRIBE_IMAGES
    return ask_vision(ctx, images, question, system=IMAGES_SYSTEM, suffix="notes", labels=True)


def asset_line(a: Asset) -> str:
    m = a.meta or {}
    who = "user" if a.found_by == "user" else (a.found_by or "found")
    line = (
        f"{a.asset_id} [{who}] {a.width}x{a.height} aspect={round(a.width / (a.height or 1), 2)} "
        f"lum={m.get('luminance')} top={m.get('lum_top')} bottom={m.get('lum_bottom')} "
        f"caption={(a.caption or '')[:60]!r}"
    )
    return line + (f" note={a.alt!r}" if a.alt else "")


class NoArgs(BaseModel):
    pass


def list_assets(ctx: Ctx, a: NoArgs):
    rows = Asset.objects.filter(run_id=ctx.run_id).order_by("id")
    return ToolOutput("\n".join(asset_line(x) for x in rows) or "no images yet")


LIST_ASSETS_TOOL = ToolSpec(
    "list_assets",
    "All images of this project (user uploads and found photos) with size, brightness and notes.",
    NoArgs,
    list_assets,
)
```

و در همین فایل توضیح `VIEW_TOOL` را عوض کن:

```python
(
    "See an image yourself (only if your model has vision). It stays visible for a while, then is removed from memory.",
)
```

## بخش ۶ — متن‌هایی که دیگر درست نیستند

۱) `orchestrator_chat.view_slide`: فهرست `lines` اول تابع را این‌طور کن:

```python
    lines = [
        f"picture of {', '.join(s for s, _ in have)} (attached to your next message)",
        "The pictures stay visible for a while and are then removed from memory: in your next "
        "message write what you see, one line per slide, before any tool call.",
    ]
```

۲) `orchestrator_chat.CHAT_TOOLS`: توضیح `view_slide` را به این تغییر بده:
`"SEE the renders of up to 4 slides together (pictures stay visible for a while; a saved text description of each is returned too)."`

۳) `prompts.ORCHESTRATOR_CHAT`: جمله‌ی «Pictures are NOT memory. A picture from view_slide or view_image is attached to your NEXT message only and is gone after it.» را با این عوض کن (عبارت «NOT memory» باید بماند):
`Pictures are NOT memory: a picture from view_slide or view_image stays visible for a while and is then removed.`

۴) `prompts.SOLO`: «Pictures are attached for ONE turn only: write what you see before any tool call.» ← `Pictures stay visible only for a while: write what you see before any tool call.`

## بخش ۷ — سیم‌کشی پنجره‌ها

- `solo._run`: به `run_agent(...)` اضافه کن `images=IMAGES_SOLO`، و `IMAGES_SOLO` را از `agent_loop` import کن.
- `orchestrator_chat.run_turn` (شاخه‌ی team) و نود `review` در `graphs/slides.py`: `images=IMAGES_ORCHESTRATOR`.
- سازنده‌ها و ویرایشگر مقدار پیش‌فرض `IMAGES_BUILDER` را می‌گیرند و تغییری نمی‌خواهند.

## بخش ۸ — تست‌ها (فقط این سه فایل + یک کمکی)

### `tests/agent_fakes.py` (کمکی؛ فاز ۲۹ هم از آن استفاده می‌کند)

```python
import itertools
import json

from apps.llm.types import ChatResult, ToolCall, Usage

_ids = itertools.count(1)


def tool(name, **args):
    cid = f"c{next(_ids)}"
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=cid, name=name, arguments=args)],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": cid,
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ],
        },
    )


def say(text):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    """A fake `generate` that answers from a fixed list (an Exception item is raised)."""

    def __init__(self, *results):
        self.results, self.seen, self.tools = list(results), [], []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.seen.append([dict(m) for m in messages])
        self.tools.append({t["function"]["name"] for t in tools or []})
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
```

### `tests/test_cost_cached.py`

```python
from decimal import Decimal
from types import SimpleNamespace

import pytest

from apps.llm.models import LLMCall
from apps.llm.router import _cost
from apps.llm.types import Usage
from apps.panel.usage import summarize


def model(cached=None, price_in="1.0", price_out="2.0"):
    return SimpleNamespace(
        price_in_per_m=None if price_in is None else Decimal(price_in),
        price_out_per_m=Decimal(price_out),
        price_cached_per_m=None if cached is None else Decimal(cached),
    )


def test_cached_tokens_are_billed_at_the_cached_price():
    u = Usage(
        input_tokens=1_000_000, output_tokens=500_000, reasoning_tokens=0, cached_tokens=900_000
    )
    assert _cost(model(cached="0.1"), u) == Decimal("1.19")  # 0.1 fresh + 0.09 cached + 1.0 output


def test_without_a_cached_price_everything_costs_the_input_price():
    u = Usage(input_tokens=1_000_000, output_tokens=0, reasoning_tokens=0, cached_tokens=900_000)
    assert _cost(model(), u) == Decimal("1")


def test_cached_tokens_never_exceed_the_input():
    u = Usage(input_tokens=100, output_tokens=0, reasoning_tokens=0, cached_tokens=500)
    assert _cost(model(cached="0.5"), u) == Decimal("100") * Decimal("0.5") / Decimal(1_000_000)


def test_unpriced_model_has_no_cost():
    assert _cost(model(price_in=None), Usage(10, 10, 0, 0)) is None


@pytest.mark.django_db
def test_usage_counts_calls_without_a_price():
    LLMCall.objects.create(profile="x", ok=True, cost_usd=None)
    LLMCall.objects.create(profile="x", ok=True, cost_usd=Decimal("0.01"))
    assert summarize()["unpriced"] == 1
```

### `tests/test_agent_threads.py`

```python
import json

import pytest
from PIL import Image
from pydantic import BaseModel

from tests.agent_fakes import Script, say, tool

from apps.workflows import threads
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import AgentThread, Run
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(
        run.id,
        "t",
        Workspace(tmp_path, SCOPES["orchestrator"]),
        {"generate": lambda *a, **k: say("n")},
    )


def go(ctx, script, task="go", tools=(), **kw):
    return run_agent(
        ctx=ctx, profile="x", system="s", task=task, tools=list(tools), generate=script, **kw
    )


def test_a_thread_is_saved_and_continued_by_the_next_call(ctx):
    go(ctx, Script(say("a")), "one", thread="t")
    second = Script(say("b"))
    go(ctx, second, "two", thread="t")
    assert [m["content"] for m in second.seen[0]] == ["s", "one", "a", "two"]
    assert [m["content"] for m in threads.load(ctx.run_id, "t")] == ["one", "a", "two", "b"]


def test_dangling_tool_calls_are_repaired_on_load(ctx):
    threads.save(
        ctx.run_id,
        "t",
        [
            {"role": "user", "content": "go"},
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{}"}}
                ],
            },
        ],
    )
    last = threads.load(ctx.run_id, "t")[-1]
    assert last["role"] == "tool" and last["tool_call_id"] == "c1"
    assert last["content"].startswith("ERROR: interrupted")


def test_every_step_is_saved_so_a_crash_loses_nothing(ctx):
    ping = ToolSpec("ping", "d", NoArgs, lambda c, a: ToolOutput("pong"))
    with pytest.raises(RuntimeError):
        go(ctx, Script(tool("ping"), RuntimeError("provider down")), tools=[ping], thread="t")
    assert [m["role"] for m in threads.load(ctx.run_id, "t")] == ["user", "assistant", "tool"]


def test_pixels_are_never_stored(ctx, tmp_path):
    img = tmp_path / "s2.png"
    Image.new("RGB", (40, 50), "#123456").save(img)
    show = ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", [img]))
    go(ctx, Script(tool("show"), say("done")), tools=[show], thread="t")
    raw = AgentThread.objects.get(run_id=ctx.run_id, key="t").messages
    assert "data:image" not in json.dumps(raw)
    assert "[picture removed" in json.dumps(raw)


def test_history_and_thread_are_exclusive(ctx):
    with pytest.raises(ValueError):
        go(ctx, Script(say("x")), thread="t", history=[{"role": "user", "content": "h"}])
```

### `tests/test_image_window.py`

```python
import base64
import io

import pytest
from PIL import Image
from pydantic import BaseModel

from tests.agent_fakes import Script, say, tool

from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Run
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


def png(tmp_path, name, size=(40, 50)):
    p = tmp_path / f"{name}.png"
    Image.new("RGB", size, "#223344").save(p)
    return p


def viewer(paths):
    it = iter(paths)
    return ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", [next(it)]))


def pics(messages):
    return sum(
        p.get("type") == "image_url"
        for m in messages
        if isinstance(m["content"], list)
        for p in m["content"]
    )


def removed(messages):
    return sum(
        p.get("text", "").startswith("[picture removed")
        for m in messages
        if isinstance(m["content"], list)
        for p in m["content"]
    )


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(
        run.id,
        "t",
        Workspace(tmp_path, SCOPES["orchestrator"]),
        {"generate": lambda *a, **k: say("notes")},
    )


def go(ctx, script, paths, images):
    return run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=[viewer(paths)],
        max_steps=12,
        generate=script,
        images=images,
    )


def test_old_pictures_go_in_one_batch_and_the_prefix_before_them_never_changes(ctx, tmp_path):
    script = Script(*[tool("show") for _ in range(5)], say("done"))
    go(ctx, script, [png(tmp_path, f"p{i}") for i in range(5)], (4, 99))
    assert [pics(s) for s in script.seen] == [0, 1, 2, 3, 4, 2]  # no eviction until the 5th view
    for k in range(4):  # append-only while nothing is evicted: the provider cache keeps hitting
        assert script.seen[k + 1][: len(script.seen[k])] == script.seen[k]
    first = next(i for i, m in enumerate(script.seen[4]) if isinstance(m["content"], list))
    assert script.seen[5][:first] == script.seen[4][:first]
    assert script.seen[5][first] != script.seen[4][first]
    assert removed(script.seen[5]) == 3


def test_a_big_view_is_never_evicted_by_the_window(ctx, tmp_path):
    paths = [png(tmp_path, f"p{i}") for i in range(3)]
    show3 = ToolSpec("show", "d", NoArgs, lambda c, a: ToolOutput("showing", paths))
    script = Script(tool("show"), say("done"))
    run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=[show3],
        generate=script,
        images=(2, 99),
    )
    assert pics(script.seen[1]) == 3  # the 3 new pictures are kept even though the window is 2


def test_the_view_budget_blocks_pictures_but_keeps_the_tool(ctx, tmp_path):
    script = Script(*[tool("show") for _ in range(3)], say("done"))
    go(ctx, script, [png(tmp_path, f"p{i}") for i in range(3)], (5, 2))
    assert all("show" in names for names in script.tools)  # the tool never leaves the list
    texts = [m["content"] for m in script.seen[-1] if m["role"] == "tool"]
    assert "IMAGE LIMIT" not in texts[1] and "IMAGE LIMIT" in texts[2]
    assert pics(script.seen[-1]) == 2


def test_direct_pictures_are_sent_small(ctx, tmp_path):
    script = Script(tool("show"), say("done"))
    go(ctx, script, [png(tmp_path, "big", (2000, 1000))], (5, 20))
    url = next(
        p["image_url"]["url"]
        for m in script.seen[1]
        if isinstance(m["content"], list)
        for p in m["content"]
        if p.get("type") == "image_url"
    )
    assert max(Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))).size) == 768


def test_every_image_tool_gets_a_saved_vision_note(ctx, tmp_path):
    seen_agents = []

    def notes(profile, messages, *, run_id=None, agent=""):
        seen_agents.append(agent)
        return say("a blue rectangle, top left")

    ctx.extra["generate"] = notes
    script = Script(tool("show"), say("done"))
    go(ctx, script, [png(tmp_path, "p0")], (5, 20))
    tool_text = next(m["content"] for m in script.seen[1] if m["role"] == "tool")
    assert "VISION NOTES" in tool_text and "a blue rectangle" in tool_text
    assert seen_agents == ["t:notes"]
```

## بخش ۹ — تست‌های قدیمی که باید بازنویسی شوند (نه حذف)

- `test_agent_loop_guards.py::test_image_turn_demands_notes_and_the_picture_is_gone_next_turn`: حالا تصویر در تماس بعدی هم هست؛ فقط قاعده با `startswith("Attached images")` و برچسب `image: <نام>` سنجیده شود.
- `test_vision_tools.py::test_view_slide_attaches_pictures_and_also_saves_a_text_description`: عبارت «attached to your next message».
- هر تستی که عبارت «shown for this turn only» یا `"[تصویر حذف شد]"` را می‌سنجد.
- FakeLLMهایی که تعداد تماس `vision` را می‌شمارند: یادداشت خودکار agent `<agent>:notes` تماس اضافه می‌زند. نتیجه‌اش با فیلتر `agent` بسنجید.

## بخش ۱۰ — اسناد

**`CLAUDE.md`:**
- قاعده‌ی ۴ را این کن: «**تصویر فقط با `asset_id` جابه‌جا می‌شود.** پیکسل فقط در حافظه‌ی یک `run_agent` زنده است (پنجره‌ی لغزان `IMAGES_*`، حذف دسته‌ای) و هرگز در DB، `AgentThread`، state گراف، `RunEvent` یا `RunMessage` نمی‌ماند.»
- قاعده‌ی ۲۸ را این کن: «حافظه‌ی دیدن متن است: هر ابزار تصویرساز یادداشت vision می‌گیرد (`agent_loop._auto_notes`)؛ تصویر در پنجره می‌ماند و دسته‌ای حذف می‌شود؛ بعد از بودجه‌ی دیدن ابزار در لیست می‌ماند و فقط متن محدودیت می‌دهد.»
- دام «`view_image` پیکسل را فقط برای یک نوبت می‌دهد (`strip_old_images`)» را با این جایگزین کن: «حذف تصویر وسط تاریخچه کش را از همان پیام به بعد می‌شکند؛ پس فقط دسته‌ای و تا نصف پنجره حذف می‌شود.»

**`STATUS.md`:** ردیف فاز ۲۸ با وضعیت ⚠ بیفزا. «روی ماشین خودت»: (۱) `price_cached_per_m` مدل‌ها را از قیمت gateway خودت در ادمین بگذار و هزینه‌ی یک اجرا را با قبل مقایسه کن؛ (۲) در یک اجرای تک‌نفره ستون `cached_tokens` را ببین: بعد از هر حذف دسته‌ای باید یک افت و بعد برگشت باشد؛ (۳) در آزمایشگاه یک عکس به پروفایل DeepSeek بده و ببین واقعاً می‌بیند.

**`docs/README.md`:** ردیف ۲۸ «زیرساخت: `AgentThread`، پنجره‌ی تصویر، هزینه‌ی cache‌دار».

## معیار پذیرش فاز ۲۸

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و دقیقاً دو migration ساخته شده.
- [ ] تست‌های بخش ۸ سبز.
- [ ] رفتار حالت‌های فعلی عوض نشده، جز پنجره‌ی تصویر و یادداشت خودکار.
- [ ] **روی ماشین خودت:** `price_cached_per_m` را بگذار و هزینه‌ی صفحه‌ی مصرف کمتر از قبل شود. تماس‌های بی‌قیمت در یادداشت «بدون قیمت» دیده شوند.

## دام‌ها

- یادداشت خودکار یک تماس vision اضافه است (ارزان). اگر پروفایل `vision` کلید نداشته باشد بی‌صدا حذف می‌شود و دیدن نمی‌شکند.
- `AgentThread` تا فاز ۲۹ فقط در تست استفاده می‌شود.
- بودجه‌ی دیدن برای هر فراخوانی `run_agent` از صفر شروع می‌شود، نه برای کل عمر پروژه.
