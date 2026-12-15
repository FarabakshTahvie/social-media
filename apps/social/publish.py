"""Publishing slides to social networks.

The Orchestrator only PREPARES a post (propose). Sending happens only in the panel view that handles the
user's approve click (claim + send). Rules 42 and 43 of CLAUDE.md.
"""

import re
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from apps.panel import labels
from apps.social import telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import runner
from apps.workflows.guards import safe_error
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

MAX_SLIDES = 10
MAX_CAPTION = 3500
STALE_SENDING = timedelta(
    minutes=10
)  # a claim older than this is a crashed send, it may be claimed again
DECK = "main"
SCENE_RE = re.compile(r"[a-z0-9_-]{1,24}")
HTML_TAG = re.compile(r"</?[a-zA-Z]")


class PublishError(Exception):
    """Message is shown to the agent and to the user (Persian)."""


def account(platform: str = SocialAccount.Platform.TELEGRAM) -> SocialAccount | None:
    acc = SocialAccount.objects.filter(platform=platform).first()
    return acc if acc and acc.token and acc.channel_id else None


def check_caption(text: str) -> str:
    caption = (text or "").strip()
    if not caption:
        raise PublishError("کپشن خالی است")
    if len(caption) > MAX_CAPTION:
        raise PublishError(f"کپشن {len(caption)} نویسه است؛ سقف {MAX_CAPTION}")
    if HTML_TAG.search(caption):
        raise PublishError("کپشن باید متن ساده باشد: تگ HTML مجاز نیست")
    if "![" in caption or "tg://" in caption:
        raise PublishError("کپشن نباید تصویر یا لینک tg:// داشته باشد")
    return caption


def load_slides(run_id, scenes: list[str]) -> list[telegram.Slide]:
    ws = Workspace(runner.workspace_root(run_id), SCOPES["orchestrator"])
    out = []
    for sid in scenes:
        if not SCENE_RE.fullmatch(sid):
            raise PublishError(f"شناسه‌ی اسلاید نامعتبر است: {sid}")
        try:
            real, _ = ws.resolve(f"renders/{DECK}/{sid}.png")
        except WorkspaceError as exc:
            raise PublishError(str(exc)) from exc
        if not real.is_file():
            raise PublishError(f"اسلاید {sid} هنوز رندر ندارد؛ اول ساخته و رندر شود")
        out.append(telegram.slide_from_png(sid, real.read_bytes()))
    return out


def propose(run_id, scenes: list[str], caption: str) -> SocialPost:
    """Prepare a post. Sends nothing."""
    platform = SocialAccount.Platform.TELEGRAM
    if account(platform) is None:
        raise PublishError(
            "حساب تلگرام تنظیم نشده است: از کاربر بخواه در پنل، صفحه‌ی «شبکه اجتماعی»، "
            "توکن بات و شناسه‌ی کانال را وارد کند"
        )
    ids = list(dict.fromkeys(scenes))
    if not 1 <= len(ids) <= MAX_SLIDES:
        raise PublishError(f"تعداد اسلایدها باید بین ۱ و {MAX_SLIDES} باشد")
    text = check_caption(caption)
    slides = load_slides(run_id, ids)
    SocialPost.objects.filter(run_id=run_id, status=SocialPost.Status.PENDING).update(
        status=SocialPost.Status.SUPERSEDED, updated_at=timezone.now()
    )
    return SocialPost.objects.create(
        run_id=run_id,
        platform=platform,
        caption=text,
        slides=[{"scene": s.scene, "sha256": s.sha256} for s in slides],
    )


def card_ctx(run) -> dict:
    """Template context of the preview card; empty when no post is waiting for the user."""
    post = SocialPost.objects.filter(run_id=run.pk).first()  # newest first (Meta.ordering)
    if post is None or post.status not in (SocialPost.Status.PENDING, SocialPost.Status.SENDING):
        return {}
    acc = SocialAccount.objects.filter(platform=post.platform).first()
    return {
        "publish": post,
        "publish_slides": [{"scene": s["scene"], "v": s["sha256"][:8]} for s in post.slides],
        "publish_channel": acc.channel_id if acc else "",
    }


