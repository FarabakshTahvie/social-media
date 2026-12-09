from datetime import UTC, datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.services.models import ServiceKey

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ServiceError(Exception):
    """Raise from inside fn(); kind decides what happens to the key."""

    def __init__(self, kind: str, message: str = "", retry_after: float | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message, self.retry_after = kind, message, retry_after


class NoKeyAvailable(Exception):
    pass


def classify_http(status: int, body: str = "") -> str:
    low = body.lower()
    if status in (401, 403):
        return "auth"
    if status == 402 or "credit" in low or "quota" in low:
        return "quota"
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "server"
    return "bad_request"


def candidates(service: str, strategy: str = "ordered") -> list[ServiceKey]:
    now = timezone.now()
    qs = (
        ServiceKey.objects.filter(service=service)
        .exclude(status=ServiceKey.Status.DISABLED)
        .filter(Q(cooldown_until__isnull=True) | Q(cooldown_until__lte=now))
    )
    keys = list(qs)
    if strategy == "smart":
        keys.sort(key=lambda k: (k.last_used_at or EPOCH, k.fail_count))
    else:
        keys.sort(key=lambda k: (k.priority, k.pk))
    return keys


def with_service_key(service: str, fn, *, strategy: str = "ordered"):
    """fn(secret) -> result. Rotates keys on rate_limit/quota/auth; re-raises other errors."""
    tried = []
    for key in candidates(service, strategy):
        try:
            result = fn(key.secret)
        except ServiceError as err:
            key.last_error = f"{err.kind}: {err.message}"[:500]
            key.fail_count += 1
            if err.kind == "auth":
                key.status = ServiceKey.Status.DISABLED
            elif err.kind in ("rate_limit", "quota"):
                default = 15 if err.kind == "rate_limit" else 6 * 3600
                key.status = ServiceKey.Status.COOLDOWN
                key.cooldown_until = timezone.now() + timedelta(seconds=err.retry_after or default)
            else:
                key.save()
                raise
            key.save()
            tried.append(f"{key.label}:{err.kind}")
            continue
        key.last_used_at = timezone.now()
        key.calls_total += 1
        key.fail_count = 0
        if key.status == ServiceKey.Status.COOLDOWN:
            key.status = ServiceKey.Status.OK
        key.save()
        return result
    raise NoKeyAvailable(f"no usable {service} key (tried: {tried or 'none'})")
