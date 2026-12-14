"""The image agent: finds, compares and describes photos. It keeps its own conversation for the project."""

from typing import Literal

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows import image_finder, prompts, runner, skill_runtime
from apps.workflows.agent_loop import IMAGES_BUILDER, Ctx, ToolOutput, ToolSpec, run_agent
from apps.workflows.assets import AssetError, register_image
from apps.workflows.events import emit
from apps.workflows.guards import guarded
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL, asset_line
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "image_agent"
AGENT = "image"
THREAD = "image"
MAX_STEPS = 14
FINALIZE = (
    "Stop calling tools. Write your report now (at most 8 lines): chosen asset_ids with what is in them, "
    "where the calm space is, and what you could not find."
)


class SearchArgs(BaseModel):
    query: str = Field(description="Concrete visual subject. English usually works best.")
    purpose: Literal["hero", "background", "inline"] = "hero"
    count: int = Field(4, ge=1, le=6, description="How many candidates to download")


class CompareArgs(BaseModel):
    asset_ids: list[str] = Field(min_length=2, max_length=6)


class DescribeArgs(BaseModel):
    asset_id: str
    note: str = Field(
        max_length=300,
        description="What the picture shows, where the calm empty space is, which role it fits",
    )


def search_images(ctx: Ctx, a: SearchArgs) -> ToolOutput:
    out = Run.objects.filter(pk=ctx.run_id).values_list("output", flat=True).first() or {}
    canvas = (out.get("scenario") or {}).get("canvas")
    found, problems = image_finder.gather([a.query], per_query=10)
    ranked = image_finder.rank(found, a.purpose, canvas, image_finder.POOL)
    assets: list[Asset] = []
    for c in ranked:
        if len(assets) >= a.count:
            break
        try:
            asset = register_image(
                ctx.run_id,
                ctx.workspace.root,
                c.image_url,
                page_url=c.page_url,
                query=a.query,
                caption=c.title,
                found_by="image_agent",
            )
        except AssetError as exc:
            problems.append(f"{c.image_url[:60]}: {exc}")
            continue
        if asset.asset_id not in {x.asset_id for x in assets}:
            assets.append(asset)
            emit(ctx.run_id, "asset", agent=ctx.agent, chosen=False, **asset.brief())
    if not assets:
        return ToolOutput(
            f"no usable image for {a.query!r} ({len(found)} candidates). "
            f"Problems: {problems[:3]}. Try another query."
        )
    tail = f"\n(skipped: {problems[:2]})" if problems else ""
    return ToolOutput("\n".join(asset_line(x) for x in assets) + tail)


def compare_images(ctx: Ctx, a: CompareArgs) -> ToolOutput:
    by = {x.asset_id: x for x in Asset.objects.filter(run_id=ctx.run_id, asset_id__in=a.asset_ids)}
    missing = [i for i in a.asset_ids if i not in by]
    if missing:
        return ToolOutput(f"ERROR: unknown asset ids {missing}")
    if any(by[i].mime == "image/svg+xml" or by[i].mime.startswith("video/") for i in a.asset_ids):
        return ToolOutput(
            "ERROR: SVG logos and videos cannot be compared on a sheet; use list_assets"
        )
    paths = [ctx.workspace.root / by[i].path for i in a.asset_ids]
    sheet = image_finder.numbered_sheet(
        paths, ctx.workspace.root / "renders" / "finder" / "compare.jpg"
    )
    legend = ", ".join(f"{n}={i}" for n, i in enumerate(a.asset_ids, 1))
    return ToolOutput(f"numbered sheet ({legend})", [sheet])


def describe_asset(ctx: Ctx, a: DescribeArgs) -> ToolOutput:
    n = Asset.objects.filter(run_id=ctx.run_id, asset_id=a.asset_id).update(alt=a.note)
    return ToolOutput("saved" if n else f"ERROR: unknown asset {a.asset_id}")


TOOLS = [
    ToolSpec(
        "search_images",
        "Search the web for images and download the best candidates; returns asset_ids with facts (no pixels).",
        SearchArgs,
        search_images,
    ),
    ToolSpec(
        "compare_images",
        "One numbered sheet of 2-6 downloaded images, to choose between them in one look.",
        CompareArgs,
        compare_images,
    ),
    ToolSpec(
        "describe_asset",
        "Save a short note about an image. Builders and the Orchestrator will read it.",
        DescribeArgs,
        describe_asset,
    ),
    LIST_ASSETS_TOOL,
    VIEW_TOOL,
    LOOK_TOOL,
]


def run_image_agent(
    run_id,
    request: str,
    *,
    generate=None,
    agent: str = AGENT,
    thread: str = THREAD,
    system: str = prompts.IMAGE_AGENT,
    role: str = "",
) -> str:
    """One request to an image agent; its thread continues from its previous requests.

    The slide team's agent is the default (agent and thread "image"). The article writer has its own
    ("writer-image", role "writer_image" for its skills).
    """
    bundle = skill_runtime.for_run(run_id, role) if role else skill_runtime.Bundle()
    ctx = Ctx(
        run_id,
        agent,
        Workspace(
            runner.workspace_root(run_id), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate, "skills": bundle.allowed},
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=system + bundle.system,
        task=request,
        tools=[*TOOLS, *bundle.tools],
        thread=thread,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate),
        finalize=FINALIZE,
        images=IMAGES_BUILDER,
    )
    return res.text.strip() or "(the image agent gave no report)"
