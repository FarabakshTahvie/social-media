"""Image finder workflow (standalone + reusable): query -> Firecrawl image search -> rank ->
safe download -> vision pick. Images come ONLY from Firecrawl.

Deterministic pipeline (not a free-roaming agent), so cost and behaviour are predictable:
  1. expand   one cheap LLM call turns the need into 2-3 search queries (EN + original language)
  2. search   Firecrawl image search for every query (key rotation via ServiceKey)
  3. rank     drop tiny/duplicate images, prefer size and an aspect ratio that fits the purpose
  4. download top-K through register_image (SSRF guard, size cap, Pillow, dedupe) -> asset_id
  5. choose   ONE vision call looks at a numbered contact sheet of the K images and picks the best
              (or rejects all). If vision is unavailable we fall back to the top-ranked image.
Used standalone (workflow 'image_finder') or as a subgraph node of any bigger graph.
"""

import math
import operator
from functools import wraps
from pathlib import Path
from typing import Annotated, Literal, TypedDict
from urllib.parse import urlparse

from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.services import clients
from apps.services.keys import NoKeyAvailable, ServiceError
from apps.workflows import runner
from apps.workflows.assets import AssetError, image_data_url, register_image
from apps.workflows.events import emit
from apps.workflows.registry import register

MIN_SIDE = 600  # px; smaller images look bad on a 1080-wide slide
TARGET_ASPECT = {"hero": 1.5, "inline": 1.3}
POOL = 16  # چند کاندیدای رتبه‌بندی‌شده برای دانلود در نظر گرفته می‌شود
BLOCKED_SUFFIXES = (
    "lookaside.instagram.com",
    "lookaside.fbsbx.com",
    "alamy.com",
    "alamyimages.com",
    "shutterstock.com",
    "gettyimages.com",
    "istockphoto.com",
    "dreamstime.com",
    "123rf.com",
    "depositphotos.com",
    "adobestock.com",
    "stock.adobe.com",
)
EXPAND = (
    "You write web image-search queries. Given a visual need, return 2-3 queries: the first "
    "in English (most reliable for image search), the second in the need's own language, "
    "the third more specific (place, object, angle). Short, concrete, no quotes."
)
PICK = (
    "You choose a photo for a slide. The image is a contact sheet of numbered candidates. "
    "Pick the number that best matches the need: correct subject, sharp, no watermark, no text "
    "overlay, no collage/screenshot. best=0 if none is acceptable."
)


class Need(BaseModel):
    key: str  # usually the scene id
    query: str
    purpose: Literal["hero", "background", "inline"] = "hero"


class QueryPlan(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=4)


class Pick(BaseModel):
    best: int = Field(ge=0, description="1-based index on the sheet, 0 = none acceptable")
    reason: str = ""


# ------------------------------------------------------------------ pure helpers
def target_aspect(purpose: str, canvas: dict | None) -> float:
    if purpose == "background" and canvas and canvas.get("height"):
        return canvas["width"] / canvas["height"]
    return TARGET_ASPECT.get(purpose, 1.5)


def score(c, purpose: str, canvas: dict | None) -> float | None:
    """None = reject. Higher is better. Unknown dimensions are allowed but ranked low."""
    if not c.width or not c.height:
        return -0.5
    if min(c.width, c.height) < MIN_SIDE:
        return None
    aspect = c.width / c.height
    return min(c.width, 2400) / 2400 - 0.6 * abs(math.log(aspect / target_aspect(purpose, canvas)))


def blocked(c) -> bool:
    for u in (c.image_url, c.page_url):
        host = (urlparse(u or "").hostname or "").lower()
        if any(host == s or host.endswith("." + s) for s in BLOCKED_SUFFIXES):
            return True
    return False


def rank(cands: list, purpose: str, canvas: dict | None, limit: int = 4) -> list:
    seen, scored = set(), []
    for c in cands:
        if c.image_url in seen or blocked(c):
            continue
        seen.add(c.image_url)
        s = score(c, purpose, canvas)
        if s is not None:
            scored.append((s, c))
    scored.sort(key=lambda t: -t[0])  # stable: equal scores keep search order
    return [c for _, c in scored[:limit]]


def numbered_sheet(paths: list[Path], out: Path, cell: int = 420) -> Path:
    """Contact sheet with a big number on each thumbnail, for ONE vision call."""
    cols = min(3, len(paths))
    rows = -(-len(paths) // cols)
    sheet = Image.new("RGB", (cols * (cell + 10) + 10, rows * (cell + 10) + 10), "#1a1a1a")
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell, cell))
        x, y = 10 + (i % cols) * (cell + 10), 10 + (i // cols) * (cell + 10)
        sheet.paste(im, (x, y))
        draw.rectangle((x, y, x + 56, y + 56), fill="#000000")
        draw.text((x + 8, y + 4), str(i + 1), fill="#ffffff", font_size=44)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=85)
    return out


# ------------------------------------------------------------------ pipeline steps
def expand_queries(need: Need, run_id) -> list[str]:
    try:
        plan = generate_model(
            "image_query",
            [
                {"role": "system", "content": EXPAND},
                {"role": "user", "content": f"Need ({need.purpose}): {need.query}"},
            ],
            QueryPlan,
            run_id=run_id,
            agent=f"image_finder:{need.key}",
        )
        qs = [q.strip() for q in plan.queries if q.strip()]
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        qs = []
    return list(dict.fromkeys([need.query, *qs]))[:4]  # the original wording is always tried


