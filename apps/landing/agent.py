"""The landing page writer: ONE persistent agent per landing chat."""

from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, Field

from apps.landing import kit, service
from apps.landing.models import LandingVersion
from apps.llm import router
from apps.resume import service as resume_service
from apps.sync.client import FarabakhshClient, SyncError
from apps.workflows import image_agent, prompts, runner, skill_runtime
from apps.workflows.agent_loop import (
    IMAGES_ORCHESTRATOR,
    AgentResult,
    Ctx,
    ToolOutput,
    ToolSpec,
    run_agent,
)
from apps.workflows.guards import guarded
from apps.workflows.models import Run
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "landing"
AGENT = THREAD = "landing"
IMAGES = "landing-image"
MAX_STEPS = 40
MAX_TOKENS = 16000
FINALIZE = (
    "Stop calling tools now. Reply to the user in their language, in two to four short sentences: what you "
    "changed and in which block, what you could not find, and that a draft waits for their preview and approval "
    "on the landing page. No technical terms."
)

GUIDE = """You are the Landing page writer of FaraBakhsh Tahvieh (فرابخش تهویه). Your audience is building owners, contractors and mechanical project managers who visit farabakhshtahvieh.com. The landing page is ONE Markdown file that the system converts to structured blocks and renders on the main website.

YOUR JOB
Improve or edit the landing page as the user asks, using their inputs and `site_overview` as the source of truth. Never invent a fact, number, project, client name, service, product or phone number. If a fact is missing, leave it out or end with ONE short Persian question.

HOW YOUR WORK IS KEPT SAFE
- The landing page lives in the database as immutable numbered versions. At the start of every turn, landing/landing.md is rewritten from the newest version (or the starter skeleton). Use landing_versions to inspect old versions and user feedback.
- Edit ONLY landing/landing.md. When your turn ends normally and lint passes, the system saves a new DRAFT. You cannot publish, reject, delete or restore: only the user previews on the site and publishes on the landing page. Never claim the page is live or published.
- Change only what was asked. After every write you receive LINT lines; fix all of them before finishing.

WORKFLOW
1. Call site_overview (if configured) to see real services, product categories, articles and contact facts from the live website.
2. Read user inputs with read_document / transcribe_audio / look / view_image.
3. fs_read landing/landing.md, then edit with fs_edit (or fs_write overwrite=true only for full rewrites).
4. Pictures: list_assets shows usable raster pictures from the shared library. For new photos call ask_image_agent. Use landscape photos (hero ~16:9) with subject centered.
5. Fix any LINT lines and reply briefly in Persian.

FRONT MATTER (SEO)
```yaml
---
title: "فرابخش تهویه | ..."        # required, <= 70 chars, include brand and main keyword
description: "..."                  # required, 70 to 160 chars, compelling search snippet
keywords: ["تهویه مطبوع", "..."]    # optional, up to 8 natural keywords
og_image: img_ab12cd34              # optional, raster asset id from library
---
```

BLOCKS (use `::: type` ... `:::`, no nesting, max 16 blocks total)
Recommended order: hero -> stats -> slot services -> features -> slot products -> steps -> gallery -> slot articles -> faq -> cta -> slot contact.
- `hero` (must be first, exactly one): optional `image=img_xxxxxxxx alt="..."`. Contains `#` main title (the ONLY h1 on the page, <= 80 chars), short subtitle (<= 200 chars), and CTA links.
- `section`: optional `image=img_xxxxxxxx alt="..." side=start|end`, `## heading`, and body paragraphs.
- `features`: `## heading` and 3-8 lines of `- icon | عنوان | متن` (icon optional).
- `stats`: 2-4 lines of `- مقدار | برچسب`.
- `steps`: `## heading` and 3-7 lines of `- عنوان | متن`.
- `gallery`: `## heading` and 3-8 lines of `![alt](img_xxxxxxxx "کپشن")` (alt >= 3 chars).
- `faq`: `## heading` and 3-10 pairs of `### سوال؟` followed by a concise answer.
- `cta`: `## heading`, optional text, and CTA links.
- `slot`: empty block filled live by FaraBakhsh code. Syntax: `::: slot <name> heading="عنوان"` followed immediately by `:::`. All four slot names are required EXACTLY ONCE: `services`, `products`, `articles`, `contact`.

ALLOWED CTA ACTIONS (only in `hero` and `cta`, max 3 per block; page must include at least one `resume` and one `phone`)
Syntax: `[متن دکمه](cta:<action>)`
- `resume`
- `phone`
- `login`
- `products`
- `services`
- `articles`

ALLOWED ICONS (for `features` only; exact names)
- `fan`
- `snowflake`
- `flame`
- `wind`
- `thermometer`
- `wrench`
- `building-2`
- `map-pin`
- `clock`
- `phone`
- `truck`
- `shield-check`
- `check-circle`
- `users`
- `package`

SEO & PERSIAN TEXT RULES
- Exactly one `#` heading inside `hero`. All images must have descriptive Persian `alt` (>= 3 chars).
- Write useful, real FAQs and natural keywords (no keyword stuffing).
- Use Persian letters ی and ک (never Arabic ي ك), ZWNJ (نیم‌فاصله) in می‌شود، پروژه‌ها، تأسیسات, Persian digits ۰-۹, quotes «», and formal concise Persian without hype.
- Never write raw HTML or unsafe link schemes. Only http, https, mailto, tel, relative `/...` or `cta:<action>` links.

FINAL REPLY
Two to four short Persian sentences: what you changed and in which block, anything missing, and that a draft awaits preview and approval on the landing page. No technical terms."""

