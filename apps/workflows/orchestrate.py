"""Team mode: ONE Orchestrator with ONE persistent conversation.

Builders (one thread per slide) and the image agent (one thread per project) are persistent too.
The first turn is the graph node `orchestrate`; later messages arrive through orchestrator_chat.run_turn.
"""

import json
from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.social import publish as social_publish
from apps.workflows import (
    articles,
    builders,
    image_agent,
    prompts,
    qa,
    runner,
    skill_runtime,
    solo,
    threads,
    writer,
)
from apps.workflows import orchestrator_chat as oc
from apps.workflows.agent_loop import (
    IMAGES_ORCHESTRATOR,
    AgentResult,
    Ctx,
    ToolOutput,
    ToolSpec,
    run_agent,
)
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.events import emit, step
from apps.workflows.guards import RunCancelled, failure_text, guarded
from apps.workflows.models import Run, RunMessage
from apps.workflows.orchestrator_chat import NoArgs, SceneId
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL
from apps.workflows.tools_slides import write_design
from apps.workflows.workspace import SCOPES, Workspace

AGENT = "orchestrator"
THREAD = "orchestrator"
PROFILE = "orchestrator"
MAX_STEPS = 60
MAX_TOKENS = 16000
NO_REPLY = "کار این نوبت تمام شد ولی گزارشی نوشته نشد؛ بنویس «ادامه بده»."
RESUMED = (
    "RESUMED after an interruption (server restart or error). Your conversation so far is above. "
    "Call list_slides and list_assets, check the plan and what exists, and continue where you stopped. "
    "Do not redo finished work."
)
RESEARCH_TOOL = next(t for t in INPUT_TOOLS if t.name == "web_research")


# ------------------------------------------------------------------ approval is a state
def approval(run_id) -> dict:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return out.get("approval") or {"status": "none", "feedback": ""}


def set_approval(run_id, status: str, feedback: str = "") -> None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    Run.objects.filter(pk=run_id).update(
        output={**out, "approval": {"status": status, "feedback": feedback}}
    )


def apply_plan(run_id, plan: dict) -> None:
    """Save a plan the USER edited in the approval card: Run.output + canvas.json + slide-kit/design.*."""
    data = ScenarioPackage.model_validate(plan).model_dump()
    root = runner.workspace_root(run_id)
    root.mkdir(parents=True, exist_ok=True)
    (root / "canvas.json").write_text(json.dumps(data["canvas"]), encoding="utf-8")
    write_design(root, data["design"], data["canvas"])
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    Run.objects.filter(pk=run_id).update(output={**out, "scenario": data})


def plan_diff(old: dict, new: dict) -> list[str]:
    lines: list[str] = []
    olds = {s["id"]: s for s in old.get("scenes", [])}
    news = {s["id"]: s for s in new.get("scenes", [])}
    lines += [f"اسلاید {sid} حذف شد" for sid in olds if sid not in news]
    for sid, s in news.items():
        if sid not in olds:
            lines.append(f"اسلاید {sid} اضافه شد")
            continue
        o = olds[sid]
        if (o.get("title") or "") != (s.get("title") or ""):
            lines.append(f"عنوان {sid} عوض شد: «{s.get('title') or ''}»")
        if o.get("text") != s.get("text"):
            lines.append(f"متن {sid} عوض شد: «{(s.get('text') or '')[:200]}»")
    old_pal = (old.get("design") or {}).get("palette") or {}
    for k, v in ((new.get("design") or {}).get("palette") or {}).items():
        if old_pal.get(k) != v:
            lines.append(f"رنگ {k} از {old_pal.get(k)} به {v}")
    if old.get("canvas") != new.get("canvas"):
        c = new.get("canvas") or {}
        lines.append(f"بوم به {c.get('width')}x{c.get('height')} عوض شد")
    return lines


