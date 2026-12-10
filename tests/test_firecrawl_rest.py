import httpx
import pytest

from apps.services import clients
from apps.services.keys import ServiceError
from apps.services.keytest import test_service_key as service_key_test
from apps.services.models import ServiceConfig, ServiceKey

pytestmark = pytest.mark.django_db


@pytest.fixture
def fc(monkeypatch):
    ServiceConfig.objects.update_or_create(
        slug="firecrawl", defaults={"name": "Firecrawl", "base_url": "https://gw.example/fc/"}
    )
    ServiceKey.objects.create(service="firecrawl", label="k1", secret="fc-secret-123456")
    monkeypatch.setattr(clients, "FIRECRAWL_MIN_GAP_S", 0)
    calls = []

    def install(status=200, payload=None, resp_headers=None, exc=None):
        def fake(url, *, json=None, timeout=None, headers=None):
            calls.append({"url": url, "json": json, "auth": headers["Authorization"]})
            if exc:
                raise exc
            return httpx.Response(
                status,
                json=payload or {},
                headers=resp_headers or {},
                request=httpx.Request("POST", url),
            )

        monkeypatch.setattr(clients.httpx, "post", fake)

    return calls, install


def test_image_search_keeps_gateway_prefix_and_parses(fc):
    calls, install = fc
    install(
        payload={
            "success": True,
            "data": {
                "images": [
                    {
                        "title": "t",
                        "imageUrl": "https://i.example/a.jpg",
                        "imageWidth": 1600,
                        "imageHeight": 900,
                        "url": "https://p.example",
                    }
                ]
            },
        }
    )
    out = clients.firecrawl_image_search("tehran", limit=3)
    assert calls[0]["url"] == "https://gw.example/fc/v2/search"
    assert calls[0]["auth"] == "Bearer fc-secret-123456" and calls[0]["json"]["sources"] == [
        "images"
    ]
    assert out[0].image_url == "https://i.example/a.jpg" and out[0].width == 1600


def test_scrape_returns_markdown(fc):
    calls, install = fc
    install(payload={"success": True, "data": {"markdown": "# hi"}})
    assert clients.firecrawl_scrape_markdown("https://x.example") == "# hi"
    assert calls[0]["url"].endswith("/fc/v2/scrape") and calls[0]["json"]["onlyMainContent"] is True


@pytest.mark.parametrize("status,kind", [(429, "rate_limit"), (402, "quota"), (401, "auth")])
def test_http_errors_map_to_service_kinds(fc, status, kind):
    calls, install = fc
    install(status=status, payload={"error": "x"}, resp_headers={"retry-after": "7"})
    with pytest.raises(ServiceError) as e:
        clients.firecrawl_post("fc-secret-123456", "/v2/search", {"query": "q"})
    assert e.value.kind == kind


def test_network_error_never_leaks_the_key(fc):
    calls, install = fc
    install(exc=httpx.ConnectError("ssl handshake failed"))
    with pytest.raises(ServiceError) as e:
        clients.firecrawl_post("fc-secret-123456", "/v2/search", {"query": "q"})
    assert e.value.kind == "network" and "fc-secret" not in str(e.value)
    res = service_key_test(ServiceKey.objects.get(label="k1"))
    assert res["ok"] is False and res["kind"] == "network"
