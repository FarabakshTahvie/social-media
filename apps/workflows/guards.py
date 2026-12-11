"""Small guards shared by the long agent turns."""

from apps.llm import router
from apps.workflows.models import Run


class RunCancelled(Exception):
    """The user pressed cancel: stop before the next model call."""


def guarded(generate, max_tokens: int | None = None):
    """Wrap a generate function: refuse to call the model once the run is cancelled."""

    def wrapped(profile, messages, **kw):
        if Run.objects.filter(pk=kw.get("run_id"), status=Run.Status.CANCELLED).exists():
            raise RunCancelled
        if max_tokens:
            kw.setdefault("params", {"max_tokens": max_tokens})
        return generate(profile, messages, **kw)

    return wrapped


def safe_error(exc: Exception) -> str:
    """'Type: message' with every stored key removed (rule 19)."""
    from apps.llm.models import ApiKey
    from apps.services.models import ServiceKey

    secrets = [
        *ApiKey.objects.values_list("secret", flat=True),
        *ServiceKey.objects.values_list("secret", flat=True),
    ]
    return router.scrub(f"{type(exc).__name__}: {str(exc)[:300]}", *secrets)