def approval_message(old: dict, new: dict) -> str:
    diff = plan_diff(old, new)
    if not diff:
        return "سناریو و طرح را بدون تغییر تایید کردم. ادامه بده."
    return (
        "سناریو و طرح را تایید کردم؛ این تغییرها را خودم در کارت دادم "
        "(در طرح ذخیره شده‌اند؛ برای همین‌ها دوباره set_plan نزن):\n- "
        + "\n- ".join(diff)
        + "\nادامه بده."
    )


def rejection_message(feedback: str) -> str:
    return (
        f"سناریو را رد کردم. فقط این را عوض کن: {feedback}\n"
        "هرچه نگفتم (شناسه‌ها، متن‌ها، پالت، فونت، چیدمان، بوم) عیناً از طرح قبلی بماند. "
        "بعد دوباره request_approval بزن."
    )


def _approved(ctx: Ctx) -> str | None:
    st = approval(ctx.run_id)["status"]
    if st == "approved":
        return None
    return {
        "none": "ERROR: the plan is not approved yet. Call set_plan, then request_approval, and stop: "
        "nothing is searched or built before the user approves.",
        "pending": "ERROR: the approval card is waiting for the user. End your turn; nothing is searched "
        "or built before they answer.",
        "rejected": "ERROR: the user rejected the plan. Change it as they asked (set_plan), then call "
        "request_approval again.",
    }[st]


def _gated(spec: ToolSpec) -> ToolSpec:
    def fn(ctx, a):
        err = _approved(ctx)
        return ToolOutput(err) if err else spec.fn(ctx, a)

    return ToolSpec(spec.name, spec.description, spec.args, fn)


# ------------------------------------------------------------------ tools
class ApprovalArgs(BaseModel):
    message: str = Field(
        description="One or two Persian sentences for the user: what the plan is and what to check in the card"
    )


class AskImageArgs(BaseModel):
    request: str = Field(
        description="Which photos are needed: scene ids, subjects, mood, canvas orientation, where the text will sit"
    )


class AskBuilderArgs(BaseModel):
    scene: SceneId
    question: str = Field(
        description="What you want to know about this slide. It answers in visible terms."
    )


class InstructArgs(BaseModel):
    scene: SceneId
    instruction: str = Field(
        description="In VISIBLE terms: which element in plain words, what is wrong, the target value, what must stay"
    )
    assets: list[str] = Field(
        default_factory=list,
        description="NEW asset_ids the builder may use in addition. It knows no image unless you hand it one.",
    )


class AskWriterArgs(BaseModel):
    request: str = Field(
        description="What the user wants written or changed, in THEIR words (topic, language, length, tone, or the "
        "change they ask for and where). Do not add your own suggestions or instructions."
    )
    attachments: list[str] = Field(
        default_factory=list,
        description="Codes of the user's attachments the article should use: asset ids (img_..., vid_...) and upload "
        "ids of documents and audio. The writer can read every attachment of the project; name the ones that matter.",
    )
    slides: list[SceneId] = Field(
        default_factory=list,
        description="Slides whose rendered pictures (and text) go to the writer, e.g. pictures the builders made "
        "for the article",
    )


class ReadArticleArgs(BaseModel):
    path: str = Field("article/main.md", description="An article file under article/")
    start: int = Field(1, ge=1, description="First line to read (400 lines per call)")


class PublishTelegramArgs(BaseModel):
    slides: list[SceneId] = Field(
        min_length=1,
        max_length=social_publish.MAX_SLIDES,
        description="Built slides to publish, in publishing order (the order of the carousel)",
    )
    caption: str = Field(
        max_length=social_publish.MAX_CAPTION,
        description="Plain-text caption in the language of the deck: a hook first line, short paragraphs, a few "
        "hashtags at the end. **bold** and line breaks only; no HTML, tables, images or tg:// links",
    )


def _anything_built(ctx: Ctx) -> bool:
    return any((ctx.workspace.root / "slides" / "main").glob("*.html"))


