"""Main graph: plan -> scenario -> (human approval) -> image finder (subgraph) -> parallel slide builders -> manifest."""

import json
import operator
from functools import wraps
from typing import Annotated, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows import documents, image_finder, prompts, qa, render, runner, skill_runtime, solo
from apps.workflows.agent_loop import ASK_USER_TOOL, IMAGES_ORCHESTRATOR, Ctx, ToolSpec, run_agent
from apps.workflows.assets import register_upload
from apps.workflows.contracts import CANVAS_PRESETS, Canvas, ScenarioPackage, snap_canvas
from apps.workflows.events import emit, step
from apps.workflows.models import Asset, RunMessage, Upload
from apps.workflows.orchestrator_chat import CHAT_TOOLS, scene_state
from apps.workflows.registry import register
from apps.workflows.tools_inputs import INPUT_TOOLS, inputs_dir
from apps.workflows.tools_media import LOOK_TOOL
from apps.workflows.tools_slides import (
    SLIDE_TOOLS,
    build_manifest,
    init_workspace,
    slide_status,
    write_design,
)
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake
PLAN_PROFILE = "orchestrator"


class State(TypedDict, total=False):
    agent_mode: str  # "solo" or missing (team)
    topic: str
    canvas: dict
    canvas_mode: str  # "auto" | "fixed"
    refs: list[dict]  # [{"upload": uuid, "role": "logo"|"photo", "name": ...}]
    files: list[dict]  # [{"upload": uuid, "kind": ..., "name": ...}]
    inputs: list[dict]  # [{"id": str, "kind": str, "name": str, "chars"?: int, "error"?: str}]
    user_assets: list[dict]  # [{asset_id, role, name, aspect}] text only
    notes: str
    scenario: dict
    feedback: str
    needs: list[dict]  # [{key, query, purpose}] -> input of the image_finder subgraph
    assets: Annotated[dict, image_finder.merge_asset_maps]  # scene_id -> [asset_id]
    find_reports: Annotated[list[dict], operator.add]  # one report per image need
    reports: Annotated[list[dict], operator.add]  # one report per builder
    qa_round: int
    qa: dict
    last_edited: list[str]
    edited_all: Annotated[list[str], operator.add]
    review_notes: Annotated[list[str], operator.add]
    first_clean: bool
    qa_checked_after_edit: bool
    result: dict


def node(fn):
    """Parallel nodes run in worker threads: give each its own DB connection lifecycle."""

    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _run_id(config) -> str:
    return config["configurable"]["run_id"]


def _ctx(config, agent: str, scope: str, **extra) -> Ctx:
    rid = _run_id(config)
    return Ctx(
        rid,
        agent,
        Workspace(runner.workspace_root(rid), SCOPES[scope], settings.WORKSPACE_MAX_TEXT_BYTES),
        extra,
    )


@node
def init(state: State, config):
    rid = _run_id(config)
    root = runner.workspace_root(rid)
    mode = "auto" if state.get("canvas_mode") == "auto" or not state.get("canvas") else "fixed"
    canvas = state.get("canvas") or {
        "width": 1080,
        "height": 1350,
    }  # در auto فقط جای‌نگهدار تا تایید
    init_workspace(root, canvas)
    step(rid, "آماده‌سازی ورودی‌ها")
    out: dict = {"canvas": canvas, "canvas_mode": mode, "user_assets": [], "inputs": []}
    for ref in state.get("refs", []):
        up = Upload.objects.get(pk=ref["upload"])
        a = register_upload(rid, root, up, caption=ref.get("name", ""))
        out["user_assets"].append(
            {
                "asset_id": a.asset_id,
                "role": ref.get("role", "photo"),
                "name": ref.get("name") or up.original_name,
                "aspect": round(a.width / a.height, 3) if a.height else 1.0,
            }
        )

    inputs_dir = root / "research" / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    for f in state.get("files", []):
        up = Upload.objects.get(pk=f["upload"])
        entry = {"id": str(up.pk), "kind": up.kind, "name": f.get("name") or up.original_name}
        if up.kind == "document":
            try:
                text = documents.extract_text(up)
                (inputs_dir / f"{up.pk}.txt").write_text(text, encoding="utf-8")
                entry["chars"] = len(text)
            except documents.DocumentError as exc:
                entry["error"] = str(exc)
        out["inputs"].append(entry)
    topic = state.get("topic", "")
    if len(topic.encode()) > 4000:  # پیام بلند مثل سند رفتار می‌کند تا پرامپت را پر نکند
        (inputs_dir / "message.txt").write_text(topic, encoding="utf-8")
        out["inputs"].append(
            {"id": "message", "kind": "document", "name": "پیام کاربر", "chars": len(topic)}
        )
        out["topic"] = topic[:600] + " …(ادامه در input با id=message)"
    return out


