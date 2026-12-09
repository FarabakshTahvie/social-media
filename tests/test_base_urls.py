import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace

import pytest

from apps.llm.adapters.gemini import GeminiAdapter
from apps.llm.errors import LLMError
from apps.llm.models import Provider
from apps.services import keytest
from apps.services.models import ServiceConfig, ServiceKey

pytestmark = pytest.mark.django_db


@pytest.fixture
def path_recorder():
    paths: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def _handle(self):
            paths.append(self.path)
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error": "boom"}')

        do_GET = _handle
        do_POST = _handle

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv.server_port, paths
    finally:
        srv.shutdown()
        srv.server_close()


def test_tavily_base_url_prefix_preserved(path_recorder):
    port, paths = path_recorder
    ServiceConfig.objects.create(
        slug="tavily", name="Tavily", base_url=f"http://127.0.0.1:{port}/gw/tavily"
    )
    sk = ServiceKey.objects.create(service="tavily", label="t1", secret="tvly-test-123456")
    res = keytest.test_service_key(sk)
    assert res["ok"] is False
    assert paths and paths[0].startswith("/gw/tavily")


@pytest.mark.xfail(reason="firecrawl SDK strips path prefix from api_url and requests /v2/search")
def test_firecrawl_base_url_prefix_preserved(path_recorder):
    port, paths = path_recorder
    ServiceConfig.objects.create(
        slug="firecrawl", name="Firecrawl", base_url=f"http://127.0.0.1:{port}/gw/firecrawl"
    )
    sk = ServiceKey.objects.create(service="firecrawl", label="f1", secret="fc-test-123456")
    res = keytest.test_service_key(sk)
    assert res["ok"] is False
    assert paths and paths[0].startswith("/gw/firecrawl")


def test_gemini_base_url_prefix_preserved(path_recorder):
    port, paths = path_recorder
    pr = Provider.objects.create(
        slug="gemini-gw",
        name="Gemini GW",
        kind=Provider.Kind.GEMINI,
        base_url=f"http://127.0.0.1:{port}/gw/gemini",
    )
    with pytest.raises(LLMError):
        GeminiAdapter().chat(
            provider=pr,
            api_key="AIzaTest123456",
            model=SimpleNamespace(model_id="gemini-2.5-flash"),
            messages=[{"role": "user", "content": "hi"}],
            tools=None,
            params={},
            timeout=5,
        )
    assert paths and paths[0].startswith("/gw/gemini")
