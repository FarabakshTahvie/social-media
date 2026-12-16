import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlparse

from django.db import close_old_connections
from django.utils import timezone

from apps.leads import contacts, coverage, fetcher, hashing, prompts, resolve, search, urltools
from apps.leads.models import (
    Campaign,
    CoverageCell,
    DomainState,
    Lead,
    QueryLog,
    SourcePage,
)
from apps.leads.schemas import PageExtraction, QueryPlan
from apps.leads.search import SearchError
from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, BudgetExceeded, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows.events import emit
from apps.workflows.guards import RunCancelled, safe_error
from apps.workflows.models import Run

MAX_RUN_SECONDS = 10800
QUERY_COOLDOWN_DAYS = 14
PAGE_TTL_DAYS = 7
DEAD_RECHECK_DAYS = 30
BLOCKED_RETRY_DAYS = 7
LOGIN_RETRY_DAYS = 30
SEED_MIN_GAP_H = 6
FETCH_WORKERS = 4
FETCH_BATCH = 8
MAX_ENRICH = 10
ENRICH_PAGES = 20
ENRICH_RESULTS = 5

_BAD_ANCHOR_EXTS = (
    ".pdf",
    ".jpg",
    ".jpeg",
    ".png",
    ".webp",
    ".gif",
    ".svg",
    ".zip",
    ".rar",
    ".mp4",
    ".mp3",
    ".docx",
    ".xlsx",
)


@dataclass
class Deps:
    generate: object | None = None
    fetch: object = fetcher.fetch
    search: object = search.run_query


DEPS = Deps()


def ensure_active(run_id, started_at: float | None = None):
    if Run.objects.filter(pk=run_id, status=Run.Status.CANCELLED).exists():
        raise RunCancelled
    if started_at is not None and (time.monotonic() - started_at) > MAX_RUN_SECONDS:
        raise TimeoutError("max run seconds reached")


def _new_stats() -> dict:
    return {
        "queries": 0,
        "results": 0,
        "new_pages": 0,
        "fetched": 0,
        "unchanged": 0,
        "duplicates": 0,
        "blocked": 0,
        "errors": 0,
        "extracted": 0,
        "leads_new": 0,
        "leads_updated": 0,
        "leads_merged": 0,
        "projects_new": 0,
        "judge_calls": 0,
        "enriched": 0,
        "dropped": 0,
        "stopped": "",
    }


def _query_key(q: str) -> str:
    return " ".join((q or "").strip().lower().split())


def should_skip(page: SourcePage, now) -> bool:
    if page.status == SourcePage.Status.PENDING:
        return False
    if page.status == SourcePage.Status.DEAD:
        return bool(
            page.last_fetched_at and page.last_fetched_at > now - timedelta(days=DEAD_RECHECK_DAYS)
        )
    if page.status in (SourcePage.Status.BLOCKED, SourcePage.Status.LOGIN, SourcePage.Status.ERROR):
        return bool(page.next_retry_at and page.next_retry_at > now)
    if page.is_seed:
        return bool(
            page.last_fetched_at and page.last_fetched_at > now - timedelta(hours=SEED_MIN_GAP_H)
        )
    return bool(page.last_fetched_at and page.last_fetched_at > now - timedelta(days=PAGE_TTL_DAYS))


def init_state(state: dict, run_id) -> dict:
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    days = max(2, math.ceil(campaign.interval_hours * 1.5 / 24))
    window_start = (timezone.now().date() - timedelta(days=days)).isoformat()
    return {
        "window_start": window_start,
        "started_at": time.monotonic(),
        "cells": [],
        "planned_queries": [],
        "stats": _new_stats(),
    }


