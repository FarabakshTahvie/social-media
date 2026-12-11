# فاز ۲۶ — بریف اصلاحی: خطای `look`، حافظه‌ی دیدن و چرخه‌ی بی‌پایان Orchestrator

*بریف اصلاحی برای Claude Code · 2026-12-11 · این فایل را در `docs/phases/phase-26-vision-loop.md` بگذار.*

**هدف:** وقتی کاربر بعد از ساخت چند مشکل را روی چند اسلاید می‌گوید، Orchestrator آن‌ها را پیدا کند، یادداشت کند، یکی‌یکی به ویرایشگر بسپارد و جمع‌بندی بدهد. الان در یک چرخه‌ی ۱۶ قدمی گیر می‌کند و خروجی نمی‌دهد.

**پیش‌نیاز:** فازهای ۰ تا ۲۵ سبز.

**وضعیت سند:** مرجع، اجرا نشده. بدون migration و بدون وابستگی تازه.

## ریشه‌ی مشکل (از روی لاگ‌های واقعی)

در اسکرین‌شات‌ها `look` و `look_slide` با `ERROR: TypeError: 'NoneType' object is not callable` شکست خورده‌اند. `view_slide` درست کار کرده، ولی Orchestrator هر بار یک اسلاید را دیده و در نوبت بعد فراموش کرده است. پنج علت پشت هم کار کرده‌اند:

| # | نشانه | علت واقعی | بخش |
| --- | --- | --- | --- |
| ۱ | هر `look` و `look_slide` یک `TypeError` می‌دهد (همه‌ی اسلایدها، هر بار ~۷ ثانیه و ~۱۰ هزار توکن) | `run_turn` در `Ctx.extra` کلید `"generate"` را با مقدار `None` می‌گذارد (پارامتر پیش‌فرض `generate=None`). `tools_media.look` می‌نویسد `ctx.extra.get("generate", router.generate)`. `dict.get` فقط وقتی پیش‌فرض را می‌دهد که **کلید نباشد**؛ کلید هست و مقدارش `None` است، پس `None(...)` صدا زده می‌شود. نودهای گراف این کلید را اصلاً نمی‌گذارند و تست‌ها همیشه یک `generate` جعلی می‌دهند، برای همین هیچ‌وقت دیده نشد. `delegate_edit` هم `"generate": ctx.extra.get("generate")` را به ویرایشگر می‌دهد، پس `look` ویرایشگر هم همین‌طور شکسته است | ۱ |
| ۲ | بعد از شکست، همان ابزار برای اسلاید بعدی دوباره صدا زده می‌شود | `run_agent` هر استثنای غیرمنتظره را مثل خطای معمولی به‌صورت متن به مدل می‌دهد. مدل فکر می‌کند اشتباه از آرگومان‌هایش بوده و تکرار می‌کند. هیچ سازوکاری «خرابی سیستم» را از «اشتباه مدل» جدا نمی‌کند | ۲ |
| ۳ | عکس را می‌بیند و نوبت بعد یادش نیست | پیکسل عمداً فقط یک نوبت می‌ماند (قانون ۴ و کش). مدل بیشتر وقت‌ها در همان نوبت فقط ابزار بعدی را صدا می‌زند و هیچ متنی از آنچه دیده نمی‌نویسد، پس دیده‌ها از تاریخچه می‌روند. `view_slide` هم فقط یک اسلاید می‌گیرد، پس برای هر اسلاید یک نوبت جدا و یک فراموشی جدا لازم می‌شود | ۳ و ۴ و ۵ |
| ۴ | بعد از ۱۶ قدم هیچ جوابی نیست یا «(stopped: max_steps)» می‌آید | `run_turn` به `run_agent` پارامتر `finalize` نمی‌دهد (نود `plan` می‌دهد) | ۶ |
| ۵ | مدل نمی‌داند با چند مشکل روی چند اسلاید چطور کار کند و کجا باید دست بکشد و بپرسد | پرامپت `ORCHESTRATOR_CHAT` فقط جریان «یک اسلاید، یک تغییر» را توصیف می‌کند | ۷ |

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/workflows/agent_loop.py`، `apps/workflows/tools_media.py`، `apps/workflows/orchestrator_chat.py`، `apps/workflows/prompts.py` (فقط ثابت `ORCHESTRATOR_CHAT`)، `apps/panel/labels.py`، `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`. از تست‌ها فقط آن‌هایی که شکست خوردند: `tests/test_orchestrator_chat.py`، `tests/test_web_tools.py`، `tests/test_qa_loop.py`، `tests/test_orchestrator_boundary.py`، `tests/test_tool_why.py`، `tests/test_chat_inputs.py`. چیز دیگری نخوان.
2. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor` و `git`. migration، `uv add`، `playwright install` و هر دستور دیگری ممنوع است. اگر فکر کردی migration لازم است، از مسیر خارج شده‌ای.
3. **دست نزن به:** مدل‌ها و migrationها، `settings.py`، `seed.py`، `router.py`، `graphs/slides.py` (از جمله `REVIEW_TOOLS` و نود `review`)، `tools_slides.py`، `workspace.py`، `flow.py`، `views.py`، قالب‌ها، `panel.js`/`panel.css`، پرامپت‌های `REVIEW`، `EDITOR`، `PLAN`، بدنه‌ی `delegate_edit`، تابع `read_slide` (می‌ماند ولی به Orchestrator داده نمی‌شود، قانون ۱۱)، و رفتارهای موجود `run_agent` (`why`، `finalize`، `ask_user`، `pauses`).
4. **ممنوع:**
   - ابزار تازه برای Orchestrator (مثل `note_slide` یا ابزار حافظه)، جدول یا فیلد تازه برای یادداشت.
   - نگه‌داشتن پیکسل بیشتر از یک نوبت، یا ذخیره‌ی پیکسل در state، `RunEvent` یا تاریخچه (قانون ۴).
   - هر تماس مدل جز از `router.generate` یا همان hook تزریقی `ctx.extra["generate"]` (قانون ۱).
   - «دروازه»‌ای که پاسخ مدل را دور بریزد و دوباره بپرسد.
   - کش‌کردن پاسخ vision.
   - تغییر `max_steps` چت، retry یا `sleep` تازه، `async`.
   - بازنویسی `scrub`.
   - اصلاح `None` در مبدأ (`run_turn`) به‌جای `tools_media`؛ فقط **یک** جای اصلاح داریم.
   - ایموجی و پیکان یونیکدی در هر قالب یا رشته‌ی UI.
