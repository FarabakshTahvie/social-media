import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.llm import router
from apps.llm.models import ApiKey, LLMModel, Profile, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows import runner
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def test_pages_are_staff_only_and_load_htmx_from_cdn(c):
    for url in [
        "/panel/",
        "/panel/lab/",
        "/panel/keys/",
        "/panel/models/",
        "/panel/usage/",
        "/panel/runs/",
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
    r_new = c.post("/panel/lab/new/", {"profile": "chat"}, **HX)
    thread_url = r_new["HX-Redirect"]
    r = c.post(f"{thread_url}send/", {"message": "salam"}, **HX)
    html = r.content.decode()
    assert "ورودی" in html and "خروجی" in html and "کلید" in html and "g1" in html
    assert 'class="num">12<' in html and 'class="num">4<' in html  # numbers are tabular
    assert (
        "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    )  # data-md gets text, not HTML
    call_id = router.LLMCall.objects.get().pk
    detail = c.get(f"/panel/calls/{call_id}/", **HX).content.decode()
    assert "language-json" in detail and "salam" in detail


def test_playground_failure_shows_attempts(c):
    r_new = c.post("/panel/lab/new/", {"profile": "chat"}, **HX)
    thread_url = r_new["HX-Redirect"]
    r = c.post(f"{thread_url}send/", {"message": "x"}, **HX)
    html = r.content.decode()
    assert "پاسخ ناموفق بود" in html and "no_usable_key" in html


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
    assert "هزینه‌ی تخمینی" in html and "هر مدل" in html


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


def test_run_timeline_poll_approve(c):
    import json

    r = c.post(
        "/panel/api/runs/",
        json.dumps({"workflow": "demo", "title": "t", "input": {"topic": "x"}}),
        content_type="application/json",
    )
    assert r.status_code == 201
    run = Run.objects.get()
    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert 'hx-trigger="load"' in page and "every 1s" not in page
    frag = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert "تایید" in frag and "approve_scenario" in frag and 'hx-swap-oob="true"' in frag
    assert "every 1s" not in frag  # paused: polling stops, approval form appears
    last = frag.split('name="after" value="')[1].split('"')[0]
    done = c.post(
        f"/panel/runs/{run.pk}/resume/", {"decision": "approve", "after": last}, **HX
    ).content.decode()
    run.refresh_from_db()
    assert run.status == "done"
    assert "node_end" in done and "تایید و ادامه" not in done
    # right after resume the response keeps a poller; the NEXT poll sees the final state and stops
    assert "every 1s" in done
    after = done.split("?after=")[1].split('"')[0]
    final = c.get(f"/panel/runs/{run.pk}/events/?after={after}", **HX).content.decode()
    assert "every 1s" not in final and "تایید و ادامه" not in final and 'data-s="done"' in final
    assert c.post(f"/panel/runs/{run.pk}/resume/", {"decision": "approve"}, **HX).status_code == 409
    bad_new = c.post("/panel/new/", {"mode": "topic", "topic": ""}, **HX).content.decode()
    assert "موضوع را بنویس" in bad_new


def test_timeline_shows_image_finder_report(c):
    from apps.workflows.models import RunEvent

    run = Run.objects.create(workflow="slides", status="done")
    RunEvent.objects.create(
        run=run,
        type="find",
        agent="image_finder",
        payload={
            "key": "s1",
            "status": "ok",
            "verified": True,
            "queries": ["a", "b"],
            "candidates": 9,
            "downloaded": 3,
            "asset_id": "img_ab12cd34",
            "reason": "clear",
            "problems": ["x: not an image"],
        },
    )
    RunEvent.objects.create(
        run=run,
        type="asset",
        agent="image_finder",
        payload={
            "asset_id": "img_ab12cd34",
            "path": "assets/img_ab12cd34.jpg",
            "width": 1600,
            "height": 1200,
            "luminance": 0.4,
            "dominant_hex": "#aa8844",
            "caption": "c",
            "page_url": "http://p",
            "chosen": True,
        },
    )
    html = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert "image finder" in html and "با vision تایید شد" in html
    assert "کاندید" in html and "دانلودشده" in html
    assert 'class="num">9<' in html and 'class="num">3<' in html
    assert "انتخاب‌شده" in html and "not an image" in html


def test_skills_page_approve_and_logo_upload(c):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.workflows import skills

    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
    v1 = skills.create_skill(
        "partners",
        "Partners",
        "partner grid",
        templates={
            "p": {
                "html": '<html lang="fa" dir="rtl"><body>{% for l in logos %}<img src="{{ assets|get:l.key }}">{% endfor %}</body></html>',
                "data": {"logos": [{"key": "acme", "name": "Acme"}]},
                "slots": [],
            }
        },
        assets={"acme": {"filename": "acme.svg", "bytes": svg, "label": "Acme"}},
        design={},
        interview={"liked": "nice", "keep": ["grid"], "vary": []},
    )
    assert "/panel/skills/" in c.get("/panel/skills/").content.decode()
    # Approve v1 via panel
    r = c.post(f"/panel/skills/partners/v{v1.number}/approved/", **HX)
    assert r.status_code == 200 and "approved" in r.content.decode()
    v1.refresh_from_db()
    assert v1.status == "approved"
    # Upload new logo -> creates draft v2 with updated data
    up = SimpleUploadedFile("gamma.svg", svg, content_type="image/svg+xml")
    r2 = c.post(
        "/panel/skills/partners/logo/",
        {"file": up, "key": "gamma", "name": "Gamma", "template": "p"},
        **HX,
    )
    assert r2.status_code == 200 and "v2" in r2.content.decode() and "draft" in r2.content.decode()
    # Serve asset safely with nosniff + sandbox CSP
    fresp = c.get("/panel/skills/partners/v2/files/assets/gamma.svg")
    assert fresp.status_code == 200 and fresp["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in fresp["Content-Security-Policy"]
    # Path traversal refused
    assert c.get("/panel/skills/partners/v2/files/../../etc/passwd").status_code == 404