def version(run_id) -> str:
    """Part of the flow version: changes when the newest post is created or changes state."""
    row = SocialPost.objects.filter(run_id=run_id).values_list("pk", "status", "error").first()
    return f"{row[0]}{row[1][0]}{int(bool(row[2]))}" if row else "0"


def claim(post_id, run_id) -> SocialPost | None:
    """Atomically take a pending post for sending (a double click gets None)."""
    now = timezone.now()
    n = (
        SocialPost.objects.filter(pk=post_id, run_id=run_id)
        .filter(
            Q(status=SocialPost.Status.PENDING)
            | Q(status=SocialPost.Status.SENDING, updated_at__lt=now - STALE_SENDING)
        )
        .update(status=SocialPost.Status.SENDING, updated_at=now)
    )
    return SocialPost.objects.get(pk=post_id) if n else None


def _back(post: SocialPost, error: str) -> SocialPost:
    post.status, post.error = SocialPost.Status.PENDING, error[:500]
    post.save(update_fields=["status", "error", "updated_at"])
    return post


def _describe(exc: telegram.TelegramError) -> str:
    text = labels.social_error_fa(exc.kind)
    if exc.retry_after:
        text += f" ({exc.retry_after} ثانیه)"
    return f"{text}: {exc.message}" if exc.message else text


def send(post: SocialPost) -> SocialPost:
    """Send a claimed post. Success -> SENT. Any failure -> back to PENDING with the reason in `error`."""
    try:
        acc = account(post.platform)
        if acc is None:
            raise PublishError("حساب تلگرام تنظیم نشده است")
        slides = load_slides(post.run_id, [s["scene"] for s in post.slides])
        old = {s["scene"]: s["sha256"] for s in post.slides}
        changed = [s.scene for s in slides if s.sha256 != old[s.scene]]
        if changed:
            raise PublishError(
                "اسلاید " + "، ".join(changed) + " بعد از پیش‌نمایش عوض شده؛ این پیش‌نمایش را رد "
                "کن تا Orchestrator دوباره بسازد"
            )
        result = telegram.send_rich(acc, slides, post.caption)
    except PublishError as exc:
        return _back(post, str(exc))
    except telegram.TelegramError as exc:
        return _back(post, _describe(exc))
    except Exception as exc:  # noqa: BLE001  (the card must always get a reason)
        return _back(post, safe_error(exc))
    username = ((result or {}).get("chat") or {}).get("username") or ""
    message_id = str((result or {}).get("message_id") or "")
    post.status, post.error = SocialPost.Status.SENT, ""
    post.remote_id = message_id
    post.remote_url = f"https://t.me/{username}/{message_id}" if username and message_id else ""
    post.sent_at = timezone.now()
    post.save(update_fields=["status", "error", "remote_id", "remote_url", "sent_at", "updated_at"])
    return post


def reject(post_id, run_id, feedback: str) -> SocialPost | None:
    n = SocialPost.objects.filter(
        pk=post_id, run_id=run_id, status=SocialPost.Status.PENDING
    ).update(status=SocialPost.Status.REJECTED, feedback=feedback, updated_at=timezone.now())
    return SocialPost.objects.get(pk=post_id) if n else None


def approved_message(post: SocialPost) -> str:
    link = f" ({post.remote_url})" if post.remote_url else ""
    return (
        f"پیش‌نمایش را تایید کردم و پست با {len(post.slides)} اسلاید در کانال تلگرام منتشر شد{link}. "
        "همان پست را دوباره منتشر نکن؛ فقط در یک یا دو جمله به من بگو."
    )


def rejected_message(feedback: str) -> str:
    if not feedback:
        return (
            "پیش‌نمایش پست تلگرام را رد کردم؛ چیزی منتشر نشد. یک سوال کوتاه بپرس که چه چیزی "
            "(اسلایدها، ترتیب یا کپشن) باید عوض شود."
        )
    return (
        f"پیش‌نمایش پست تلگرام را رد کردم؛ چیزی منتشر نشد. فقط این را عوض کن: {feedback}\n"
        "هرچه نگفتم (اسلایدها، ترتیب، کپشن) عیناً بماند و دوباره publish_telegram بزن."
    )