5. **تست:** فقط سه فایل بخش «تست‌ها» را بنویس. تست قدیمی که با این فاز تداخل دارد **بازنویسی شود، حذف نشود** (فهرست محتمل‌ها در بخش ۹).
6. **ابهام:** حدس نزن؛ با تست یا اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۱۰) و commit با پیام `phase-26: ...`.

## تصمیم‌ها

1. **باگ در `tools_media`:** `ctx.extra.get("generate") or router.generate`. بقیه‌ی کد همین الگو را درست دارد (`run_agent`).
2. **یک تابع مشترک برای تماس vision** (`ask_vision`) که چند تصویر را در **یک** تماس می‌گیرد. `look`، `look_slide` و یادداشت خودکار `view_slide` از همین استفاده می‌کنند.
3. **Orchestrator چند اسلاید را یک‌جا می‌بیند:** `view_slide` تا ۴ اسلاید و `look_slide` تا ۸ اسلاید می‌گیرند. پیدا کردن «چیزی بین چند اسلاید» از «۸ ابزار» به «۱ ابزار» می‌رسد. شکل قدیمی آرگومان (`{"scene": "s2"}`) همچنان پذیرفته می‌شود، چون تاریخچه و بعضی مدل‌ها همان را می‌فرستند.
4. **حافظه‌ی دیدن = متن:** پیکسل یک نوبت می‌ماند، ولی هر `view_slide` یک **توضیح متنی** از همان اسلایدها (با مدل vision ارزان) در همان نتیجه‌ی ابزار می‌گذارد. نتیجه‌ی ابزار در تاریخچه می‌ماند، پس دیده‌ها گم نمی‌شوند. در شکست vision این بخش بی‌صدا حذف می‌شود و دیدن خراب نمی‌شود.
5. **قانون «بنویس بعد عمل کن»:** نوبتی که تصویر دارد با `IMAGE_TURN_RULE` شروع می‌شود (در همان پیام موقتِ تصویر؛ ذخیره نمی‌شود، پس پیشوند و کش دست‌نخورده می‌مانند). هر تصویر برچسب `image: <نام>` می‌گیرد.
6. **خرابی سیستم قطع‌کننده دارد:** استثنای غیرمنتظره‌ی ابزار، یعنی هر چیزی جز `ValidationError` و `WorkspaceError`، «خرابی سیستم» است. بعد از `FAULT_LIMIT = 2` بار پیاپی، همان ابزار تا پایان همان `run_agent` خاموش می‌شود و بدون اجرا پیام روشن می‌گیرد. موفقیت شمارنده را صفر می‌کند.
7. **هر نوبت چت `finalize` دارد:** اگر قدم‌ها تمام شد، یک جمع‌بندی بدون ابزار برای کاربر نوشته می‌شود و یافته‌ها در `RunMessage` می‌مانند.
8. **ابزار یادداشت و دروازه‌ی اجباری عمداً نیست:** هر دو یا ابزار تازه می‌خواهند یا یک تماس اضافه و پیام assistant پشت‌سرهم، که روی providerها ناپایدار است. جایش را یادداشت خودکار vision (۴) و قاعده‌ی نوبت تصویر (۵) می‌گیرند.

## ۱. رفع باگ `look` و تابع مشترک vision: `apps/workflows/tools_media.py` (جایگزین کامل)

```python
"""Seeing images: `look` (text answer from a vision model) and `view_image` (pixels, one turn)."""

from pathlib import Path

from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError

LOOK_SIDE = 1280  # detail matters: a thin line must survive the downscale
LOOK_SYSTEM = "Answer about the image briefly and concretely."


class LookArgs(BaseModel):
    target: str = Field(description="asset_id (img_xxxx) or a render path (renders/...png)")
    question: str = Field(description="What you want to know about the image")


class ViewArgs(BaseModel):
    target: str


def resolve_image(ctx: Ctx, target: str):
    if target.startswith("img_"):
        asset = Asset.objects.filter(run_id=ctx.run_id, asset_id=target).first()
        if not asset:
            raise WorkspaceError(f"unknown asset {target}")
        return ctx.workspace.root / asset.path
    if not target.startswith(("renders/", "assets/")):
        raise WorkspaceError("target must be an asset_id or a path under renders/ or assets/")
    path = (ctx.workspace.root / target).resolve()
    if not path.is_relative_to(ctx.workspace.root) or not path.is_file():
        raise WorkspaceError(f"not found: {target}")
    return path


def generate_for(ctx: Ctx):
    """The generate function of this ctx.

    `ctx.extra["generate"]` is a test hook and the key can exist with the value None (the chat passes
    generate=None). `.get(key, default)` would then return None and crash with
    "'NoneType' object is not callable": always combine with `or`.
    """
    return ctx.extra.get("generate") or router.generate


def ask_vision(
    ctx: Ctx,
    images: list[tuple[str, Path]],
    question: str,
    *,
    system: str = LOOK_SYSTEM,
    suffix: str = "look",
    labels: bool | None = None,
) -> str:
    """ONE vision call over one or more images; returns the text answer.

    images: [(name, path)]. With several images (or labels=True) every image is announced by a text
    part `image: <name>`, so the answer can be tied to the right one. The pixels live only inside
    this call; the caller keeps the returned TEXT.
    """
    named = len(images) > 1 if labels is None else labels
    parts: list[dict] = [{"type": "text", "text": question}]
    for name, path in images:
        if named:
            parts.append({"type": "text", "text": f"image: {name}"})
        parts.append(
            {"type": "image_url", "image_url": {"url": image_data_url(path, max_side=LOOK_SIDE)}}
        )
    res = generate_for(ctx)(
        "vision",
        [{"role": "system", "content": system}, {"role": "user", "content": parts}],
        run_id=ctx.run_id,
        agent=f"{ctx.agent}:{suffix}",
    )
    return (res.text or "").strip()


def look(ctx: Ctx, a: LookArgs):
    img = resolve_image(ctx, a.target)
    text = ask_vision(ctx, [(a.target, img)], a.question)
    return ToolOutput(
        text
        or "ERROR: the vision model returned an empty answer; ask it more simply or use view_image"
    )


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look", "Ask a vision model a question about an image. Cheap, text only.", LookArgs, look
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays in context for ONE turn.",
    ViewArgs,
    view_image,
)
```

