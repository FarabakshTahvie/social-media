"""Tools of the planning Orchestrator: read documents, transcribe audio, delegate web research."""

from django.conf import settings
from pydantic import BaseModel, Field

from apps.workflows import prompts, runner, skill_runtime
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.models import Run, Upload
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_web import WEB_TOOLS
from apps.workflows.transcript import transcribe_audio
from apps.workflows.uploads import UUID_RE
from apps.workflows.workspace import SCOPES, Workspace

MAX_WEB_RESEARCH = 3


def inputs_dir(run_id):
    return runner.workspace_root(run_id) / "research" / "inputs"


def run_inputs(run_id) -> dict[str, str]:
    """id -> kind برای سند/صوت‌های پروژه (ورودی اولیه + پیوست‌های چت)؛ ctx.extra['inputs']."""
    run = Run.objects.get(pk=run_id)
    ids = [str(i["upload"]) for i in (run.input or {}).get("files", []) if i.get("upload")]
    for att in run.messages.values_list("attachments", flat=True):
        ids += [str(x) for x in (att or []) if UUID_RE.match(str(x))]
    out = {
        str(u.pk): u.kind
        for u in Upload.objects.filter(pk__in=ids)
        if u.kind in ("audio", "document")
    }
    if (inputs_dir(run_id) / "message.txt").exists():
        out["message"] = "document"
    return out


class ReadDocArgs(BaseModel):
    id: str = Field(description="id of an input listed in INPUTS (or 'message')")
    offset: int = Field(0, ge=0)
    limit: int = Field(12000, ge=500, le=20000)


def read_document(ctx: Ctx, a: ReadDocArgs) -> ToolOutput:
    if a.id not in ctx.extra.get("inputs", {}):
        return ToolOutput("ERROR: unknown input id")
    p = inputs_dir(ctx.run_id) / f"{a.id}.txt"
    if not p.exists():
        return ToolOutput(
            "ERROR: no text yet (audio needs transcribe_audio first, or extraction failed)"
        )
    text = p.read_text("utf-8")
    end = a.offset + a.limit
    rest = max(0, len(text) - end)
    return ToolOutput(
        f"[{a.offset}-{min(end, len(text))} of {len(text)} chars; {rest} remaining]\n"
        f"{text[a.offset : end]}"
    )


class TranscribeArgs(BaseModel):
    id: str
    language: str = "fa"


def transcribe_tool(ctx: Ctx, a: TranscribeArgs) -> ToolOutput:
    if ctx.extra.get("inputs", {}).get(a.id) != "audio":
        return ToolOutput("ERROR: not an audio input")
    up = Upload.objects.get(pk=a.id)
    doc = transcribe_audio(up.abspath(), run_id=ctx.run_id, language_hint=a.language)
    d = inputs_dir(ctx.run_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{a.id}.txt").write_text(doc.text, encoding="utf-8")
    head = doc.text[:6000]
    more = "\n(read the rest with read_document)" if len(doc.text) > 6000 else ""
    return ToolOutput(f"{len(doc.text)} chars transcribed.\n{head}{more}")


class ResearchArgs(BaseModel):
    goal: str = Field(
        description=(
            "What exactly to find out on the web. Specific; not the whole topic if documents cover it."
        )
    )


def run_research(
    run_id, goal: str, *, agent: str = "research", thread: str = "", role: str = "research"
) -> str:
    bundle = skill_runtime.for_run(run_id, role)
    ctx = Ctx(
        run_id,
        agent,
        Workspace(
            runner.workspace_root(run_id), SCOPES["research"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile="search_agent",
        system=prompts.RESEARCH + bundle.system,
        task=f"Goal: {goal}",
        tools=[*WEB_TOOLS, *FS_TOOLS[:2], *bundle.tools],
        thread=thread,
        max_steps=12,
    )
    return res.text


def research_tool(ctx: Ctx, a: ResearchArgs) -> ToolOutput:
    n = ctx.extra.setdefault("research_calls", 0)
    if n >= MAX_WEB_RESEARCH:
        return ToolOutput(
            f"ERROR: web_research limit ({MAX_WEB_RESEARCH}) reached; write the notes with what you have"
        )
    ctx.extra["research_calls"] = n + 1
    return ToolOutput(run_research(ctx.run_id, a.goal)[:8000])


INPUT_TOOLS = [
    ToolSpec(
        "read_document",
        "Read a chunk of an uploaded document / transcript / pasted message.",
        ReadDocArgs,
        read_document,
    ),
    ToolSpec(
        "transcribe_audio",
        "Transcribe an uploaded audio input to text (needed before reading it).",
        TranscribeArgs,
        transcribe_tool,
    ),
    ToolSpec(
        "web_research",
        "Search the web and read pages for ONE specific goal. Use only when the inputs lack the facts.",
        ResearchArgs,
        research_tool,
    ),
]
