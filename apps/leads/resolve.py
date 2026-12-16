from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime

from django.db import transaction

from apps.leads import contacts, names, prompts, scoring
from apps.leads.models import (
    Campaign,
    Evidence,
    Lead,
    LeadIdentifier,
    ProfileType,
    Project,
    ProjectRole,
)
from apps.leads.schemas import ExtractedProject, PageExtraction, SameVerdict
from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, BudgetExceeded, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows.guards import RunCancelled

MAX_JUDGE_CALLS = 20
STAGE_RANK = {
    "unknown": 0,
    "planning": 1,
    "design": 2,
    "structure": 3,
    "finishing": 4,
    "done": 5,
}


@dataclass
class _Entry:
    id: int
    type_id: int
    name_key: str
    city_key: str


class LeadIndex:
    def __init__(self, campaign: Campaign):
        self.campaign = campaign
        self.entries: list[_Entry] = [
            _Entry(row.id, row.type_id, row.name_key, names.name_key(row.city))
            for row in Lead.objects.filter(campaign=campaign).only(
                "id", "type_id", "name_key", "city"
            )
        ]

    def add(self, lead: Lead):
        self.entries = [e for e in self.entries if e.id != lead.id]
        self.entries.append(_Entry(lead.id, lead.type_id, lead.name_key, names.name_key(lead.city)))

    def remove(self, lead_id: int):
        self.entries = [e for e in self.entries if e.id != lead_id]


def _found_set(found: contacts.Found, kind: str) -> set[str]:
    if kind == "phone":
        return found.phones
    if kind == "email":
        return found.emails
    if kind == "website":
        return found.websites
    return found.socials.get(kind, set())


def _parse_int(raw: str) -> int | None:
    s = contacts.to_ascii_digits(str(raw or ""))
    digits = "".join(ch for ch in s if ch.isdigit())
    return int(digits) if digits else None


def _coerce_attributes(pt: ProfileType, raw_attrs) -> dict:
    spec = {f["key"]: f.get("kind", "str") for f in (pt.fields or [])}
    out: dict = {}
    for attr in raw_attrs or []:
        if attr.key not in spec:
            continue
        vals = [str(v).strip() for v in (attr.values or []) if str(v).strip()]
        if not vals:
            continue
        kind = spec[attr.key]
        if kind == "str":
            out[attr.key] = vals[0]
        elif kind == "int":
            num = _parse_int(vals[0])
            if num is not None:
                out[attr.key] = num
        elif kind == "list":
            dedup: list[str] = []
            seen: set[str] = set()
            for v in vals:
                low = v.lower()
                if low not in seen:
                    seen.add(low)
                    dedup.append(v)
                if len(dedup) >= 20:
                    break
            if dedup:
                out[attr.key] = dedup
    return out


def _short_record(lead: Lead) -> dict:
    return {
        "name": lead.name,
        "city": lead.city,
        "type": lead.type.slug,
        "summary": lead.summary[:200],
        "attributes": lead.attributes,
    }


def _recompute_score(lead: Lead, now: datetime) -> None:
    kinds = set(lead.identifiers.values_list("kind", flat=True))
    projects = [pr.project for pr in lead.project_roles.select_related("project")]
    lead.score = scoring.score(lead.relevance, kinds, projects, now)
    lead.save(update_fields=["score", "updated_at"])


