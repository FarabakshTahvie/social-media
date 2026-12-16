"""Phase 35: leads (customer finder) panel pages, CSV export and run_continue wiring."""

import csv
import io
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.utils import timezone

from apps.leads import seed, tasks
from apps.leads import service as leads_service
from apps.leads.models import (
    Campaign,
    Evidence,
    Lead,
    LeadIdentifier,
    ProfileType,
    Project,
    SourcePage,
)
from apps.llm.models import ApiKey, Provider
from apps.panel import flow as flow_mod
from apps.workflows.events import emit
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c():
    call_command("seed_models")
    u = get_user_model().objects.create_user("leads-admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def _types():
    return list(ProfileType.objects.values_list("pk", flat=True))


def _form_data(**over):
    data = {
        "name": "تهویه مطبوع",
        "brief": "فروش چیلر و هواساز به پیمانکاران",
        "topics": "پیمانکار تهویه\nشرکت تاسیسات",
        "seed_urls": "https://a.ir/list",
        "dims_geo": "تهران\nشیراز",
        "dims_kind": "برج مسکونی",
        "dims_source": "وب",
        "profile_types": [str(x) for x in _types()],
        "interval_hours": "24",
        "max_queries": "8",
        "cells_per_run": "4",
        "max_pages": "30",
        "max_depth": "1",
        "enrich_min_score": "55",
        "token_budget": "",
    }
    data.update(over)
    return data


def _campaign(**over):
    seed.ensure()
    over.setdefault("name", "تهویه")
    over.setdefault("brief", "فروش چیلر")
    camp = Campaign.objects.create(**over)
    camp.profile_types.set(ProfileType.objects.all())
    return camp


def _gemini_key():
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g", secret="AIzaTEST123456"
    )


def test_campaign_form_validation(c):
    # no topic / seed / dim -> error, nothing created
    r = c.post(
        "/panel/leads/new/",
        _form_data(topics="", seed_urls="", dims_geo="", dims_kind="", dims_source=""),
        **HX,
    )
    assert r.status_code == 200 and Campaign.objects.count() == 0
    assert "حداقل یکی" in r.content.decode()

    # bad URL rejected
    r = c.post("/panel/leads/new/", _form_data(seed_urls="ftp://bad\nnot a url"), **HX)
    assert Campaign.objects.count() == 0
    assert "http://" in r.content.decode()

    # product of dims over 2000 rejected
    many_kinds = "\n".join(f"نوع{i}" for i in range(65))
    r = c.post(
        "/panel/leads/new/",
        _form_data(topics="", seed_urls="", geo_iran="on", dims_geo="", dims_kind=many_kinds),
        **HX,
    )
    assert Campaign.objects.count() == 0
    assert "2000" in r.content.decode()

    # geo_iran expands to 31 provinces
    r = c.post(
        "/panel/leads/new/",
        _form_data(topics="", seed_urls="", geo_iran="on", dims_geo="تهران"),
        **HX,
    )
    assert r.status_code == 204 and "HX-Redirect" in r
    camp = Campaign.objects.get()
    assert len(camp.dims["geo"]) == 31
    assert len(seed.IRAN_PROVINCES) == 31
    assert "تهران" in camp.dims["geo"] and camp.dims["kind"] == ["برج مسکونی"]

    # plain POST redirects to the campaign page
    r2 = c.post("/panel/leads/new/", _form_data(name="دوم"))
    assert (
        r2.status_code == 302
        and f"/panel/leads/{Campaign.objects.latest('id').pk}/" in r2["Location"]
    )


def test_run_now(c, monkeypatch, django_capture_on_commit_callbacks):
    camp = _campaign()
    enqueued = []
    monkeypatch.setattr(tasks.execute, "delay", lambda rid: enqueued.append(rid))

    # profiles have no usable key -> 409 with a toast
    r = c.post(f"/panel/leads/{camp.pk}/run/", **HX)
    assert r.status_code == 409 and Run.objects.count() == 0
    assert "HX-Trigger" in r

    _gemini_key()
    with django_capture_on_commit_callbacks(execute=True):
        r = c.post(f"/panel/leads/{camp.pk}/run/", **HX)
    assert r.status_code == 204
    run = Run.objects.get()
    assert run.workflow == "leads" and run.status == Run.Status.QUEUED
    assert run.input == {"campaign_id": camp.pk}
    assert enqueued == [str(run.id)]

    # an active run blocks a second one
    r = c.post(f"/panel/leads/{camp.pk}/run/", **HX)
    assert r.status_code == 409 and Run.objects.count() == 1


