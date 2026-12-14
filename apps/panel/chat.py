import base64

from django.conf import settings
from django.utils import timezone

from apps.llm.models import LLMCall, Profile
from apps.workflows.assets import image_data_url
from apps.workflows.models import Upload
from apps.workflows.transcript import FORMATS

MAX_ATTACHMENTS = 6


def upload_part(u: Upload) -> dict:
    if u.kind == "audio":
        fmt = FORMATS[u.abspath().suffix.lower()]
        return {
            "type": "input_audio",
            "input_audio": {
                "data": base64.b64encode(u.abspath().read_bytes()).decode(),
                "format": fmt,
            },
        }
    if u.kind == "logo":
        raw = u.abspath().read_bytes()
        return {
            "type": "text",
            "text": f"[SVG: {u.original_name}]\n{raw.decode('utf-8', 'replace')}",
        }
    return {"type": "image_url", "image_url": {"url": image_data_url(u.abspath())}}


def build_messages(thread) -> list[dict]:
    out = []
    for m in thread.messages.all():
        if m.role == "assistant" and not m.content:
            continue  # error message is never sent to the model
        if m.role == "user" and m.attachments:
            by_id = {str(u.pk): u for u in Upload.objects.filter(pk__in=m.attachments)}
            parts = [{"type": "text", "text": m.content or "(بدون متن)"}]
            parts += [upload_part(by_id[i]) for i in m.attachments if i in by_id]  # fixed order
            out.append({"role": "user", "content": parts})
        else:
            out.append({"role": m.role, "content": m.content})
    return out


def cache_state(scope_id, *, agent: str | None = None) -> dict | None:
    """Provider prompt-cache state for continuing a conversation (last ok call in this scope)."""
    qs = LLMCall.objects.filter(run_id=scope_id, ok=True)
    if agent:
        qs = qs.filter(agent=agent)
    last = qs.select_related("model__provider").order_by("-id").first()
    if not last or not last.model:
        return None
    ttl = last.model.provider.cache_ttl_seconds
    age = (timezone.now() - last.created_at).total_seconds()
    tokens = last.input_tokens + last.output_tokens
    price = last.model.price_in_per_m
    return {
        "age": age,
        "ttl": ttl,
        "tokens": tokens,
        "model": last.model.display_name,
        "context_window": last.model.context_window,
        "last_at": last.created_at,
        "stale": age > ttl and tokens >= settings.CACHE_WARN_MIN_TOKENS,
        "max_usd": (last.input_tokens * price / 1_000_000)
        if price is not None
        else None,  # upper bound: no cache discount
    }


def capability_problem(profile_slug: str, uploads: list[Upload]) -> str | None:
    """If the first active step can't take the message, block before calling (bad_request=fail)."""
    if any(u.kind == "document" for u in uploads):
        return "سند در آزمایشگاه پشتیبانی نمی‌شود؛ متن آن را در پیام بچسبان"
    if any(u.kind == "video" for u in uploads):
        return "ویدیو در آزمایشگاه پشتیبانی نمی‌شود"
    profile = Profile.objects.filter(slug=profile_slug, is_active=True).first()
    if not profile:
        return "این پروفایل وجود ندارد یا غیرفعال است" if uploads else None
    step = (
        profile.steps.select_related("model__provider")
        .filter(model__is_active=True, model__provider__is_active=True)
        .first()
    )
    if not step:
        return "این پروفایل هیچ مدل فعالی ندارد" if uploads else None
    transcribes = step.model.api == "transcriptions"
    if transcribes:
        if not any(u.kind == "audio" for u in uploads):
            return "این مدل فقط صوت را رونویسی می‌کند؛ یک فایل صوتی پیوست کن"
    elif not uploads:
        return None
    if any(u.kind in ("image", "logo") for u in uploads) and not step.model.supports_vision:
        return (
            f"مدل اول این پروفایل ({step.model.display_name}) تصویر را نمی‌فهمد؛ "
            "پروفایل vision یا chat را انتخاب کن"
        )
    if (
        any(u.kind == "audio" for u in uploads)
        and step.model.provider.kind != "gemini"
        and not transcribes
    ):
        return "فایل صوتی فعلاً فقط با مدل‌های Gemini پشتیبانی می‌شود (پروفایل transcript)"
    return None
