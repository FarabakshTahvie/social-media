"""Leads (customer finder): campaign pages, lead table, detail modal and CSV export."""

import csv
import io
from urllib.parse import urlencode

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.leads import service
from apps.leads.models import (
    Campaign,
    Evidence,
    Lead,
    LeadIdentifier,
    ProfileType,
    Project,
    SourcePage,
)
from apps.panel import labels, setup
from apps.panel.forms import CampaignForm
from apps.panel.htmx import toast
from apps.panel.views import staff
from apps.services.keys import candidates
from apps.workflows import runner
from apps.workflows.models import Run

LEAD_PROFILES = ("lead_planner", "lead_extractor", "lead_judge")
PAGE_SIZE = 50
FORM = "panel/_lead_form.html"
TABLE = "panel/_lead_table.html"
DETAIL = "panel/_lead_detail.html"


def _readiness() -> dict:
    from apps.llm.models import Profile

    profiles = []
    for slug in LEAD_PROFILES:
        p = Profile.objects.filter(slug=slug, is_active=True).first()
        ok = bool(p) and setup.profile_ready(p)[0]
        fa_name, _ = labels.profile_label(slug)
        profiles.append({"slug": slug, "label": fa_name, "ok": ok})
    missing_services = [s for s in ("tavily", "firecrawl") if not candidates(s)]
    return {
        "profiles": profiles,
        "profiles_ready": all(x["ok"] for x in profiles),
        "missing_services": missing_services,
    }


def _active_run_ids() -> set[int]:
    ids: set[int] = set()
    for inp in Run.objects.filter(
        workflow="leads", status__in=[Run.Status.QUEUED, Run.Status.RUNNING]
    ).values_list("input", flat=True):
        if isinstance(inp, dict) and inp.get("campaign_id") is not None:
            ids.add(int(inp["campaign_id"]))
    return ids


def _table_ctx(campaign: Campaign, params) -> dict:
    qs = Lead.objects.filter(campaign=campaign).select_related("type")
    type_slug = (params.get("type") or "").strip()
    status = (params.get("status") or "").strip()
    q = (params.get("q") or "").strip()
    min_score = (params.get("min_score") or "").strip()
    only_new = params.get("new") == "1"
    if type_slug:
        qs = qs.filter(type__slug=type_slug)
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(city__icontains=q))
    if min_score.isdigit():
        qs = qs.filter(score__gte=int(min_score))
    if only_new and campaign.last_run_at:
        qs = qs.filter(first_seen_at__gt=campaign.last_run_at)
    total = qs.count()
    try:
        page = max(1, int(params.get("page") or 1))
    except ValueError:
        page = 1
    offset = (page - 1) * PAGE_SIZE
    leads = list(qs.order_by("-score", "-last_seen_at")[offset : offset + PAGE_SIZE])
    idents: dict[int, list[LeadIdentifier]] = {}
    for ident in LeadIdentifier.objects.filter(lead__in=leads).order_by("kind", "value"):
        idents.setdefault(ident.lead_id, []).append(ident)
    for lead in leads:
        lead.ident_list = idents.get(lead.id, [])
        lead.status_fa = dict(Lead.Status.choices).get(lead.status, lead.status)
    qs_params = {
        k: v
        for k, v in {
            "type": type_slug,
            "status": status,
            "q": q,
            "min_score": min_score,
            "new": "1" if only_new else "",
        }.items()
        if v
    }
    return {
        "campaign": campaign,
        "leads": leads,
        "total": total,
        "page": page,
        "has_prev": page > 1,
        "has_next": offset + PAGE_SIZE < total,
        "prev_qs": urlencode({**qs_params, "page": page - 1}),
        "next_qs": urlencode({**qs_params, "page": page + 1}),
        "filters": {
            "type": type_slug,
            "status": status,
            "q": q,
            "min_score": min_score,
            "new": only_new,
        },
        "types": list(campaign.profile_types.all()),
        "statuses": Lead.Status.choices,
    }