def plan(state: dict, run_id) -> dict:
    ensure_active(run_id, state.get("started_at"))
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    dims = campaign.dims or {}
    has_dims = any(dims.get(k) for k in ("geo", "kind", "source"))
    if not (campaign.topics or []) and not has_dims:
        return {"cells": [], "planned_queries": []}

    now = timezone.now()
    coverage.ensure_cells(campaign)
    cells = coverage.pick(campaign, campaign.cells_per_run, now)
    cutoff = now - timedelta(days=QUERY_COOLDOWN_DAYS)
    recent_logs = list(QueryLog.objects.filter(campaign=campaign).order_by("-created_at")[:40])
    used_keys = set(
        QueryLog.objects.filter(campaign=campaign, created_at__gte=cutoff).values_list(
            "query_key", flat=True
        )
    )
    pt_list = list(campaign.profile_types.filter(is_active=True))

    planned: list[dict] = []
    seen_q: set[str] = set()
    try:
        qp = generate_model(
            "lead_planner",
            prompts.planner_messages(
                campaign.brief, pt_list, cells, recent_logs, campaign.max_queries
            ),
            QueryPlan,
            retries=1,
            generate=DEPS.generate or router.generate,
            run_id=run_id,
            agent="leads:plan",
        )
        for q in qp.queries:
            qk = _query_key(q.query)
            if not qk or len(q.query) > 200 or qk in used_keys or qk in seen_q:
                continue
            seen_q.add(qk)
            cell_id = (
                cells[q.cell].id if (q.cell is not None and 0 <= q.cell < len(cells)) else None
            )
            planned.append({"query": q.query.strip(), "cell_id": cell_id, "kind": q.kind})
            if len(planned) >= campaign.max_queries:
                break
    except (BudgetExceeded, RunCancelled):
        raise
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        planned = []

    if not planned:
        topics = list(campaign.topics or [])
        iter_cells = cells or [None]
        for i, cell in enumerate(iter_cells):
            if len(planned) >= campaign.max_queries:
                break
            topic = topics[i % len(topics)] if topics else ""
            parts = [p for p in [topic, cell.kind if cell else "", cell.geo if cell else ""] if p]
            q_str = " ".join(parts).strip()[:200]
            qk = _query_key(q_str)
            if not qk or qk in used_keys or qk in seen_q:
                continue
            seen_q.add(qk)
            planned.append({"query": q_str, "cell_id": cell.id if cell else None, "kind": "web"})

    return {
        "cells": [c.id for c in cells],
        "planned_queries": planned,
    }


def _queue_url(
    campaign: Campaign,
    url: str,
    *,
    run_id,
    now,
    depth: int,
    is_seed: bool = False,
    query_log: QueryLog | None = None,
    focus_lead: Lead | None = None,
) -> tuple[bool, bool]:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False, False
    domain = p.hostname.lower()
    st = DomainState.objects.filter(domain=domain).first()
    if st and st.blocked_until and st.blocked_until > now:
        return False, False

    uk = urltools.url_key(url)
    page, created = SourcePage.objects.get_or_create(
        campaign=campaign,
        url_key=uk,
        defaults={
            "url": url[:1000],
            "domain": domain[:253],
            "status": SourcePage.Status.PENDING,
            "depth": depth,
            "is_seed": is_seed,
            "queued_run": run_id,
            "query_log": query_log,
            "focus_lead": focus_lead,
        },
    )
    if created:
        return True, True
    if is_seed:
        if (
            page.status == SourcePage.Status.DEAD
            and page.last_fetched_at
            and page.last_fetched_at > now - timedelta(days=DEAD_RECHECK_DAYS)
        ):
            return False, False
        if (
            page.status == SourcePage.Status.ERROR
            and page.next_retry_at
            and page.next_retry_at > now
        ):
            return False, False
        if (
            page.status
            in (SourcePage.Status.OK, SourcePage.Status.UNCHANGED, SourcePage.Status.DUPLICATE)
            and page.last_fetched_at
            and page.last_fetched_at > now - timedelta(hours=SEED_MIN_GAP_H)
        ):
            return False, False
    elif should_skip(page, now):
        return False, False
    page.status = SourcePage.Status.PENDING
    page.queued_run = run_id
    if is_seed:
        page.is_seed = True
    if query_log is not None:
        page.query_log = query_log
    if focus_lead is not None:
        page.focus_lead = focus_lead
    page.save(update_fields=["status", "queued_run", "is_seed", "query_log", "focus_lead"])
    return True, False