def merge_leads(primary: Lead, secondary: Lead, index: LeadIndex, now: datetime) -> Lead:
    if primary.id == secondary.id:
        return primary
    if secondary.id < primary.id:
        primary, secondary = secondary, primary

    for ident in list(secondary.identifiers.all()):
        LeadIdentifier.objects.get_or_create(
            campaign=primary.campaign,
            kind=ident.kind,
            value=ident.value,
            defaults={"lead": primary},
        )
    secondary.evidence.update(lead=primary)
    for pr in list(secondary.project_roles.all()):
        ProjectRole.objects.get_or_create(project=pr.project, lead=primary, role=pr.role)
    secondary.project_roles.all().delete()

    if not primary.city and secondary.city:
        primary.city = secondary.city
    if not primary.summary and secondary.summary:
        primary.summary = secondary.summary
    attrs = dict(primary.attributes or {})
    for k, v in (secondary.attributes or {}).items():
        if k not in attrs or attrs[k] in ("", None, []):
            attrs[k] = v
        elif isinstance(attrs[k], list) and isinstance(v, list):
            seen = {str(x).lower() for x in attrs[k]}
            for item in v:
                if str(item).lower() not in seen and len(attrs[k]) < 20:
                    seen.add(str(item).lower())
                    attrs[k].append(item)
    primary.attributes = attrs
    primary.relevance = max(primary.relevance, secondary.relevance)
    primary.first_seen_at = min(primary.first_seen_at, secondary.first_seen_at)
    primary.last_seen_at = max(primary.last_seen_at, secondary.last_seen_at, now)
    primary.save()

    secondary.delete()
    index.remove(secondary.id)
    index.add(primary)
    _recompute_score(primary, now)
    return primary


def _judge_same(
    a_dict: dict,
    b_lead: Lead,
    *,
    run_id,
    stats: dict,
    generate=None,
) -> bool:
    if stats.get("judge_calls", 0) >= MAX_JUDGE_CALLS:
        return False
    stats["judge_calls"] = stats.get("judge_calls", 0) + 1
    try:
        verdict = generate_model(
            "lead_judge",
            prompts.judge_messages(a_dict, _short_record(b_lead)),
            SameVerdict,
            retries=1,
            generate=generate or router.generate,
            run_id=run_id,
            agent="leads:judge",
        )
        return bool(verdict.same)
    except (BudgetExceeded, RunCancelled):
        raise
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        return False


def _parse_date(raw: str) -> date | None:
    s = (raw or "").strip()[:10]
    if len(s) != 10:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def _resolve_projects(
    campaign: Campaign,
    projects: list[ExtractedProject],
    lead_by_name_key: dict[str, Lead],
    source_url: str,
    run_id,
    now: datetime,
    stats: dict,
) -> None:
    existing = list(Project.objects.filter(campaign=campaign))
    for ep in projects:
        pk = names.name_key(ep.name)
        if len(pk) < 2:
            continue
        ck = names.name_key(ep.city)
        match = next(
            (p for p in existing if p.name_key == pk and names.name_key(p.city) == ck), None
        )
        if match is None:
            best_r, best_p = 0.0, None
            for p in existing:
                if names.name_key(p.city) == ck:
                    r = names.ratio(ep.name, p.name)
                    if r >= names.FUZZY_SAME and r > best_r:
                        best_r, best_p = r, p
            match = best_p
        if match is None:
            match = Project.objects.create(
                campaign=campaign,
                name=ep.name[:200],
                name_key=pk[:200],
                city=ep.city[:80],
                kind=ep.kind[:80],
                stage=ep.stage,
                size=ep.size[:80],
                summary=ep.summary,
                announced_on=_parse_date(ep.announced),
                source_url=source_url[:1000],
                first_seen_at=now,
                last_seen_at=now,
                created_run=run_id,
            )
            existing.append(match)
            stats["projects_new"] = stats.get("projects_new", 0) + 1
        else:
            changed = ["last_seen_at"]
            match.last_seen_at = now
            if not match.kind and ep.kind:
                match.kind = ep.kind[:80]
                changed.append("kind")
            if not match.size and ep.size:
                match.size = ep.size[:80]
                changed.append("size")
            if not match.summary and ep.summary:
                match.summary = ep.summary
                changed.append("summary")
            if match.announced_on is None and (d := _parse_date(ep.announced)):
                match.announced_on = d
                changed.append("announced_on")
            if not match.source_url and source_url:
                match.source_url = source_url[:1000]
                changed.append("source_url")
            if STAGE_RANK.get(ep.stage, 0) > STAGE_RANK.get(match.stage, 0):
                match.stage = ep.stage
                changed.append("stage")
            match.save(update_fields=changed)

        for rl in ep.roles:
            lk = names.name_key(rl.lead_name)
            lead = lead_by_name_key.get(lk)
            if lead is not None:
                ProjectRole.objects.get_or_create(project=match, lead=lead, role=rl.role)
                _recompute_score(lead, now)