def _campaign_ctx(campaign: Campaign, form=None, **extra) -> dict:
    if form is None:
        form = CampaignForm(initial=CampaignForm().initial_from(campaign))
    runs = list(
        Run.objects.filter(workflow="leads", input__campaign_id=campaign.id).order_by(
            "-created_at"
        )[:10]
    )
    for r in runs:
        r.orphan = runner.is_orphan(r)
    return {
        "page": "leads",
        "campaign": campaign,
        "form": form,
        "form_action": reverse("panel-lead-save", args=[campaign.pk]),
        "runs": runs,
        "projects": list(Project.objects.filter(campaign=campaign).order_by("-last_seen_at")[:30]),
        "stats": {
            "leads": Lead.objects.filter(campaign=campaign).count(),
            "new_leads": Lead.objects.filter(campaign=campaign, status=Lead.Status.NEW).count(),
            "projects": Project.objects.filter(campaign=campaign).count(),
            "pages": SourcePage.objects.filter(campaign=campaign).count(),
        },
        "active": campaign.id in _active_run_ids(),
        **_readiness(),
        **extra,
    }


def _form_response(request, form, campaign=None, *, saved: bool = False):
    ctx = {
        "form": form,
        "form_action": reverse("panel-lead-save", args=[campaign.pk])
        if campaign is not None
        else reverse("panel-leads-new"),
    }
    if campaign is not None:
        ctx["campaign"] = campaign
    resp = render(request, FORM, ctx)
    if saved:
        resp = toast(resp, "کمپین ذخیره شد", "success")
    return resp


@staff
def leads_list(request):
    campaigns = list(Campaign.objects.annotate(leads_count=Count("leads")).order_by("-created_at"))
    active = _active_run_ids()
    for c in campaigns:
        c.active = c.id in active
    return render(
        request,
        "panel/leads.html",
        {
            "page": "leads",
            "campaigns": campaigns,
            "form": CampaignForm(),
            "form_action": reverse("panel-leads-new"),
            "submit_label": "ساخت کمپین",
            **_readiness(),
        },
    )


@staff
@require_POST
def campaign_create(request):
    form = CampaignForm(request.POST)
    if form.is_valid():
        campaign = form.save()
        if request.htmx:
            resp = HttpResponse(status=204)
            resp["HX-Redirect"] = reverse("panel-lead-campaign", args=[campaign.pk])
            return resp
        return redirect("panel-lead-campaign", pk=campaign.pk)
    resp = _form_response(request, form)
    resp["HX-Retarget"] = "#lead-form"
    return resp


