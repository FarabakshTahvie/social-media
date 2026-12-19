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
            describe_images,  # lazy: tools_media imports this module
        )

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
    if (
        thread
        and prior
        and prior[-1].get("role") == "user"
        and isinstance(prior[-1].get("content"), str)
    ):
        # the previous call died before the model answered: one user message, not two in a row
        task = prior.pop()["content"] + "\n\n" + task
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