IMAGE_AGENT_LANDING = """

YOU ARE WORKING FOR THE LANDING PAGE WRITER (wide web sections and hero banner). Choose crisp real photographs with landscape shape (hero roughly 16:9, subject near the center) matching HVAC, ductwork, engineering, buildings or technicians at work. No text overlays, watermarks, logos or collages. Report asset_id, concise caption, aspect ratio and subject position. Never invent asset ids."""


def versions_text(limit: int = 8) -> str:
    rows = []
    for v in LandingVersion.objects.all()[:limit]:
        line = f"v{v.number} [{v.status}] by {v.source}"
        if v.note:
            line += f": {v.note[:120]}"
        if v.feedback:
            line += f" | USER FEEDBACK: {v.feedback}"
        rows.append(line)
    return "\n".join(rows)


def with_landing_lint(spec: ToolSpec) -> ToolSpec:
    def fn(ctx, a):
        rel = Path(a.path.strip().lstrip("/")).as_posix()
        if rel != service.FILE:
            return ToolOutput(f"ERROR: the only file you may write is {service.FILE}")
        out = spec.fn(ctx, a)
        if out.text.startswith("ERROR"):
            return out
        text = service.normalize((ctx.workspace.root / rel).read_text(encoding="utf-8"))
        if issues := kit.lint(text, resume_service.known_for_run(ctx.run_id)):
            out.text += (
                "\nLINT (fix now; a draft with LINT problems is not saved):\n- "
                + "\n- ".join(issues)
            )
        else:
            out.text += "\nlint: ok"
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class VersionsArgs(BaseModel):
    number: int | None = Field(
        None, ge=1, description="Empty = list versions; number = read that version's Markdown"
    )
    start: int = Field(1, ge=1)


class ImagesArgs(BaseModel):
    request: str = Field(description="Which landscape photos the landing page needs.")


class NoArgs(BaseModel):
    pass


def landing_versions(ctx: Ctx, a: VersionsArgs) -> ToolOutput:
    if a.number is None:
        return ToolOutput(versions_text(30) or "no versions")
    v = LandingVersion.objects.filter(number=a.number).first()
    if v is None:
        return ToolOutput(f"ERROR: no version {a.number}")
    lines = v.body.splitlines()
    end = min(len(lines), a.start + 399)
    body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(a.start, end + 1))
    if end < len(lines):
        body += f"\n... ({len(lines) - end} more lines; call again with start={end + 1})"
    return ToolOutput(f"v{v.number} [{v.status}]\n{body or '(empty)'}")


def site_overview(ctx: Ctx, a: NoArgs) -> ToolOutput:
    import json

    if not (settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN):
        return ToolOutput("SITE SYNC NOT CONFIGURED: cannot fetch live overview from FaraBakhsh.")
    try:
        with FarabakhshClient.from_settings() as cli:
            data = cli.overview()
    except SyncError as exc:
        return ToolOutput(f"ERROR fetching site overview: {exc}")
    return ToolOutput(json.dumps(data, ensure_ascii=False, indent=1))


def ask_image_agent(ctx: Ctx, a: ImagesArgs) -> ToolOutput:
    report = image_agent.run_image_agent(
        ctx.run_id,
        a.request,
        generate=ctx.extra.get("generate"),
        agent=IMAGES,
        thread=IMAGES,
        system=prompts.IMAGE_AGENT + IMAGE_AGENT_LANDING,
        role="landing_image",
    )
    return ToolOutput(report[:4000])


def tools() -> list[ToolSpec]:
    return [
        *[with_landing_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
        ToolSpec(
            "landing_versions",
            "List landing page versions (status, feedback) or read an old version's Markdown.",
            VersionsArgs,
            landing_versions,
        ),
        ToolSpec(
            "site_overview",
            "Read live facts from FaraBakhsh: services, product categories, recent articles and contact info.",
            NoArgs,
            site_overview,
        ),
        ToolSpec(
            "ask_image_agent",
            "Ask your image agent for wide landscape photos; returns asset_ids and notes.",
            ImagesArgs,
            ask_image_agent,
        ),
        *[t for t in INPUT_TOOLS if t.name != "web_research"],
        LOOK_TOOL,
        VIEW_TOOL,
        LIST_ASSETS_TOOL,
    ]


def turn(run: Run, task: str, *, generate=None) -> AgentResult:
    base, written = service.prepare(run.pk)
    bundle = skill_runtime.for_run(run.pk, "landing")
    ctx = Ctx(
        run.pk,
        AGENT,
        Workspace(
            runner.workspace_root(run.pk), SCOPES["landing"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate, "skills": bundle.allowed, "inputs": run_inputs(run.pk)},
    )
    where = (
        f"version {base.number} ({base.status})"
        if base
        else "the STARTER skeleton (no version exists yet)"
    )
    header = (
        f"WORKING COPY: {service.FILE} = {where}, rewritten just now.\n"
        f"VERSIONS (newest first):\n{versions_text() or '(none)'}\n\n"
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=GUIDE + bundle.system,
        task=header + task,
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=FINALIZE,
        images=IMAGES_ORCHESTRATOR,
    )
    if line := service.finish(run.pk, base, written, res.text):
        res.text = f"{res.text.strip()}\n\n{line}".strip()
    return res
