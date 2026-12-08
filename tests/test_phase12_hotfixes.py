import uuid
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from google.genai import types

from apps.llm import router
from apps.llm.adapters import gemini as gm
from apps.llm.errors import LLMError
from apps.llm.models import ApiKey, LLMCall, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
OK = types.GenerateContentResponse.model_validate(
    {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "ok"}]}, "finish_reason": "STOP"}
        ]
    }
)


def make_client(resp):
    """Simulate SDK behavior: Client.__del__ closes shared state; models has no ref to client."""
    state = SimpleNamespace(closed=False)

    class FakeClient:
        def __init__(self, **kw):
            def gen(model, contents, config):
                if state.closed:
                    raise RuntimeError("Cannot send a request, as the client has been closed.")
                return resp

            self.models = SimpleNamespace(generate_content=gen)

        def close(self):
            state.closed = True

        def __del__(self):
            state.closed = True

    return FakeClient, state


def test_gemini_client_is_alive_during_the_call_and_closed_after(monkeypatch):
    cls, state = make_client(OK)
    monkeypatch.setattr(gm.genai, "Client", cls)
    r = gm.GeminiAdapter().chat(
        provider=None,
        api_key="k",
        model=SimpleNamespace(model_id="m"),
        messages=[{"role": "user", "content": "hi"}],
        tools=None,
        params={},
        timeout=5,
    )
    assert r.text == "ok" and state.closed


def _exc(module, name):
    cls = type(name, (Exception,), {})
    cls.__module__ = module
    return cls("x")


def test_httpx2_errors_are_classified():
    assert gm.map_gemini_error(_exc("httpx2", "ReadTimeout")).kind == "timeout"
    assert gm.map_gemini_error(_exc("httpx2", "ConnectError")).kind == "network"
    assert gm.map_gemini_error(_exc("httpcore2", "ReadError")).kind == "network"
    assert gm.map_gemini_error(RuntimeError("boom")).kind == "unknown"


def test_secret_is_scrubbed_from_error_paths(monkeypatch):
    call_command("seed_models")
    secret = "AIzaSECRETSECRET99"
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g", secret=secret)

    class Boom:
        def chat(self, **kw):
            raise LLMError("bad_request", f"key {kw['api_key']} rejected", status=400)

    monkeypatch.setitem(router.ADAPTERS, "gemini", Boom())
    with pytest.raises(LLMError) as e:
        router.generate("chat", [{"role": "user", "content": "x"}])
    assert secret not in e.value.message and secret not in str(e.value)
    assert secret not in LLMCall.objects.get().error_message
    assert secret not in ApiKey.objects.get().last_error


def test_sticky_key_survives_without_process_memory(monkeypatch):
    call_command("seed_models")
    g = Provider.objects.get(slug="gemini")
    for label in ("g1", "g2"):
        ApiKey.objects.create(provider=g, label=label, secret=f"secret-{label}")
    used = []

    class Fake:
        def chat(self, **kw):
            used.append(kw["api_key"])
            return ChatResult(text="a", usage=Usage(input_tokens=1, output_tokens=1))

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    scope = uuid.uuid4()
    for _ in range(4):
        router.generate("chat", [{"role": "user", "content": "x"}], run_id=scope, agent="lab")
    assert len(set(used)) == 1 and not hasattr(router, "_STICKY")


@pytest.fixture
def staff_client():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    return c


def test_run_links_resolve(staff_client):
    run = Run.objects.create(workflow="demo")
    html = staff_client.get("/panel/runs/").content.decode()
    assert f'href="/panel/runs/{run.pk}/"' in html and "\\" not in html.split("href=")[1][:80]
    assert staff_client.get(f"/panel/runs/{run.pk}/").status_code == 200


def test_base_has_no_github_markdown_and_swaps_409(staff_client):
    html = staff_client.get("/panel/keys/").content.decode()
    assert "github-markdown" not in html
    assert 'name="htmx-config"' in html and '"code":"409"' in html


def test_service_key_test_route_is_replaced(staff_client, monkeypatch):
    from apps.services import keytest
    from apps.services.models import ServiceKey

    monkeypatch.setattr(
        keytest, "Firecrawl", lambda **kw: SimpleNamespace(search=lambda *a, **k: None)
    )
    sk = ServiceKey.objects.create(service="firecrawl", label="f1", secret="fc-123456789")
    r = staff_client.post(f"/panel/api/service-keys/{sk.pk}/test/")
    assert r.status_code == 200 and r.json()["ok"] is True
