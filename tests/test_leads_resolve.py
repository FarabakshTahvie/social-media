import json
import uuid

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.leads import contacts, resolve, seed
from apps.leads.models import Campaign, Evidence, Lead, LeadIdentifier, ProfileType, ProjectRole
from apps.leads.schemas import (
    ExtractedAttribute,
    ExtractedContact,
    ExtractedLead,
    ExtractedProject,
    PageExtraction,
    RoleLink,
)
from apps.llm.models import ApiKey, Provider
from apps.llm.types import ChatResult

pytestmark = pytest.mark.django_db


def _setup_campaign():
    seed.ensure()
    c = Campaign.objects.create(name="تست", brief="فروش چیلر")
    c.profile_types.set(ProfileType.objects.all())
    return c


def test_identifier_match_merges_and_adds_evidence():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    now = timezone.now()
    rid = uuid.uuid4()
    stats = {}

    found1 = contacts.extract("09123456789", [])
    ext1 = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="contractor",
                name="شرکت تهویه آلفا",
                city="تهران",
                relevance=70,
                contacts=[ExtractedContact(kind="phone", value="09123456789")],
                evidence="شرکت تهویه آلفا 09123456789",
            )
        ],
    )
    resolve.apply_extraction(
        c, ext1, found1, "https://a.ir/1", run_id=rid, now=now, index=idx, stats=stats
    )
    assert Lead.objects.count() == 1

    found2 = contacts.extract("09123456789 info@alpha.ir", [])
    ext2 = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="contractor",
                name="گروه تهویه آلفا",
                city="تهران",
                relevance=85,
                contacts=[
                    ExtractedContact(kind="phone", value="+989123456789"),
                    ExtractedContact(kind="email", value="info@alpha.ir"),
                ],
                evidence="info@alpha.ir",
            )
        ],
    )
    resolve.apply_extraction(
        c, ext2, found2, "https://b.ir/2", run_id=rid, now=now, index=idx, stats=stats
    )
    assert Lead.objects.count() == 1
    lead = Lead.objects.get()
    assert set(lead.identifiers.values_list("kind", "value")) == {
        ("phone", "+989123456789"),
        ("email", "info@alpha.ir"),
    }
    assert Evidence.objects.filter(lead=lead, field="email", source_url="https://b.ir/2").exists()


def test_fill_if_empty_never_overwrites():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    now = timezone.now()
    rid = uuid.uuid4()
    stats = {}
    found = contacts.extract("09123456789", [])

    ext1 = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="contractor",
                name="پیمانکار پارس",
                city="تهران",
                relevance=60,
                contacts=[ExtractedContact(kind="phone", value="09123456789")],
                attributes=[
                    ExtractedAttribute(key="contractor_grade", values=["پایه ۱"]),
                    ExtractedAttribute(key="specialties", values=["تهویه", "تاسیسات"]),
                ],
                evidence="پارس",
            )
        ],
    )
    resolve.apply_extraction(
        c, ext1, found, "https://a.ir/1", run_id=rid, now=now, index=idx, stats=stats
    )

    ext2 = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="contractor",
                name="پیمانکار پارس",
                city="شیراز",
                relevance=80,
                contacts=[ExtractedContact(kind="phone", value="09123456789")],
                attributes=[
                    ExtractedAttribute(key="contractor_grade", values=["پایه ۲"]),
                    ExtractedAttribute(key="specialties", values=["تهویه", "برق"]),
                ],
                evidence="پارس ۲",
            )
        ],
    )
    resolve.apply_extraction(
        c, ext2, found, "https://b.ir/2", run_id=rid, now=now, index=idx, stats=stats
    )

    lead = Lead.objects.get()
    assert lead.city == "تهران"
    assert lead.attributes["contractor_grade"] == "پایه ۱"
    assert lead.attributes["specialties"] == ["تهویه", "تاسیسات", "برق"]


def test_two_leads_merge_on_bridging_identifiers():
    c = _setup_campaign()
    pt = ProfileType.objects.get(slug="company")
    l1 = Lead.objects.create(
        campaign=c, type=pt, name="شرکت الف", name_key="الف", city="تهران", relevance=60
    )
    l2 = Lead.objects.create(
        campaign=c, type=pt, name="شرکت ب", name_key="ب", city="تهران", relevance=80
    )
    LeadIdentifier.objects.create(lead=l1, campaign=c, kind="phone", value="+989121111111")
    LeadIdentifier.objects.create(lead=l2, campaign=c, kind="email", value="a@b.ir")

    idx = resolve.LeadIndex(c)
    now = timezone.now()
    found = contacts.extract("09121111111 a@b.ir", [])
    ext = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="company",
                name="شرکت الف",
                contacts=[
                    ExtractedContact(kind="phone", value="09121111111"),
                    ExtractedContact(kind="email", value="a@b.ir"),
                ],
                evidence="پل",
            )
        ],
    )
    resolve.apply_extraction(
        c, ext, found, "https://a.ir", run_id=uuid.uuid4(), now=now, index=idx, stats={}
    )
    assert Lead.objects.count() == 1
    kept = Lead.objects.get()
    assert kept.id == l1.id and kept.relevance == 80
    assert kept.identifiers.count() == 2