def plan_task(state: State) -> str:
    lines = [f"USER MESSAGE: {state.get('topic') or '(none)'}", "INPUTS:"]
    for i in state.get("inputs", []):
        extra = f", {i['chars']} chars" if i.get("chars") else ""
        err = f" [UNREADABLE: {i['error']}]" if i.get("error") else ""
        lines.append(f"- id={i['id']} kind={i['kind']} name={i['name']!r}{extra}{err}")
    if not state.get("inputs"):
        lines.append("- (no documents or audio)")
    lines.append(
        "USER IMAGES/LOGOS: " + json.dumps(state.get("user_assets", []), ensure_ascii=False)
    )
    lines.append(
        f"CANVAS: {'AUTO (decided later)' if state.get('canvas_mode') == 'auto' else state['canvas']}"
    )
    return "\n".join(lines)


def route_agents(state: State) -> str:
    return "solo" if state.get("agent_mode") == "solo" else "plan"


@node
def solo_build(state: State, config):
    return solo.build(
        _run_id(config),
        task=plan_task(state),
        inputs={i["id"]: i["kind"] for i in state.get("inputs", [])},
        canvas_fixed=state["canvas"] if state.get("canvas_mode") == "fixed" else None,
        renderer=RENDERER,
    )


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


@node
def scenario(state: State, config):
    rid = _run_id(config)
    step(rid, "نوشتن سناریو")
    bundle = skill_runtime.for_run(rid, "scenario")
    note = (
        f"\n\nREVISION REQUEST FROM THE USER: {state['feedback']}" if state.get("feedback") else ""
    )
    ua = state.get("user_assets", [])
    known = {a["asset_id"] for a in ua}
    mode = state.get("canvas_mode", "fixed")
    presets = ", ".join(f"{w}x{h}" for w, h in CANVAS_PRESETS.values())
    canvas_line = (
        f"CANVAS: AUTO. Pick exactly ONE of [{presets}] for the content and where it will be posted "
        "(carousel post 1080x1350, square post 1080x1080, story/reel 1080x1920, presentation 1920x1080)."
        if mode == "auto"
        else f"CANVAS (fixed, copy exactly): {state['canvas']}"
    )
    content = (
        f"{canvas_line}\nUSER ASSETS (reference in scenes[].asset_ids; logos also in design.logo_asset_ids):\n"
        f"{json.dumps(ua, ensure_ascii=False)}\nNOTES FROM PLANNING (the ONLY factual source):\n{state.get('notes', '')}{note}"
    )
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
    pkg.canvas = Canvas(**state["canvas"]) if mode != "auto" else snap_canvas(pkg.canvas)
    for s in pkg.scenes:
        s.asset_ids = [a for a in s.asset_ids if a in known]
    pkg.design.logo_asset_ids = [a for a in pkg.design.logo_asset_ids if a in known]
    return {"scenario": pkg.model_dump(), "feedback": ""}


