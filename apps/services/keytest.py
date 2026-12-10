"""Real (but cheap) test calls for service keys: Tavily (SDK) and Firecrawl (REST)."""

from tavily import TavilyClient

from apps.services import config
from apps.services.clients import _tavily_error, firecrawl_post
from apps.services.keys import ServiceError


def test_service_key(key) -> dict:
    """One real, cheap call with THIS key. Costs 1 credit."""
    try:
        if key.service == "tavily":
            TavilyClient(api_key=key.secret, api_base_url=config.base_url("tavily")).search(
                "ping", max_results=1
            )
        else:
            firecrawl_post(key.secret, "/v2/search", {"query": "ping", "limit": 1}, timeout=30)
    except ServiceError as e:
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    except Exception as exc:  # noqa: BLE001
        e = (
            _tavily_error(exc)
            if key.service == "tavily"
            else ServiceError("unknown", type(exc).__name__)
        )
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    return {"ok": True, "model": key.service, "tokens": 1}
