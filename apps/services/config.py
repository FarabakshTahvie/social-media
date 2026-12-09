from apps.services.models import ServiceConfig


def base_url(slug: str) -> str | None:
    v = ServiceConfig.objects.filter(slug=slug).values_list("base_url", flat=True).first()
    return (v or "").strip().rstrip("/") or None
