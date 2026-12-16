from datetime import timedelta

import httpx
import pytest
from django.utils import timezone

from apps.leads import fetcher
from apps.leads.models import DomainState
from apps.services import clients
from apps.services.models import ServiceConfig, ServiceKey
from apps.workflows import assets

pytestmark = pytest.mark.django_db


def _html(body: str, *, title: str = "صفحه") -> str:
    return f"<!doctype html><html><head><title>{title}</title></head><body>{body}</body></html>"


@pytest.fixture(autouse=True)
def _stub_net(monkeypatch):
    monkeypatch.setattr(fetcher, "sleep", lambda s: None)
    monkeypatch.setattr(fetcher, "_LAST_HIT", {})
    monkeypatch.setattr(assets, "check_public_url", lambda url, allow_private=False: None)


def _mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def test_ok_html_and_links():
    long_p = "این شرکت پیمانکار تاسیسات مکانیکی و تهویه مطبوع در تهران است. " * 20
    html = _html(f"<article><p>{long_p}</p><a href='/contact'>تماس</a></article>")

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=html, headers={"content-type": "text/html; charset=utf-8"})

    res = fetcher.fetch("https://example.ir/about", client=_mock_client(handler))
    assert res.status == "ok"
    assert res.by == "httpx"
    assert "تاسیسات مکانیکی" in res.text
    assert "https://example.ir/contact" in res.links


def test_404_and_401_no_fallback(monkeypatch):
    fc_calls = []
    monkeypatch.setattr(clients, "firecrawl_scrape", lambda *a, **kw: fc_calls.append(a))
    ServiceKey.objects.create(service="firecrawl", label="k", secret="fc-123456")

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.path == "/missing":
            return httpx.Response(404, text="not found")
        return httpx.Response(401, text="unauthorized")

    c = _mock_client(handler)
    assert fetcher.fetch("https://example.ir/missing", client=c).status == "not_found"
    assert fetcher.fetch("https://example.ir/private", client=c).status == "login"
    assert fc_calls == []


def test_403_falls_back_to_firecrawl(monkeypatch):
    ServiceKey.objects.create(service="firecrawl", label="k", secret="fc-123456")
    calls = []

    def fake_scrape(url, **kw):
        calls.append(url)
        return clients.Scrape(
            markdown="شرکت تهویه مطبوع پارس با بیش از ۲۰ سال سابقه طراحی و اجرای سیستم‌های چیلر و هواساز در تهران و شیراز. "
            * 10,
            links=["https://example.ir/projects"],
            status_code=200,
        )

    monkeypatch.setattr(clients, "firecrawl_scrape", fake_scrape)

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(403, text="forbidden")

    res = fetcher.fetch("https://example.ir/p1", client=_mock_client(handler))
    assert len(calls) == 1
    assert res.status == "ok" and res.by == "firecrawl"

    monkeypatch.setattr(
        clients,
        "firecrawl_scrape",
        lambda url, **kw: clients.Scrape(markdown="", links=[], status_code=403, error="blocked"),
    )
    res2 = fetcher.fetch("https://example.ir/p2", client=_mock_client(handler))
    assert res2.status == "blocked" and res2.by == "firecrawl"


def test_block_page_and_js_shell_fall_back(monkeypatch):
    ServiceKey.objects.create(service="firecrawl", label="k", secret="fc-123456")
    fc = []

    def fake_scrape(url, **kw):
        fc.append(url)
        return clients.Scrape(
            markdown="متن کامل پیمانکار تاسیسات در شیراز و تهران " * 15, links=[], status_code=200
        )

    monkeypatch.setattr(clients, "firecrawl_scrape", fake_scrape)

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.path == "/cf":
            return httpx.Response(
                200,
                text=_html("<p>Just a moment... Checking your browser</p>"),
                headers={"content-type": "text/html"},
            )
        return httpx.Response(
            200,
            text=_html("<div id='root'></div><p>کوتاه</p>"),
            headers={"content-type": "text/html"},
        )

    c = _mock_client(handler)
    r1 = fetcher.fetch("https://example.ir/cf", client=c)
    r2 = fetcher.fetch("https://example.ir/spa", client=c)
    assert r1.status == "ok" and r2.status == "ok"
    assert len(fc) == 2


