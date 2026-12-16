import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.leads import fetcher, pipeline
from apps.leads.models import (
    Campaign,
    CoverageCell,
    DomainState,
    Lead,
    ProfileType,
    QueryLog,
    SourcePage,
)
from apps.llm.errors import BudgetExceeded, LLMError
from apps.llm.models import ApiKey, Provider
from apps.llm.types import ChatResult
from apps.workflows import runner
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def env(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    call_command("seed_models")
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g", secret="AIzaTEST123456"
    )
    c = Campaign.objects.create(
        name="تهویه",
        brief="فروش چیلر و هواساز",
        topics=["پیمانکار تهویه"],
        dims={"geo": ["تهران"], "kind": ["برج مسکونی"], "source": ["وب"]},
        max_queries=4,
        cells_per_run=2,
        max_pages=10,
        max_depth=1,
    )
    c.profile_types.set(ProfileType.objects.all())

    def reset_deps(gen, fetch_map, search_map):
        def fake_fetch(url, **kw):
            return fetch_map.get(url, fetcher.FetchResult("not_found", http_status=404))

        def fake_search(q, *, start_date=None, kind="web"):
            return search_map.get(q, [])

        monkeypatch.setattr(pipeline.DEPS, "generate", gen)
        monkeypatch.setattr(pipeline.DEPS, "fetch", fake_fetch)
        monkeypatch.setattr(pipeline.DEPS, "search", fake_search)

    return c, reset_deps


def _ext_json(leads=None, projects=None, follow=None, page_status="ok"):
    return json.dumps(
        {
            "page_status": page_status,
            "leads": leads or [],
            "projects": projects or [],
            "follow": follow or [],
        },
        ensure_ascii=False,
    )


def test_full_run(env):
    c, set_deps = env
    calls = []

    def gen(profile, msgs, **kw):
        calls.append(profile)
        if profile == "lead_planner":
            return ChatResult(
                text=json.dumps(
                    {"queries": [{"query": "پیمانکار تهویه تهران", "cell": 0, "kind": "web"}]},
                    ensure_ascii=False,
                )
            )
        return ChatResult(
            text=_ext_json(
                leads=[
                    {
                        "type": "contractor",
                        "name": "تهویه آلفا",
                        "city": "تهران",
                        "relevance": 80,
                        "contacts": [{"kind": "phone", "value": "09123456789"}],
                        "evidence": "تهویه آلفا 09123456789",
                    }
                ]
            )
        )

    set_deps(
        gen,
        {
            "https://a.ir/p1": fetcher.FetchResult(
                "ok",
                200,
                text="شرکت تهویه آلفا مجری تاسیسات 09123456789 در تهران است " * 15,
                title="صفحه اول",
                links=[],
                by="httpx",
            )
        },
        {"پیمانکار تهویه تهران": [{"title": "A", "url": "https://a.ir/p1", "snippet": "..."}]},
    )

    run = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.DONE
    assert "summary" in run.output
    assert Lead.objects.filter(campaign=c, name="تهویه آلفا").exists()
    assert QueryLog.objects.filter(campaign=c).count() == 1
    assert CoverageCell.objects.filter(campaign=c, searches__gt=0).exists()
    assert RunEvent.objects.filter(run=run, type="step").exists()
    assert RunEvent.objects.filter(run=run, type="log").exists()


def test_second_run_costs_no_llm(env):
    c, set_deps = env
    c.seed_urls = ["https://seed.ir/1"]
    c.topics = []
    c.dims = {}
    c.save()

    extract_calls = {"n": 0}

    def gen(profile, msgs, **kw):
        if profile == "lead_extractor":
            extract_calls["n"] += 1
        return ChatResult(text=_ext_json())

    seed_text = "لیست شرکت‌های تهویه مطبوع در تهران " * 20
    set_deps(
        gen,
        {
            "https://seed.ir/1": fetcher.FetchResult(
                "ok", 200, text=seed_text, links=[], by="httpx"
            ),
        },
        {},
    )
    r1 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r1.id)
    assert extract_calls["n"] == 1

    # Second run immediately: seed gap 6h -> skipped
    r2 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r2.id)
    assert extract_calls["n"] == 1

    # Seed overdue with same content -> unchanged (no LLM)
    SourcePage.objects.filter(campaign=c).update(
        last_fetched_at=timezone.now() - timedelta(hours=10)
    )
    r3 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r3.id)
    assert extract_calls["n"] == 1
    assert SourcePage.objects.get(campaign=c).status == SourcePage.Status.UNCHANGED

    # Seed changed -> extracted again
    SourcePage.objects.filter(campaign=c).update(
        last_fetched_at=timezone.now() - timedelta(hours=10)
    )
    set_deps(
        gen,
        {
            "https://seed.ir/1": fetcher.FetchResult(
                "ok", 200, text="محتوای کاملاً تازه درباره چیلر " * 25, links=[], by="httpx"
            )
        },
        {},
    )
    r4 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r4.id)
    assert extract_calls["n"] == 2