## ۲. خرابی سیستم، قطع‌کننده و قاعده‌ی نوبت تصویر: `apps/workflows/agent_loop.py` (جایگزین کامل)

تغییرها نسبت به فاز ۲۴: ثابت‌های `FAULT_LIMIT` و `IMAGE_TURN_RULE`، دو تابع متن خطا، شمارنده‌ی `faults`، برچسب و قاعده در پیام تصویر. بقیه عیناً همان است.

```python
"""Tool loop for agents: routes every turn through apps.llm.router.generate.

Supports:
  * typed tool arguments via Pydantic (ToolSpec)
  * tool errors returned as text to the model (never crashing the loop)
  * system faults (unexpected exceptions) switch a tool off after FAULT_LIMIT in a row
  * ToolOutput.images attached ONLY for the next turn (and stripped on subsequent turns
    without mutating earlier prefix messages, preserving provider prompt caches)
  * RunEvent logging (llm, tool_call, tool_result)
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from apps.llm import router
from apps.workflows.assets import image_data_url
from apps.workflows.events import emit
from apps.workflows.workspace import Workspace, WorkspaceError

WHY_DESC = "One short Persian sentence for the user: what you are doing now and why."
WHY_RULE = (
    "\n\nEvery tool call must include `why`: one short Persian sentence (under 15 words) "
    "telling the user what you are doing and why."
)
FAULT_LIMIT = 2  # system faults in a row before a tool is switched off for the rest of the task
IMAGE_TURN_RULE = (
    "Attached images (this turn only). They disappear after your next reply and you will NOT see "
    "them again, so BEFORE any tool call write in plain text what you see: one short line per image "
    "(its name, then the elements, positions and problems that matter, or 'nothing wrong'). "
    "That text is your memory. Then continue the task."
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


def _strip_old_images(messages: list[dict]) -> list[dict]:
    """Replace image parts in earlier turns with a fixed text marker, leaving the prefix stable."""
    out = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list) and any(
            isinstance(p, dict) and p.get("type") == "image_url" for p in c
        ):
            new_parts = [
                {"type": "text", "text": "[تصویر حذف شد]"}
                if isinstance(p, dict) and p.get("type") == "image_url"
                else p
                for p in c
            ]
            out.append({**m, "content": new_parts})
        else:
            out.append(m)
    return out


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
    """Unexpected exception of a tool: same first line as before, plus a hint that it is not the model's fault."""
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


def run_agent(
    *,
    ctx: Ctx,
    profile: str,
    system: str,
    task: str,
    tools: list[ToolSpec],
    history: list[dict] | None = None,
    max_steps: int = 12,
    generate=None,
    effort: str = "",
    finalize: str = "",
) -> AgentResult:
    generate = generate or ctx.extra.get("generate") or router.generate
    tool_map = {t.name: t for t in tools}
    tool_schemas = [t.schema() for t in tools] or None
    messages: list[dict] = [{"role": "system", "content": system + (WHY_RULE if tools else "")}]
    if history:
        messages.extend(history)
    messages.append({"role": "user", "content": task})

    totals = {"input": 0, "output": 0, "reasoning": 0, "cached": 0}
    pending_images: list[Path] = []
    faults: dict[str, int] = {}  # tool name -> system faults in a row
    last_text = ""

    for step in range(1, max_steps + 1):
        call_messages = list(messages)
        if pending_images:
            # Strip any older images from the prefix and attach current turn images as the LAST message.
            call_messages = _strip_old_images(call_messages)
            parts: list[dict] = [{"type": "text", "text": IMAGE_TURN_RULE}]
            for p in dict.fromkeys(pending_images):
                parts.append({"type": "text", "text": f"image: {p.stem}"})
                parts.append({"type": "image_url", "image_url": {"url": image_data_url(p)}})
            call_messages.append({"role": "user", "content": parts})
            pending_images = []

        res = generate(
            profile,
            call_messages,
            tools=tool_schemas,
            run_id=ctx.run_id,
            agent=ctx.agent,
            effort=effort,
        )
        # Keep the non-image prefix messages append-only; if we injected a transient image turn,
        # record a fixed placeholder once so subsequent turns keep an identical prefix.
        if len(call_messages) > len(messages):
            messages.append({"role": "user", "content": "[تصویر حذف شد]"})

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

        assistant_msg = res.assistant_message or {"role": "assistant", "content": res.text or None}
        messages.append(assistant_msg)

        if not res.tool_calls:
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
                    if result.images:
                        pending_images.extend(result.images)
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
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": out_text,
                }
            )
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

## ۳. چند اسلاید یک‌جا، یادداشت خودکار و `finalize`: `apps/workflows/orchestrator_chat.py`

فقط پنج بلوک عوض می‌شود. بقیه‌ی فایل (کارت‌ها، `delegate_edit`، ابزارهای اسکیل، `run_turn` به‌جز دو خط) دست‌نخورده می‌ماند.

### الف) importها

بلوک importهای بالای فایل از `import json` تا خط `from apps.workflows.tools_media import ...` به این شکل شود (importهای میانی `apps.workflows` که هست همان می‌ماند؛ فقط این سه تغییر):

```python
import json
import re
from pathlib import Path
from typing import Annotated

