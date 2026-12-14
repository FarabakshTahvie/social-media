"""The article writer: ONE persistent agent for the project's articles (Markdown under article/).

It has its own researcher (thread writer-search) and image agent (thread writer-image). The Orchestrator wakes it
with ask_writer and names the user's attachments by code; the writer can read EVERY attachment of the project.
"""

from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import articles, image_agent, prompts, runner, skill_runtime, tools_inputs
from apps.workflows.agent_loop import IMAGES_ORCHESTRATOR, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.guards import guarded
from apps.workflows.models import Asset, Upload
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "writer"
AGENT = THREAD = "writer"
SEARCH = "writer-search"
IMAGES = "writer-image"
MAX_STEPS = 40
MAX_TOKENS = 16000
MAX_RESEARCH = 6  # researcher calls per ask_writer request
NO_REPORT = "(the writer gave no report; the article is below)"
FINALIZE = (
    "Stop calling tools. Reply to the Orchestrator now, at most 8 short lines: the article file(s) you wrote "
    "or changed, what each part covers, the asset ids you used, what you could not find or do, and any "
    "assumption. Do not paste the article: the system appends its code."
)


def attachment_index(run_id) -> list[dict]:
    """Every attachment of the project by code: user pictures and videos (asset ids), documents and audio (upload ids)."""
    rows = []
    for a in Asset.objects.filter(run_id=run_id, found_by="user").order_by("id"):
        if a.mime.startswith("video/"):
            kind, info = "video", f"{a.mime}, {a.size_bytes // 1024} KB, file ../{a.path}"
        elif a.mime == "image/svg+xml":
            kind, info = "logo", f"file ../{a.path}"
        else:
            kind, info = "image", f"{a.width}x{a.height}, file ../{a.path}"
        rows.append({"id": a.asset_id, "kind": kind, "name": a.caption or a.path, "info": info})
    kinds = run_inputs(run_id)
    ups = {str(u.pk): u for u in Upload.objects.filter(pk__in=[k for k in kinds if k != "message"])}
    for uid, kind in kinds.items():
        name = (
            "the user's long message"
            if uid == "message"
            else (ups[uid].original_name if uid in ups else uid)
        )
        use = (
            "audio: transcribe_audio first, then read_document"
            if kind == "audio"
            else "read_document"
        )
        rows.append({"id": uid, "kind": kind, "name": name, "info": use})
    return rows


def build_task(run_id, request: str, named, slides) -> str:
    root = runner.workspace_root(run_id)
    rows = attachment_index(run_id)
    by_id = {r["id"]: r for r in rows}

    def line(r: dict) -> str:
        return f'- {r["id"]} [{r["kind"]}] "{r["name"]}" ({r["info"]})'

    named = list(dict.fromkeys(named))
    chosen = [by_id[i] for i in named if i in by_id]
    lines = [
        "REQUEST FROM THE ORCHESTRATOR (the user's words):",
        request.strip(),
        "",
        "ATTACHMENTS THE ORCHESTRATOR NAMED:",
    ]
    lines += [line(r) for r in chosen] or ["(none named)"]
    if missing := [i for i in named if i not in by_id]:
        lines.append(
            f"(not attachments of this project: {', '.join(missing)}; list_assets shows every picture)"
        )
    if rest := [r for r in rows if r not in chosen]:
        lines += [
            "ALL THE OTHER ATTACHMENTS OF THE PROJECT (use them if they help):",
            *[line(r) for r in rest],
        ]
    if slides:
        lines += ["", "SLIDES SENT TO YOU:"]
        for s in slides:
            pic = f"picture ../{s['png']}" if s["png"] else "not rendered yet"
            lines.append(f"- {s['scene']}: {pic}; title {s['title']!r}; text {s['text'][:300]!r}")
    adir = root / articles.DIR
    mine = (
        [articles.meta(root, p.relative_to(root).as_posix()) for p in sorted(adir.glob("*.md"))]
        if adir.exists()
        else []
    )
    lines += [
        "",
        "ARTICLE FILES NOW: "
        + (", ".join(f"{m['path']} ({m['words']} words)" for m in mine) or "none yet"),
    ]
    return "\n".join(lines)