def test_follow_respects_depth(env):
    c, set_deps = env
    c.seed_urls = ["https://site.ir/list"]
    c.topics = []
    c.dims = {}
    c.max_depth = 1
    c.save()

    def gen(profile, msgs, **kw):
        url_line = [ln for ln in msgs[1]["content"].splitlines() if ln.startswith("PAGE URL:")][0]
        if "list" in url_line:
            return ChatResult(text=_ext_json(follow=[0]))
        return ChatResult(
            text=_ext_json(follow=[0], leads=[{"type": "company", "name": "شرکت دنبال‌شده"}])
        )

    set_deps(
        gen,
        {
            "https://site.ir/list": fetcher.FetchResult(
                "ok", 200, text="فهرست شرکت‌ها " * 30, links=["https://site.ir/d1"], by="httpx"
            ),
            "https://site.ir/d1": fetcher.FetchResult(
                "ok",
                200,
                text="جزئیات شرکت دنبال‌شده " * 30,
                links=["https://site.ir/d2"],
                by="httpx",
            ),
            "https://site.ir/d2": fetcher.FetchResult(
                "ok", 200, text="عمق ۲ نباید بیاید " * 30, links=[], by="httpx"
            ),
        },
        {},
    )
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r.id)
    assert SourcePage.objects.filter(campaign=c, url="https://site.ir/d1").exists()
    assert not SourcePage.objects.filter(campaign=c, url="https://site.ir/d2").exists()


def test_near_duplicate_page_skips_llm(env):
    c, set_deps = env
    c.seed_urls = ["https://a.ir/1"]
    c.topics = []
    c.dims = {}
    c.save()

    ext_calls = {"n": 0}

    def gen(profile, msgs, **kw):
        ext_calls["n"] += 1
        return ChatResult(text=_ext_json())

    body = " ".join(f"پیمانکار{i}" for i in range(60))
    set_deps(
        gen,
        {
            "https://a.ir/1": fetcher.FetchResult("ok", 200, text=body, links=[], by="httpx"),
        },
        {},
    )
    r1 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r1.id)
    assert ext_calls["n"] == 1

    c.seed_urls = ["https://b.ir/2"]
    c.save()
    set_deps(
        gen,
        {
            "https://b.ir/2": fetcher.FetchResult(
                "ok", 200, text=body + " جدید", links=[], by="httpx"
            ),
        },
        {},
    )
    r2 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r2.id)
    assert ext_calls["n"] == 1
    assert SourcePage.objects.filter(campaign=c, status=SourcePage.Status.DUPLICATE).exists()


def test_planner_filters_and_fallback(env):
    c, set_deps = env
    c.max_queries = 2
    c.save()
    QueryLog.objects.create(
        campaign=c,
        run_id=c.id if False else "11111111-1111-1111-1111-111111111111",
        query="کوئری تکراری",
        query_key="کوئری تکراری",
    )

    seen_queries = []

    def fake_search(q, *, start_date=None, kind="web"):
        seen_queries.append(q)
        return []

    def gen_fail(profile, msgs, **kw):
        raise LLMError("auth", "llm down")

    set_deps(gen_fail, {}, {})

    pipeline.DEPS.search = fake_search
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r.id)
    assert 1 <= len(seen_queries) <= 2


def test_transient_errors_do_not_kill_run(env):
    c, set_deps = env
    c.seed_urls = ["https://err.ir/1"]
    c.topics = []
    c.dims = {}
    c.save()

    set_deps(
        lambda p, m, **kw: ChatResult(text=_ext_json()),
        {"https://err.ir/1": fetcher.FetchResult("transient", 503, error="down")},
        {},
    )
    for _ in range(5):
        SourcePage.objects.filter(campaign=c).update(
            next_retry_at=timezone.now() - timedelta(minutes=1)
        )
        r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
        runner.execute(r.id)
        r.refresh_from_db()
        assert r.status == Run.Status.DONE
    p = SourcePage.objects.get(campaign=c)
    assert p.status == SourcePage.Status.DEAD and p.fail_count == 5


def test_blocked_domain_skipped_in_collect(env):
    c, set_deps = env
    DomainState.objects.create(
        domain="blocked.ir", blocked_until=timezone.now() + timedelta(days=2)
    )
    set_deps(
        lambda p, m, **kw: ChatResult(
            text=json.dumps({"queries": [{"query": "q1", "cell": 0, "kind": "web"}]})
        ),
        {},
        {"q1": [{"title": "B", "url": "https://blocked.ir/p", "snippet": ""}]},
    )
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r.id)
    assert not SourcePage.objects.filter(campaign=c, domain="blocked.ir").exists()


