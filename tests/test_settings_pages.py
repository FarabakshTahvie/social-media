"""Tests for phase 17: setup checklist, grouped keys, service key test, profiles UI, usage."""

from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from tavily import errors as te

from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, Provider
from apps.panel import labels, setup
from apps.panel.models import ChatThread
from apps.panel.usage import summarize
from apps.services import keytest
from apps.services.models import ServiceKey
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c():
    u = get_user_model().objects.create_user("admin17", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def _seed_all_required_keys():
    call_command("seed_models")
    for pr in Provider.objects.all():
        ApiKey.objects.create(provider=pr, label=f"{pr.slug}-1", secret=f"secret-{pr.slug}-123456")


def test_setup_status_flags_missing_seed_keys_and_base_url(monkeypatch):
    monkeypatch.setattr(setup, "chromium_installed", lambda: True)
    # 1) Empty DB -> only "seed" check
    checks = setup.setup_status()
    assert (
        len(checks) == 1 and checks[0].key == "seed" and not checks[0].ok and checks[0].blocks_run
    )

    # 2) Seeded without keys -> every required profile fails, chromium passes
    call_command("seed_models")
    checks = setup.setup_status()
    by_key = {ch.key: ch for ch in checks}
    for slug in setup.REQUIRED:
        assert not by_key[f"profile-{slug}"].ok and by_key[f"profile-{slug}"].blocks_run
    assert by_key["chromium"].ok

    # 3) Empty base_url on an active openai_compat provider with keys -> base-<slug> fails
    ds = Provider.objects.get(slug="deepseek")
    ds.base_url = ""
    ds.save()
    ApiKey.objects.create(provider=ds, label="d1", secret="sk-deepseek-123456")
    checks = setup.setup_status()
    by_key = {ch.key: ch for ch in checks}
    assert not by_key["base-deepseek"].ok and by_key["base-deepseek"].blocks_run


def test_setup_ready_when_all_required_profiles_have_a_usable_key(monkeypatch):
    monkeypatch.setattr(setup, "chromium_installed", lambda: True)
    _seed_all_required_keys()
    assert setup.blocking() == []
    # Warnings remain for missing Tavily/Firecrawl, but none are blocking
    warns = setup.warnings()
    assert {w.key for w in warns} == {
        "svc-tavily",
        "svc-firecrawl",
        "farabakhsh-sync",
        "public-base-url",
    }
    assert all(not w.blocks_run for w in warns)


def test_service_keys_do_not_block_but_warn(c, monkeypatch):
    monkeypatch.setattr(setup, "chromium_installed", lambda: True)
    _seed_all_required_keys()
    html = c.get("/panel/").content.decode()
    assert "آماده‌ی ساخت؟" in html
    assert "هشدار اختیاری" in html
    assert "مسدودکننده" not in html
    # Submit button is enabled when only non-blocking warnings exist
    submit_fragment = html.rsplit("شروع ساخت", 1)[0].rsplit("<button", 1)[1]
    assert "disabled" not in submit_fragment


def test_run_button_is_disabled_only_for_blocking_checks(c, monkeypatch, settings):
    monkeypatch.setattr(setup, "chromium_installed", lambda: False)
    _seed_all_required_keys()
    ServiceKey.objects.create(service="tavily", label="t1", secret="tvly-123456789")
    ServiceKey.objects.create(service="firecrawl", label="f1", secret="fc-123456789")
    html = c.get("/panel/").content.decode()
    submit_fragment = html.rsplit("شروع ساخت", 1)[0].rsplit("<button", 1)[1]
    assert "disabled" in submit_fragment
    assert "Chromium برای رندر اسلاید" in html

    # Once chromium is ok and all keys exist, compact green banner renders and button is enabled
    monkeypatch.setattr(setup, "chromium_installed", lambda: True)
    settings.FARABAKHSH_BASE_URL = "https://fb.example"
    settings.FARABAKHSH_SYNC_TOKEN = "sync-tok"
    settings.PUBLIC_BASE_URL = "https://ai.example"
    html_ready = c.get("/panel/").content.decode()
    assert "همه‌چیز برای ساخت اسلاید آماده است." in html_ready
    submit_ready = html_ready.rsplit("شروع ساخت", 1)[0].rsplit("<button", 1)[1]
    assert "disabled" not in submit_ready


def test_key_test_result_is_persian_and_scrubbed(c, monkeypatch):
    call_command("seed_models")
    g = Provider.objects.get(slug="gemini")
    secret = "AIzaSECRET99999999"
    k = ApiKey.objects.create(provider=g, label="g1", secret=secret)

    monkeypatch.setattr(
        "apps.panel.views.test_key",
        lambda key: {"ok": False, "kind": "auth", "status": 401, "error": "invalid key ***"},
    )
    html = c.post(f"/panel/keys/llm/{k.pk}/test/", **HX).content.decode()
    assert labels.KEY_ERRORS["auth"] in html
    assert secret not in html
    assert "جزئیات فنی" in html


def test_service_key_test_maps_errors_and_never_leaks_the_secret(monkeypatch):
    secret = "tvly-SECRET-LEAK-98765"
    sk = ServiceKey.objects.create(service="tavily", label="t1", secret=secret)

    class BoomClient:
        def __init__(self, api_key, api_base_url=None):
            pass

        def search(self, *a, **kw):
            raise te.InvalidAPIKeyError(f"bad key {secret}")

    monkeypatch.setattr(keytest, "TavilyClient", BoomClient)
    res = keytest.test_service_key(sk)
    assert res["ok"] is False and res["kind"] == "auth"
    assert secret not in res["error"] and "***" in res["error"]

    fc = ServiceKey.objects.create(service="firecrawl", label="f1", secret="fc-SECRET-123456")
    monkeypatch.setattr(keytest, "firecrawl_post", lambda *a, **kw: {})
    ok_res = keytest.test_service_key(fc)
    assert ok_res == {"ok": True, "model": "firecrawl", "tokens": 1}


def test_keys_page_grouped_by_provider_and_base_url_editable(c):
    call_command("seed_models")
    ds = Provider.objects.get(slug="deepseek")
    ds.base_url = ""
    ds.save()
    html = c.get("/panel/keys/").content.decode()
    assert "آدرس API خالی است" in html
    assert 'name="base_url"' in html
    assert "این تست یک اعتبار مصرف می‌کند" in html or "hx-confirm" not in html  # only on rows

    resp = c.post(
        f"/panel/keys/provider/{ds.pk}/base-url/",
        {"base_url": "https://api.deepseek.com/v1"},
        **HX,
    )
    assert resp.status_code == 200
    ds.refresh_from_db()
    assert ds.base_url == "https://api.deepseek.com/v1"
    assert "آدرس API خالی است" not in resp.content.decode()

    # Creating a key returns "همین حالا تست کن"
    r = c.post(
        "/panel/keys/llm/create/",
        {
            "provider": ds.pk,
            "label": "ds1",
            "secret": "sk-ds-1234567890",
            "priority": 1,
            "group_id": ds.pk,
        },
        **HX,
    )
    assert r.status_code == 200 and "همین حالا تست کن" in r.content.decode()


def test_models_page_orders_profiles_and_shows_chain(c):
    call_command("seed_models")
    html = c.get("/panel/models/").content.decode()
    # Order matches PROFILE_ORDER: orchestrator before builder before search_agent before chat
    pos_orch = html.index('id="profile-' + str(Profile.objects.get(slug="orchestrator").pk) + '"')
    pos_bldr = html.index('id="profile-' + str(Profile.objects.get(slug="builder").pk) + '"')
    pos_srch = html.index('id="profile-' + str(Profile.objects.get(slug="search_agent").pk) + '"')
    pos_chat = html.index('id="profile-' + str(Profile.objects.get(slug="chat").pk) + '"')
    assert pos_orch < pos_bldr < pos_srch < pos_chat
    assert "سازنده و ویرایشگر اسلاید" in html
    assert "Claude Haiku 5.5" in html and "DeepSeek V4.1 Flash (1017)" in html
    assert "فقط ناآماده‌ها" in html
    assert "تنظیمات پیشرفته" in html


def test_usage_by_agent_and_cache_rate(c):
    call_command("seed_models")
    m = LLMModel.objects.first()
    k = ApiKey.objects.create(provider=m.provider, label="k1", secret="secret-usage-12345")
    run = Run.objects.create(workflow="slides", title="اسلاید تست")
    thread = ChatThread.objects.create(title="گفتگوی آزمایشی", profile="chat")

    LLMCall.objects.create(
        run_id=run.pk,
        agent="builder:s2",
        profile="builder",
        model=m,
        key=k,
        ok=True,
        input_tokens=1000,
        output_tokens=200,
        cached_tokens=250,
    )
    LLMCall.objects.create(
        run_id=thread.pk,
        agent="lab",
        profile="chat",
        model=m,
        key=k,
        ok=True,
        input_tokens=1000,
        output_tokens=100,
        cached_tokens=750,
    )

    u = summarize(days=7)
    assert u["cache_rate"] == 0.5
    agents = {r["agent"]: r for r in u["by_agent"]}
    assert "builder:s2" in agents and "lab" in agents

    html = c.get("/panel/usage/table/?days=7", **HX).content.decode()
    assert "نرخ کش" in html and "50.0%" in html
    assert "هر ایجنت" in html
    assert "سازنده · s2" in html
    assert f'href="/panel/runs/{run.pk}/"' in html and "اسلاید تست" in html
    assert f'href="/panel/lab/{thread.pk}/"' in html and "گفتگوی آزمایشی" in html

    # Per-run usage fragment on run_detail filters to that run only
    run_html = c.get(f"/panel/runs/{run.pk}/usage/", **HX).content.decode()
    assert "25.0%" in run_html and "سازنده · s2" in run_html and "گفتگوی آزمایشی" not in run_html


def test_api_service_key_test_route_exists(c, monkeypatch):
    monkeypatch.setattr(
        keytest, "TavilyClient", lambda **kw: SimpleNamespace(search=lambda *a, **k: {})
    )
    sk = ServiceKey.objects.create(service="tavily", label="t1", secret="tvly-123456789")
    r = c.post(f"/panel/api/service-keys/{sk.pk}/test/")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "model": "tavily", "tokens": 1}