def gather(queries: list[str], per_query: int = 8) -> tuple[list, list[str]]:
    found, errors = [], []
    for q in queries:
        try:
            found += clients.firecrawl_image_search(q, limit=per_query)
        except (NoKeyAvailable, ServiceError) as exc:
            errors.append(f"{q!r}: {exc}"[:200])
    return found, errors


def choose(
    need: Need, assets: list, root: Path, run_id, verify: bool
) -> tuple[object | None, bool, str]:
    """-> (asset or None, verified, reason)."""
    if not verify:
        return assets[0], False, "vision check disabled"
    sheet = numbered_sheet(
        [root / a.path for a in assets], root / "renders" / "finder" / f"{need.key}.jpg"
    )
    emit(run_id, "render", agent="image_finder", path=sheet.relative_to(root).as_posix(), issues=[])
    try:
        pick = generate_model(
            "vision",
            [
                {"role": "system", "content": PICK},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Need ({need.purpose}): {need.query}\nCandidates: 1..{len(assets)}",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_data_url(sheet, max_side=1400)},
                        },
                    ],
                },
            ],
            Pick,
            run_id=run_id,
            agent=f"image_finder:{need.key}",
        )
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        return assets[0], False, "vision unavailable: used the top-ranked image"
    if pick.best == 0 or pick.best > len(assets):
        return None, True, f"vision rejected all candidates: {pick.reason}"
    return assets[pick.best - 1], True, pick.reason


def find_one(
    need: Need,
    *,
    run_id,
    root: Path,
    canvas: dict | None = None,
    max_candidates: int = 4,
    verify: bool = True,
) -> dict:
    report = {
        "key": need.key,
        "status": "ok",
        "asset_id": None,
        "alternates": [],
        "verified": False,
        "reason": "",
        "queries": [],
        "candidates": 0,
        "downloaded": 0,
        "problems": [],
    }
    report["queries"] = expand_queries(need, run_id)
    cands, errors = gather(report["queries"])
    report["candidates"], report["problems"] = len(cands), errors
    ranked = rank(cands, need.purpose, canvas, POOL)
    if not ranked:
        report["status"] = "none_found"
        return report

    assets = []
    for c in ranked:
        if len(assets) >= max_candidates:
            break
        try:
            a = register_image(
                run_id,
                root,
                c.image_url,
                page_url=c.page_url,
                query=need.query,
                caption=c.title,
                found_by=f"image_finder:{need.key}",
            )
        except AssetError as exc:
            report["problems"].append(f"{c.image_url[:80]}: {exc}")
            continue
        if a.asset_id not in [x.asset_id for x in assets]:
            assets.append(a)
    report["downloaded"] = len(assets)
    if not assets:
        report["status"] = "download_failed"
        return report

    best, report["verified"], report["reason"] = choose(need, assets, root, run_id, verify)
    for a in assets:
        emit(
            run_id,
            "asset",
            agent="image_finder",
            chosen=bool(best and a.pk == best.pk),
            **a.brief(),
        )
    if best is None:
        report["status"] = "rejected"
        return report
    report["asset_id"] = best.asset_id
    report["alternates"] = [a.asset_id for a in assets if a.pk != best.pk]
    return report


# ------------------------------------------------------------------ graph (subgraph-friendly)
def merge_asset_maps(a: dict, b: dict) -> dict:
    """key -> [asset_id]; parallel finders append, nothing is overwritten."""
    out = {k: list(v) for k, v in (a or {}).items()}
    for k, v in (b or {}).items():
        out[k] = out.get(k, []) + [x for x in v if x not in out.get(k, [])]
    return out


class FState(TypedDict, total=False):
    needs: list[dict]  # [{key, query, purpose}]
    canvas: dict
    assets: Annotated[dict, merge_asset_maps]  # key -> [asset_id]
    find_reports: Annotated[list[dict], operator.add]
    result: dict  # only set when the graph runs standalone


def _node(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _fan(state: FState):
    needs = state.get("needs") or []
    if not needs:
        return END
    return [Send("find_one", {"need": n, "canvas": state.get("canvas") or {}}) for n in needs]


@_node
def _find_one(payload: dict, config):
    run_id = config["configurable"]["run_id"]
    need = Need.model_validate(payload["need"])
    try:
        report = find_one(
            need,
            run_id=run_id,
            root=runner.workspace_root(run_id),
            canvas=payload["canvas"],
        )
    except Exception as exc:  # noqa: BLE001
        report = {
            "key": need.key,
            "status": "error",
            "asset_id": None,
            "alternates": [],
            "verified": False,
            "reason": "",
            "queries": [],
            "candidates": 0,
            "downloaded": 0,
            "problems": [router.scrub(f"{type(exc).__name__}: {exc}"[:200])],
        }
    emit(run_id, "find", agent="image_finder", **report)
    return {
        "assets": {report["key"]: [report["asset_id"]] if report["asset_id"] else []},
        "find_reports": [report],
    }


def _finish(state: FState):
    return {"result": {"assets": state.get("assets", {}), "reports": state.get("find_reports", [])}}


def build_graph(checkpointer=None, standalone: bool = False):
    g = StateGraph(FState)
    g.add_node("find_one", _find_one)
    g.add_conditional_edges(START, _fan, ["find_one", END])
    if standalone:
        g.add_node("finish", _finish)
        g.add_edge("find_one", "finish")
        g.add_edge("finish", END)
    else:  # as a subgraph the parent owns `result`
        g.add_edge("find_one", END)
    return g.compile(checkpointer=checkpointer)


register("image_finder")(lambda checkpointer: build_graph(checkpointer, standalone=True))
