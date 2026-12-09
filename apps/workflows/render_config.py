import re

from django.conf import settings

from apps.workflows.models import RenderCDN, RenderSettings

HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def clean_host(raw: str) -> str:
    """'https://CDN.Example.com/x' -> 'cdn.example.com'; ValueError for junk/IP/localhost."""
    h = (raw or "").strip().lower()
    h = re.sub(r"^[a-z]+://", "", h).split("/")[0].split(":")[0]
    if not HOST_RE.match(h):
        raise ValueError("نام دامنه معتبر نیست (مثلاً cdn.example.com)")
    return h


def get_policy() -> tuple[str, tuple[str, ...]]:
    """(mode, active hosts). جدول‌های خالی -> مقدار settings (برای تست‌ها و پروژه‌ی تازه)."""
    st = RenderSettings.objects.filter(pk=1).first()
    mode = st.mode if st else settings.RENDER_NETWORK
    if RenderCDN.objects.exists():
        hosts = tuple(RenderCDN.objects.filter(is_active=True).values_list("host", flat=True))
    else:
        hosts = tuple(settings.RENDER_ALLOWED_HOSTS)
    return mode, hosts
