"""Workflow `skill_author`: slides the user liked -> a reusable, VERIFIED, versioned skill.

  collect  read the chosen slides (HTML + render + the assets they use) from the source run
  author   per slide (parallel): LLM turns the HTML into a Django template + data, we render it
           and compare with the original picture; wrong? the difference goes back to the LLM
           (max 3 tries). A template that cannot reproduce the slide is NOT saved.
  approval the user sees original vs reproduced for every slide, and approves or rejects
  save     templates + data + assets (+ logos the user asked for) + SKILL.md + examples -> v1

The interview (what to keep, what varies, required elements, logos) is validated BEFORE this runs
(SkillInterview), so the author never has to guess what is important.
"""

import json
import operator
import re
import uuid
from functools import wraps
from typing import Annotated, Literal, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from pydantic import BaseModel, Field, field_validator, model_validator

from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows import render, render_config, runner, skill_runtime, skills
from apps.workflows.events import emit
from apps.workflows.models import Asset, Upload
from apps.workflows.registry import register
from apps.workflows.slide_lint import lint_slide
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake
MAX_TRIES = 3

PROMPT = """You turn ONE finished slide (HTML) into a reusable Django template.
Rules:
- The layout, CSS, classes and structure stay IDENTICAL. Change only what is listed as VARIABLE.
- Everything listed as KEEP must stay byte-for-byte; REQUIRED elements must remain present.
- Variable text becomes {{ slot }}; repeated items become {% for item in items %}; a per-item image becomes
  {{ assets|get:item.key }}; a fixed image becomes {{ assets.<key> }} using ONLY the asset keys listed.
- `data` must hold the ORIGINAL slide's values so that rendering template+data reproduces the original picture.
- Auto-escaping is on. No scripts, no hot-linked images. Return template_html, data, slots, description."""


class Slot(BaseModel):
    key: str
    description: str = ""


class TemplateDraft(BaseModel):
    template_html: str
    data: dict = {}
    slots: list[Slot] = []
    description: str = ""


