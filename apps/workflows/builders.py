"""Builders: persistent threads. A builder remembers what it built and nothing else.

Two modes (Run.input["agent_mode"]):
  team         one thread per slide (builder:<scene>), slides built in parallel
  one_builder  ONE thread for the whole deck (builder:deck), slides built one after another,
               so every small detail of slide k is copied from slides 1..k-1

A builder has NO image search and does not know that any image exists: it only gets the asset_ids the
Orchestrator hands over (plus the logos of the design contract).
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.db import close_old_connections
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import orchestrator_chat as oc
from apps.workflows import prompts, runner, skill_runtime, threads
from apps.workflows.agent_loop import IMAGES_BUILDER, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.contracts import ScenarioPackage
from apps.workflows.guards import RunCancelled, failure_text, guarded
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL
from apps.workflows.tools_slides import SLIDE_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "builder"
MAX_STEPS = 14
MAX_PARALLEL = 4
DECK_THREAD = "builder:deck"
NEEDS = re.compile(r"NEEDS IMAGE:\s*(.+)", re.I)
WRITERS = {"fs_write", "fs_edit", "render_slide"}
QUESTION_REFUSAL = "ERROR: this message is a QUESTION: answer in words, change nothing."
DECK_CONSISTENCY = (
    "DECK CONSISTENCY: you build every slide of this deck in this conversation. For the same kind of element "
    "(card, divider, tag, icon, number block, quote, footer, logo row) reuse, character for character, the markup "
    "and CSS you already wrote in earlier slides: same classes, sizes, radii, shadows, line widths, icon size and "
    "spacing. A new detail is allowed only when no earlier slide has anything like it; then write it so that "
    "later slides can copy it."
)


class BuildItem(BaseModel):
    scene: oc.SceneId
    assets: list[str] = Field(
        default_factory=list,
        description="asset_ids this slide may use. The builder knows NO other image: hand over every one it needs.",
    )
    note: str = Field(
        "",
        description="Where each asset goes (hero on top, background, logo row...) and anything else it must know",
    )


class BuildSlidesArgs(BaseModel):
    scenes: list[BuildItem] = Field(min_length=1, max_length=12)
    reference: str = Field(
        "",
        description="Scene id of an already built slide to match (optional; build it first, look, then the rest)",
    )


def single(run_id) -> bool:
    """True when this project uses ONE builder (one conversation) for the whole deck."""
    inp = Run.objects.filter(pk=run_id).values_list("input", flat=True).first() or {}
    return inp.get("agent_mode") == "one_builder"


def plan_of(run_id) -> ScenarioPackage | None:
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    return ScenarioPackage.model_validate(out["scenario"]) if out.get("scenario") else None


def thread_key(run_id, scene: str) -> str:
    return DECK_THREAD if single(run_id) else f"builder:{scene}"


def has_thread(run_id, scene: str) -> bool:
    """Does the builder remember this slide? (team: its own thread exists; one_builder: the deck
    thread exists AND this slide's file was part of it. A slide made from a template has no memory.)"""
    key = thread_key(run_id, scene)
    if not threads.exists(run_id, key):
        return False
    if key != DECK_THREAD:
        return True
    needle = f"slides/main/{scene}.html"
    return any(needle in json.dumps(m, ensure_ascii=False) for m in threads.load(run_id, key))


def _briefs(run_id, ids: list[str]) -> tuple[list[dict], list[str]]:
    by = {a.asset_id: a for a in Asset.objects.filter(run_id=run_id, asset_id__in=ids)}
    return [by[i].brief() for i in ids if i in by], [i for i in ids if i not in by]


def build_task(
    pkg,
    scene_id: str,
    briefs: list[dict],
    note: str,
    reference: str,
    rebuild: bool = False,
    deck: bool = False,
) -> str:
    scene = next(s for s in pkg.scenes if s.id == scene_id)
    lines = []
    if rebuild:
        lines.append(
            "RE-BUILD: you already worked on this slide, so the file may exist. "
            "fs_read it first, keep what is right, fix the rest."
        )
    lines += [
        f"BUILD slides/main/{scene_id}.html",
        f"Canvas {pkg.canvas.width}x{pkg.canvas.height}. Slide class: slide layout-{pkg.design.layout_for(scene.role)}",
        "SCENE: " + json.dumps(scene.model_dump(exclude={"asset_ids"}), ensure_ascii=False),
        "DESIGN (shared by every slide; use ONLY these tokens/classes): "
        + json.dumps(pkg.design.model_dump(), ensure_ascii=False),
        ("ASSETS (the ONLY images you may use): " + json.dumps(briefs, ensure_ascii=False))
        if briefs
        else "ASSETS: none. Build this slide without photos.",
    ]
    if note:
        lines.append("PLACEMENT NOTE from the Orchestrator: " + note)
    if deck:  # the builder remembers the earlier slides: no `reference` needed
        lines.append(DECK_CONSISTENCY)
    elif reference:
        lines.append(
            f"REFERENCE: slides/main/{reference}.html is already built: fs_read it first and keep its "
            "structure, rhythm and spacing so the deck stays one family."
        )
    return "\n".join(lines)


def _readonly(spec: ToolSpec) -> ToolSpec:
    """Same name, description and schema (so the provider's prompt cache still matches), but it changes nothing."""
    if spec.name not in WRITERS:
        return spec
    return ToolSpec(
        spec.name, spec.description, spec.args, lambda ctx, a: ToolOutput(QUESTION_REFUSAL)
    )


def base_tools(readonly: bool = False) -> list[ToolSpec]:
    tools = [*SLIDE_TOOLS, LOOK_TOOL, VIEW_TOOL]
    return [_readonly(t) for t in tools] if readonly else tools


def run_builder(
    run_id, scene_id: str, task: str, *, renderer, generate=None, readonly: bool = False
):
    bundle = skill_runtime.for_run(run_id, "builder")
    key = thread_key(run_id, scene_id)
    rules = prompts.BUILDER_DECK_THREAD if key == DECK_THREAD else prompts.BUILDER_THREAD
    ctx = Ctx(
        run_id,
        key,
        Workspace(
            runner.workspace_root(run_id), SCOPES["builder"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"renderer": renderer, "generate": generate, "skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=prompts.builder_prompt() + rules + bundle.system,
        task=task,
        tools=[*base_tools(readonly), *bundle.tools],
        thread=key,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate),
        images=IMAGES_BUILDER,
    )
    return ctx, res


def _report(ctx: Ctx, scene_id: str, res, given: list[str]) -> dict:
    html = ctx.workspace.root / "slides" / "main" / f"{scene_id}.html"
    text = html.read_text(encoding="utf-8") if html.exists() else ""
    status, problems = oc.scene_state(ctx, scene_id)  # live: files + the last render event
    if res.stopped != "final":
        problems = [*problems, f"the builder stopped early ({res.stopped})"]
        status = "needs_attention" if status == "ok" else status
    said = res.text.strip()
    return {
        "scene": scene_id,
        "status": status,
        "problems": problems,
        "used": sorted(set(oc.IMG_REF.findall(text))),
        "given": list(given),
        "needs_image": [m.strip() for m in NEEDS.findall(said)],
        "said": said[:500],
    }


def build_one(
    run_id, pkg, item: BuildItem, *, reference, renderer, generate=None, deck: bool = False
) -> dict:
    ids = list(
        dict.fromkeys([*item.assets, *pkg.design.logo_asset_ids])
    )  # design logos are automatic
    briefs, unknown = _briefs(run_id, ids)
    if unknown:
        return {
            "scene": item.scene,
            "error": f"unknown asset ids {unknown}; use list_assets",
            "retry": False,
        }
    task = build_task(
        pkg,
        item.scene,
        briefs,
        item.note,
        reference,
        rebuild=has_thread(run_id, item.scene),
        deck=deck,
    )
    ctx, res = run_builder(run_id, item.scene, task, renderer=renderer, generate=generate)
    return _report(ctx, item.scene, res, given=item.assets)


def _attempt(fn, scene: str) -> dict:
    try:
        return fn()
    except RunCancelled:
        raise
    except Exception as exc:  # noqa: BLE001  (a failed slide is a result, not a dead run)
        return {"scene": scene, "error": failure_text(exc, f"builder {scene}"), "retry": True}


def _safe(fn, scene: str) -> dict:
    close_old_connections()  # these run in worker threads
    try:
        return _attempt(fn, scene)
    finally:
        close_old_connections()


def build_many(
    run_id, pkg, items: list[BuildItem], *, reference, renderer, generate=None
) -> list[dict]:
    deck = single(run_id)

    def job(it: BuildItem):
        return lambda: build_one(
            run_id,
            pkg,
            it,
            reference="" if deck else reference,
            renderer=renderer,
            generate=generate,
            deck=deck,
        )

    if deck:  # ONE conversation: slide k is built with everything the builder made in slides 1..k-1
        return [_attempt(job(it), it.scene) for it in items]
    with ThreadPoolExecutor(max_workers=min(MAX_PARALLEL, len(items))) as pool:
        futures = [pool.submit(_safe, job(it), it.scene) for it in items]
        return [f.result() for f in futures]


def _line(r: dict) -> str:
    sid = r["scene"]
    if "error" in r:
        tail = (
            " Call build_slides again for it: its builder continues its own work."
            if r.get("retry")
            else ""
        )
        return f"{sid}: NOT BUILT: {r['error']}.{tail}"
    line = f"{sid}: {r['status']}; images used: {', '.join(r['used']) or 'none'}"
    if r["problems"]:
        line += "; problems: " + "; ".join(r["problems"][:3])
    if r["said"]:
        line += "\n   builder: " + r["said"].replace("\n", " | ")[:300]
    return line


def format_reports(reports: list[dict], pkg, items: list[BuildItem]) -> str:
    plan_assets = {s.id: s.asset_ids for s in pkg.scenes}
    lines = [_line(r) for r in reports]
    built = [r for r in reports if "error" not in r]
    no_image = [r["scene"] for r in built if not r["given"]]
    forgotten = [
        f"{r['scene']} ({', '.join(a for a in plan_assets.get(r['scene'], []) if a not in r['given'])})"
        for r in built
        if any(a not in r["given"] for a in plan_assets.get(r["scene"], []))
    ]
    needs = [f"{r['scene']}: {n}" for r in built for n in r["needs_image"]]
    if no_image:
        lines.append(
            "BUILT WITHOUT ANY IMAGE FROM YOU: "
            + ", ".join(no_image)
            + ". A builder cannot know an image "
            "exists unless you hand it one. Was that intended?"
        )
    if forgotten:
        lines.append("THE PLAN LISTS IMAGES YOU DID NOT HAND OVER: " + "; ".join(forgotten))
    if needs:
        lines.append("NEEDS IMAGE (the builders asked): " + " | ".join(needs))
    return "\n".join(lines)


def instruct(
    run_id, scene: str, instruction: str, asset_ids: list[str], *, renderer, generate=None
) -> str:
    briefs, unknown = _briefs(run_id, asset_ids)
    if unknown:
        return f"ERROR: unknown asset ids {unknown}; use list_assets"
    lines = []
    if not has_thread(run_id, scene):
        lines.append(
            f"You have no memory of slides/main/{scene}.html (it was made from a template, or by an earlier "
            "session): fs_read it first."
        )
        if pkg := plan_of(run_id):
            sc = next((s for s in pkg.scenes if s.id == scene), None)
            if sc:
                lines.append(
                    "SCENE: " + json.dumps(sc.model_dump(exclude={"asset_ids"}), ensure_ascii=False)
                )
            lines.append("DESIGN: " + json.dumps(pkg.design.model_dump(), ensure_ascii=False))
    lines.append(f"INSTRUCTION for slides/main/{scene}.html:\n{instruction}")
    if briefs:
        lines.append(
            "NEW ASSETS (you may use these in addition to any you already have): "
            + json.dumps(briefs, ensure_ascii=False)
        )
    ctx, res = run_builder(run_id, scene, "\n".join(lines), renderer=renderer, generate=generate)
    r = _report(ctx, scene, res, given=asset_ids)
    return _line(r) + ("\nNEEDS IMAGE: " + " | ".join(r["needs_image"]) if r["needs_image"] else "")


def ask(run_id, scene: str, question: str, *, generate=None) -> str:
    if not has_thread(run_id, scene):
        return (
            f"ERROR: slide {scene} has no builder memory yet (not built, or made from a template). "
            "Use slide_card / view_slide / look_slide."
        )
    _, res = run_builder(
        run_id,
        scene,
        f"QUESTION about slides/main/{scene}.html (answer in words; change, write and render NOTHING):\n{question}",
        renderer=None,
        generate=generate,
        readonly=True,
    )
    return res.text.strip() or "(no answer)"