from django.conf import settings
from pydantic import BaseModel, Field, model_validator
```

و خط ایمپورت ابزار رسانه:

```python
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL, ask_vision
```

### ب) آرگومان‌ها

درست بعد از خط `IMG_REF = ...` این را اضافه کن:

```python
SceneId = Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,24}$", description="scene id such as s2")]
```

کلاس `LookArgs(SceneArgs)` را **حذف** و جایش این سه کلاس را بگذار (`SceneArgs`، `EditArgs`، `FindArgs`، `NoArgs` بمانند):

```python
class _SeveralScenes(BaseModel):
    """Also accepts the old single-scene shape: models and old histories still send {"scene": "s2"}."""

    @model_validator(mode="before")
    @classmethod
    def _old_shape(cls, data):
        if isinstance(data, dict) and "scenes" not in data and "scene" in data:
            data = {**{k: v for k, v in data.items() if k != "scene"}, "scenes": [data["scene"]]}
        return data


class ViewSlideArgs(_SeveralScenes):
    scenes: list[SceneId] = Field(
        min_length=1, max_length=4, description="Slides to see together, at most 4"
    )


class LookSlideArgs(_SeveralScenes):
    scenes: list[SceneId] = Field(
        min_length=1, max_length=8, description="Slides to ask about, at most 8"
    )
    question: str = Field(description="ONE concrete question, asked about every listed slide")
```

### ج) ابزارها

توابع `view_slide` و `look_slide` فعلی را **کامل** با این بلوک جایگزین کن (`read_slide` و `deck_sheet` دست نخورند):

```python
SLIDES_SYSTEM = (
    "You look at rendered slides. Every image is announced by a line 'image: <scene id>'. "
    "Answer the question for EACH slide separately: one short line per slide that starts with its "
    "scene id and a colon. Be concrete (place, color, size, text). If the thing asked about is not "
    "there, say 'absent' for that slide. Never guess and never judge taste."
)
DESCRIBE_SLIDES = (
    "Describe each slide with FACTS only, two short lines: every visible element with its place "
    "(top/middle/bottom, left/right/center) and color, any line, divider, dot row, icon or logo, "
    "and the headline text if readable. No opinions and no advice."
)


def _renders(ctx: Ctx, scenes: list[str]) -> tuple[list[tuple[str, Path]], list[str]]:
    """([(scene, png)] for slides that have a render, [scene ids that have none])."""
    have: list[tuple[str, Path]] = []
    missing: list[str] = []
    for sid in scenes:
        png = ctx.workspace.root / _paths(sid)[1]
        if png.exists():
            have.append((sid, png))
        else:
            missing.append(sid)
    return have, missing


def _checked(ctx: Ctx, scenes: list[str]) -> list[str]:
    run = Run.objects.get(pk=ctx.run_id)
    unique = list(dict.fromkeys(scenes))
    for sid in unique:
        _require(run, sid)
    return unique


def view_slide(ctx: Ctx, a: ViewSlideArgs) -> ToolOutput:
    """Pictures for ONE turn (up to 4 slides together) plus a SAVED text description of each."""
    have, missing = _renders(ctx, _checked(ctx, a.scenes))
    if not have:
        return ToolOutput(f"ERROR: no render yet for {', '.join(missing)}")
    lines = [
        f"picture of {', '.join(s for s, _ in have)} (shown for this turn only)",
        "The pictures are attached to your NEXT message and then gone: in that message write what "
        "you see, one line per slide, before any tool call.",
    ]
    if missing:
        lines.append(f"no render yet: {', '.join(missing)}")
    try:
        notes = ask_vision(
            ctx, have, DESCRIBE_SLIDES, system=SLIDES_SYSTEM, suffix="notes", labels=True
        )
    except Exception:  # noqa: BLE001  (the description is a bonus: it must never break a view)
        notes = ""
    if notes:
        lines.append("VISION NOTES (saved text, they stay in the conversation):\n" + notes)
    return ToolOutput("\n".join(lines), [png for _, png in have])


def look_slide(ctx: Ctx, a: LookSlideArgs) -> ToolOutput:
    """ONE vision call about many slides; the answer is saved text, one line per slide."""
    scenes = _checked(ctx, a.scenes)
    have, missing = _renders(ctx, scenes)
    if not have:
        return ToolOutput(f"ERROR: no render yet for {', '.join(missing)}")
    answer = ask_vision(ctx, have, a.question, system=SLIDES_SYSTEM, suffix="look", labels=True)
    if not answer:
        return ToolOutput(
            "ERROR: the vision model returned an empty answer; ask it again more simply"
        )
    tail = f"\n(no render yet: {', '.join(missing)})" if missing else ""
    return ToolOutput(answer + tail)
```

### د) فهرست `CHAT_TOOLS`

دو `ToolSpec` با نام‌های `view_slide` و `look_slide` را با این دو جایگزین کن (ترتیب و بقیه‌ی ابزارها همان بماند):

```python
(
    ToolSpec(
        "view_slide",
        "SEE the renders of up to 4 slides together (pictures for ONE turn only; a saved text "
        "description of each is returned too).",
        ViewSlideArgs,
        view_slide,
    ),
)
(
    ToolSpec(
        "look_slide",
        "Ask a vision model ONE question about up to 8 slides at once; returns one saved text line "
        "per slide. The best way to FIND something among slides.",
        LookSlideArgs,
        look_slide,
    ),
)
```

### هـ) `finalize` در نوبت چت

قبل از تابع `run_turn` این ثابت را بگذار:

```python
FINALIZE_CHAT = (
    "Stop calling tools now. Reply to the user in their language, in two to four short sentences: "
    "what you checked, what you found, what you changed, and what is still open or what you need "
    "from them. No technical terms."
)
```

و در `run_turn` داخل فراخوانی `run_agent(...)` بعد از `generate=generate,` این خط اضافه شود:

```python
finalize = (FINALIZE_CHAT,)
```

## ۴. پرامپت: `apps/workflows/prompts.py` (فقط `ORCHESTRATOR_CHAT`)

در ثابت `ORCHESTRATOR_CHAT` بلافاصله **بعد از** خطی که با `2 rounds); (4) tell the user what changed in one or two sentences.` تمام می‌شود و **قبل از** خطی که با `For a new photo use find_image` شروع می‌شود، این بلوک را اضافه کن. هیچ بخش دیگری از ثابت عوض نمی‌شود و واژه‌ی `read_slide` نباید در آن بیاید (تست فاز ۲۵).

```text
Pictures are NOT memory. A picture from view_slide or view_image is attached to your NEXT message only and is gone after it.
So when pictures arrive, your reply starts with plain text, one line per slide: what you see and what is wrong (or 'nothing wrong'), before any tool call. That text is your memory; never view a slide again just to remember it.
To FIND something among several slides (a line, an icon, a color, a misaligned block) use ONE look_slide call with all the scenes and one concrete question: you get a saved text answer per slide. Use view_slide (up to 4 slides together) only when you must judge by eye or compare slides.
When the user names problems on several slides: (1) list_slides; (2) one look_slide or view_slide over all the slides they mention; (3) write a numbered findings list in text (slide, what is wrong, target value); (4) one delegate_edit per finding, then check each fix once with look_slide. Never inspect the same slide twice for the same question.
If after 3 inspection calls you still cannot find what the user described, STOP and ask them one short, specific question (which slide, which part, what it looks like) instead of searching on.
If a tool answers with 'system fault' or 'switched off', do not retry it: use another tool, or tell the user plainly what you could not check.
```

## ۵. برچسب‌های فارسی: `apps/panel/labels.py`

مقدار `SUFFIX_FA` را عوض کن:

```python
SUFFIX_FA = {
    "plan": "برنامه‌ریزی",
    "review": "بازبینی",
    "look": "پرسش بصری",
    "notes": "یادداشت بصری",
}
```

و در `TOOL_FA` این دو ردیف عوض شوند:

```python
    "view_slide": "دیدن اسلایدها",
    "look_slide": "پرسش از مدل بینایی درباره‌ی اسلایدها",
