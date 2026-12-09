"""Real (but cheap) test calls for service keys: Tavily and Firecrawl."""

from firecrawl import Firecrawl
from tavily import TavilyClient

from apps.services import config
from apps.services.clients import _firecrawl_error, _tavily_error
from apps.services.keys import ServiceError


def test_service_key(key) -> dict:
    """One real, cheap call with THIS key. Costs 1 credit."""
    try:
        if key.service == "tavily":
            TavilyClient(api_key=key.secret, api_base_url=config.base_url("tavily")).search(
                "ping", max_results=1
            )
        else:
            Firecrawl(api_key=key.secret, api_url=config.base_url("firecrawl")).search(
                "ping", limit=1
            )
    except ServiceError as e:
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    except Exception as exc:  # noqa: BLE001 - every SDK error becomes a normalized ServiceError
        e = (_tavily_error if key.service == "tavily" else _firecrawl_error)(exc)
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    return {"ok": True, "model": key.service, "tokens": 1}
