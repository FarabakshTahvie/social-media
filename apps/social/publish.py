"""Publishing slides to social networks.

The agent only PREPARES posts (propose / propose_many). Sending happens only in the panel view that handles the
user's approve click (claim + send), ONE post per click, so several networks go out one after another.
Rules 42, 43, 54 and 55 of CLAUDE.md.
"""

import hashlib
import re
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.utils import timezone

from apps.panel import labels
from apps.social import bale, eitaa, instagram, media, rubika, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import runner
from apps.workflows.guards import safe_error
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

P = SocialAccount.Platform
PLATFORMS = tuple(P.values)
MAX_SLIDES = 10
MAX_CAPTION = 3500  # the largest of CAPTION_MAX: the ceiling in tool schemas
CAPTION_MAX = {
    P.TELEGRAM: 3500,
    P.BALE: 1024,  # Bale InputMediaPhoto (used in sendMediaGroup) limits caption to 0..1024 chars
    P.RUBIKA: 3500,
    P.EITAA: 3500,
    P.INSTAGRAM: instagram.MAX_CAPTION,
}
NOTES = {
    P.TELEGRAM: "one rich message with the slides as a carousel; **bold** is allowed in the caption",
    P.BALE: "one album; plain-text caption",
    P.RUBIKA: "slides are sent one by one, the caption goes with the first; plain text",
    P.EITAA: "slides are sent one by one, the caption goes with the first; plain text",
    P.INSTAGRAM: instagram.RULES,
}
STALE_SENDING = timedelta(
    minutes=10
)  # a claim older than this is a crashed send, it may be claimed again
DECK = "main"
SCENE_RE = re.compile(r"[a-z0-9_-]{1,24}")
HTML_TAG = re.compile(r"</?[a-zA-Z]")
NO_PUBLIC_URL = (
    "آدرس عمومی سرور تنظیم نشده است: از کاربر بخواه PUBLIC_BASE_URL را در .env بگذارد "
    "(اینستاگرام عکس را از سرور او دانلود می‌کند) و سرور را از اینترنت قابل دسترس کند"
)
REPORT_TAIL = (
    "هرچه منتشر شده را دوباره منتشر نکن. برای هر شبکه‌ی ردشده که بازخورد دارد فقط همان را عوض کن و "
    "publish_social را فقط برای همان شبکه دوباره بزن؛ اگر بازخورد ندارد یک سوال کوتاه بپرس. "
    "جواب را در یک تا دو جمله بنویس."
)
NOTE_TAIL = "این‌ها قبلاً تمام شده‌اند؛ فقط اگر پیام بعدی من درباره‌ی‌شان است به آن‌ها توجه کن."


class PublishError(Exception):
    """Message is shown to the agent and to the user (Persian)."""


def platform_name(platform: str) -> str:
    return dict(P.choices).get(platform, platform)


def account(platform: str = P.TELEGRAM) -> SocialAccount | None:
    acc = SocialAccount.objects.filter(platform=platform).first()
    return acc if acc and acc.token and acc.channel_id else None


def describe_accounts() -> list[str]:
    """One line per network for the agent: ready or not, and the rules of that network."""
    lines, missing = [], []
    for platform in PLATFORMS:
        acc = account(platform)
        if acc is None:
            missing.append(platform)
            continue
        lines.append(
            f"{platform} ({platform_name(platform)}): ready, channel {acc.channel_id}; "
            f"caption up to {CAPTION_MAX[platform]} characters; {NOTES[platform]}"
        )
    if missing:
        lines.append(
            "NOT SET UP (the user adds them in the panel page 'شبکه اجتماعی'): "
            + ", ".join(missing)
        )
    return lines


def check_caption(text: str, platform: str = P.TELEGRAM) -> str:
    caption = (text or "").strip()
    if platform == P.INSTAGRAM:
        caption = instagram.plain(caption)
    if not caption:
        raise PublishError("کپشن خالی است")
    limit = CAPTION_MAX[platform]
    if len(caption) > limit:
        raise PublishError(f"کپشن {len(caption)} نویسه است؛ سقف {platform_name(platform)} {limit}")
    if HTML_TAG.search(caption):
        raise PublishError("کپشن باید متن ساده باشد: تگ HTML مجاز نیست")
    if "![" in caption or "tg://" in caption:
        raise PublishError("کپشن نباید تصویر یا لینک tg:// داشته باشد")
    if platform == P.INSTAGRAM and (problem := instagram.caption_problem(caption)):
        raise PublishError(problem)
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