def test_shared_phone_on_one_page_is_dropped():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    found = contacts.extract("02188776655", [])
    ext = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="company",
                name="شرکت یکم",
                contacts=[ExtractedContact(kind="phone", value="02188776655")],
            ),
            ExtractedLead(
                type="company",
                name="شرکت دوم",
                contacts=[ExtractedContact(kind="phone", value="02188776655")],
            ),
        ],
    )
    resolve.apply_extraction(
        c,
        ext,
        found,
        "https://dir.ir",
        run_id=uuid.uuid4(),
        now=timezone.now(),
        index=idx,
        stats={},
    )
    assert Lead.objects.count() == 2
    assert LeadIdentifier.objects.count() == 0


def test_cross_type_identifier_not_attached():
    c = _setup_campaign()
    co = ProfileType.objects.get(slug="company")
    l_co = Lead.objects.create(campaign=c, type=co, name="شرکت سپهر", name_key="سپهر", city="تهران")
    LeadIdentifier.objects.create(lead=l_co, campaign=c, kind="phone", value="+989123456789")

    idx = resolve.LeadIndex(c)
    found = contacts.extract("09123456789", [])
    ext = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="engineer",
                name="مهندس حمید رضایی",
                city="تهران",
                contacts=[ExtractedContact(kind="phone", value="09123456789")],
            )
        ],
    )
    resolve.apply_extraction(
        c, ext, found, "https://a.ir", run_id=uuid.uuid4(), now=timezone.now(), index=idx, stats={}
    )
    assert Lead.objects.count() == 2
    eng = Lead.objects.get(type__slug="engineer")
    assert not eng.identifiers.exists()


def test_invented_identifiers_dropped():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    found = contacts.extract("صفحه بدون شماره واقعی", [])
    ext = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="company",
                name="شرکت خیالی پارس",
                contacts=[
                    ExtractedContact(kind="phone", value="09129998877"),
                    ExtractedContact(kind="email", value="fake@pars.ir"),
                ],
            )
        ],
    )
    resolve.apply_extraction(
        c, ext, found, "https://a.ir", run_id=uuid.uuid4(), now=timezone.now(), index=idx, stats={}
    )
    assert Lead.objects.count() == 1
    assert LeadIdentifier.objects.count() == 0


def test_fuzzy_bands():
    call_command("seed_models")
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g", secret="AIza1234567890"
    )
    c = _setup_campaign()
    co = ProfileType.objects.get(slug="company")
    Lead.objects.create(
        campaign=c,
        type=co,
        name="پارس تهویه صنعت ایرانیان",
        name_key="پارس تهویه صنعت ایرانیان",
        city="تهران",
    )
    Lead.objects.create(
        campaign=c,
        type=co,
        name="تاسیسات حرارتی برودتی البرز گستر",
        name_key="تاسیسات حرارتی برودتی البرز گستر",
        city="تهران",
    )

    idx = resolve.LeadIndex(c)
    now = timezone.now()
    judge_calls = []

    def fake_gen(profile, msgs, **kw):
        judge_calls.append(profile)
        txt = msgs[1]["content"]
        same = "البرز" in txt
        return ChatResult(text=json.dumps({"same": same, "reason": "ok"}, ensure_ascii=False))

    # >= 92: token_set_ratio('پارس تهویه صنعت ایرانیان', 'پارس تهویه صنعت') == 100 -> no judge
    ext_high = PageExtraction(
        page_status="ok",
        leads=[ExtractedLead(type="company", name="پارس تهویه صنعت", city="تهران")],
    )
    resolve.apply_extraction(
        c,
        ext_high,
        contacts.Found(),
        "https://a.ir",
        run_id=uuid.uuid4(),
        now=now,
        index=idx,
        stats={},
        generate=fake_gen,
    )
    assert judge_calls == []
    assert Lead.objects.count() == 2

    # 80..92 band: "تاسیسات حرارتی البرز گستر" vs "تاسیسات حرارتی برودتی البرز گستر" -> judge called
    ext_mid_same = PageExtraction(
        page_status="ok",
        leads=[ExtractedLead(type="company", name="تاسیسات حرارتی البرز گستر فردا", city="تهران")],
    )
    stats = {}
    resolve.apply_extraction(
        c,
        ext_mid_same,
        contacts.Found(),
        "https://b.ir",
        run_id=uuid.uuid4(),
        now=now,
        index=idx,
        stats=stats,
        generate=fake_gen,
    )
    assert stats["judge_calls"] == 1
    assert Lead.objects.count() == 2

    # different verdict -> new lead
    def fake_diff(profile, msgs, **kw):
        return ChatResult(text=json.dumps({"same": False, "reason": "diff"}))

    Lead.objects.create(
        campaign=c,
        type=co,
        name="مهندسی صنایع سرمایشی خلیج فارس",
        name_key="مهندسی صنایع سرمایشی خلیج فارس",
        city="شیراز",
    )
    idx = resolve.LeadIndex(c)
    ext_mid_diff = PageExtraction(
        page_status="ok",
        leads=[ExtractedLead(type="company", name="صنایع سرمایشی خلیج پارس", city="شیراز")],
    )
    resolve.apply_extraction(
        c,
        ext_mid_diff,
        contacts.Found(),
        "https://c.ir",
        run_id=uuid.uuid4(),
        now=now,
        index=idx,
        stats={},
        generate=fake_diff,
    )
    assert Lead.objects.count() == 4

    # Exhaust MAX_JUDGE_CALLS -> creates new without calling generate
    called_after_cap = []
    stats_cap = {"judge_calls": resolve.MAX_JUDGE_CALLS}
    resolve.apply_extraction(
        c,
        PageExtraction(
            page_status="ok",
            leads=[
                ExtractedLead(type="company", name="تاسیسات حرارتی البرز گستر نوین", city="تهران")
            ],
        ),
        contacts.Found(),
        "https://d.ir",
        run_id=uuid.uuid4(),
        now=now,
        index=idx,
        stats=stats_cap,
        generate=lambda *a, **kw: called_after_cap.append(1),
    )
    assert called_after_cap == []
    assert Lead.objects.count() == 5