```

## ۶. چه چیزی عمداً عوض نمی‌شود

- `delegate_edit` همان می‌ماند. باگ آن (`"generate": None`) با اصلاح `tools_media.generate_for` خودبه‌خود رفع می‌شود و `look` ویرایشگر هم کار می‌کند.
- `REVIEW_TOOLS` و پرامپت `REVIEW` عوض نمی‌شوند. نود `review` از `view_slide` جدید و قاعده‌ی نوبت تصویر بهره می‌برد، بدون هیچ تغییری.
- `max_steps=16` چت همان می‌ماند؛ ابزار جمعی و `finalize` مشکل را حل می‌کنند.

## ۷. تست‌ها (فقط این سه فایل)

### `tests/test_vision_tools.py`

```python
import pytest
from PIL import Image
from pydantic import ValidationError

from apps.llm.types import ChatResult, Usage
from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Run
from apps.workflows.tools_media import LookArgs, look
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


def make_png(path, color="#223344"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (135, 169), color).save(path)
    return path


class Vision:
    """Fake generate: records every call and answers with a fixed text."""

    def __init__(self, text="s1: gold line on the right. s2: absent"):
        self.text, self.calls = text, []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.calls.append({"profile": profile, "messages": messages, "agent": agent})
        return ChatResult(text=self.text, usage=Usage(1, 1))


@pytest.fixture
def deck(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        output={
            "scenario": {
                "scenes": [
                    {"id": "s1", "role": "hook", "title": "الف", "text": "متن"},
                    {"id": "s2", "role": "body", "title": "ب", "text": "متن"},
                    {"id": "s3", "role": "cta", "title": "ج", "text": "متن"},
                ]
            }
        },
    )
    root = runner.workspace_root(run.id)
    make_png(root / "renders/main/s1.png")
    make_png(root / "renders/main/s2.png", "#445566")

    def ctx(**extra):
        return Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), extra)

    return ctx


def test_look_survives_a_generate_hook_that_is_present_but_none(deck, monkeypatch):
    fake = Vision("ok")
    monkeypatch.setattr("apps.llm.router.generate", fake)  # the real default must be used
    out = look(deck(generate=None), LookArgs(target="renders/main/s1.png", question="q?"))
    assert out.text == "ok"
    assert fake.calls[0]["profile"] == "vision"


def test_look_slide_also_survives_a_none_hook(deck, monkeypatch):
    fake = Vision("s1: fine")
    monkeypatch.setattr("apps.llm.router.generate", fake)
    out = oc.look_slide(deck(generate=None), oc.LookSlideArgs(scenes=["s1"], question="q"))
    assert out.text == "s1: fine"


def test_look_slide_asks_one_question_about_many_slides_in_a_single_call(deck):
    fake = Vision()
    out = oc.look_slide(
        deck(generate=fake),
        oc.LookSlideArgs(scenes=["s1", "s2", "s3"], question="is there a gold line?"),
    )
    assert len(fake.calls) == 1
    parts = fake.calls[0]["messages"][1]["content"]
    assert [p["text"] for p in parts if p["type"] == "text"] == [
        "is there a gold line?",
        "image: s1",
        "image: s2",
    ]
    assert [p["image_url"]["url"][:15] for p in parts if p["type"] == "image_url"] == [
        "data:image/jpeg"
    ] * 2
    assert "s1: gold line" in out.text and "no render yet: s3" in out.text
    assert fake.calls[0]["agent"] == "orchestrator:look"


def test_look_slide_unknown_scene_and_no_render(deck):
    fake = Vision()
    with pytest.raises(WorkspaceError):
        oc.look_slide(deck(generate=fake), oc.LookSlideArgs(scenes=["s9"], question="q"))
    out = oc.look_slide(deck(generate=fake), oc.LookSlideArgs(scenes=["s3"], question="q"))
    assert out.text.startswith("ERROR") and not fake.calls


def test_view_slide_attaches_pictures_and_also_saves_a_text_description(deck):
    fake = Vision("s1: heading top right; s2: one photo")
    ctx = deck(generate=fake)
    out = oc.view_slide(ctx, oc.ViewSlideArgs(scenes=["s1", "s2"]))
    base = ctx.workspace.root
    assert out.images == [base / "renders/main/s1.png", base / "renders/main/s2.png"]
    assert "picture of s1, s2 (shown for this turn only)" in out.text
    assert "write what you see" in out.text
    assert "VISION NOTES" in out.text and "heading top right" in out.text
    assert fake.calls[0]["agent"] == "orchestrator:notes"


