import json

from django import template
from django.utils.html import format_html

from apps.panel import labels

register = template.Library()

STATUS_FA = {
    "queued": "در صف",
    "running": "در حال اجرا",
    "waiting_input": "منتظر تایید شما",
    "done": "تمام شد",
    "failed": "ناموفق",
    "cancelled": "لغو شد",
    "interrupted": "قطع شد",
    "ok": "آماده",
    "needs_attention": "نیاز به بررسی",
    "draft": "پیش‌نویس",
    "approved": "تاییدشده",
    "rejected": "ردشده",
    "cooldown": "در انتظار",
    "disabled": "غیرفعال",
}

SLIDE_STATUS_FA = {
    "ok": "آماده",
    "needs_attention": "نیاز به بررسی",
    "failed": "ناموفق",
    "pending": "در انتظار",
    "rendering": "در حال رندر",
    "rendered": "رندر شد",
}


@register.filter
def pretty(value):
    """dict/list -> indented JSON text. Returns a plain str, so Django still auto-escapes it."""
    return json.dumps(value, ensure_ascii=False, indent=1, default=str)


@register.simple_tag
def icon(name: str, css: str = "size-4") -> str:
    """A Lucide placeholder; panel.js turns every <i data-lucide> into an <svg>."""
    return format_html('<i data-lucide="{}" class="{}" aria-hidden="true"></i>', name, css)


@register.filter
def status_fa(value):
    return STATUS_FA.get(value, value)


@register.filter
def slide_status_fa(value):
    return SLIDE_STATUS_FA.get(value, value)


@register.filter
def agent_fa(value):
    return labels.agent_label(value)


@register.filter
def pct(value):
    try:
        return round(float(value) * 100, 1)
    except (TypeError, ValueError):
        return 0


@register.filter
def compact(value):
    """12345 -> 12.3k ، 1200000 -> 1.2m"""
    try:
        n = float(value)
    except (TypeError, ValueError):
        return value
    for unit, div in (("m", 1e6), ("k", 1e3)):
        if abs(n) >= div:
            return f"{n / div:.1f}".rstrip("0").rstrip(".") + unit
    return str(int(n))


@register.filter
def basename(value):
    return str(value).rsplit("/", 1)[-1]