def test_single_token_names_exact_only():
    c = _setup_campaign()
    co = ProfileType.objects.get(slug="company")
    Lead.objects.create(campaign=c, type=co, name="شرکت آلفا", name_key="آلفا", city="تهران")
    idx = resolve.LeadIndex(c)
    ext = PageExtraction(
        page_status="ok", leads=[ExtractedLead(type="company", name="آلفاتک", city="تهران")]
    )
    resolve.apply_extraction(
        c,
        ext,
        contacts.Found(),
        "https://a.ir",
        run_id=uuid.uuid4(),
        now=timezone.now(),
        index=idx,
        stats={},
    )
    assert Lead.objects.count() == 2


def test_focus_lead():
    c = _setup_campaign()
    co = ProfileType.objects.get(slug="company")
    focus = Lead.objects.create(
        campaign=c, type=co, name="شرکت تهویه پارس", name_key="تهویه پارس", city="تهران"
    )
    idx = resolve.LeadIndex(c)
    found = contacts.extract("09121234567", [])
    ext = PageExtraction(
        page_status="ok",
        leads=[
            ExtractedLead(
                type="company",
                name="تهویه پارس",
                city="تهران",
                contacts=[ExtractedContact(kind="phone", value="09121234567")],
            ),
            ExtractedLead(type="company", name="شرکت رقیب شیراز", city="شیراز"),
        ],
    )
    stats = {}
    resolve.apply_extraction(
        c,
        ext,
        found,
        "https://a.ir",
        run_id=uuid.uuid4(),
        now=timezone.now(),
        index=idx,
        stats=stats,
        focus_lead=focus,
    )
    assert Lead.objects.count() == 1
    assert focus.identifiers.filter(kind="phone").exists()
    assert stats["dropped"] == 1


def test_unknown_type_dropped():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    ext = PageExtraction(
        page_status="ok",
        leads=[ExtractedLead(type="ghost_type", name="شرکت ناشناس تست")],
    )
    stats = {}
    resolve.apply_extraction(
        c,
        ext,
        contacts.Found(),
        "https://a.ir",
        run_id=uuid.uuid4(),
        now=timezone.now(),
        index=idx,
        stats=stats,
    )
    assert Lead.objects.count() == 0
    assert stats["dropped"] == 1


def test_project_dedupe_stage_and_roles():
    c = _setup_campaign()
    idx = resolve.LeadIndex(c)
    now = timezone.now()
    rid = uuid.uuid4()
    ext1 = PageExtraction(
        page_status="ok",
        leads=[ExtractedLead(type="contractor", name="پیمانکار سازه گستر")],
        projects=[
            ExtractedProject(
                name="برج تجاری نیایش",
                city="تهران",
                stage="structure",
                roles=[RoleLink(lead_name="پیمانکار سازه گستر", role="contractor")],
            )
        ],
    )
    resolve.apply_extraction(
        c, ext1, contacts.Found(), "https://a.ir/1", run_id=rid, now=now, index=idx, stats={}
    )
    # Earlier stage must NOT downgrade; role links properly
    ext2 = PageExtraction(
        page_status="ok",
        leads=[],
        projects=[ExtractedProject(name="برج تجاری نیایش", city="تهران", stage="planning")],
    )
    resolve.apply_extraction(
        c, ext2, contacts.Found(), "https://a.ir/2", run_id=rid, now=now, index=idx, stats={}
    )
    assert c.projects.count() == 1
    pr = c.projects.get()
    assert pr.stage == "structure"
    assert ProjectRole.objects.filter(project=pr, role="contractor").exists()
