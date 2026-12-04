import json

from django import template

register = template.Library()


@register.filter
def pretty(value):
    """dict/list -> indented JSON text. Returns a plain str, so Django still auto-escapes it."""
    return json.dumps(value, ensure_ascii=False, indent=1, default=str)