def approval(state: State):
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if not decision.get("approved"):
        return Command(
            goto="scenario", update={"feedback": decision.get("feedback", "Please rewrite.")}
        )
    if "scenario" in decision:  # the user edited it in the panel: re-validate before trusting it
        try:
            pkg = ScenarioPackage.model_validate(decision["scenario"])
        except ValueError as exc:
            return Command(
                goto="scenario", update={"feedback": f"Your edit was invalid: {str(exc)[:300]}"}
            )
        known = {a["asset_id"] for a in state.get("user_assets", [])}
        bad = pkg.check_assets(known)
        if bad:
            return Command(
                goto="scenario",
                update={"feedback": f"Your edit referenced unknown assets: {bad[:5]}"},
            )
        return Command(goto="prep_assets", update={"scenario": pkg.model_dump()})
    return Command(goto="prep_assets")


def prep_assets(state: State, config):
    """ScenarioPackage.asset_needs -> the image_finder input. No agent, no cost."""
    rid = _run_id(config)
    step(rid, "پیدا کردن تصاویر")
    pkg = ScenarioPackage.model_validate(state["scenario"])
    root = runner.workspace_root(rid)
    canvas = pkg.canvas.model_dump()
    (root / "canvas.json").write_text(json.dumps(canvas))
    # the approved DesignSpec becomes slide-kit/design.css: one visual contract for every builder
    write_design(root, pkg.design.model_dump(), canvas)
    have = {s.id for s in pkg.scenes if s.asset_ids}
    needs = [
        {"key": n.scene_id, "query": n.query, "purpose": n.purpose}
        for n in pkg.asset_needs
        if n.scene_id not in have
    ]
    return {"canvas": canvas, "needs": needs}


def dispatch(state: State, config):
    step(_run_id(config), "ساخت اسلایدها")
    return {}


def fan_out(state: State):
    pkg = ScenarioPackage.model_validate(state["scenario"])
    ids = state.get("assets", {})
    return [
        Send(
            "build_slide",
            {
                "scene": s.model_dump()
                | {
                    "asset_ids": list(dict.fromkeys([*s.asset_ids, *ids.get(s.id, [])])),
                    "layout": f"layout-{pkg.design.layout_for(s.role)}",
                },
                "design": pkg.design.model_dump(),
                "canvas": state["canvas"],
                "deck": "main",
            },
        )
        for s in pkg.scenes
    ]


@node
def build_slide(payload: dict, config):
    scene, rid = payload["scene"], _run_id(config)
    bundle = skill_runtime.for_run(rid, "builder")
    ctx = _ctx(
        config, f"builder:{scene['id']}", "builder", renderer=RENDERER, skills=bundle.allowed
    )
    briefs = [a.brief() for a in Asset.objects.filter(run_id=rid, asset_id__in=scene["asset_ids"])]
    task = (
        f"Canvas {payload['canvas']['width']}x{payload['canvas']['height']}. Write "
        f"slides/{payload['deck']}/{scene['id']}.html\nSCENE: {json.dumps(scene, ensure_ascii=False)}\n"
        f"ASSETS: {json.dumps(briefs, ensure_ascii=False)}\n"
        f"DESIGN (shared by every slide; use ONLY these tokens/classes): "
        f"{json.dumps(payload['design'], ensure_ascii=False)}"
    )
    res = run_agent(
        ctx=ctx,
        profile="builder",
        system=prompts.builder_prompt() + bundle.system,
        task=task,
        tools=[*SLIDE_TOOLS, LOOK_TOOL, *bundle.tools],
        max_steps=14,
    )
    html_rel = f"slides/{payload['deck']}/{scene['id']}.html"
    png = ctx.workspace.root / "renders" / payload["deck"] / f"{scene['id']}.png"
    status, problems = slide_status(
        png=png if png.exists() else None,
        html=ctx.workspace.root / html_rel,
        stopped=res.stopped,
        last_render=ctx.extra.get("renders", {}).get(html_rel),
    )
    return {
        "reports": [
            {
                "scene": scene["id"],
                "status": status,
                "problems": problems,
                "ok": status == "ok",
                "steps": res.steps,
                "stopped": res.stopped,
                "tokens": res.tokens,
            }
        ]
    }


