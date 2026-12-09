"""Thin wrappers around Tavily and Firecrawl. Key rotation lives in with_service_key()."""

import threading
import time
from dataclasses import dataclass

from firecrawl import Firecrawl
from firecrawl.v2.utils import error_handler as fe
from tavily import TavilyClient
from tavily import errors as te

from apps.services import config
from apps.services.keys import ServiceError, with_service_key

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


def _firecrawl_error(exc: Exception) -> ServiceError:
    msg = str(exc)[:300]
    if isinstance(exc, fe.RateLimitError):
        return ServiceError("rate_limit", msg)
    if isinstance(exc, fe.PaymentRequiredError):
        return ServiceError("quota", msg)
    if isinstance(exc, fe.UnauthorizedError):
        return ServiceError("auth", msg)
    if isinstance(exc, (fe.InternalServerError, fe.RequestTimeoutError)):
        return ServiceError("server", msg)
    return ServiceError("bad_request", msg)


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


def tavily_search(
    query: str, *, max_results: int = 5, depth: str = "basic", topic: str = "general"
) -> list[dict]:
    def call(secret):
        r = TavilyClient(api_key=secret, api_base_url=config.base_url("tavily")).search(
            query, max_results=max_results, search_depth=depth, topic=topic
        )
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
        r = Firecrawl(api_key=secret, api_url=config.base_url("firecrawl")).search(
            query, limit=limit
        )
        return [
            {
                "title": getattr(x, "title", "") or "",
                "url": x.url,
                "snippet": getattr(x, "description", "") or "",
            }
            for x in (r.web or [])
        ]

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))


def firecrawl_image_search(query: str, *, limit: int = 8) -> list[ImageCandidate]:
    """Images come ONLY from Firecrawl (sources=['images']). Add 'imagesize:1920x1080' for HD."""

    def call(secret):
        _firecrawl_throttle()
        r = Firecrawl(api_key=secret, api_url=config.base_url("firecrawl")).search(
            query, sources=["images"], limit=limit
        )
        return [
            ImageCandidate(x.title or "", x.image_url, x.image_width, x.image_height, x.url or "")
            for x in (r.images or [])
            if x.image_url
        ]

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))


def firecrawl_scrape_markdown(url: str, *, only_main_content: bool = True) -> str:
    def call(secret):
        _firecrawl_throttle()
        doc = Firecrawl(api_key=secret, api_url=config.base_url("firecrawl")).scrape(
            url, formats=["markdown"], only_main_content=only_main_content
        )
        return doc.markdown or ""

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))
