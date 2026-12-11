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