def test_a_failing_vision_model_never_breaks_view_slide(deck):
    def boom(*a, **k):
        raise RuntimeError("vision down")

    out = oc.view_slide(deck(generate=boom), oc.ViewSlideArgs(scenes=["s1"]))
    assert len(out.images) == 1 and "VISION NOTES" not in out.text
    assert oc.view_slide(deck(generate=boom), oc.ViewSlideArgs(scenes=["s3"])).text.startswith(
        "ERROR"
    )


def test_args_accept_the_old_single_scene_shape_and_reject_junk():
    assert oc.LookSlideArgs.model_validate({"scene": "s2", "question": "q"}).scenes == ["s2"]
    assert oc.ViewSlideArgs.model_validate({"scene": "s2"}).scenes == ["s2"]
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=["../etc"])
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=["a", "b", "c", "d", "e"])
    with pytest.raises(ValidationError):
        oc.ViewSlideArgs(scenes=[])
    with pytest.raises(ValidationError):
        oc.LookSlideArgs(scenes=[f"s{i}" for i in range(9)], question="q")
```

### `tests/test_agent_loop_guards.py`

```python
import pytest
from PIL import Image
from pydantic import BaseModel

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Run, RunEvent
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


class NoArgs(BaseModel):
    pass


def call(n, name):
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=f"c{n}", name=name, arguments={})],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {"id": f"c{n}", "type": "function", "function": {"name": name, "arguments": "{}"}}
            ],
        },
    )


def done(text="done"):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    def __init__(self, *results):
        self.results, self.seen = list(results), []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.seen.append(list(messages))
        return self.results.pop(0)


@pytest.fixture
def ctx(tmp_path):
    run = Run.objects.create(workflow="slides")
    return Ctx(run.id, "t", Workspace(tmp_path, SCOPES["orchestrator"]), {})


def go(ctx, script, *tools):
    return run_agent(
        ctx=ctx,
        profile="x",
        system="s",
        task="go",
        tools=list(tools),
        max_steps=10,
        generate=script,
    )


def results(ctx):
    return list(RunEvent.objects.filter(run_id=ctx.run_id, type="tool_result").order_by("id"))


def test_a_tool_with_a_system_fault_is_switched_off_after_two_in_a_row(ctx):
    ran = []

    def boom(c, a):
        ran.append(1)
        raise TypeError("'NoneType' object is not callable")

    script = Script(*[call(i, "boom") for i in range(4)], done())
    res = go(ctx, script, ToolSpec("boom", "d", NoArgs, boom))
    assert res.stopped == "final"
    assert len(ran) == 2  # the third and fourth call never ran
    rows = results(ctx)
    assert len(rows) == 4 and all(not r.payload["ok"] for r in rows)
    assert "TypeError" in rows[0].payload["text"] and "system fault" in rows[0].payload["text"]
    assert "switched off" in rows[2].payload["text"]
    assert "switched off" in rows[3].payload["text"]


def test_expected_tool_errors_never_switch_a_tool_off(ctx):
    ran = []

    def bad_path(c, a):
        ran.append(1)
        raise WorkspaceError("not found")

    go(
        ctx,
        Script(*[call(i, "bad") for i in range(4)], done()),
        ToolSpec("bad", "d", NoArgs, bad_path),
    )
    assert len(ran) == 4


def test_a_success_clears_the_fault_streak(ctx):
    outcomes = iter(["boom", "ok", "boom", "boom"])
    ran = []

    def flaky(c, a):
        ran.append(1)
        if next(outcomes) == "boom":
            raise RuntimeError("x")
        return ToolOutput("fine")

    go(
        ctx,
        Script(*[call(i, "flaky") for i in range(4)], done()),
        ToolSpec("flaky", "d", NoArgs, flaky),
    )
    assert len(ran) == 4  # without the reset the fourth call would be refused
    assert not any("switched off" in r.payload["text"] for r in results(ctx))


def test_image_turn_demands_notes_and_the_picture_is_gone_next_turn(ctx, tmp_path):
    img = tmp_path / "renders" / "s2.png"
    img.parent.mkdir(parents=True)
    Image.new("RGB", (40, 50), "#123456").save(img)

    def show(c, a):
        return ToolOutput("showing", [img])

    def plain(c, a):
        return ToolOutput("ok")

    script = Script(call(1, "show"), call(2, "plain"), done())
    go(ctx, script, ToolSpec("show", "d", NoArgs, show), ToolSpec("plain", "d", NoArgs, plain))

    image_turn = script.seen[1][-1]
    assert image_turn["role"] == "user" and isinstance(image_turn["content"], list)
    rule = image_turn["content"][0]["text"]
    assert rule.startswith("Attached images (this turn only)") and "BEFORE any tool call" in rule
    assert {"type": "text", "text": "image: s2"} in image_turn["content"]
    assert sum(p["type"] == "image_url" for p in image_turn["content"]) == 1

    after = script.seen[2]
    assert {"role": "user", "content": "[تصویر حذف شد]"} in after
    assert not any(
        isinstance(m.get("content"), list)
        and any(p.get("type") == "image_url" for p in m["content"])
        for m in after
    )
```

### `tests/test_chat_turn_guards.py`

```python
import pytest

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.panel import labels
from apps.workflows import orchestrator_chat as oc
from apps.workflows import prompts
from apps.workflows.models import Run, RunMessage

pytestmark = pytest.mark.django_db

SUMMARY = "دو اسلاید را دیدم؛ هنوز خط طلایی پیدا نشد؛ لطفاً بگو دقیقاً کدام قسمت است."


