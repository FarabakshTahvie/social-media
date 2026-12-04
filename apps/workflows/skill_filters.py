from django import template

register = template.Library()


@register.filter
def get(mapping, key):
    """{{ assets|get:logo.key }}: look up a dict by a variable key inside a skill template."""
    try:
        return mapping.get(key, "")
    except AttributeError:
        return ""