@staff
def campaign_page(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    ctx = _campaign_ctx(campaign, table=_table_ctx(campaign, request.GET))
    return render(request, "panel/lead_campaign.html", ctx)


@staff
@require_POST
def campaign_save(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    form = CampaignForm(request.POST)
    if form.is_valid():
        form.save(campaign)
        return _form_response(
            request,
            CampaignForm(initial=CampaignForm().initial_from(campaign)),
            campaign,
            saved=True,
        )
    return _form_response(request, form, campaign)


@staff
@require_POST
def campaign_toggle(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    campaign.enabled = not campaign.enabled
    campaign.save(update_fields=["enabled"])
    if request.htmx:
        resp = HttpResponse(status=204)
        resp["HX-Refresh"] = "true"
        return resp
    return redirect("panel-lead-campaign", pk=campaign.pk)


@staff
@require_POST
def campaign_delete(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    campaign.delete()
    if request.htmx:
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = reverse("panel-leads")
        return resp
    return redirect("panel-leads")


@staff
@require_POST
def campaign_run(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    if campaign.id in _active_run_ids():
        return toast(HttpResponse(status=409), "این کمپین همین حالا یک اجرای فعال دارد", "warning")
    if not _readiness()["profiles_ready"]:
        return toast(
            HttpResponse(status=409),
            "پروفایل‌های مشتری‌یاب آماده نیستند: seed_models را اجرا کن و برای مدل‌هایشان کلید بگذار",
            "warning",
        )
    run = service.start_campaign_run(campaign)
    if run is None:
        return toast(HttpResponse(status=409), "این کمپین همین حالا یک اجرای فعال دارد", "warning")
    return toast(HttpResponse(status=204), "اجرا در صف قرار گرفت", "success")


@staff
def campaign_table(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    return render(request, TABLE, _table_ctx(campaign, request.GET))


def _detail_ctx(lead: Lead, **extra) -> dict:
    attrs = [
        (k, "، ".join(map(str, v)) if isinstance(v, list) else str(v))
        for k, v in (lead.attributes or {}).items()
    ]
    return {
        "lead": lead,
        "attrs": attrs,
        "status_fa": dict(Lead.Status.choices).get(lead.status, lead.status),
        "identifiers": list(lead.identifiers.order_by("kind", "value")),
        "evidence": list(lead.evidence.order_by("-seen_at", "-id")[:60]),
        "projects": list(
            Project.objects.filter(roles__lead=lead).distinct().order_by("-last_seen_at")[:20]
        ),
        "statuses": Lead.Status.choices,
        "types": list(ProfileType.objects.all()),
        **extra,
    }


@staff
def lead_detail(request, pk):
    lead = get_object_or_404(Lead.objects.select_related("type", "campaign"), pk=pk)
    if request.method == "POST":
        status = request.POST.get("status", "")
        if status in dict(Lead.Status.choices):
            lead.status = status
        lead.note = request.POST.get("note", "").strip()[:4000]
        lead.save(update_fields=["status", "note", "updated_at"])
        return render(request, DETAIL, _detail_ctx(lead, saved=True))
    return render(request, DETAIL, _detail_ctx(lead))


def _safe_cell(value) -> str:
    s = "" if value is None else str(value)
    if s[:1] in ("=", "+", "-", "@"):
        return "'" + s
    return s


@staff
def campaign_export(request, pk):
    campaign = get_object_or_404(Campaign, pk=pk)
    leads = list(
        Lead.objects.filter(campaign=campaign)
        .select_related("type")
        .order_by("-score", "-last_seen_at")
    )
    idents: dict[int, dict[str, list[str]]] = {}
    for ident in LeadIdentifier.objects.filter(lead__in=leads).order_by("value"):
        idents.setdefault(ident.lead_id, {}).setdefault(ident.kind, []).append(ident.value)
    sources: dict[int, list[str]] = {}
    seen: dict[int, set[str]] = {}
    for lead_id, url in (
        Evidence.objects.filter(lead__in=leads).order_by("id").values_list("lead_id", "source_url")
    ):
        bucket = sources.setdefault(lead_id, [])
        if url and url not in seen.setdefault(lead_id, set()) and len(bucket) < 3:
            seen[lead_id].add(url)
            bucket.append(url)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "نوع",
            "نام",
            "شهر",
            "امتیاز",
            "وضعیت",
            "تلفن‌ها",
            "ایمیل‌ها",
            "سایت‌ها",
            "شبکه‌ها",
            "خلاصه",
            "attributes",
            "اولین مشاهده",
            "آخرین مشاهده",
            "منابع",
        ]
    )
    for lead in leads:
        kinds = idents.get(lead.id, {})
        socials = [
            f"{k}:{v}" for k in ("instagram", "telegram", "linkedin") for v in kinds.get(k, [])
        ]
        writer.writerow(
            [
                _safe_cell(lead.type.slug),
                _safe_cell(lead.name),
                _safe_cell(lead.city),
                lead.score,
                lead.status,
                _safe_cell("، ".join(kinds.get("phone", []))),
                _safe_cell("، ".join(kinds.get("email", []))),
                _safe_cell("، ".join(kinds.get("website", []))),
                _safe_cell("، ".join(socials)),
                _safe_cell(lead.summary),
                _safe_cell(", ".join(f"{k}={v}" for k, v in (lead.attributes or {}).items())),
                timezone.localtime(lead.first_seen_at).strftime("%Y-%m-%d %H:%M"),
                timezone.localtime(lead.last_seen_at).strftime("%Y-%m-%d %H:%M"),
                _safe_cell(" ، ".join(sources.get(lead.id, []))),
            ]
        )
    body = "\ufeff" + buf.getvalue()
    resp = HttpResponse(body, content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="leads-{campaign.pk}.csv"'
    return resp
