from apps.services import clients
from apps.services.keys import NoKeyAvailable, ServiceError

RESULTS_PER_QUERY = 8


class SearchError(Exception):
    pass


def run_query(query: str, *, start_date: str | None = None, kind: str = "web") -> list[dict]:
    topic = "news" if kind == "news" else "general"
    try:
        return clients.tavily_search(
            query, max_results=RESULTS_PER_QUERY, topic=topic, start_date=start_date
        )
    except (NoKeyAvailable, ServiceError) as tavily_exc:
        try:
            return clients.firecrawl_web_search(query, limit=RESULTS_PER_QUERY)
        except (NoKeyAvailable, ServiceError) as fc_exc:
            raise SearchError(f"{tavily_exc}; {fc_exc}") from fc_exc