REVIEW_TOOLS = {"list_slides", "slide_card", "view_slide", "delegate_edit"}


def _auto_findings(rid, scene_ids, reports=None) -> list[qa.QAFinding]:
    root = runner.workspace_root(rid)
    ctx = Ctx(rid, "qa", Workspace(root, SCOPES["orchestrator"]), {})
    rep_by_scene = {r["scene"]: r for r in (reports or [])}
    out = []
    for sid in scene_ids:
        status, problems = scene_state(ctx, sid)
        if status == "ok" and (r := rep_by_scene.get(sid)) and r["status"] != "ok":
            status, problems = r["status"], r.get("problems") or []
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


@node
def visual_qa(state: State, config):
    rid = _run_id(config)
    rnd = state.get("qa_round", 0) + 1
    step(rid, "بررسی یکدستی اسلایدها" if rnd == 1 else "بازبینی بعد از اصلاح")
    pkg = ScenarioPackage.model_validate(state["scenario"])
    root = runner.workspace_root(rid)
    ids = [s.id for s in pkg.scenes]
    auto = _auto_findings(rid, ids, state.get("reports") if rnd == 1 else None)
    slides = [
        {
            "id": s.id,
            "layout": f"layout-{pkg.design.layout_for(s.role)}",
            "png": root / "renders" / "main" / f"{s.id}.png",
        }
        for s in pkg.scenes
        if (root / "renders" / "main" / f"{s.id}.png").exists()
    ]
    report = qa.QAReport(consistent=True, summary="بازبینی در دسترس نبود")
    if slides:
        try:
            report = generate_model(
                "vision",
                qa.build_messages(pkg.design.model_dump(), state["canvas"], slides),
                qa.QAReport,
                run_id=rid,
                agent="qa",
            )
        except (AllAttemptsFailed, LLMError, StructuredOutputError):
            pass
    need = qa.blockers(report, auto)
    emit(
        rid,
        "qa",
        agent="qa",
        round=rnd,
        consistent=not need,
        summary=report.summary,
        findings=[f.model_dump() for f in [*report.findings, *auto]][:20],
    )
    out: dict = {
        "qa_round": rnd,
        "qa": {
            "report": report.model_dump(),
            "auto": [a.model_dump() for a in auto],
            "need": [n.model_dump() for n in need],
        },
        "qa_checked_after_edit": True,
    }
    if rnd == 1:
        out["first_clean"] = not need
    return out


def route_after_qa(state: State) -> str:
    return "review" if state["qa"]["need"] else "assemble"


def _recording(spec: ToolSpec, edited: list[str]) -> ToolSpec:
    def fn(ctx, a):
        out = spec.fn(ctx, a)
        if a.scene not in edited:
            edited.append(a.scene)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


@node
def review(state: State, config):
    rid = _run_id(config)
    step(rid, "اصلاح اسلایدهای مشکل‌دار")
    bundle = skill_runtime.for_run(rid, "orchestrator_chat")
    edited: list[str] = []
    ctx = Ctx(
        rid,
        "orchestrator:review",
        Workspace(
            runner.workspace_root(rid), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"renderer": RENDERER, "skills": bundle.allowed},
    )
    tools = [
        (_recording(t, edited) if t.name == "delegate_edit" else t)
        for t in CHAT_TOOLS
        if t.name in REVIEW_TOOLS
    ]
    task = (
        f"QA ROUND {state['qa_round']}.\nFINDINGS (from a reviewer who never saw the topic):\n"
        + json.dumps(state["qa"]["need"], ensure_ascii=False)
        + "\nDESIGN CONTRACT:\n"
        + json.dumps(state["scenario"]["design"], ensure_ascii=False)
    )
    res = run_agent(
        ctx=ctx,
        profile="orchestrator",
        system=prompts.REVIEW + bundle.system,
        task=task,
        tools=[*tools, *bundle.tools],
        max_steps=16,
        images=IMAGES_ORCHESTRATOR,
    )
    return {
        "last_edited": edited,
        "edited_all": edited,
        "review_notes": [(res.text or "").strip()[:300]],
        "qa_checked_after_edit": False,
    }