def test_table_filters_and_detail_status(c):
    camp = _campaign(last_run_at=timezone.now() - timedelta(hours=2))
    other = _campaign(name="دیگر")
    co = ProfileType.objects.get(slug="company")
    eng = ProfileType.objects.get(slug="engineer")
    old = timezone.now() - timedelta(days=3)
    lead = Lead.objects.create(
        campaign=camp,
        type=co,
        name="شرکت تهویه آلفا",
        name_key="تهویه آلفا",
        city="تهران",
        score=80,
        relevance=70,
        status="new",
        attributes={"field": "تهویه", "cities": ["تهران", "کرج"]},
        first_seen_at=timezone.now(),
    )
    Lead.objects.create(
        campaign=camp,
        type=eng,
        name="مهندس رضایی",
        name_key="رضایی",
        city="شیراز",
        score=30,
        relevance=40,
        status="ignored",
        first_seen_at=old,
    )
    Lead.objects.create(
        campaign=other, type=co, name="شرکت کمپین دیگر", name_key="دیگر", city="تهران", score=99
    )
    LeadIdentifier.objects.create(lead=lead, campaign=camp, kind="phone", value="+989123456789")
    Evidence.objects.create(
        lead=lead,
        field="phone",
        value="+989123456789",
        source_url="https://a.ir/p1",
        snippet="تماس ۰۹۱۲۳۴۵۶۷۸۹",
    )

    html = c.get(f"/panel/leads/{camp.pk}/table/", **HX).content.decode()
    assert "شرکت تهویه آلفا" in html and "مهندس رضایی" in html
    assert "شرکت کمپین دیگر" not in html
    assert html.index("شرکت تهویه آلفا") < html.index("مهندس رضایی")  # score desc

    html = c.get(f"/panel/leads/{camp.pk}/table/", {"type": "engineer"}, **HX).content.decode()
    assert "مهندس رضایی" in html and "شرکت تهویه آلفا" not in html

    html = c.get(f"/panel/leads/{camp.pk}/table/", {"status": "ignored"}, **HX).content.decode()
    assert "مهندس رضایی" in html and "شرکت تهویه آلفا" not in html

    html = c.get(f"/panel/leads/{camp.pk}/table/", {"min_score": "50"}, **HX).content.decode()
    assert "شرکت تهویه آلفا" in html and "مهندس رضایی" not in html

    html = c.get(f"/panel/leads/{camp.pk}/table/", {"q": "شیراز"}, **HX).content.decode()
    assert "مهندس رضایی" in html and "شرکت تهویه آلفا" not in html

    html = c.get(f"/panel/leads/{camp.pk}/table/", {"new": "1"}, **HX).content.decode()
    assert "شرکت تهویه آلفا" in html and "مهندس رضایی" not in html

    # detail modal: fields, identifiers, attributes, evidence, projects
    Project.objects.create(
        campaign=camp, name="برج نیایش", name_key="نیایش", city="تهران", stage="structure"
    )
    detail = c.get(f"/panel/leads/lead/{lead.pk}/", **HX).content.decode()
    assert "شرکت تهویه آلفا" in detail and "+989123456789" in detail
    assert "تهویه" in detail and "تهران، کرج" in detail
    assert "https://a.ir/p1" in detail and "تماس ۰۹۱۲۳۴۵۶۷۸۹" in detail
    assert 'rel="noopener noreferrer"' in detail

    r = c.post(f"/panel/leads/lead/{lead.pk}/", {"status": "contacted", "note": "تماس گرفتم"}, **HX)
    lead.refresh_from_db()
    assert r.status_code == 200 and lead.status == "contacted" and lead.note == "تماس گرفتم"
    assert "تماس گرفتم" in r.content.decode()