def set_plan(ctx: Ctx, pkg: ScenarioPackage) -> ToolOutput:
    out = solo.set_plan(ctx, pkg)
    out.text = out.text.replace(
        "render_slide every existing slide again",
        "tell the builder of every existing slide to rebuild it with the new design (instruct_builder)",
    )
    if not _anything_built(ctx):
        set_approval(ctx.run_id, "none")
        out.text += "\nNothing is built yet, so the plan needs the user's approval: call request_approval and stop."
    return out


def request_approval(ctx: Ctx, a: ApprovalArgs) -> ToolOutput:
    if builders.plan_of(ctx.run_id) is None:
        return ToolOutput("ERROR: call set_plan first")
    set_approval(ctx.run_id, "pending")
    return ToolOutput(a.message.strip() or "سناریو و طرح آماده است؛ در کارت بالا بررسی و تایید کن.")


def ask_image_agent(ctx: Ctx, a: AskImageArgs) -> ToolOutput:
    report = image_agent.run_image_agent(ctx.run_id, a.request, generate=ctx.extra.get("generate"))
    return ToolOutput(report[:4000])


def build_slides(ctx: Ctx, a: builders.BuildSlidesArgs) -> ToolOutput:
    pkg = builders.plan_of(ctx.run_id)
    if pkg is None:
        return ToolOutput("ERROR: no plan yet: call set_plan first")
    known = {s.id for s in pkg.scenes}
    ids = [i.scene for i in a.scenes]
    if len(set(ids)) != len(ids):
        return ToolOutput("ERROR: a scene is listed twice")
    bad = [i for i in [*ids, a.reference] if i and i not in known]
    if bad:
        return ToolOutput(f"ERROR: unknown scenes {bad}; the plan has {sorted(known)}")
    reports = builders.build_many(
        ctx.run_id,
        pkg,
        a.scenes,
        reference=a.reference,
        renderer=ctx.extra["renderer"],
        generate=ctx.extra.get("generate"),
    )
    return ToolOutput(builders.format_reports(reports, pkg, a.scenes))


def instruct_builder(ctx: Ctx, a: InstructArgs) -> ToolOutput:
    return ToolOutput(
        builders.instruct(
            ctx.run_id,
            a.scene,
            a.instruction,
            a.assets,
            renderer=ctx.extra["renderer"],
            generate=ctx.extra.get("generate"),
        )
    )


def ask_builder(ctx: Ctx, a: AskBuilderArgs) -> ToolOutput:
    return ToolOutput(
        builders.ask(ctx.run_id, a.scene, a.question, generate=ctx.extra.get("generate"))
    )


def ask_writer(ctx: Ctx, a: AskWriterArgs) -> ToolOutput:
    slides = []
    if a.slides:
        scenes = oc._scenes(Run.objects.get(pk=ctx.run_id))
        for sid in oc._checked(ctx, a.slides):
            png = oc._paths(sid)[1]
            slides.append(
                {
                    "scene": sid,
                    "png": png if (ctx.workspace.root / png).exists() else "",
                    "title": scenes[sid].get("title") or "",
                    "text": scenes[sid].get("text") or "",
                }
            )
    report = writer.run_writer(
        ctx.run_id,
        a.request,
        attachments=a.attachments,
        slides=slides,
        generate=ctx.extra.get("generate"),
    )
    return ToolOutput(report)


def read_article(ctx: Ctx, a: ReadArticleArgs) -> ToolOutput:
    rel = Path(a.path.strip().lstrip("/")).as_posix()
    if not rel.startswith(articles.DIR + "/"):
        return ToolOutput("ERROR: articles live under article/")
    return ToolOutput(ctx.workspace.read(rel, start=a.start))


def publish_telegram(ctx: Ctx, a: PublishTelegramArgs) -> ToolOutput:
    """Prepare the post and stop: only the user's click on the preview card sends it."""
    try:
        post = social_publish.propose(ctx.run_id, a.slides, a.caption)
    except social_publish.PublishError as exc:
        return ToolOutput(f"ERROR: {exc}")
    return ToolOutput(
        f"پیش‌نمایش پست تلگرام ({len(post.slides)} اسلاید) آماده است. اسلایدها و کپشن را در کارت "
        "پایین ببین و تایید یا رد کن؛ تا تایید نکنی چیزی در کانال منتشر نمی‌شود."
    )