def collect(state: dict, run_id) -> dict:
    ensure_active(run_id, state.get("started_at"))
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    stats = dict(state.get("stats") or _new_stats())
    now = timezone.now()
    queued = 0

    for url in campaign.seed_urls or []:
        ok, _ = _queue_url(campaign, url, run_id=run_id, now=now, depth=0, is_seed=True)
        if ok:
            queued += 1

    leftover = list(
        SourcePage.objects.filter(
            campaign=campaign, status=SourcePage.Status.PENDING, queued_run__isnull=True
        ).order_by("depth", "id")[: max(0, campaign.max_pages - queued)]
    )
    if leftover:
        SourcePage.objects.filter(pk__in=[p.pk for p in leftover]).update(queued_run=run_id)
        queued += len(leftover)

    for pq in state.get("planned_queries", []):
        ensure_active(run_id, state.get("started_at"))
        if queued >= campaign.max_pages:
            break
        q_text = pq["query"]
        cell = (
            CoverageCell.objects.filter(pk=pq.get("cell_id")).first() if pq.get("cell_id") else None
        )
        try:
            results = DEPS.search(
                q_text, start_date=state.get("window_start"), kind=pq.get("kind", "web")
            )
        except SearchError as exc:
            emit(
                run_id,
                "log",
                agent="leads",
                text=f"جستجو ناموفق برای «{q_text}»: {safe_error(exc)}",
            )
            continue
        stats["queries"] += 1
        stats["results"] += len(results)
        qlog = QueryLog.objects.create(
            campaign=campaign,
            run_id=run_id,
            query=q_text[:250],
            query_key=_query_key(q_text)[:250],
            cell=cell,
            purpose=QueryLog.Purpose.PLAN,
            results=len(results),
        )
        new_pages = 0
        for item in results:
            if queued >= campaign.max_pages:
                break
            ok, created = _queue_url(
                campaign,
                item.get("url", ""),
                run_id=run_id,
                now=now,
                depth=0,
                query_log=qlog,
            )
            if ok:
                queued += 1
            if created:
                new_pages += 1
        if new_pages:
            QueryLog.objects.filter(pk=qlog.pk).update(new_pages=new_pages)
            stats["new_pages"] += new_pages

    return {"stats": stats}


def _candidate_anchors(
    page: SourcePage,
    links: list[str],
    campaign: Campaign,
    now,
    existing_by_key: dict[str, SourcePage],
) -> list[tuple[int, str, str]]:
    if page.depth >= campaign.max_depth:
        return []
    out: list[tuple[int, str, str]] = []
    seen_uk: set[str] = set()
    for link in links:
        lp = urlparse(link)
        if lp.scheme not in ("http", "https") or not urltools.same_site(page.url, link):
            continue
        if lp.path.lower().endswith(_BAD_ANCHOR_EXTS):
            continue
        uk = urltools.url_key(link)
        if uk == page.url_key or uk in seen_uk:
            continue
        ex = existing_by_key.get(uk)
        if ex is not None and should_skip(ex, now):
            continue
        seen_uk.add(uk)
        path_disp = (lp.path or "/") + (f"?{lp.query}" if lp.query else "")
        out.append((len(out), path_disp[:60], link))
        if len(out) >= prompts.MAX_ANCHORS:
            break
    return out


def _work_page(
    page_id: int,
    *,
    campaign_id: int,
    run_id,
    started_at: float | None,
    simhashes: list[tuple[int, int]],
    existing_by_key: dict[str, SourcePage],
    brief: str,
    pt_list: list,
) -> dict:
    close_old_connections()
    try:
        ensure_active(run_id, started_at)
        page = SourcePage.objects.select_related("focus_lead").get(pk=page_id)
        campaign = Campaign.objects.get(pk=campaign_id)
        now = timezone.now()

        res = DEPS.fetch(page.url)
        if res.status != "ok":
            return {"page_id": page_id, "kind": f"fetch_{res.status}", "res": res}

        ch = hashing.content_hash(res.text)
        if page.content_hash and page.content_hash == ch:
            return {"page_id": page_id, "kind": "unchanged", "res": res, "ch": ch}

        sh = hashing.simhash(res.text)
        if (
            not page.focus_lead_id
            and hashing.near_duplicate(sh, simhashes, exclude_id=page.id) is not None
        ):
            return {"page_id": page_id, "kind": "duplicate", "res": res, "ch": ch, "sh": sh}

        found = contacts.extract(res.text, res.links)
        anchors = _candidate_anchors(page, res.links, campaign, now, existing_by_key)
        anchor_msgs = [(idx, label, urlparse(u).path or "/") for idx, label, u in anchors]
        focus = (page.focus_lead.name, page.focus_lead.city) if page.focus_lead else None
        msgs = prompts.extractor_messages(
            brief, pt_list, page.url, found, anchor_msgs, res.text, focus=focus
        )
        extraction = generate_model(
            "lead_extractor",
            msgs,
            PageExtraction,
            retries=1,
            generate=DEPS.generate or router.generate,
            run_id=run_id,
            agent="leads:extract",
        )
        return {
            "page_id": page_id,
            "kind": "extracted",
            "res": res,
            "ch": ch,
            "sh": sh,
            "found": found,
            "anchors": anchors,
            "extraction": extraction,
        }
    except (BudgetExceeded, RunCancelled, TimeoutError):
        raise
    except Exception as exc:  # noqa: BLE001
        return {"page_id": page_id, "kind": "failed", "error": safe_error(exc)}
    finally:
        close_old_connections()