def test_transient_retries_then_gives_up(monkeypatch):
    ServiceKey.objects.create(service="firecrawl", label="k", secret="fc-123456")
    monkeypatch.setattr(
        clients, "firecrawl_scrape", lambda *a, **kw: pytest.fail("must not fallback")
    )
    sleeps = []
    monkeypatch.setattr(fetcher, "sleep", lambda s: sleeps.append(s))
    body = _html("<p>" + ("محتوای فنی تاسیسات و چیلر صنعتی " * 30) + "</p>")
    state = {"n": 0}

    def handler_recover(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        state["n"] += 1
        if state["n"] <= 2:
            return httpx.Response(503, text="busy")
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})

    res = fetcher.fetch("https://retry.ir/1", client=_mock_client(handler_recover))
    assert res.status == "ok"
    assert len([s for s in sleeps if s >= 2.0]) >= 2
    assert any(s >= 6.0 for s in sleeps)

    sleeps.clear()

    def handler_always(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(503, text="down")

    res2 = fetcher.fetch("https://fail.ir/1", client=_mock_client(handler_always))
    assert res2.status == "transient"


def test_retry_after(monkeypatch):
    sleeps = []
    monkeypatch.setattr(fetcher, "sleep", lambda s: sleeps.append(s))
    calls = {"n": 0}
    body = _html("<p>" + ("پیمانکار مکانیک و برق در اصفهان " * 30) + "</p>")

    def handler_5(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "5"})
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})

    res = fetcher.fetch("https://ra5.ir/1", client=_mock_client(handler_5))
    assert res.status == "ok" and 5.0 in sleeps

    sleeps.clear()

    def handler_120(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(429, headers={"Retry-After": "120"})

    res2 = fetcher.fetch("https://ra120.ir/1", client=_mock_client(handler_120))
    assert res2.status == "transient" and sleeps == []


def test_robots():
    hits = {"robots": 0, "page": 0}
    body = _html("<p>" + ("توضیحات پروژه عمرانی در شیراز " * 30) + "</p>")

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            hits["robots"] += 1
            return httpx.Response(200, text="User-agent: *\nDisallow: /private/\n")
        hits["page"] += 1
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})

    c = _mock_client(handler)
    r1 = fetcher.fetch("https://rob.ir/private/x", client=c)
    r2 = fetcher.fetch("https://rob.ir/public/y", client=c)
    assert r1.status == "skipped" and r1.error == "robots"
    assert r2.status == "ok"
    assert hits["robots"] == 1 and hits["page"] == 1


