import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.llm import router
from apps.llm.models import ApiKey, LLMModel, Profile, Provider
from apps.llm.types import ChatResult, Usage

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    c = APIClient()
    c.force_authenticate(u)
    return c


def test_requires_admin():
    assert APIClient().get("/panel/api/keys/").status_code in (401, 403)


def test_key_secret_is_write_only_and_masked(client):
    g = Provider.objects.get(slug="gemini")
    r = client.post(
        "/panel/api/keys/",
        {"provider": g.pk, "label": "k1", "secret": "AIzaSyABCDEFGH123"},
        format="json",
    )
    assert r.status_code == 201
    assert "secret" not in r.json() and r.json()["masked"] == "AIza…23"
    assert "AIzaSyABCDEFGH123" not in client.get("/panel/api/keys/").content.decode()
    assert (
        client.post("/panel/api/keys/", {"provider": g.pk, "label": "x"}, format="json").status_code
        == 400
    )
    # editing the label must not require re-sending the secret
    kid = r.json()["id"]
    assert (
        client.patch(f"/panel/api/keys/{kid}/", {"label": "k2"}, format="json").status_code == 200
    )
    assert ApiKey.objects.get(pk=kid).secret == "AIzaSyABCDEFGH123"


def test_replace_profile_steps_atomically(client):
    p = Profile.objects.get(slug="web_cleaner")
    m = {x.slug: x.pk for x in LLMModel.objects.all()}
    k = ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="a", secret="s")
    body = [
        {"model": m["gemini-3-1-flash-lite"], "keys": [k.pk], "on_error": {"503": "next_model"}},
        {"model": m["deepseek-flash"]},
    ]
    r = client.put(f"/panel/api/profiles/{p.pk}/steps/", body, format="json")
    assert r.status_code == 200
    steps = r.json()["steps"]
    assert [s["model_slug"] for s in steps] == ["gemini-3-1-flash-lite", "deepseek-flash"]
    assert steps[0]["keys"] == [k.pk] and steps[0]["on_error"] == {"503": "next_model"}


def test_playground_and_usage(client, monkeypatch):
    class Fake:
        def chat(self, **kw):
            return ChatResult(
                text="**salam**",
                usage=Usage(input_tokens=12, output_tokens=4, reasoning_tokens=1, cached_tokens=2),
            )

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s")
    r = client.post(
        "/panel/api/playground/",
        {"profile": "chat", "messages": [{"role": "user", "content": "hi"}]},
        format="json",
    )
    assert r.status_code == 200
    d = r.json()
    assert d["text"] == "**salam**" and d["key"] == "g1" and d["usage"]["cached"] == 2
    u = client.get("/panel/api/usage/").json()
    assert u["total"]["input"] == 12 and u["by_key"][0]["key__label"] == "g1"
    calls = client.get("/panel/api/calls/").json()
    assert "request" not in (calls["results"][0] if "results" in calls else calls[0])
    detail = client.get(f"/panel/api/calls/{d['call_id']}/").json()
    assert detail["request"]["messages"][0]["content"] == "hi"


def test_playground_all_failed_returns_502(client):
    r = client.post(
        "/panel/api/playground/",
        {"profile": "chat", "messages": [{"role": "user", "content": "hi"}]},
        format="json",
    )
    assert r.status_code == 502 and r.json()["attempts"][0]["skipped"] == "no_usable_key"


def test_panel_page_renders_with_local_assets():
    u = get_user_model().objects.create_user("a2", password="x", is_staff=True)
    from django.test import Client

    c = Client()
    c.force_login(u)
    html = c.get("/panel/lab/").content.decode()
    for needle in [
        "panel/vendor/vazirmatn.css",
        "panel/vendor/daisyui.css",
        "panel/vendor/tailwindcss-browser.js",
        "panel/vendor/marked.umd.js",
        "panel/vendor/purify.min.js",
        "panel/vendor/highlight.min.js",
        "panel/vendor/lucide.min.js",
        'dir="rtl"',
    ]:
        assert needle in html
    assert "cdn.jsdelivr.net" not in html
    assert Client().get("/panel/playground/").status_code == 302  # anonymous -> login