def process_pages(state: dict, run_id, *, budget: int) -> dict:
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    stats = dict(state.get("stats") or _new_stats())
    started_at = state.get("started_at")
    index = resolve.LeadIndex(campaign)
    pt_list = list(campaign.profile_types.filter(is_active=True))
    fetched = 0
    simhashes = list(
        SourcePage.objects.filter(campaign=campaign, simhash__isnull=False).values_list(
            "id", "simhash"
        )
    )

    while fetched < budget:
        ensure_active(run_id, started_at)
        batch = list(
            SourcePage.objects.select_related("focus_lead", "query_log")
            .filter(campaign=campaign, status=SourcePage.Status.PENDING, queued_run=run_id)
            .order_by("depth", "id")[: min(FETCH_BATCH, budget - fetched)]
        )
        if not batch:
            break
        existing_by_key = {p.url_key: p for p in SourcePage.objects.filter(campaign=campaign)}
        pages_by_id = {p.id: p for p in batch}

        with ThreadPoolExecutor(max_workers=FETCH_WORKERS) as pool:
            futs = [
                pool.submit(
                    _work_page,
                    p.id,
                    campaign_id=campaign.id,
                    run_id=run_id,
                    started_at=started_at,
                    simhashes=list(simhashes),
                    existing_by_key=existing_by_key,
                    brief=campaign.brief,
                    pt_list=pt_list,
                )
                for p in batch
            ]
            for fut in as_completed(futs):
                outcome = fut.result()  # propagates BudgetExceeded / RunCancelled / TimeoutError
                fetched += 1
                stats["fetched"] += 1
                page = pages_by_id[outcome["page_id"]]
                now = timezone.now()
                kind = outcome["kind"]

                if kind == "unchanged":
                    res = outcome["res"]
                    page.status = SourcePage.Status.UNCHANGED
                    page.http_status = res.http_status
                    page.fetched_by = res.by
                    page.last_fetched_at = now
                    page.queued_run = None
                    page.save(
                        update_fields=[
                            "status",
                            "http_status",
                            "fetched_by",
                            "last_fetched_at",
                            "queued_run",
                        ]
                    )
                    stats["unchanged"] += 1
                elif kind == "duplicate":
                    res = outcome["res"]
                    page.status = SourcePage.Status.DUPLICATE
                    page.http_status = res.http_status
                    page.fetched_by = res.by
                    page.content_hash = outcome["ch"]
                    page.simhash = outcome["sh"]
                    page.last_fetched_at = now
                    page.queued_run = None
                    page.save(
                        update_fields=[
                            "status",
                            "http_status",
                            "fetched_by",
                            "content_hash",
                            "simhash",
                            "last_fetched_at",
                            "queued_run",
                        ]
                    )
                    stats["duplicates"] += 1
                elif kind == "extracted":
                    res = outcome["res"]
                    ext: PageExtraction = outcome["extraction"]
                    page.http_status = res.http_status
                    page.fetched_by = res.by
                    page.title = (res.title or page.title)[:300]
                    page.last_fetched_at = now
                    page.queued_run = None
                    if ext.page_status == "blocked":
                        page.status = SourcePage.Status.BLOCKED
                        page.next_retry_at = now + timedelta(days=BLOCKED_RETRY_DAYS)
                        page.save(
                            update_fields=[
                                "http_status",
                                "fetched_by",
                                "title",
                                "last_fetched_at",
                                "queued_run",
                                "status",
                                "next_retry_at",
                            ]
                        )
                        stats["blocked"] += 1
                    elif ext.page_status == "login_wall":
                        page.status = SourcePage.Status.LOGIN
                        page.next_retry_at = now + timedelta(days=LOGIN_RETRY_DAYS)
                        page.save(
                            update_fields=[
                                "http_status",
                                "fetched_by",
                                "title",
                                "last_fetched_at",
                                "queued_run",
                                "status",
                                "next_retry_at",
                            ]
                        )
                    elif ext.page_status == "not_found":
                        page.status = SourcePage.Status.DEAD
                        page.save(
                            update_fields=[
                                "http_status",
                                "fetched_by",
                                "title",
                                "last_fetched_at",
                                "queued_run",
                                "status",
                            ]
                        )
                    else:
                        if (
                            not page.focus_lead_id
                            and hashing.near_duplicate(outcome["sh"], simhashes, exclude_id=page.id)
                            is not None
                        ):
                            page.status = SourcePage.Status.DUPLICATE
                            page.content_hash = outcome["ch"]
                            page.simhash = outcome["sh"]
                            page.save(
                                update_fields=[
                                    "http_status",
                                    "fetched_by",
                                    "title",
                                    "last_fetched_at",
                                    "queued_run",
                                    "status",
                                    "content_hash",
                                    "simhash",
                                ]
                            )
                            stats["duplicates"] += 1
                            continue
                        new_leads = 0
                        if ext.page_status == "ok":
                            new_leads = resolve.apply_extraction(
                                campaign,
                                ext,
                                outcome["found"],
                                page.url,
                                run_id=run_id,
                                now=now,
                                index=index,
                                stats=stats,
                                focus_lead=page.focus_lead,
                                generate=DEPS.generate,
                            )
                        page.status = SourcePage.Status.OK
                        page.content_hash = outcome["ch"]
                        page.simhash = outcome["sh"]
                        simhashes.append((page.id, outcome["sh"]))
                        page.last_extracted_at = now
                        page.leads_found = len(ext.leads)
                        page.fail_count = 0
                        page.save(
                            update_fields=[
                                "http_status",
                                "fetched_by",
                                "title",
                                "last_fetched_at",
                                "queued_run",
                                "status",
                                "content_hash",
                                "simhash",
                                "last_extracted_at",
                                "leads_found",
                                "fail_count",
                            ]
                        )
                        stats["extracted"] += 1
                        if new_leads and page.query_log_id:
                            from django.db.models import F

                            QueryLog.objects.filter(pk=page.query_log_id).update(
                                new_leads=F("new_leads") + new_leads
                            )
                        if page.depth < campaign.max_depth and not page.focus_lead_id:
                            anchors_map = {idx: u for idx, _, u in outcome["anchors"]}
                            cur_queued = SourcePage.objects.filter(
                                campaign=campaign,
                                status=SourcePage.Status.PENDING,
                                queued_run=run_id,
                            ).count()
                            for a_idx in ext.follow[: prompts.MAX_FOLLOW]:
                                if fetched + cur_queued >= budget:
                                    break
                                u = anchors_map.get(a_idx)
                                if not u:
                                    continue
                                ok, created = _queue_url(
                                    campaign,
                                    u,
                                    run_id=run_id,
                                    now=now,
                                    depth=page.depth + 1,
                                    query_log=page.query_log,
                                )
                                if ok:
                                    cur_queued += 1
                                if created:
                                    stats["new_pages"] += 1
                elif kind == "failed":
                    page.status = SourcePage.Status.ERROR
                    page.fail_count += 1
                    page.next_retry_at = now + timedelta(hours=6)
                    page.note = outcome["error"][:200]
                    page.last_fetched_at = now
                    page.queued_run = None
                    page.save(
                        update_fields=[
                            "status",
                            "fail_count",
                            "next_retry_at",
                            "note",
                            "last_fetched_at",
                            "queued_run",
                        ]
                    )
                    stats["errors"] += 1
                else:
                    res = outcome["res"]
                    page.http_status = res.http_status
                    page.fetched_by = res.by
                    page.last_fetched_at = now
                    page.queued_run = None
                    page.note = res.error[:200]
                    if res.status == "blocked":
                        page.status = SourcePage.Status.BLOCKED
                        page.next_retry_at = now + timedelta(days=BLOCKED_RETRY_DAYS)
                        stats["blocked"] += 1
                    elif res.status == "login":
                        page.status = SourcePage.Status.LOGIN
                        page.next_retry_at = now + timedelta(days=LOGIN_RETRY_DAYS)
                    elif res.status == "not_found":
                        page.status = SourcePage.Status.DEAD
                    elif res.status == "skipped":
                        page.status = SourcePage.Status.SKIPPED
                    else:  # fetch_transient
                        page.fail_count += 1
                        if page.fail_count >= 5:
                            page.status = SourcePage.Status.DEAD
                        else:
                            page.status = SourcePage.Status.ERROR
                            page.next_retry_at = now + timedelta(hours=min(2**page.fail_count, 48))
                        stats["errors"] += 1
                    page.save(
                        update_fields=[
                            "http_status",
                            "fetched_by",
                            "last_fetched_at",
                            "queued_run",
                            "note",
                            "status",
                            "next_retry_at",
                            "fail_count",
                        ]
                    )

    return {"stats": stats}