def test_domain_gate_and_streaks():
    net_calls = {"n": 0}

    def handler_block(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        net_calls["n"] += 1
        return httpx.Response(403, text="denied")

    c = _mock_client(handler_block)
    assert fetcher.fetch("https://gated.ir/a", client=c).status == "blocked"
    assert fetcher.fetch("https://gated.ir/b", client=c).status == "blocked"
    ds = DomainState.objects.get(domain="gated.ir")
    assert ds.blocked_until and ds.blocked_until > timezone.now() + timedelta(days=6)
    prev = net_calls["n"]
    assert fetcher.fetch("https://gated.ir/c", client=c).status == "blocked"
    assert net_calls["n"] == prev

    def handler_503(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(503, text="err")

    c503 = _mock_client(handler_503)
    for i in range(3):
        assert fetcher.fetch(f"https://tr.ir/{i}", client=c503).status == "transient"
    ds_tr = DomainState.objects.get(domain="tr.ir")
    assert ds_tr.blocked_until and ds_tr.blocked_until > timezone.now() + timedelta(hours=5)

    # ok resets fail_streak
    DomainState.objects.filter(domain="tr.ir").update(blocked_until=None)
    body = _html("<p>" + ("اطلاعات کامل پیمانکاران مجاز " * 30) + "</p>")
    ok_res = fetcher.fetch(
        "https://tr.ir/ok",
        client=_mock_client(
            lambda r: httpx.Response(200, text=body, headers={"content-type": "text/html"})
        ),
    )
    assert ok_res.status == "ok"
    ds_tr.refresh_from_db()
    assert ds_tr.fail_streak == 0


def test_unsupported_and_oversize():
    big = b"<html><body><p>" + (b"x " * (2 * 1024 * 1024)) + b"</p></body></html>"

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        if req.url.path == "/a.pdf":
            return httpx.Response(
                200, content=b"%PDF-1.4", headers={"content-type": "application/pdf"}
            )
        return httpx.Response(200, content=big, headers={"content-type": "text/html"})

    c = _mock_client(handler)
    r_pdf = fetcher.fetch("https://files.ir/a.pdf", client=c)
    assert r_pdf.status == "skipped" and r_pdf.error == "unsupported"
    r_big = fetcher.fetch("https://files.ir/big", client=c)
    assert len(r_big.text.encode("utf-8")) <= fetcher.MAX_HTML_BYTES


def test_ssrf_blocked(monkeypatch):
    def block_private(url, allow_private=False):
        if "127.0.0.1" in url:
            raise assets.AssetError("private")

    monkeypatch.setattr(assets, "check_public_url", block_private)
    called = []
    c = _mock_client(lambda r: called.append(r.url) or httpx.Response(200))
    res = fetcher.fetch("http://127.0.0.1/admin", client=c)
    assert res.status == "skipped" and res.error == "unsafe"
    assert called == []


def test_windows_1256_decodes():
    body = _html(
        "<p>" + ("شركت مهندسي و پيمانكاري تهويه مطبوع در تهران " * 20) + "</p>", title="صفحه"
    )
    raw = body.encode("windows-1256")

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, content=raw, headers={"content-type": "text/html"})

    res = fetcher.fetch("https://win1256.ir/p", client=_mock_client(handler))
    assert res.status == "ok" and "تهويه" in res.text


def test_throttle(monkeypatch):
    sleeps = []
    monkeypatch.setattr(fetcher, "sleep", lambda s: sleeps.append(s))
    body = _html("<p>" + ("پروژه ساختمانی بزرگ در کرج و تهران " * 30) + "</p>")

    def handler(req: httpx.Request):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=body, headers={"content-type": "text/html"})

    c = _mock_client(handler)
    fetcher.fetch("https://throttle.ir/1", client=c)
    fetcher.fetch("https://throttle.ir/2", client=c)
    assert any(abs(s - fetcher.MIN_GAP_S) < 0.25 for s in sleeps)


def test_firecrawl_scrape_reads_metadata(monkeypatch):
    ServiceConfig.objects.update_or_create(
        slug="firecrawl", defaults={"name": "Firecrawl", "base_url": "https://gw.example/fc"}
    )
    ServiceKey.objects.create(service="firecrawl", label="k1", secret="fc-secret-123")
    monkeypatch.setattr(clients, "FIRECRAWL_MIN_GAP_S", 0)
    monkeypatch.setattr(
        clients,
        "firecrawl_post",
        lambda secret, path, payload, timeout=90: {
            "markdown": "# hello",
            "links": ["https://a.ir/1"],
            "metadata": {"statusCode": 403, "error": "blocked", "title": "Title"},
        },
    )
    sc = clients.firecrawl_scrape("https://a.ir")
    assert sc.status_code == 403 and sc.error == "blocked" and sc.links == ["https://a.ir/1"]
    assert clients.firecrawl_scrape_markdown("https://a.ir") == "# hello"
