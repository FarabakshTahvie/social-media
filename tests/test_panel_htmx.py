import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.llm import router
from apps.llm.models import ApiKey, LLMModel, Profile, Provider
from apps.llm.types import ChatResult, Usage

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c():
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def test_pages_are_staff_only_and_load_htmx_from_cdn(c):
    for url in [
        "/panel/playground/",
        "/panel/keys/",
        "/panel/models/",
        "/panel/usage/",
    ]:
        assert Client().get(url).status_code == 302
        html = c.get(url).content.decode()
        assert (
            "htmx.org@2.0.11/dist/htmx.min.js" in html
            and "hx-headers" in html
            and "csrf" in html.lower()
        )


def test_playground_turn_shows_tokens_and_escapes_html(c, monkeypatch):
    class Fake:
        def chat(self, **kw):
            return ChatResult(
                text="<script>alert(1)</script> **hi**",
                usage=Usage(input_tokens=12, output_tokens=4, reasoning_tokens=1, cached_tokens=2),
            )

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s")
    r = c.post("/panel/playground/send/", {"message": "salam", "profile": "chat"}, **HX)
    html = r.content.decode()
    assert "in 12 · out 4 · reasoning 1 · cached 2" in html and "key: g1" in html
    assert (
        "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    )  # data-md gets text, not HTML
    call_id = router.LLMCall.objects.get().pk
    detail = c.get(f"/panel/calls/{call_id}/", **HX).content.decode()
    assert "language-json" in detail and "salam" in detail


def test_playground_failure_shows_attempts(c):
    r = c.post("/panel/playground/send/", {"message": "x", "profile": "chat"}, **HX)
    assert "همه‌ی تلاش‌ها ناموفق بود" in r.content.decode() and "no_usable_key" in r.content.decode()


def test_key_crud_via_htmx(c, monkeypatch):
    g = Provider.objects.get(slug="gemini")
    r = c.post(
        "/panel/keys/llm/create/",
        {"provider": g.pk, "label": "k1", "secret": "AIzaSyABCDEFGH123", "priority": 5},
        **HX,
    )
    assert r.status_code == 200 and r["HX-Trigger"] == "key-created"
    body = r.content.decode()
    assert "AIza…23" in body and "AIzaSyABCDEFGH123" not in body
    bad = c.post(
        "/panel/keys/llm/create/",
        {"provider": g.pk, "label": "", "secret": "", "priority": 1},
        **HX,
    )
    assert bad["HX-Retarget"] == "#key-form-llm" and "text-error" in bad.content.decode()
    k = ApiKey.objects.get()
    assert "disabled" in c.post(f"/panel/keys/llm/{k.pk}/toggle/", **HX).content.decode()
    monkeypatch.setattr(
        "apps.panel.views.test_key", lambda key: {"ok": True, "model": "m", "tokens": 7}
    )
    assert "OK · m · 7 tokens" in c.post(f"/panel/keys/llm/{k.pk}/test/", **HX).content.decode()
    ApiKey.objects.filter(pk=k.pk).update(status="cooldown", fail_count=3)
    assert "ok" in c.post(f"/panel/keys/llm/{k.pk}/reset/", **HX).content.decode()
    assert c.post(f"/panel/keys/llm/{k.pk}/delete/", **HX).content == b""
    assert not ApiKey.objects.exists()
    assert (
        c.post(
            "/panel/keys/service/create/",
            {"service": "firecrawl", "label": "f1", "secret": "fc-123456789", "priority": 1},
            **HX,
        ).status_code
        == 200
    )


def test_profile_editor_actions(c):
    p = Profile.objects.get(slug="web_cleaner")
    g = Provider.objects.get(slug="gemini")
    k1 = ApiKey.objects.create(provider=g, label="a", secret="s1")
    k2 = ApiKey.objects.create(provider=g, label="b", secret="s2")
    first = p.steps.get(order=1)
    url = lambda a: f"/panel/profiles/{p.pk}/{a}/"  # noqa: E731
    # move step 1 down -> order swaps
    c.post(url("down"), {"step": first.pk}, **HX)
    assert list(p.steps.values_list("model__slug", flat=True))[0] == "gemini-3-1-flash-lite"
    # save rules + key order (b before a)
    c.post(
        url("save_step"),
        {
            "step": first.pk,
            "on_error": '{"503": "next_model", "rate_limit": "next_key"}',
            "max_retries_same": 2,
            "timeout_s": 60,
            f"key_{k1.pk}": 2,
            f"key_{k2.pk}": 1,
        },
        **HX,
    )
    first.refresh_from_db()
    assert first.on_error["503"] == "next_model" and first.max_retries_same == 2
    assert list(first.stepkey_set.order_by("order").values_list("key_id", flat=True)) == [
        k2.pk,
        k1.pk,
    ]
    # invalid JSON / invalid action word are rejected with a message
    bad = c.post(
        url("save_step"),
        {"step": first.pk, "on_error": "{oops", "max_retries_same": 1, "timeout_s": 60},
        **HX,
    )
    assert "JSON نامعتبر" in bad.content.decode()
    bad = c.post(
        url("save_step"),
        {
            "step": first.pk,
            "on_error": '{"503": "explode"}',
            "max_retries_same": 1,
            "timeout_s": 60,
        },
        **HX,
    )
    assert "باید یکی از" in bad.content.decode()
    # add + delete step, strategy
    c.post(url("add_step"), {"model": LLMModel.objects.get(slug="gemini-3-6-flash").pk}, **HX)
    assert p.steps.count() == 4
    c.post(url("delete_step"), {"step": p.steps.last().pk}, **HX)
    assert list(p.steps.values_list("order", flat=True)) == [1, 2, 3]
    c.post(url("strategy"), {"key_strategy": "ordered"}, **HX)
    p.refresh_from_db()
    assert p.key_strategy == "ordered"


def test_usage_fragment(c):
    html = c.get("/panel/usage/table/?days=7", **HX).content.decode()
    assert "cost (est.)" in html and "هر مدل" in html


def test_profile_editor_saves_free_text_effort_and_warns_on_unknown(c):
    p = Profile.objects.get(slug="web_cleaner")
    first = p.steps.get(order=1)
    url = f"/panel/profiles/{p.pk}/save_step/"
    base = {"step": first.pk, "on_error": "", "max_retries_same": 1, "timeout_s": 60}
    html = c.post(url, {**base, "effort": " High "}, **HX).content.decode()
    first.refresh_from_db()
    assert first.effort == "high" and "خارج از پیشنهادها" not in html and 'list="effort-' in html
    html = c.post(url, {**base, "effort": "ultra"}, **HX).content.decode()
    first.refresh_from_db()
    assert (
        first.effort == "ultra" and "خارج از پیشنهادها" in html
    )  # free text is stored, only warned
    c.post(url, {**base, "effort": ""}, **HX)
    first.refresh_from_db()
    assert first.effort == ""