def _auto_findings(ctx: Ctx, scene_ids: list[str]) -> list[qa.QAFinding]:
    out = []
    for sid in scene_ids:
        status, problems = oc.scene_state(ctx, sid)
        if status != "ok":
            out.append(
                qa.QAFinding(
                    scene_id=sid,
                    severity="blocker",
                    issue=f"automatic: {status}: {'; '.join(problems)[:300]}",
                    fix="fix the listed render problems, keep the shared design",
                )
            )
    return out


def blind_qa(ctx: Ctx, a: NoArgs) -> ToolOutput:
    pkg = builders.plan_of(ctx.run_id)
    if pkg is None:
        return ToolOutput("ERROR: no plan yet")
    root = ctx.workspace.root
    slides = [
        {
            "id": s.id,
            "layout": f"layout-{pkg.design.layout_for(s.role)}",
            "png": root / "renders" / "main" / f"{s.id}.png",
        }
        for s in pkg.scenes
        if (root / "renders" / "main" / f"{s.id}.png").exists()
    ]
    if not slides:
        return ToolOutput("ERROR: nothing is rendered yet: build the slides first")
    auto = _auto_findings(ctx, [s.id for s in pkg.scenes])
    report = qa.QAReport(consistent=True, summary="بازبینی در دسترس نبود")
    try:
        report = generate_model(
            "vision",
            qa.build_messages(pkg.design.model_dump(), pkg.canvas.model_dump(), slides),
            qa.QAReport,
            run_id=ctx.run_id,
            agent="qa",
            generate=ctx.extra.get("generate"),
        )
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        pass
    need = qa.blockers(report, auto)
    everything = [*report.findings, *auto]
    emit(
        ctx.run_id,
        "qa",
        agent="qa",
        consistent=not need,
        summary=report.summary,
        findings=[f.model_dump() for f in everything][:20],
    )
    lines = [f"consistent: {not need}", report.summary]
    lines += [f"{f.scene_id} [{f.severity}] {f.issue} | fix: {f.fix}" for f in everything]
    lines.append(
        "The reviewer never saw the topic and can be wrong: look at each blocker yourself (slide_card, "
        "view_slide) before you act. Minor items are taste: skip them."
    )
    return ToolOutput("\n".join(lines))


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            "set_plan",
            "Save the scenario and the ONE design contract of the deck (always send EVERY scene). "
            "Changing the plan before anything is built asks the user to approve again.",
            ScenarioPackage,
            set_plan,
        ),
        ToolSpec(
            "request_approval",
            "Show the user the approval card for the saved plan and END your turn. Nothing is searched or "
            "built before they approve.",
            ApprovalArgs,
            request_approval,
            pauses=True,
        ),
        _gated(
            ToolSpec(
                "ask_image_agent",
                "Ask the image agent for photos. It reports asset_ids and what is in each picture. "
                "Builders do not see these until you hand the asset_ids over.",
                AskImageArgs,
                ask_image_agent,
            )
        ),
        _gated(
            ToolSpec(
                "build_slides",
                "Have the builder write and render slides: in team mode one builder per slide in parallel, in "
                "one-builder mode one builder working through the list in order. A builder has no image "
                "search and knows no image unless you list its asset_ids in `assets` (design logos are automatic).",
                builders.BuildSlidesArgs,
                build_slides,
            )
        ),
        _gated(
            ToolSpec(
                "instruct_builder",
                "Tell the builder what to change in ONE slide, in visible terms. It remembers what it built.",
                InstructArgs,
                instruct_builder,
            )
        ),
        ToolSpec(
            "ask_builder",
            "Ask the builder of a slide a question (why is it like this, what is where). It changes nothing.",
            AskBuilderArgs,
            ask_builder,
        ),
        ToolSpec(
            "blind_qa",
            "A reviewer who sees only the design contract and the renders checks that the deck is one family.",
            NoArgs,
            blind_qa,
        ),
        ToolSpec(
            "ask_writer",
            "Wake the article writer (its own conversation, researcher and image agent) to write or change an "
            "article. Not gated by the slide plan. Its report ends with the article's Markdown.",
            AskWriterArgs,
            ask_writer,
        ),
        ToolSpec(
            "read_article",
            "Read an article file (400 lines per call) when the report was cut or you need to read it again.",
            ReadArticleArgs,
            read_article,
        ),
        ToolSpec(
            "publish_telegram",
            "Prepare a post for the user's Telegram channel: the slides (built, in this order) as one carousel "
            "plus a caption. It publishes NOTHING: it shows the user a preview card and ends your turn; the "
            "post is sent only when the user presses approve. Call it only after the user asked to publish or "
            "said yes when you asked.",
            PublishTelegramArgs,
            publish_telegram,
            pauses=True,
        ),
        LIST_ASSETS_TOOL,
        RESEARCH_TOOL,
        *[_gated(t) if t.name == "use_template" else t for t in oc.CHAT_TOOLS],
    ]


