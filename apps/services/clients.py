"""Thin wrappers around Tavily (SDK) and Firecrawl (REST). Key rotation lives in with_service_key()."""

import threading
import time
from dataclasses import dataclass

import httpx
from tavily import TavilyClient
from tavily import errors as te

from apps.services import config
from apps.services.keys import ServiceError, classify_http, with_service_key

FIRECRAWL_DEFAULT = "https://api.firecrawl.dev"
_FC_LOCK = threading.Lock()
_FC_LAST = 0.0
FIRECRAWL_MIN_GAP_S = 0.6


def _firecrawl_throttle():
    global _FC_LAST
    with _FC_LOCK:
        wait = _FC_LAST + FIRECRAWL_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _FC_LAST = time.monotonic()


def _tavily_error(exc: Exception) -> ServiceError:
    msg = str(exc)[:300]
    if isinstance(exc, te.UsageLimitExceededError):
        return ServiceError("quota", msg)
    if isinstance(exc, (te.InvalidAPIKeyError, te.ForbiddenError, te.MissingAPIKeyError)):
        return ServiceError("auth", msg)
    if isinstance(exc, te.TimeoutError):
        return ServiceError("server", msg)
    return ServiceError("bad_request", msg)


def _guard(fn, mapper):
    def wrapped(secret):
        try:
            return fn(secret)
        except ServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise mapper(exc) from exc

    return wrapped


@dataclass
class ImageCandidate:
    title: str
    image_url: str
    width: int | None
    height: int | None
    page_url: str


@dataclass
class Scrape:
    markdown: str
    links: list[str]
    status_code: int | None = None
    error: str = ""
    title: str = ""


def firecrawl_base() -> str:
    return config.base_url("firecrawl") or FIRECRAWL_DEFAULT


def firecrawl_post(secret: str, path: str, payload: dict, *, timeout: float = 60.0) -> dict:
    """POST {base}{path} and return `data`. The base keeps its path prefix (a gateway at /fc works)."""
    url = firecrawl_base() + path
    try:
        r = httpx.post(
            url,
            json=payload,
            timeout=timeout,
            headers={"Authorization": f"Bearer {secret}", "Content-Type": "application/json"},
        )
    except httpx.TimeoutException as exc:
        raise ServiceError("server", f"timeout: {type(exc).__name__}") from exc
    except httpx.HTTPError as exc:  # SSL/VPN/DNS: never crash a pipeline, image_finder catches it
        raise ServiceError("network", type(exc).__name__) from exc
    body = r.text[:300].replace(secret, "***")
    if r.status_code >= 400:
        retry = None
        try:
            retry = float(r.headers.get("retry-after"))
        except (TypeError, ValueError):
            pass
        raise ServiceError(
            classify_http(r.status_code, body), f"HTTP {r.status_code}: {body}", retry
        )
    try:
        data = r.json()
    except ValueError as exc:
        raise ServiceError("bad_request", f"not JSON: {body[:120]}") from exc
    if data.get("success") is False:
        raise ServiceError("bad_request", str(data.get("error") or body)[:300])
    return data.get("data") or {}


def tavily_search(
    query: str,
    *,
    max_results: int = 5,
    depth: str = "basic",
    topic: str = "general",
    start_date: str | None = None,
) -> list[dict]:
    def call(secret):
        kw = {"max_results": max_results, "search_depth": depth, "topic": topic}
        if start_date:
            kw["start_date"] = start_date
        r = TavilyClient(api_key=secret, api_base_url=config.base_url("tavily")).search(query, **kw)
        return [
            {
                "title": x.get("title", ""),
                "url": x["url"],
                "snippet": x.get("content", ""),
                "score": x.get("score"),
            }
            for x in r.get("results", [])
        ]

    return with_service_key("tavily", _guard(call, _tavily_error))


def firecrawl_web_search(query: str, *, limit: int = 5) -> list[dict]:
    def call(secret):
        _firecrawl_throttle()
        d = firecrawl_post(secret, "/v2/search", {"query": query, "limit": limit}, timeout=30)
        return [
            {"title": x.get("title") or "", "url": x["url"], "snippet": x.get("description") or ""}
            for x in (d.get("web") or [])
            if x.get("url")
        ]

    return with_service_key("firecrawl", call)


def firecrawl_image_search(query: str, *, limit: int = 8) -> list[ImageCandidate]:
    """Images come ONLY from Firecrawl (sources=images). Add 'imagesize:1920x1080' for HD."""

    def call(secret):
        _firecrawl_throttle()
        d = firecrawl_post(
            secret,
            "/v2/search",
            {"query": query, "limit": limit, "sources": ["images"]},
            timeout=30,
        )
        return [
            ImageCandidate(
                x.get("title") or "",
                x["imageUrl"],
                x.get("imageWidth"),
                x.get("imageHeight"),
                x.get("url") or "",
            )
            for x in (d.get("images") or [])
            if x.get("imageUrl")
        ]

    return with_service_key("firecrawl", call)


def firecrawl_scrape(
    url: str,
    *,
    want_links: bool = True,
    max_age_ms: int | None = None,
    only_main_content: bool = True,
) -> Scrape:
    def call(secret):
        _firecrawl_throttle()
        payload: dict = {
            "url": url,
            "formats": ["markdown", "links"] if want_links else ["markdown"],
            "onlyMainContent": only_main_content,
        }
        if max_age_ms is not None:
            payload["maxAge"] = max_age_ms
        d = firecrawl_post(secret, "/v2/scrape", payload, timeout=90)
        meta = d.get("metadata") or {}
        return Scrape(
            markdown=d.get("markdown") or "",
            links=[x for x in (d.get("links") or []) if isinstance(x, str)],
            status_code=meta.get("statusCode"),
            error=str(meta.get("error") or ""),
            title=str(meta.get("title") or ""),
        )

    return with_service_key("firecrawl", call)


def firecrawl_scrape_markdown(url: str, *, only_main_content: bool = True) -> str:
    return firecrawl_scrape(url, want_links=False, only_main_content=only_main_content).markdown