def test_a_chat_turn_that_runs_out_of_steps_still_answers_the_user(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        output={
            "scenario": {"scenes": [{"id": "s1", "role": "hook", "title": "الف", "text": "متن"}]}
        },
    )
    seen = []

    def fake(profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""):
        seen.append(tools is None)
        if tools is None:  # the finalize turn
            return ChatResult(
                text=SUMMARY,
                usage=Usage(1, 1),
                finish_reason="stop",
                assistant_message={"role": "assistant", "content": SUMMARY},
            )
        n = len(seen)
        return ChatResult(
            text="",
            tool_calls=[ToolCall(id=f"c{n}", name="list_slides", arguments={})],
            usage=Usage(1, 1),
            finish_reason="tool_calls",
            assistant_message={
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"c{n}",
                        "type": "function",
                        "function": {"name": "list_slides", "arguments": "{}"},
                    }
                ],
            },
        )

    reply = oc.run_turn(run.id, "خط طلایی را پیدا کن", renderer=lambda *a, **k: None, generate=fake)
    assert reply == SUMMARY
    assert len(seen) == 17 and seen.count(True) == 1  # 16 steps + one finalize turn
    assert RunMessage.objects.filter(run=run, role="assistant").last().content == SUMMARY
    run.refresh_from_db()
    assert run.busy is False


def test_prompt_teaches_the_memory_rules_without_reopening_code_access():
    p = prompts.ORCHESTRATOR_CHAT
    for needle in ("NOT memory", "look_slide", "STOP and ask", "system fault"):
        assert needle in p
    assert "read_slide" not in p


def test_slide_tools_take_several_scenes_and_read_slide_stays_hidden():
    tools = {t.name: t for t in oc.CHAT_TOOLS}
    for name in ("view_slide", "look_slide"):
        props = tools[name].schema()["function"]["parameters"]["properties"]
        assert props["scenes"]["type"] == "array" and "scene" not in props
    assert "read_slide" not in tools


def test_labels_for_the_new_vision_calls():
    assert labels.agent_label("orchestrator:notes") == "ارکستراتور · یادداشت بصری"
    assert labels.agent_label("orchestrator:look") == "ارکستراتور · پرسش بصری"