# ------------------------------------------------------------------ turns
def snapshot(run_id) -> dict:
    return solo.safe_snapshot(
        run_id
    )  # live slide lists merged into Run.output; plan and approval stay


def _run(run_id, task, *, inputs, renderer, canvas_fixed=None, generate=None) -> AgentResult:
    bundle = skill_runtime.for_run(run_id, "orchestrator_chat")
    ctx = Ctx(
        run_id,
        AGENT,
        Workspace(
            runner.workspace_root(run_id), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {
            "renderer": renderer,
            "generate": generate,
            "skills": bundle.allowed,
            "inputs": inputs,
            "canvas_fixed": canvas_fixed,
        },
    )
    return run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.orchestrator_prompt(builders.single(run_id)) + bundle.system,
        task=task,
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=oc.FINALIZE_CHAT,
        images=IMAGES_ORCHESTRATOR,
    )


def build(run_id, *, task: str, inputs: dict, canvas_fixed: dict | None, renderer) -> dict:
    """The first turn, run as the graph node `orchestrate`. An error is a message, not a dead run."""
    step(run_id, "ساخت با Orchestrator")
    if threads.exists(run_id, THREAD):  # the node runs again after a restart
        task = RESUMED
    try:
        res = _run(run_id, task, inputs=inputs, renderer=renderer, canvas_fixed=canvas_fixed)
        reply = res.text.strip()[:20000] or NO_REPLY
    except RunCancelled:
        return {
            "result": snapshot(run_id)
        }  # the runner sees the cancelled status right after this node
    except Exception as exc:  # noqa: BLE001
        reply = (
            f"خطا در این نوبت: {failure_text(exc, 'orchestrate.build')}\n"
            "بنویس «ادامه بده» تا از همین‌جا ادامه دهد."
        )
    if not RunMessage.objects.filter(run_id=run_id, role="assistant", content=reply).exists():
        RunMessage.objects.create(run_id=run_id, role="assistant", content=reply)
    return {"result": snapshot(run_id)}


def turn(run: Run, task: str, *, renderer, generate=None) -> AgentResult:
    """A later message: the same conversation continues. The caller (run_turn) owns busy and the RunMessages."""
    fixed = None
    if not (run.output or {}).get("scenario") and (run.input or {}).get("canvas_mode") == "fixed":
        fixed = run.input["canvas"]  # the user's canvas choice still holds until a plan exists
    try:
        return _run(
            run.pk,
            task,
            inputs=run_inputs(run.pk),
            renderer=renderer,
            canvas_fixed=fixed,
            generate=generate,
        )
    finally:
        solo.sync_output(run.pk)
