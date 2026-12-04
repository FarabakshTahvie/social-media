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


def summarize(run_id=None, days: int = 7) -> dict:
    qs = LLMCall.objects.all()
    if run_id:
        qs = qs.filter(run_id=run_id)
    else:
        qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=days))

    def rows(field):
        return [_clean(r) for r in qs.values(field).annotate(**AGG).order_by("-calls")]

    return {
        "total": _clean(qs.aggregate(**AGG)),
        "by_model": rows("model__display_name"),
        "by_key": rows("key__label"),
        "by_profile": rows("profile"),
    }