def with_article_lint(spec: ToolSpec) -> ToolSpec:
    """fs_write / fs_edit on article/*.md: Markdown only, and the lint answers in the same tool result."""

    def fn(ctx, a):
        rel = Path(a.path.strip().lstrip("/")).as_posix()
        in_article = rel.startswith(articles.DIR + "/")
        if in_article and not rel.endswith(".md"):
            return ToolOutput("ERROR: files under article/ must be Markdown (.md)")
        out = spec.fn(ctx, a)
        if in_article and not out.text.startswith("ERROR"):
            known = set(Asset.objects.filter(run_id=ctx.run_id).values_list("path", flat=True))
            text = (ctx.workspace.root / rel).read_text(encoding="utf-8")
            if issues := articles.lint_article(text, known, ctx.workspace.root):
                out.text += "\nLINT (fix now):\n- " + "\n- ".join(issues)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class ResearchArgs(BaseModel):
    goal: str = Field(
        description="What to find out on the web, specific. The researcher returns notes with source URLs "
        "and remembers your earlier questions."
    )


class ImagesArgs(BaseModel):
    request: str = Field(
        description="Which pictures the article needs (cover and figures): subjects, mood, orientation. "
        "One request may ask for several."
    )


def ask_researcher(ctx: Ctx, a: ResearchArgs) -> ToolOutput:
    used = ctx.extra.get("research_calls") or 0
    if used >= MAX_RESEARCH:
        return ToolOutput(
            f"ERROR: research limit ({MAX_RESEARCH}) reached for this task; write with what you have"
        )
    ctx.extra["research_calls"] = used + 1
    notes = tools_inputs.run_research(
        ctx.run_id, a.goal, agent=SEARCH, thread=SEARCH, role="writer_search"
    )
    return ToolOutput(notes[:8000])


def ask_image_agent(ctx: Ctx, a: ImagesArgs) -> ToolOutput:
    report = image_agent.run_image_agent(
        ctx.run_id,
        a.request,
        generate=ctx.extra.get("generate"),
        agent=IMAGES,
        thread=IMAGES,
        system=prompts.IMAGE_AGENT + prompts.IMAGE_AGENT_ARTICLE,
        role="writer_image",
    )
    return ToolOutput(report[:4000])


def tools() -> list[ToolSpec]:
    return [
        *[with_article_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
        ToolSpec(
            "ask_researcher",
            "Ask your own web researcher a specific question. Use only when the inputs lack the facts.",
            ResearchArgs,
            ask_researcher,
        ),
        ToolSpec(
            "ask_image_agent",
            "Ask your own image agent for photos (cover and figures); it returns asset_ids with notes.",
            ImagesArgs,
            ask_image_agent,
        ),
        *[t for t in INPUT_TOOLS if t.name != "web_research"],
        LOOK_TOOL,
        VIEW_TOOL,
        LIST_ASSETS_TOOL,
    ]


def run_writer(run_id, request: str, *, attachments=(), slides=(), generate=None) -> str:
    """One task for the writer; its thread continues from the earlier tasks. Returns its report + the article code."""
    bundle = skill_runtime.for_run(run_id, "writer")
    root = runner.workspace_root(run_id)
    ctx = Ctx(
        run_id,
        AGENT,
        Workspace(root, SCOPES["writer"], settings.WORKSPACE_MAX_TEXT_BYTES),
        {"generate": generate, "skills": bundle.allowed, "inputs": run_inputs(run_id)},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.WRITER + bundle.system,
        task=build_task(run_id, request, attachments, slides),
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=FINALIZE,
        images=IMAGES_ORCHESTRATOR,
    )
    return (res.text.strip() or NO_REPORT) + articles.report_block(root)