def propose(run_id, scenes: list[str], caption: str, platform: str = P.TELEGRAM) -> SocialPost:
    """Prepare ONE post. Sends nothing. A newer pending post of the SAME network replaces the old one."""
    if platform not in PLATFORMS:
        raise PublishError(f"شبکه‌ی {platform} پشتیبانی نمی‌شود")
    name = platform_name(platform)
    if account(platform) is None:
        raise PublishError(
            f"حساب {name} تنظیم نشده است: از کاربر بخواه در پنل، صفحه‌ی «شبکه اجتماعی»، "
            "توکن و شناسه‌ی کانال یا حساب را وارد کند"
        )
    ids = list(dict.fromkeys(scenes))
    if not 1 <= len(ids) <= MAX_SLIDES:
        raise PublishError(f"تعداد اسلایدها باید بین ۱ و {MAX_SLIDES} باشد")
    text = check_caption(caption, platform)
    slides = load_slides(run_id, ids)
    if platform == P.INSTAGRAM:
        if not settings.PUBLIC_BASE_URL:
            raise PublishError(NO_PUBLIC_URL)
        if problem := instagram.slides_problem(slides):
            raise PublishError(problem)
    SocialPost.objects.filter(
        run_id=run_id, platform=platform, status=SocialPost.Status.PENDING
    ).update(status=SocialPost.Status.SUPERSEDED, updated_at=timezone.now())
    return SocialPost.objects.create(
        run_id=run_id,
        platform=platform,
        caption=text,
        slides=[{"scene": s.scene, "sha256": s.sha256} for s in slides],
    )


def propose_many(
    run_id, scenes: list[str], items: list[tuple[str, str]]
) -> tuple[list[SocialPost], dict[str, str]]:
    """items: [(platform, caption)]. Every network is prepared on its own: one that cannot be does not stop the rest."""
    posts, errors = [], {}
    for platform, caption in items:
        try:
            posts.append(propose(run_id, scenes, caption, platform))
        except PublishError as exc:
            errors[platform] = str(exc)
    return posts, errors


def card_ctx(run) -> dict:
    """Template context of the preview cards (one per waiting post); empty when nothing waits for the user."""
    posts = list(
        SocialPost.objects.filter(
            run_id=run.pk, status__in=(SocialPost.Status.PENDING, SocialPost.Status.SENDING)
        ).order_by("id")
    )
    if not posts:
        return {}
    channels = {a.platform: a.channel_id for a in SocialAccount.objects.all()}
    items, shown = [], None
    for p in posts:
        key = tuple((s["scene"], s["sha256"]) for s in p.slides)
        items.append(
            {
                "post": p,
                "channel": channels.get(p.platform, ""),
                "slides": [{"scene": s["scene"], "v": s["sha256"][:8]} for s in p.slides],
                "show_slides": key != shown,  # the same slides are shown once, not once per network
            }
        )
        shown = key
    sig = ".".join(f"{p.pk}{p.status[0]}{int(bool(p.error))}" for p in posts)
    return {"publish_posts": items, "publish_sig": sig}


def version(run_id) -> str:
    """Part of the flow version: changes when ANY post of the run is created or changes state."""
    rows = list(
        SocialPost.objects.filter(run_id=run_id).order_by("pk").values_list("pk", "status", "error")
    )
    if not rows:
        return "0"
    text = "|".join(f"{pk}{status[0]}{int(bool(error))}" for pk, status, error in rows)
    return hashlib.sha1(text.encode()).hexdigest()[:8]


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


def _describe(exc: Exception) -> str:
    kind = getattr(exc, "kind", "")
    message = getattr(exc, "message", str(exc))
    retry_after = getattr(exc, "retry_after", None)
    text = labels.social_error_fa(kind)
    if retry_after:
        text += f" ({retry_after} ثانیه)"
    return f"{text}: {message}" if message else text