def enrich(state: dict, run_id) -> dict:
    ensure_active(run_id, state.get("started_at"))
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    stats = dict(state.get("stats") or _new_stats())
    now = timezone.now()

    cands = [
        lead
        for lead in Lead.objects.filter(
            campaign=campaign,
            score__gte=campaign.enrich_min_score,
            enriched_at__isnull=True,
        )
        .prefetch_related("identifiers")
        .order_by("-score")
        if not lead.identifiers.filter(kind__in=["phone", "email"]).exists()
    ][:MAX_ENRICH]

    if not cands:
        return {"stats": stats}

    queued = 0
    for lead in cands:
        ensure_active(run_id, state.get("started_at"))
        if queued >= ENRICH_PAGES:
            break
        q = f"{lead.name} {lead.city} شماره تماس".strip()[:200]
        try:
            results = DEPS.search(q, start_date=None, kind="web")
        except SearchError:
            continue
        qlog = QueryLog.objects.create(
            campaign=campaign,
            run_id=run_id,
            query=q,
            query_key=_query_key(q),
            purpose=QueryLog.Purpose.ENRICH,
            results=len(results[:ENRICH_RESULTS]),
        )
        for item in results[:ENRICH_RESULTS]:
            if queued >= ENRICH_PAGES:
                break
            ok, _ = _queue_url(
                campaign,
                item.get("url", ""),
                run_id=run_id,
                now=now,
                depth=campaign.max_depth,
                query_log=qlog,
                focus_lead=lead,
            )
            if ok:
                queued += 1

    res = process_pages(
        {"campaign_id": campaign.id, "stats": stats, "started_at": state.get("started_at")},
        run_id,
        budget=ENRICH_PAGES,
    )
    stats = res["stats"]
    Lead.objects.filter(pk__in=[x.pk for x in cands]).update(enriched_at=now)
    stats["enriched"] += len(cands)
    return {"stats": stats}


