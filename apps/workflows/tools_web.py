"""Research/asset tools. Everything an agent gets back is short text; bytes never enter prompts."""

import json

from pydantic import BaseModel, Field

from apps.llm.structured import generate_model
from apps.services import clients
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import AssetError, register_image
from apps.workflows.events import emit


class SearchArgs(BaseModel):
    query: str
    max_results: int = Field(5, ge=1, le=10)


class ReadPageArgs(BaseModel):
    url: str
    goal: str = Field(description="What you need from this page; used to filter the content")


class ImageSearchArgs(BaseModel):
    query: str = Field(description='Concrete visual subject, e.g. "Tehran Milad Tower at night"')
    limit: int = Field(8, ge=3, le=12)


class AssetDownloadArgs(BaseModel):
    candidate_id: str = Field(description="id from image_search, like c3")
    caption: str = ""
    alt: str = ""


class PageDigest(BaseModel):
    relevant: bool
    summary: str
    facts: list[str] = []


def web_search(ctx: Ctx, a: SearchArgs):
    hits = clients.tavily_search(a.query, max_results=a.max_results)
    return ToolOutput(
        "\n".join(f"- {h['title']} | {h['url']}\n  {h['snippet'][:300]}" for h in hits)
        or "no results"
    )


def read_page(ctx: Ctx, a: ReadPageArgs):
    md = clients.firecrawl_scrape_markdown(a.url)
    if not md.strip():
        return ToolOutput("ERROR: page is empty or could not be read")
    digest = generate_model(
        "web_cleaner",
        [
            {
                "role": "system",
                "content": "You filter web pages. Keep only what serves the goal. "
                "Facts must be copied or tightly paraphrased, never invented.",
            },
            {"role": "user", "content": f"GOAL: {a.goal}\n\nPAGE (markdown):\n{md[:60_000]}"},
        ],
        PageDigest,
        run_id=ctx.run_id,
        agent=ctx.agent,
    )
    emit(ctx.run_id, "page", agent=ctx.agent, url=a.url, chars=len(md), relevant=digest.relevant)
    return ToolOutput(json.dumps(digest.model_dump(), ensure_ascii=False))


def image_search(ctx: Ctx, a: ImageSearchArgs):
    cands = clients.firecrawl_image_search(a.query, limit=a.limit)
    store = ctx.extra.setdefault("candidates", {})
    lines = []
    for c in cands:
        cid = f"c{len(store) + 1}"
        store[cid] = {**c.__dict__, "query": a.query}
        lines.append(f"{cid}: {c.title[:80]!r} {c.width}x{c.height} from {c.page_url[:80]}")
    return ToolOutput("\n".join(lines) or "no images found; try a different query")


def asset_download(ctx: Ctx, a: AssetDownloadArgs):
    cand = ctx.extra.get("candidates", {}).get(a.candidate_id)
    if not cand:
        return ToolOutput(f"ERROR: unknown candidate {a.candidate_id}. Call image_search first.")
    try:
        asset = register_image(
            ctx.run_id,
            ctx.workspace.root,
            cand["image_url"],
            page_url=cand["page_url"],
            query=cand["query"],
            caption=a.caption or cand["title"],
            alt=a.alt,
            found_by=ctx.agent,
        )
    except AssetError as exc:
        return ToolOutput(f"ERROR: {exc}. Pick another candidate.")
    emit(ctx.run_id, "asset", agent=ctx.agent, **asset.brief())
    return ToolOutput(json.dumps(asset.brief(), ensure_ascii=False))


WEB_TOOLS = [
    ToolSpec(
        "web_search",
        "Search the web (Tavily). Returns titles, URLs, snippets.",
        SearchArgs,
        web_search,
    ),
    ToolSpec(
        "read_page",
        "Read one URL; returns a goal-filtered digest, not the raw page.",
        ReadPageArgs,
        read_page,
    ),
]
IMAGE_TOOLS = [
    ToolSpec(
        "image_search",
        "Find candidate images via Firecrawl. Returns ids, NOT pixels.",
        ImageSearchArgs,
        image_search,
    ),
    ToolSpec(
        "asset_download",
        "Download a candidate into the job; returns its asset_id and "
        "metadata (size, aspect, dominant color, brightness).",
        AssetDownloadArgs,
        asset_download,
    ),
]