class LogoInput(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{1,30}$")
    name: str
    asset_id: str | None = None  # a registry asset of the source run (e.g. found by image_finder)
    upload: str | None = (
        None  # a file the user uploaded in the panel (name inside MEDIA_ROOT/uploads)
    )

    @model_validator(mode="after")
    def _one_source(self):
        if bool(self.asset_id) == bool(self.upload):
            raise ValueError("give exactly one of asset_id / upload for a logo")
        return self


class SkillInterview(BaseModel):
    """What the Orchestrator must learn from the user BEFORE a skill is made."""

    liked: str = Field(
        min_length=3, description="What they liked about these slides, in their words"
    )
    keep: list[str] = []
    vary: list[str] = []
    must_include: list[str] = []
    logos: list[LogoInput] = []
    mode: Literal["strict", "flexible"] = "flexible"
    notes: str = ""

    @model_validator(mode="after")
    def _asked(self):
        if not self.keep and not self.vary:
            raise ValueError(
                "ask the user what must stay fixed and what changes before creating a skill"
            )
        return self


class AuthorInput(BaseModel):
    source_run_id: uuid.UUID
    scenes: list[str] = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    name: str
    description: str
    interview: SkillInterview

    @field_validator("scenes")
    @classmethod
    def _ids(cls, v):
        if any(not re.fullmatch(r"[a-z0-9_-]{1,24}", s) for s in v):
            raise ValueError("invalid scene id")
        return v


class State(TypedDict, total=False):
    request: dict
    items: list[dict]
    drafts: Annotated[list[dict], operator.add]
    result: dict


def _node(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _src(req: dict) -> Workspace:
    return Workspace(
        runner.workspace_root(req["source_run_id"]),
        SCOPES["builder"],
        settings.WORKSPACE_MAX_TEXT_BYTES,
    )


def collect_items(req: dict) -> list[dict]:
    ws = _src(req)
    items = []
    for sid in req["scenes"]:
        html_rel, png_rel = f"slides/main/{sid}.html", f"renders/main/{sid}.png"
        html_p, png_p = ws.root / html_rel, ws.root / png_rel
        if not html_p.exists() or not png_p.exists():
            raise ValueError(f"scene {sid!r} needs both slides/main/{sid}.html and its render")
        html = html_p.read_text(encoding="utf-8")
        ids = sorted(set(re.findall(r"img_\w+", html)))
        assets = {
            a.asset_id: a.path
            for a in Asset.objects.filter(run_id=req["source_run_id"], asset_id__in=ids)
        }
        items.append({"scene": sid, "html": html, "png": png_rel, "assets": assets})
    return items


def verify_draft(
    draft: TemplateDraft, *, item: dict, req: dict, canvas: dict, renderer
) -> tuple[float, list[str]]:
    """Render template+data into slides/_verify/ (same folder depth as the original) and compare."""
    ws = _src(req)
    asset_map = {
        k: f"../../{path}" for k, path in item["assets"].items()
    }  # asset_id -> same relative path
    problems: list[str] = []
    try:
        html = skills.render_text(draft.template_html, draft.data, asset_map)
    except Exception as exc:  # noqa: BLE001  (template syntax errors etc. go back to the LLM)
        return 1.0, [f"template error: {type(exc).__name__}: {str(exc)[:200]}"]
    mode, allowed_hosts = render_config.get_policy()
    problems += lint_slide(
        html,
        set(item["assets"].values()),
        allowed_hosts=allowed_hosts,
        network=mode,
    )
    rel = f"slides/_verify/{item['scene']}.html"
    ws.write(rel, html, overwrite=True)
    out_rel = f"renders/_verify/{item['scene']}.png"
    rep = renderer(ws.root, rel, out_rel, width=canvas["width"], height=canvas["height"])
    problems += list(rep.issues)
    return skills.image_distance(ws.root / item["png"], ws.root / out_rel), problems


def draft_for(item: dict, req: dict, run_id, canvas: dict, renderer=None, generate=None) -> dict:
    renderer = renderer or RENDERER
    iv = req["interview"]
    bundle = skill_runtime.for_run(run_id, "skill_author")
    brief = (
        f"VARIABLE: {iv['vary']}\nKEEP (verbatim): {iv['keep']}\nREQUIRED: {iv['must_include']}\n"
        f"MODE: {iv['mode']}\nNOTES: {iv['notes']}\nASSET KEYS (use exactly these): {sorted(item['assets'])}\n\n"
        f"SLIDE HTML:\n{item['html']}"
    )
    messages = [
        {"role": "system", "content": PROMPT + bundle.system},
        {"role": "user", "content": brief},
    ]
    best = {
        "scene": item["scene"],
        "ok": False,
        "distance": 1.0,
        "problems": ["no attempt succeeded"],
        "draft": None,
        "tries": 0,
    }
    attempts = 0
    for attempt in range(1, MAX_TRIES + 1):
        attempts = attempt
        try:
            draft = generate_model(
                "skill_author",
                messages,
                TemplateDraft,
                run_id=run_id,
                agent=f"skill_author:{item['scene']}",
                generate=generate,
            )
        except StructuredOutputError as exc:
            best["problems"], best["tries"] = [str(exc)[:200]], attempt
            break
        dist, problems = verify_draft(draft, item=item, req=req, canvas=canvas, renderer=renderer)
        ok = dist <= skills.DISTANCE_OK and not problems
        if ok or dist < best["distance"]:
            best = {
                "scene": item["scene"],
                "ok": ok,
                "distance": round(dist, 4),
                "problems": problems,
                "draft": draft.model_dump(),
                "tries": attempt,
            }
        emit(
            run_id,
            "skill_try",
            agent=f"skill_author:{item['scene']}",
            scene=item["scene"],
            attempt=attempt,
            distance=round(dist, 4),
            ok=ok,
            problems=problems[:5],
        )
        if ok:
            break
        messages += [
            {"role": "assistant", "content": json.dumps(draft.model_dump(), ensure_ascii=False)},
            {
                "role": "user",
                "content": f"Rendering your template reproduced the slide with difference {dist:.3f} "
                f"(must be <= {skills.DISTANCE_OK}). Problems: {problems or 'none listed'}. "
                "Fix the template/data so it renders the ORIGINAL slide exactly. Reply with JSON only.",
            },
        ]
    best["tries"] = attempts  # how many tries were actually spent (not which one scored best)
    return best


def _canvas(req: dict) -> dict:
    p = runner.workspace_root(req["source_run_id"]) / "canvas.json"
    return (
        json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"width": 1080, "height": 1350}
    )


@_node
def collect(state: State, config):
    req = AuthorInput.model_validate(state["request"]).model_dump(mode="json")
    return {"request": req, "items": collect_items(req)}


def fan(state: State):
    return [Send("author_scene", {"item": i, "request": state["request"]}) for i in state["items"]]


@_node
def author_scene(payload: dict, config):
    run_id = config["configurable"]["run_id"]
    req = payload["request"]
    return {"drafts": [draft_for(payload["item"], req, run_id, _canvas(req))]}


def approval(state: State):
    req = state["request"]
    drafts = sorted(state.get("drafts", []), key=lambda d: d["scene"])
    images = []
    for d in drafts:
        images += [
            {
                "run_id": req["source_run_id"],
                "path": f"renders/main/{d['scene']}.png",
                "caption": f"{d['scene']}: original",
            },
            {
                "run_id": req["source_run_id"],
                "path": f"renders/_verify/{d['scene']}.png",
                "caption": f"{d['scene']}: reproduced from the template (difference {d['distance']})",
            },
        ]
    decision = interrupt(
        {
            "kind": "approve_skill",
            "name": req["name"],
            "slug": req["slug"],
            "images": images,
            "scenes": [
                {k: d[k] for k in ("scene", "ok", "distance", "problems", "tries")} for d in drafts
            ],
        }
    )
    if not decision.get("approved"):
        return Command(
            goto=END,
            update={"result": {"status": "rejected", "reason": decision.get("reason", "")}},
        )
    return Command(goto="save")


def _logo_bytes(req: dict, logo: dict) -> tuple[str, bytes]:
    if logo.get("asset_id"):
        a = Asset.objects.get(run_id=req["source_run_id"], asset_id=logo["asset_id"])
        return a.path, (runner.workspace_root(req["source_run_id"]) / a.path).read_bytes()
    val = logo["upload"]
    try:
        uid = uuid.UUID(str(val))
    except ValueError:
        uid = None
    if uid is not None:
        up = Upload.objects.filter(pk=uid).first()
        if not up or not up.abspath().is_file():
            raise skills.SkillError(f"upload {val!r} not found")
        return up.original_name, up.abspath().read_bytes()
    p = (settings.MEDIA_ROOT / "uploads" / val).resolve()
    if not p.is_relative_to((settings.MEDIA_ROOT / "uploads").resolve()) or not p.is_file():
        raise skills.SkillError(f"upload {val!r} not found")
    return p.name, p.read_bytes()


@_node
def save(state: State, config):
    req = state["request"]
    root = runner.workspace_root(req["source_run_id"])
    good = [d for d in state.get("drafts", []) if d["ok"]]
    bad = [d["scene"] for d in state.get("drafts", []) if not d["ok"]]
    if not good:
        return {
            "result": {
                "status": "failed",
                "excluded": bad,
                "reason": "no slide could be reproduced",
            }
        }
    items = {i["scene"]: i for i in state["items"]}
    assets, templates, examples = {}, {}, {}
    for d in good:
        item = items[d["scene"]]
        for aid, path in item["assets"].items():
            fname = path.rsplit("/", 1)[-1]
            assets[aid] = {"filename": fname, "bytes": (root / path).read_bytes(), "label": aid}
        draft = TemplateDraft.model_validate(d["draft"])
        templates[d["scene"]] = {
            "html": draft.template_html,
            "data": draft.data,
            "description": draft.description,
            "slots": [s.model_dump() for s in draft.slots],
        }
        examples[d["scene"]] = root / item["png"]
    for logo in req["interview"]["logos"]:
        fname, data = _logo_bytes(req, logo)
        assets[logo["key"]] = {"filename": fname, "bytes": data, "label": logo["name"]}
    design_p = root / "slide-kit" / "design.json"
    version = skills.create_skill(
        req["slug"],
        req["name"],
        req["description"],
        templates=templates,
        assets=assets,
        design=json.loads(design_p.read_text(encoding="utf-8")) if design_p.exists() else {},
        interview=req["interview"],
        source_run=req["source_run_id"],
        examples=examples,
    )
    skills.set_status(version, "approved")  # the user already approved it in the interrupt above
    emit(
        config["configurable"]["run_id"],
        "skill_saved",
        slug=req["slug"],
        version=1,
        templates=sorted(templates),
    )
    return {
        "result": {
            "status": "saved",
            "skill": req["slug"],
            "version": 1,
            "templates": sorted(templates),
            "excluded": bad,
        }
    }


def build_graph(checkpointer=None):
    g = StateGraph(State)
    g.add_node("collect", collect)
    g.add_node("author_scene", author_scene)
    g.add_node("approval", approval, destinations=("save", END))
    g.add_node("save", save)
    g.add_edge(START, "collect")
    g.add_conditional_edges("collect", fan, ["author_scene"])
    g.add_edge("author_scene", "approval")
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer)


register("skill_author")(build_graph)