def finalize(state: dict, run_id) -> dict:
    if Run.objects.filter(pk=run_id, status=Run.Status.CANCELLED).exists():
        return {}
    campaign = Campaign.objects.get(pk=state["campaign_id"])
    now = timezone.now()
    SourcePage.objects.filter(
        campaign=campaign, status=SourcePage.Status.PENDING, queued_run=run_id
    ).update(queued_run=None)

    cells = list(CoverageCell.objects.filter(pk__in=state.get("cells", [])))
    logs = list(QueryLog.objects.filter(run_id=run_id, purpose=QueryLog.Purpose.PLAN))
    s_by_cell: dict[int, int] = {}
    l_by_cell: dict[int, int] = {}
    for lg in logs:
        if lg.cell_id:
            s_by_cell[lg.cell_id] = s_by_cell.get(lg.cell_id, 0) + 1
            l_by_cell[lg.cell_id] = l_by_cell.get(lg.cell_id, 0) + lg.new_leads
    coverage.record(cells, s_by_cell, l_by_cell, now)

    campaign.last_run_at = now
    campaign.save(update_fields=["last_run_at"])

    stats = dict(state.get("stats") or _new_stats())
    summary = (
        f"{stats['leads_new']} lead تازه، {stats['leads_updated']} به‌روزشده، "
        f"{stats['projects_new']} پروژه‌ی تازه، {stats['blocked']} صفحه بلاک"
    )
    if stats.get("stopped"):
        summary += f" (توقف: {stats['stopped']})"
    emit(run_id, "log", agent="leads", text=summary)
    return {"result": {"stats": stats, "summary": summary}}