def send(post: SocialPost) -> SocialPost:
    """Send a claimed post. Success -> SENT. Any failure -> back to PENDING with the reason in `error`."""
    try:
        acc = account(post.platform)
        if acc is None:
            raise PublishError(f"حساب {post.get_platform_display()} تنظیم نشده است")
        slides = load_slides(post.run_id, [s["scene"] for s in post.slides])
        old = {s["scene"]: s["sha256"] for s in post.slides}
        changed = [s.scene for s in slides if s.sha256 != old[s.scene]]
        if changed:
            raise PublishError(
                "اسلاید " + "، ".join(changed) + " بعد از پیش‌نمایش عوض شده؛ این پیش‌نمایش را رد "
                "کن تا ایجنت دوباره بسازد"
            )
        caption_text = str(post.caption)
        if post.platform == P.TELEGRAM:
            result = telegram.send_rich(acc, slides, caption_text)
            username = ((result or {}).get("chat") or {}).get("username") or ""
            message_id = str((result or {}).get("message_id") or "")
            post.remote_id = message_id
            post.remote_url = (
                f"https://t.me/{username}/{message_id}" if username and message_id else ""
            )
        elif post.platform == P.BALE:
            result = bale.send_media_group(acc, slides, caption_text)
            msg = result[0] if isinstance(result, list) and result else (result or {})
            message_id = str(msg.get("message_id") or "")
            post.remote_id = message_id
            channel_handle = str(acc.channel_id).lstrip("@")
            post.remote_url = (
                str(f"https://ble.ir/{channel_handle}/{message_id}") if message_id else ""
            )
        elif post.platform == P.RUBIKA:
            result = rubika.send_slides(acc, slides, caption_text)
            post.remote_id = str((result or {}).get("message_id") or "")
            post.remote_url = ""
        elif post.platform == P.EITAA:
            result = eitaa.send_slides(acc, slides, caption_text)
            post.remote_id = str((result or {}).get("message_id") or "")
            post.remote_url = ""
        elif post.platform == P.INSTAGRAM:
            if not settings.PUBLIC_BASE_URL:
                raise PublishError(NO_PUBLIC_URL)
            urls = [media.public_url(post.run_id, s["scene"], s["sha256"]) for s in post.slides]
            result = instagram.publish(
                acc,
                urls,
                caption_text,
                container=post.remote_id,  # left by an earlier attempt, see instagram.publish
                on_container=lambda cid: SocialPost.objects.filter(pk=post.pk).update(
                    remote_id=cid
                ),
            )
            post.remote_id, post.remote_url = result["id"], result["permalink"]
        else:
            raise PublishError(f"پلتفرم {post.platform} پشتیبانی نمی‌شود")
    except PublishError as exc:
        return _back(post, str(exc))
    except (
        telegram.TelegramError,
        bale.BaleError,
        rubika.RubikaError,
        eitaa.EitaaError,
        instagram.InstagramError,
    ) as exc:
        return _back(post, _describe(exc))
    except Exception as exc:  # noqa: BLE001  (the card must always get a reason)
        return _back(post, safe_error(exc))

    post.status, post.error = SocialPost.Status.SENT, ""
    post.sent_at = timezone.now()
    post.save(update_fields=["status", "error", "remote_id", "remote_url", "sent_at", "updated_at"])
    return post


def reject(post_id, run_id, feedback: str) -> SocialPost | None:
    n = SocialPost.objects.filter(
        pk=post_id, run_id=run_id, status=SocialPost.Status.PENDING
    ).update(status=SocialPost.Status.REJECTED, feedback=feedback, updated_at=timezone.now())
    return SocialPost.objects.get(pk=post_id) if n else None


def take_report(run_id, *, wait_for_all: bool = True) -> str:
    """Words for the agent about every post the user decided on and the agent was not told about yet.

    wait_for_all=True ('' while any post still waits): used after a decision, so the agent gets ONE message
    when the user has finished. False: used before the user's next chat message (as a silent note), so the
    agent never answers without knowing what was already sent.
    """
    S = SocialPost.Status
    if (
        wait_for_all
        and SocialPost.objects.filter(run_id=run_id, status__in=(S.PENDING, S.SENDING)).exists()
    ):
        return ""
    posts = list(
        SocialPost.objects.filter(
            run_id=run_id, status__in=(S.SENT, S.REJECTED), reported_at__isnull=True
        ).order_by("id")
    )
    if not posts:
        return ""
    taken = SocialPost.objects.filter(
        pk__in=[p.pk for p in posts], reported_at__isnull=True
    ).update(reported_at=timezone.now())
    if not taken:
        return ""
    lines = []
    for p in posts:
        name = p.get_platform_display()
        if p.status == S.SENT:
            lines.append(f"- {name}: منتشر شد" + (f" ({p.remote_url})" if p.remote_url else ""))
        else:
            lines.append(
                f"- {name}: رد شد"
                + (f"؛ بازخورد: {p.feedback}" if p.feedback else "؛ بدون بازخورد")
            )
    tail = REPORT_TAIL if wait_for_all else NOTE_TAIL
    return "نتیجه‌ی تصمیم من درباره‌ی پیش‌نمایش‌ها:\n" + "\n".join(lines) + "\n" + tail