def route_after_review(state: State) -> str:
    if state.get("last_edited") and state.get("qa_round", 0) < settings.QA_MAX_ROUNDS:
        return "visual_qa"
    return "assemble"


@node
def assemble(state: State, config):
    rid = _run_id(config)
    step(rid, "جمع‌بندی و گزارش")
    root = runner.workspace_root(rid)
    manifest = build_manifest(rid, root)
    reports = sorted(state.get("reports", []), key=lambda r: r["scene"])
    qa_state = state.get("qa") or {}
    need_ids = [f["scene_id"] for f in qa_state.get("need", [])]
    edited_all = list(dict.fromkeys(state.get("edited_all") or []))
    if state.get("qa_checked_after_edit", True):
        unresolved = need_ids
    else:
        edited_set = set(edited_all)
        unresolved = [sid for sid in need_ids if sid not in edited_set]

    # Live render/file state for attention (re-check after review edits so fixed slides clear)
    attention: list[str] = []
    if state.get("qa"):
        ctx = Ctx(rid, "assemble", Workspace(root, SCOPES["orchestrator"]), {})
        for r in reports:
            st, _ = scene_state(ctx, r["scene"])
            if st == "needs_attention":
                attention.append(r["scene"])
    else:
        attention = [r["scene"] for r in reports if r["status"] == "needs_attention"]

    report = qa.final_report(
        n_slides=len(manifest["renders"]),
        qa_rounds=state.get("qa_round", 0),
        first_clean=state.get("first_clean", False),
        edited=edited_all,
        unresolved=unresolved,
        attention=attention,
        no_image=sum(1 for r in state.get("find_reports", []) if r.get("status") != "ok"),
        review_note=(state.get("review_notes") or [""])[-1],
    )
    if not RunMessage.objects.filter(run_id=rid, role="assistant", content=report).exists():
        RunMessage.objects.create(run_id=rid, role="assistant", content=report)
    return {
        "result": {
            "slides": [r["file"] for r in manifest["renders"]],
            "reports": reports,
            "failed": [r["scene"] for r in reports if r["status"] == "failed"],
            "attention": attention,
            "images": state.get("find_reports", []),
            "scenario": state.get(
                "scenario"
            ),  # the Orchestrator needs it after the build (chat/edits)
            "report": report,
        }
    }


@register("slides")
def build(checkpointer):
    g = StateGraph(State)
    g.add_node("init", init)
    g.add_node("solo", solo_build)
    g.add_node("plan", plan)
    g.add_node("scenario", scenario)
    g.add_node("approval", approval, destinations=("scenario", "prep_assets"))
    g.add_node("prep_assets", prep_assets)
    g.add_node("image_finder", image_finder.build_graph())  # reusable subgraph
    g.add_node("dispatch", dispatch)
    g.add_node("build_slide", build_slide)
    g.add_node("assemble", assemble)
    g.add_edge(START, "init")
    g.add_conditional_edges("init", route_agents, ["plan", "solo"])
    g.add_edge("solo", END)
    g.add_edge("plan", "scenario")
    g.add_edge("scenario", "approval")
    g.add_edge("prep_assets", "image_finder")
    g.add_edge("image_finder", "dispatch")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    if settings.QA_ENABLED:
        g.add_node("visual_qa", visual_qa)
        g.add_node("review", review)
        g.add_edge("build_slide", "visual_qa")
        g.add_conditional_edges("visual_qa", route_after_qa, ["review", "assemble"])
        g.add_conditional_edges("review", route_after_review, ["visual_qa", "assemble"])
    else:
        g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