```

## ۸. ترتیب اجرا

1. بخش ۱ (`tools_media.py`) و بخش ۲ (`agent_loop.py`)، سپس `tests/test_vision_tools.py` و `tests/test_agent_loop_guards.py`.
2. بخش‌های ۳ و ۴ و ۵ (`orchestrator_chat.py`، `prompts.py`، `labels.py`)، سپس `tests/test_chat_turn_guards.py`.
3. تست‌های قدیمی (بخش ۹)، سپس اسناد (بخش ۱۰).
4. اجرای کامل و commit:

```bash
uv run pytest tests/test_vision_tools.py tests/test_agent_loop_guards.py tests/test_chat_turn_guards.py -q
uv run pytest tests/test_orchestrator_chat.py tests/test_web_tools.py tests/test_qa_loop.py tests/test_orchestrator_boundary.py tests/test_tool_why.py -q
make lint && make test && uv run python manage.py doctor
git add -A && git commit -m 'phase-26: look hook fix, many-slide vision, saved visual notes, fault breaker'
```

## ۹. تست‌های قدیمی که احتمالاً باید بازنویسی شوند (نه حذف)

- هر تستی که `view_slide(ctx, SceneArgs(scene=...))` یا `look_slide(ctx, LookArgs(scene=..., question=...))` را مستقیم صدا می‌زند ← `ViewSlideArgs(scenes=[...])` و `LookSlideArgs(scenes=[...], question=...)`. فراخوانی از طریق مدل با شکل قدیمی `{"scene": ...}` بدون تغییر کار می‌کند.
- FakeLLM در `test_orchestrator_chat.py` و `test_qa_loop.py`: `view_slide` حالا یک تماس `vision` با agent به شکل `orchestrator:notes` (یا `orchestrator:review:notes`) می‌زند. FakeLLM باید برای پروفایل `vision` با پیام chat ساده یک متن ساده بدهد، یا استثنا بدهد (که بی‌صدا بلعیده می‌شود). شمارش تماس‌ها و «تصویر فقط در یک تماس» را فقط با agentهای مربوط به همان تست مقایسه کن.
- `test_web_tools.py::test_look_and_view`: ساختار پیام تک‌تصویری `look` عمداً بدون برچسب `image:` مانده است و اندازه‌ی تصویر ۱۲۸۰ شده؛ اگر به ۱۰۲۴ حساس بود همان را بازنویسی کن.
- هر تستی که متن «Attached images (this turn only):» را با دونقطه‌ی انتهایی مقایسه می‌کند ← فقط با `startswith("Attached images (this turn only)")`.

## ۱۰. به‌روزرسانی اسناد

**`CLAUDE.md`** — قاعده‌های تازه بعد از ۲۷:

- **۲۸. دیدن و حافظه:** پیکسل فقط یک نوبت می‌ماند؛ حافظه‌ی Orchestrator متن است. `view_slide` (تا ۴ اسلاید) همیشه یک توضیح متنی vision هم برمی‌گرداند، `look_slide` (تا ۸ اسلاید) چند اسلاید را در یک تماس می‌پرسد، و هر نوبتی که تصویر دارد با `agent_loop.IMAGE_TURN_RULE` شروع می‌شود. هر تماس vision از `tools_media.ask_vision` می‌گذرد. ابزار یادداشت یا حافظه‌ی دیگری برای Orchestrator ساخته نمی‌شود.
- **۲۹. خرابی سیستمی ابزار:** هر استثنای غیرمنتظره‌ی ابزار (جز `ValidationError` و `WorkspaceError`) «system fault» است؛ بعد از `FAULT_LIMIT` بار پیاپی همان ابزار تا پایان همان `run_agent` خاموش می‌شود. hookهای اختیاری `ctx.extra` فقط با `ctx.extra.get(k) or default` خوانده می‌شوند. هر نوبت چت Orchestrator `finalize` دارد.

و در «دام‌های شناخته‌شده»: *`dict.get(key, default)` وقتی کلید با مقدار `None` موجود است `None` برمی‌گرداند (باگ فاز ۲۶: `look` در چت پروژه). برای `ctx.extra["generate"]` همیشه `or`.*

**`STATUS.md`:** ردیف فاز ۲۶ را اضافه کن («بریف اصلاحی: خطای `look`، حافظه‌ی دیدن و چرخه‌ی بی‌پایان Orchestrator»، وضعیت ⚠ تمام ولی مورد باز دارد، با یادداشت: `tools_media.ask_vision` و `generate_for`، `view_slide`/`look_slide` چنداسلایدی با شکل قدیمی سازگار، یادداشت خودکار vision، `FAULT_LIMIT` و `IMAGE_TURN_RULE` در `agent_loop`، `finalize` در `run_turn`، قانون‌های ۲۸ و ۲۹، سه فایل تست). «فاز جاری» و «سشن بعدی از اینجا شروع کند» را به‌روز کن و این موارد را به «روی ماشین خودت» اضافه کن:

- **روی ماشین خودت (فاز ۲۶):**
  - (۱) یک دک با ≥۵ اسلاید بساز و بنویس «روی اسلاید الف و ب و ج خط طلایی هست». در روند کار باید یک `look_slide` با فهرست `scenes` و جواب متنی یک‌خطی برای هر اسلاید ببینی، بدون هیچ `TypeError`. بعد یک `delegate_edit` برای هر یافته و جمع‌بندی فارسی.
  - (۲) با `view_slide` دو اسلاید را بخواه؛ در «جزئیات» نتیجه‌ی ابزار بخش `VISION NOTES` باشد و متن assistant در نوبت بعد با یک خط برای هر اسلاید شروع شود (در جزئیات تماس نگاه کن).
  - (۳) کلیدهای پروفایل `vision` را موقتاً غیرفعال کن؛ `look_slide` دوبار شکست بخورد و بار سوم «switched off» بگیرد؛ نوبت باید در چند قدم با پیام روشن به کاربر تمام شود، نه ۱۶ قدم.
  - (۴) چیزی را بخواه که وجود ندارد («ستاره‌ی بنفش در اسلاید ۲»)؛ بعد از حداکثر ۳ تماس بازرسی باید یک پرسش کوتاه از تو بپرسد.
  - (۵) در `/panel/usage/` ایجنت‌های «ارکستراتور · پرسش بصری» و «ارکستراتور · یادداشت بصری» دیده شوند و هزینه‌شان در برابر تماس‌های اصلی ناچیز باشد.

**`docs/README.md`:** ردیف فاز ۲۶ بعد از ۲۵:

| ۲۶ | بریف اصلاحی: خطای `look`، حافظه‌ی دیدن و چرخه‌ی Orchestrator | رفع `generate=None` در `tools_media`، `view_slide`/`look_slide` چنداسلایدی با یادداشت متنی vision، قطع‌کننده‌ی خرابی سیستم و `finalize` در چت | [phase-26](phases/phase-26-vision-loop.md) |

**`docs/architecture-agents.md` §۸:** این بند را اضافه کن: «پیکسل فقط یک نوبت به Orchestrator می‌رسد؛ حافظه‌ی او متن است: `view_slide` همراه تصویر یک توضیح متنی vision هم می‌دهد، `look_slide` چند اسلاید را در یک تماس می‌پرسد و نوبت تصویر با قاعده‌ی «اول بنویس بعد عمل کن» شروع می‌شود. ابزاری که دوبار پشت‌سرهم خرابی سیستمی بدهد تا پایان همان نوبت خاموش می‌شود و هر نوبت چت در پایان یک جمع‌بندی برای کاربر می‌نویسد.»

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ هیچ migration تازه‌ای ساخته نشده.
- [ ] سه فایل تست تازه سبز و تست‌های قدیمی بازنویسی‌شده سبز؛ تست‌های فاز ۲۵ (`test_orchestrator_boundary.py`) بدون تغییر منطق سبز می‌مانند.
- [ ] بخش «روی ماشین خودت (فاز ۲۶)» بالا، هر پنج مورد، انجام و نتیجه در `STATUS.md` نوشته شده.
- [ ] `CLAUDE.md` قاعده‌های ۲۸ و ۲۹ و دام تازه را دارد؛ `docs/README.md` و `docs/architecture-agents.md` به‌روزند.

## دام‌ها

- `generate=None` در `Ctx.extra` عمداً دست‌نخورده می‌ماند و فقط `generate_for` آن را درست می‌خواند. اگر روزی hook دیگری در `ctx.extra` اضافه کردی، همین الگو (`or`) را به کار ببر.
- برچسب `image: <نام>` از `Path.stem` می‌آید. دو تصویر هم‌نام از پوشه‌های مختلف در یک نوبت، گیج‌کننده‌اند؛ برای اسلایدها (شناسه‌ی صحنه) و دارایی‌ها (`img_xxxx`) مشکلی پیش نمی‌آید.
- یادداشت خودکار `view_slide` یک تماس vision اضافه است (چند ثانیه). اگر آن را حذف کنی، فقط قاعده‌ی نوبت تصویر می‌ماند و فراموشی برمی‌گردد؛ حذفش نکن.
- `FAULT_LIMIT` برای هر `run_agent` جدا شمرده می‌شود. نوبت بعدی چت دوباره از صفر شروع می‌کند، که عمدی است (مشکل ممکن است موقتی بوده باشد).
- متن نتیجه‌ی ابزار برای خطای سیستمی همچنان با `ERROR: <Type>: <message>` شروع می‌شود تا تست‌ها و پنل مثل قبل کار کنند.

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا مدل Orchestrator واقعی (Sonnet یا DeepSeek) در نوبت تصویر واقعاً متن یک‌خطی برای هر اسلاید می‌نویسد؟ در جزئیات تماس بعد از `view_slide` نگاه کن. اگر نه، یادداشت خودکار vision پشتوانه است؛ دروازه نساز.
2. آیا Gemini برای `look_slide` با ۸ تصویر در یک تماس مشکلی دارد (حجم، زمان، رد درخواست)؟ اگر داشت فقط `max_length` در `LookSlideArgs` را کم کن.
3. آیا `parameters_json_schema` در Gemini الگوی `pattern` داخل `items` آرایه را می‌پذیرد؟ اگر `bad_request` داد، `pattern` را از `SceneId` بردار و اعتبارسنجی را فقط به `field_validator` بسپار.
4. آیا وضوح ۱۲۸۰ برای دیدن خط نازک طلایی کافی است؟ اگر مدل vision آن را نمی‌بیند، `LOOK_SIDE` را بالا ببر؛ منطق را عوض نکن.