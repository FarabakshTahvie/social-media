"""Small guards shared by the long agent turns."""

import logging
import traceback
from pathlib import Path

from django.conf import settings

from apps.llm import router
from apps.workflows.models import Run

log = logging.getLogger(__name__)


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


def _secrets() -> list[str]:
    """Every stored key. Never raises: this runs inside error handlers."""
    try:
        from apps.llm.models import ApiKey
        from apps.services.models import ServiceKey
        from apps.social.models import SocialAccount

        return [
            *ApiKey.objects.values_list("secret", flat=True),
            *ServiceKey.objects.values_list("secret", flat=True),
            *SocialAccount.objects.values_list("token", flat=True),
        ]
    except Exception:  # noqa: BLE001  (wrong encryption key, no table...)
        return []


def safe_error(exc: Exception, limit: int = 300) -> str:
    """'Type: message' with every stored key removed (rule 19)."""
    return router.scrub(f"{type(exc).__name__}: {str(exc)[:limit]}", *_secrets())


def _where(exc: BaseException) -> str:
    """The innermost frame of OUR code (not .venv): 'apps/workflows/x.py:12 in func'."""
    base = Path(settings.BASE_DIR).resolve()
    found = ""
    for f in traceback.extract_tb(exc.__traceback__):
        try:
            rel = Path(f.filename).resolve().relative_to(base)
        except (ValueError, OSError):
            continue
        if ".venv" in rel.parts or "site-packages" in rel.parts:
            continue
        found = f"{rel.as_posix()}:{f.lineno} in {f.name}"
    return found


def failure_text(exc: Exception, label: str = "", limit: int = 300) -> str:
    """The text a user may see, and a scrubbed traceback in the server console.

    Returns 'Type: message' and, when known, a second line '@ path:line in function'.
    No stored key is ever in the returned text or in the log (rules 2 and 19).
    """
    secrets = _secrets()
    trace = router.scrub("".join(traceback.format_exception(exc)), *secrets)
    log.error("%s failed:\n%s", label or "task", trace)
    short = router.scrub(f"{type(exc).__name__}: {str(exc)[:limit]}", *secrets)
    where = _where(exc)
    return f"{short}\n@ {where}" if where else short