def test_page_budget_and_leftover(env):
    c, set_deps = env
    c.seed_urls = ["https://a.ir/1", "https://a.ir/2", "https://a.ir/3"]
    c.max_pages = 2
    c.topics = []
    c.dims = {}
    c.save()
    set_deps(
        lambda p, m, **kw: ChatResult(text=_ext_json()),
        {
            "https://a.ir/1": fetcher.FetchResult(
                "ok", 200, text="متن یک " * 60, links=[], by="httpx"
            ),
            "https://a.ir/2": fetcher.FetchResult(
                "ok", 200, text="متن دو " * 60, links=[], by="httpx"
            ),
            "https://a.ir/3": fetcher.FetchResult(
                "ok", 200, text="متن سه " * 60, links=[], by="httpx"
            ),
        },
        {},
    )
    r1 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r1.id)
    assert SourcePage.objects.filter(campaign=c, status=SourcePage.Status.OK).count() == 2
    left = SourcePage.objects.get(campaign=c, url="https://a.ir/3")
    assert left.status == SourcePage.Status.PENDING and left.queued_run is None

    r2 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r2.id)
    left.refresh_from_db()
    assert left.status == SourcePage.Status.OK


def test_budget_exceeded_stops_gracefully(env):
    c, set_deps = env
    c.seed_urls = ["https://b.ir/1"]
    c.topics = []
    c.dims = {}
    c.save()

    def gen_budget(profile, msgs, **kw):
        raise BudgetExceeded("100 of 50")

    set_deps(
        gen_budget,
        {
            "https://b.ir/1": fetcher.FetchResult(
                "ok", 200, text="محتوای صفحه " * 60, links=[], by="httpx"
            )
        },
        {},
    )
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id}, token_budget=50)
    runner.execute(r.id)
    r.refresh_from_db()
    assert r.status == Run.Status.DONE
    assert r.output["stats"]["stopped"] == "budget"


def test_cancel_stays_cancelled(env):
    c, set_deps = env
    c.seed_urls = ["https://c.ir/1"]
    c.topics = []
    c.dims = {}
    c.save()
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})

    def gen_and_cancel(profile, msgs, **kw):
        Run.objects.filter(pk=r.id).update(status=Run.Status.CANCELLED)
        return ChatResult(text=_ext_json())

    set_deps(
        gen_and_cancel,
        {"https://c.ir/1": fetcher.FetchResult("ok", 200, text="متن " * 80, links=[], by="httpx")},
        {},
    )
    runner.execute(r.id)
    r.refresh_from_db()
    assert r.status == Run.Status.CANCELLED
    assert RunEvent.objects.filter(run=r, type="run", payload__status="cancelled").exists()


def test_enrich(env):
    c, set_deps = env
    c.topics = []
    c.dims = {}
    c.enrich_min_score = 50
    c.save()
    co = ProfileType.objects.get(slug="company")
    lead = Lead.objects.create(
        campaign=c,
        type=co,
        name="پارس چیلر",
        name_key="پارس چیلر",
        city="تهران",
        relevance=90,
        score=60,
    )

    def gen(profile, msgs, **kw):
        return ChatResult(
            text=_ext_json(
                leads=[
                    {
                        "type": "company",
                        "name": "پارس چیلر",
                        "city": "تهران",
                        "relevance": 90,
                        "contacts": [{"kind": "phone", "value": "09121112233"}],
                        "evidence": "09121112233",
                    }
                ]
            )
        )

    set_deps(
        gen,
        {
            "https://enrich.ir/p": fetcher.FetchResult(
                "ok", 200, text="پارس چیلر تهران 09121112233 " * 20, links=[], by="httpx"
            )
        },
        {
            "پارس چیلر تهران شماره تماس": [
                {"title": "E", "url": "https://enrich.ir/p", "snippet": ""}
            ]
        },
    )
    r = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r.id)
    lead.refresh_from_db()
    assert lead.enriched_at is not None
    assert lead.identifiers.filter(kind="phone", value="+989121112233").exists()


def test_restart_is_idempotent(env):
    c, set_deps = env
    c.seed_urls = ["https://r.ir/1", "https://r.ir/2"]
    c.topics = []
    c.dims = {}
    c.save()

    calls = {"n": 0}

    def gen(profile, msgs, **kw):
        calls["n"] += 1
        return ChatResult(
            text=_ext_json(
                leads=[
                    {"type": "company", "name": "شرکت تست پایدار", "city": "تهران", "relevance": 70}
                ]
            )
        )

    set_deps(
        gen,
        {
            "https://r.ir/1": fetcher.FetchResult(
                "ok", 200, text="شرکت تست پایدار یک " * 25, links=[], by="httpx"
            ),
            "https://r.ir/2": fetcher.FetchResult(
                "ok", 200, text="شرکت تست پایدار دو " * 25, links=[], by="httpx"
            ),
        },
        {},
    )
    r1 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r1.id)
    assert Lead.objects.filter(campaign=c).count() == 1

    # Re-run fresh from start after crash simulation: same lead, no duplicates
    r2 = Run.objects.create(workflow="leads", input={"campaign_id": c.id})
    runner.execute(r2.id)
    assert Lead.objects.filter(campaign=c).count() == 1