@transaction.atomic
def apply_extraction(
    campaign: Campaign,
    extraction: PageExtraction,
    found: contacts.Found,
    source_url: str,
    *,
    run_id,
    now: datetime,
    index: LeadIndex,
    stats: dict,
    focus_lead: Lead | None = None,
    generate=None,
) -> int:
    types_by_slug = {pt.slug: pt for pt in campaign.profile_types.filter(is_active=True)}
    normalized_per_lead: list[list[tuple[str, str]]] = []
    ident_claims: Counter[tuple[str, str]] = Counter()

    for item in extraction.leads:
        pairs: list[tuple[str, str]] = []
        seen_local: set[tuple[str, str]] = set()
        for c in item.contacts:
            val = contacts.normalize_identifier(c.kind, c.value)
            if not val or val not in _found_set(found, c.kind):
                continue
            pair = (c.kind, val)
            if pair not in seen_local:
                seen_local.add(pair)
                pairs.append(pair)
                ident_claims[pair] += 1
        normalized_per_lead.append(pairs)

    shared_idents = {pair for pair, cnt in ident_claims.items() if cnt >= 2}
    lead_by_name_key: dict[str, Lead] = {}
    new_count = 0

    for item, pairs in zip(extraction.leads, normalized_per_lead, strict=True):
        pt = types_by_slug.get(item.type)
        nk = names.name_key(item.name)
        if pt is None or len(nk) < 2:
            stats["dropped"] = stats.get("dropped", 0) + 1
            continue

        if focus_lead is not None:
            if names.ratio(item.name, focus_lead.name) < names.FOCUS_FUZZY:
                stats["dropped"] = stats.get("dropped", 0) + 1
                continue

        valid_pairs = [p for p in pairs if p not in shared_idents]
        matched_lead: Lead | None = None

        if focus_lead is not None:
            matched_lead = focus_lead
        elif valid_pairs:
            by_ident: dict[int, Lead] = {}
            for kind, val in valid_pairs:
                existing_ident = (
                    LeadIdentifier.objects.select_related("lead")
                    .filter(campaign=campaign, kind=kind, value=val)
                    .first()
                )
                if existing_ident and existing_ident.lead.type_id == pt.id:
                    by_ident[existing_ident.lead_id] = existing_ident.lead
            if by_ident:
                ordered = sorted(by_ident.values(), key=lambda x: x.id)
                matched_lead = ordered[0]
                for other in ordered[1:]:
                    matched_lead = merge_leads(matched_lead, other, index, now)

        if matched_lead is None and not valid_pairs:
            ck = names.name_key(item.city)
            same_city = [
                e
                for e in index.entries
                if e.type_id == pt.id and (not ck or not e.city_key or e.city_key == ck)
            ]
            exact = next((e for e in same_city if e.name_key == nk), None)
            if exact:
                matched_lead = Lead.objects.get(pk=exact.id)
            else:
                best_r, best_e = 0.0, None
                for e in same_city:
                    r = names.ratio(item.name, e.name_key)
                    if r > best_r:
                        best_r, best_e = r, e
                if best_e is not None and best_r >= names.FUZZY_SAME:
                    matched_lead = Lead.objects.get(pk=best_e.id)
                elif best_e is not None and best_r >= names.FUZZY_MAYBE:
                    cand = Lead.objects.select_related("type").get(pk=best_e.id)
                    a_rec = {
                        "name": item.name,
                        "city": item.city,
                        "type": pt.slug,
                        "summary": item.summary[:200],
                        "attributes": _coerce_attributes(pt, item.attributes),
                    }
                    if _judge_same(a_rec, cand, run_id=run_id, stats=stats, generate=generate):
                        matched_lead = cand

        attrs = _coerce_attributes(pt, item.attributes)
        snippet = (item.evidence or "")[:300]

        if matched_lead is None:
            matched_lead = Lead.objects.create(
                campaign=campaign,
                type=pt,
                name=item.name[:200],
                name_key=nk[:200],
                city=item.city[:80],
                summary=item.summary,
                attributes=attrs,
                relevance=item.relevance,
                first_seen_at=now,
                last_seen_at=now,
                created_run=run_id,
            )
            index.add(matched_lead)
            new_count += 1
            stats["leads_new"] = stats.get("leads_new", 0) + 1
            Evidence.objects.create(
                lead=matched_lead,
                field="name",
                value=item.name[:500],
                source_url=source_url[:1000],
                snippet=snippet,
                seen_at=now,
            )
            if item.city:
                Evidence.objects.create(
                    lead=matched_lead,
                    field="city",
                    value=item.city[:500],
                    source_url=source_url[:1000],
                    snippet=snippet,
                    seen_at=now,
                )
            for k, v in attrs.items():
                val_str = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
                Evidence.objects.create(
                    lead=matched_lead,
                    field=k[:60],
                    value=val_str[:500],
                    source_url=source_url[:1000],
                    snippet=snippet,
                    seen_at=now,
                )
        else:
            stats["leads_updated"] = stats.get("leads_updated", 0) + 1
            changed = ["last_seen_at", "relevance"]
            matched_lead.last_seen_at = now
            matched_lead.relevance = max(matched_lead.relevance, item.relevance)
            if not matched_lead.city and item.city:
                matched_lead.city = item.city[:80]
                changed.append("city")
                Evidence.objects.create(
                    lead=matched_lead,
                    field="city",
                    value=item.city[:500],
                    source_url=source_url[:1000],
                    snippet=snippet,
                    seen_at=now,
                )
            if not matched_lead.summary and item.summary:
                matched_lead.summary = item.summary
                changed.append("summary")
            cur_attrs = dict(matched_lead.attributes or {})
            attrs_changed = False
            for k, v in attrs.items():
                if k not in cur_attrs or cur_attrs[k] in ("", None, []):
                    cur_attrs[k] = v
                    attrs_changed = True
                    val_str = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
                    Evidence.objects.create(
                        lead=matched_lead,
                        field=k[:60],
                        value=val_str[:500],
                        source_url=source_url[:1000],
                        snippet=snippet,
                        seen_at=now,
                    )
                elif isinstance(cur_attrs[k], list) and isinstance(v, list):
                    seen = {str(x).lower() for x in cur_attrs[k]}
                    added: list[str] = []
                    for elem in v:
                        if str(elem).lower() not in seen and len(cur_attrs[k]) < 20:
                            seen.add(str(elem).lower())
                            cur_attrs[k].append(elem)
                            added.append(str(elem))
                    if added:
                        attrs_changed = True
                        Evidence.objects.create(
                            lead=matched_lead,
                            field=k[:60],
                            value=", ".join(added)[:500],
                            source_url=source_url[:1000],
                            snippet=snippet,
                            seen_at=now,
                        )
            if attrs_changed:
                matched_lead.attributes = cur_attrs
                changed.append("attributes")
            matched_lead.save(update_fields=changed)
            index.add(matched_lead)

        for kind, val in valid_pairs:
            conflict = (
                LeadIdentifier.objects.select_related("lead")
                .filter(campaign=campaign, kind=kind, value=val)
                .first()
            )
            if conflict is not None:
                if conflict.lead_id == matched_lead.id:
                    continue
                if conflict.lead.type_id != pt.id:
                    continue
                matched_lead = merge_leads(matched_lead, conflict.lead, index, now)
                stats["leads_merged"] = stats.get("leads_merged", 0) + 1
            else:
                LeadIdentifier.objects.create(
                    lead=matched_lead, campaign=campaign, kind=kind, value=val
                )
                Evidence.objects.create(
                    lead=matched_lead,
                    field=kind[:60],
                    value=val[:500],
                    source_url=source_url[:1000],
                    snippet=snippet,
                    seen_at=now,
                )

        _recompute_score(matched_lead, now)
        lead_by_name_key[nk] = matched_lead

    _resolve_projects(
        campaign,
        extraction.projects,
        lead_by_name_key,
        source_url,
        run_id,
        now,
        stats,
    )
    return new_count
