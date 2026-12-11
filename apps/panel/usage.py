from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.llm.models import LLMCall

AGG = {
    "calls": Count("id"),
    "ok": Count("id", filter=Q(ok=True)),
    "input": Sum("input_tokens"),
    "output": Sum("output_tokens"),
    "reasoning": Sum("reasoning_tokens"),
    "cached": Sum("cached_tokens"),
    "cost_usd": Sum("cost_usd"),
}


def _clean(row: dict) -> dict:
    return {
        k: (float(v or 0) if k == "cost_usd" else (v or 0) if k != "calls" else v)
        for k, v in row.items()
    }


def _run_index(ids) -> dict[str, dict]:
    """run_id -> {title, url}. A run_id is either a slide Run or a lab ChatThread."""
    from apps.panel.models import ChatThread
    from apps.workflows.models import Run

    out: dict[str, dict] = {}
    for pk, title in Run.objects.filter(pk__in=ids).values_list("pk", "title"):
        out[str(pk)] = {"title": title or "بدون عنوان", "url": f"/panel/runs/{pk}/"}
    for pk, title in ChatThread.objects.filter(pk__in=ids).values_list("pk", "title"):
        out.setdefault(str(pk), {"title": title or "بدون عنوان", "url": f"/panel/lab/{pk}/"})
    return out


def summarize(run_id=None, days: int = 7) -> dict:
    qs = LLMCall.objects.all()
    if run_id:
        qs = qs.filter(run_id=run_id)
    else:
        qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=days))

    def rows(field):
        return [_clean(r) for r in qs.values(field).annotate(**AGG).order_by("-calls")]

    total = _clean(qs.aggregate(**AGG))
    run_rows = [_clean(r) for r in qs.exclude(run_id=None).values("run_id").annotate(**AGG)]
    run_rows.sort(key=lambda r: r["calls"], reverse=True)
    index = _run_index([r["run_id"] for r in run_rows]) if run_rows else {}
    for r in run_rows:
        info = index.get(str(r["run_id"]), {"title": "حذف‌شده", "url": ""})
        r["title"], r["url"] = info["title"], info["url"]

    return {
        "total": total,
        "unpriced": qs.filter(ok=True, cost_usd__isnull=True).count(),
        "cache_rate": round(total["cached"] / total["input"], 3) if total["input"] else 0,
        "by_model": rows("model__display_name"),
        "by_key": rows("key__label"),
        "by_profile": rows("profile"),
        "by_agent": rows("agent"),
        "by_run": run_rows,
    }