def test_export_csv(c):
    camp = _campaign()
    other = _campaign(name="دیگر")
    co = ProfileType.objects.get(slug="company")
    lead = Lead.objects.create(
        campaign=camp,
        type=co,
        name="=SUM(A1)",
        name_key="sum",
        city="تهران",
        score=77,
        relevance=60,
        status="reviewed",
        summary="خلاصه",
        attributes={"field": "تهویه"},
    )
    LeadIdentifier.objects.create(lead=lead, campaign=camp, kind="phone", value="+989123456789")
    LeadIdentifier.objects.create(lead=lead, campaign=camp, kind="email", value="a@b.ir")
    LeadIdentifier.objects.create(lead=lead, campaign=camp, kind="instagram", value="pars")
    Evidence.objects.create(lead=lead, field="name", value="=SUM(A1)", source_url="https://s1.ir/a")
    Evidence.objects.create(lead=lead, field="name", value="=SUM(A1)", source_url="https://s2.ir/b")
    Evidence.objects.create(lead=lead, field="name", value="=SUM(A1)", source_url="https://s3.ir/c")
    Evidence.objects.create(lead=lead, field="name", value="=SUM(A1)", source_url="https://s4.ir/d")
    Lead.objects.create(
        campaign=other, type=co, name="شرکت دیگر", name_key="دیگر", city="تهران", score=90
    )

    r = c.get(f"/panel/leads/{camp.pk}/export/")
    assert r.status_code == 200 and r["Content-Type"].startswith("text/csv")
    raw = r.content.decode("utf-8")
    assert raw.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(raw.lstrip("\ufeff"))))
    assert rows[0][0] == "نوع" and "نام" in rows[0] and "منابع" in rows[0]
    assert len(rows) == 2
    row = rows[1]
    assert row[1] == "'=SUM(A1)"  # formula injection guard
    assert row[3] == "77" and row[4] == "reviewed"
    assert "+989123456789" in row[5] and "a@b.ir" in row[6] and "instagram:pars" in row[8]
    assert "field=تهویه" in row[10]
    assert row[13].count("https://s") == 3 and "https://s4.ir/d" not in row[13]
    assert "شرکت دیگر" not in raw


def test_run_continue_enqueues_for_leads(c, monkeypatch):
    enqueued = []
    monkeypatch.setattr(leads_service, "enqueue", lambda rid: enqueued.append(str(rid)))

    stale = Run.objects.create(
        workflow="leads",
        status=Run.Status.RUNNING,
        heartbeat_at=timezone.now() - timedelta(seconds=200),
    )
    r = c.post(f"/panel/runs/{stale.pk}/continue/", **HX)
    assert r.status_code == 200 and enqueued == [str(stale.id)]

    fresh = Run.objects.create(
        workflow="leads",
        status=Run.Status.RUNNING,
        heartbeat_at=timezone.now(),
    )
    r = c.post(f"/panel/runs/{fresh.pk}/continue/", **HX)
    assert r.status_code == 409 and enqueued == [str(stale.id)]

    queued = Run.objects.create(workflow="leads", status=Run.Status.QUEUED)
    r = c.post(f"/panel/runs/{queued.pk}/continue/", **HX)
    assert r.status_code == 409


def test_flow_shows_log_events():
    run = Run.objects.create(workflow="leads", status="done")
    emit(run.id, "step", label="جمع‌بندی")
    emit(run.id, "log", agent="leads", text="۷ lead تازه، ۳ صفحه بلاک")
    flow = flow_mod.build_flow(run)
    note = flow.phases[0].lanes["leads"].items[0]
    assert note.kind == "note" and note.text == "۷ lead تازه، ۳ صفحه بلاک"
    assert flow.phases[0].lanes["leads"].label == "مشتری‌یاب"


def test_campaign_page_and_list_render(c):
    camp = _campaign()
    SourcePage.objects.create(
        campaign=camp, url_key="a.ir/x", url="https://a.ir/x", domain="a.ir", status="ok"
    )
    page = c.get(f"/panel/leads/{camp.pk}/")
    assert page.status_code == 200
    html = page.content.decode()
    assert "تهویه" in html and "اجرا الان" in html and "CSV" in html
    assert f"/panel/leads/{camp.pk}/export/" in html
    assert "پروفایل‌های مشتری‌یاب آماده نیستند" in html  # no key yet
    listing = c.get("/panel/leads/").content.decode()
    assert "تهویه" in listing and "کمپین تازه" in listing
    nav = listing.split('href="/panel/leads/"')[0].rsplit("nav-item", 1)[1]
    assert "is-active" in nav
