# فاز ۳۴ — شبکه اجتماعی (تلگرام) و انتشار اسلاید توسط Orchestrator

**هدف:** در منوی پنل گزینه‌ی «شبکه اجتماعی» اضافه می‌شود که بخش اولش تلگرام است. توکن بات، شناسه‌ی کانال و آدرس پروکسی Bot API در آن ذخیره می‌شود. Orchestrator ابزار `publish_telegram` را می‌گیرد. این ابزار اسلایدهای انتخاب‌شده را به ترتیب همراه کپشن به‌صورت **پیش‌نمایش** آماده می‌کند، در ستون وسط پروژه کارت پیش‌نمایش می‌آید و فقط با کلیک «تایید و انتشار» پیام Rich با `sendRichMessage` به کانال می‌رود.
**پیش‌نیاز:** فاز ۳۳.
**وضعیت سند:** کد کامل در همین سند است. تنها بخشی که باید با مستندات رسمی تطبیق داده شود، ساختار فیلدهای رسانه‌ی پیام Rich است (گام ۰).

## قوانین سخت برای Claude Code

1. اول `CLAUDE.md` و `STATUS.md` را بخوان. فقط فایل‌های جدول «فایل‌های مجاز» را بخوان یا بنویس. فایل دیگری را نخوان و تغییر نده.
2. هر چیزی که در «تصمیم‌ها» نیست نساز. موارد زیر **خارج از دامنه** هستند و نباید ساخته شوند:
   - اینستاگرام، بله و ایتا
   - زمان‌بندی انتشار
   - ویرایش یا حذف پست بعد از ارسال
   - چند حساب برای یک شبکه
   - ویرایش کپشن داخل کارت
   - صف تلاش مجدد
   - ابزار انتشار برای حالت `solo`
   - تماس LLM برای نوشتن کپشن (خود Orchestrator کپشن را می‌نویسد)
   - fallback به `sendMediaGroup` یا `sendPhoto`
3. وابستگی جدید اضافه نکن. `httpx` و `Pillow` موجودند.
4. ابهام را حدس نزن. با WebFetch/WebSearch مستندات رسمی تلگرام را بخوان (گام ۰). اگر مستندات بگوید پیام Rich در کانال مجاز نیست، **متوقف شو**، یافته را در `STATUS.md` بنویس و جایگزین نساز.
5. توکن واقعی نخوان، چاپ نکن و commit نکن. تست‌ها فقط از توکن ساختگی استفاده می‌کنند.
6. هیچ تستی را ضعیف نکن. تنها تغییر مجاز در تست‌های موجود، افزودن `PUBLISH_RULES` به عبارت پرامپتی است که تست‌ها انتظار دارند (گام ۴).
7. قوانین `CLAUDE.md` برقرار است:
   - فایل متنی همیشه با `encoding="utf-8"` باز یا خوانده شود (تست AST دارد).
   - آیکون فقط با `{% icon %}` و بدون ایموجی یا پیکان یونیکدی در قالب‌ها.
   - رنگ فقط از توکن‌های `panel.css`.
   - هر پیام خطا از `scrub` بگذرد.
8. اگر `tests/test_image_finder.py::test_fetch_image_bytes_wraps_httpx_errors` قرمز بود، از قبل قرمز است و ربطی به این فاز ندارد؛ دست نزن و فقط گزارش کن.
9. پایان کار: `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (گام ۹) و commit با پیام `phase-34: ...`.

**دستورهای مجاز:** `git status --short`، `grep`، `uv run python manage.py makemigrations social`، `uv run python manage.py migrate`، `uv run pytest tests/test_social.py -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git add -A`، `git commit`. دستور دیگری اجرا نکن.

### فایل‌های مجاز

| نوع | فایل |
| --- | --- |
| جدید | `apps/social/__init__.py` (خالی)، `apps/social/apps.py`، `apps/social/models.py`، `apps/social/admin.py`، `apps/social/telegram.py`، `apps/social/publish.py`، `apps/social/migrations/0001_initial.py` (تولیدشده)، `apps/panel/views_social.py`، `apps/panel/templates/panel/social.html`، `apps/panel/templates/panel/_social_telegram.html`، `apps/panel/templates/panel/_publish_card.html`، `tests/test_social.py` |
| تغییر | `config/settings.py`، `apps/workflows/guards.py`، `apps/workflows/prompts.py`، `apps/workflows/orchestrate.py`، `apps/panel/labels.py`، `apps/panel/forms.py`، `apps/panel/urls.py`، `apps/panel/views.py`، `apps/panel/templates/panel/_nav.html`، `apps/panel/templates/panel/run_detail.html`، `apps/panel/templates/panel/_flow_oob.html`، `apps/panel/static/panel/panel.css`، `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`، تست‌های موجودی که `ARTICLE_RULES` را مقایسه می‌کنند |

## تصمیم‌ها

1. **ابزار فقط آماده می‌کند، کلیک کاربر منتشر می‌کند.** `publish_telegram` یک `SocialPost` با وضعیت `pending` می‌سازد و چون `pauses=True` است، نوبت Orchestrator همان‌جا تمام می‌شود. ارسال واقعی فقط در view تایید انجام می‌شود. مدل هیچ مسیری برای ارسال مستقیم ندارد.
2. **اجازه‌ی دو مرحله‌ای (در پرامپت):** اگر کاربر صریحاً نگفته منتشر کن، Orchestrator اول یک سوال کوتاه می‌پرسد. اگر صریح گفته باشد، ابزار را صدا می‌زند و خود کارت تایید نهایی است.
3. **وضعیت‌ها:** `pending` (منتظر کاربر)، `sending` (کلیک تایید در حال ارسال)، `sent`، `rejected`، `superseded` (پیش‌نمایش جدیدتر جایش را گرفته). خطای ارسال، پست را به `pending` برمی‌گرداند و دلیل را روی کارت نشان می‌دهد تا کاربر دوباره تلاش کند.
4. **صحت پیش‌نمایش:** هنگام ساخت پیش‌نمایش `sha256` هر PNG ذخیره می‌شود. موقع ارسال دوباره خوانده می‌شود و اگر اسلایدی عوض شده باشد، ارسال رد می‌شود. کاربر همان چیزی را منتشر می‌کند که دیده است.
5. **قالب پیام:** یک پیام Rich با `sendRichMessage`. اگر چند اسلاید باشد، `<tg-slideshow>` (کاروسل) و اگر یکی باشد، یک بلوک عکس، بعد کپشن به‌صورت Rich Markdown. فایل‌ها آپلود (multipart) می‌شوند، چون سرور محلی URL عمومی ندارد.
6. **سقف:** حداکثر ۱۰ اسلاید و کپشن ۳۵۰۰ نویسه. کپشن متن ساده است: `**bold**`، خط جدید و هشتگ مجازند؛ HTML، تصویر `![` و لینک `tg://` رد می‌شوند. `$` و `#` ابتدای خط هنگام ساخت پیام escape می‌شوند تا قیمت‌ها فرمول و هشتگ‌ها تیتر نشوند.
7. **حساب:** یک ردیف `SocialAccount` برای هر پلتفرم. توکن با `EncryptedTextField` رمزنگاری می‌شود و در UI فقط `masked` دیده می‌شود. فیلد `platform` (فعلاً فقط `telegram`) راه را برای شبکه‌های بعدی باز می‌گذارد، بدون ساختن چیزی برای آن‌ها.
8. **آدرس پروکسی:** ریشه‌ی جایگزین `https://api.telegram.org` است (بدون `/bot...`). درخواست‌ها به `{base}/bot{token}/{method}` می‌روند و خالی بودن یعنی آدرس رسمی.
9. **اطلاع به Orchestrator:** بعد از تایید یا رد، مثل کارت تایید سناریو یک `RunMessage` کاربر ساخته می‌شود و یک نوبت چت شروع می‌شود تا حافظه‌ی Orchestrator بداند چه شد. فقط وقتی `busy=False` و `Run.status == done` است، تایید یا رد پذیرفته می‌شود.

## گام ۰ — وارسی مستندات رسمی تلگرام (جستجو با Claude Code)

قبل از نوشتن `telegram.py` این صفحه‌ها را با WebFetch بخوان (آدرس‌ها با پسوند `.md` در دسترس‌اند):

- `https://core.telegram.org/bots/api/methods/sendrichmessage.md`
- `https://core.telegram.org/bots/api/types/inputrichmessage.md`
- `https://core.telegram.org/bots/api/types/inputrichmessagemedia.md`
- `https://core.telegram.org/bots/api/types/inputmediaphoto.md`
- `https://core.telegram.org/bots/api/rich-messages.md`
- `https://core.telegram.org/bots/api-changelog.md`

فرض‌های زیر را روی مستندات بسنج. هر مورد را در `STATUS.md` زیر «یافته‌های فاز ۳۴» با «تایید شد» یا «اصلاح شد: ...» بنویس:

| # | فرض کد این سند | اگر فرق داشت |
| --- | --- | --- |
| ۱ | `sendRichMessage` پارامترهای `chat_id` و `rich_message` (JSON-serialized) را می‌گیرد و در کانال هم مجاز است | اگر در کانال مجاز نیست: متوقف شو و گزارش بده (قانون ۴) |
| ۲ | `InputRichMessage` فیلد `markdown` دارد و رسانه‌ی آپلودی در آرایه‌ای به نام `media` از `InputRichMessageMedia` می‌آید | فقط نام فیلد را در `build_rich_message` عوض کن |
| ۳ | هر `InputRichMessageMedia` شامل `id` و `media` (از نوع InputMedia) است و در Markdown با `tg://photo?id=<id>` به آن ارجاع می‌شود | فقط ساختار همان دیکشنری و الگوی لینک را اصلاح کن |
| ۴ | آپلود فایل با `{"type": "photo", "media": "attach://<نام فیلد multipart>"}` انجام می‌شود | فقط همان دیکشنری را اصلاح کن |
| ۵ | `<tg-slideshow>` با بلوک‌های Markdown رسانه‌ای کار می‌کند و سقفش از ۱۰ آیتم کمتر نیست | `MAX_SLIDES` را در `publish.py` کم کن |
| ۶ | `\$` و `\#` در Rich Markdown به‌عنوان نویسه‌ی ساده‌ی escape‌شده پذیرفته می‌شوند | تابع `_escape` را مطابق مستندات اصلاح کن |

فقط این سه جا مجاز به تغییر بر اساس یافته‌ها هستند: `build_rich_message`، چیدمان `data`/`files` در `send_rich` و تست‌هایی که همین دو را می‌سنجند. ساختار دیگری را عوض نکن.

## گام ۱ — اپ `social`

**`apps/social/__init__.py`**: خالی.

**`apps/social/apps.py`**

```python
from django.apps import AppConfig


class Config(AppConfig):
    name = "apps.social"
    label = "social"
```

**`apps/social/models.py`**

```python
from django.db import models

from apps.core.crypto import EncryptedTextField, mask


class SocialAccount(models.Model):
    """The account of one social network that slides can be published to (one row per platform)."""

    class Platform(models.TextChoices):
        TELEGRAM = "telegram", "تلگرام"

    platform = models.CharField(max_length=20, choices=Platform.choices, unique=True)
    token = EncryptedTextField(blank=True)
    channel_id = models.CharField(max_length=120, blank=True, help_text="@username or -100...")
    base_url = models.URLField(
        blank=True, help_text="Root of a Bot API proxy; empty = https://api.telegram.org"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.get_platform_display()

    @property
    def masked(self) -> str:
        return mask(self.token)


class SocialPost(models.Model):
    """One post prepared by the Orchestrator. It is sent only after the user approves it."""

    class Status(models.TextChoices):
        PENDING = "pending"
        SENDING = "sending"
        SENT = "sent"
        REJECTED = "rejected"
        SUPERSEDED = "superseded"

    run = models.ForeignKey("workflows.Run", on_delete=models.CASCADE, related_name="social_posts")
    platform = models.CharField(max_length=20, choices=SocialAccount.Platform.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    caption = models.TextField()
    slides = models.JSONField(
        default=list
    )  # [{"scene": "s1", "sha256": "..."}] in publishing order
    feedback = models.TextField(blank=True)
    error = models.TextField(blank=True)
    remote_id = models.CharField(max_length=64, blank=True)
    remote_url = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.platform}#{self.pk} {self.status}"
```

**`apps/social/admin.py`**

```python
from django.contrib import admin

from apps.social.models import SocialAccount, SocialPost


@admin.register(SocialAccount)
class SocialAccountAdmin(admin.ModelAdmin):
    list_display = ("platform", "channel_id", "base_url", "masked")
    exclude = ("token",)  # the token is set from the panel only; the admin never shows it


@admin.register(SocialPost)
class SocialPostAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "platform", "status", "created_at", "sent_at")
    list_filter = ("platform", "status")
```

**`config/settings.py`**: در `INSTALLED_APPS` بعد از `"apps.services",` اضافه کن:

```python
("apps.social",)
```

سپس `uv run python manage.py makemigrations social` و `uv run python manage.py migrate`.

## گام ۲ — کلاینت تلگرام

**`apps/social/telegram.py`**

```python
"""Telegram Bot API over REST (httpx). Rich messages: sendRichMessage (Bot API 10.2+).

The request URL contains the bot token: it is never logged, never put in an error message, never stored.
"""

import hashlib
import io
import json
import logging
import re
from dataclasses import dataclass

import httpx
from PIL import Image

from apps.llm import router

logging.getLogger("httpx").setLevel(
    logging.WARNING
)  # its INFO line prints the whole URL, token included

DEFAULT_BASE = "https://api.telegram.org"
MAX_PHOTO_BYTES = 9 * 1024 * 1024  # Telegram refuses photos above 10 MB


class TelegramError(Exception):
    """kind: auth chat forbidden rate_limit server network timeout bad_request."""

    def __init__(self, kind: str, message: str = "", *, retry_after: int | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message, self.retry_after = kind, message, retry_after


def classify(status: int, description: str) -> str:
    if status in (401, 404):
        return "auth"  # a wrong token (or a wrong proxy path) answers 401/404
    if status == 403:
        return "forbidden"
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "server"
    if "chat not found" in description.lower():
        return "chat"
    return "bad_request"


def call(
    account, method: str, data: dict | None = None, files: dict | None = None, timeout: float = 60.0
):
    """POST {base}/bot{token}/{method}; returns Telegram's `result`."""
    base = (account.base_url or DEFAULT_BASE).strip().rstrip("/")
    url = f"{base}/bot{account.token}/{method}"
    try:
        r = httpx.post(url, data=data or {}, files=files or None, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise TelegramError("timeout", type(exc).__name__) from exc
    except (
        httpx.HTTPError
    ) as exc:  # SSL/VPN/DNS: only the class name, never the message (it may hold the URL)
        raise TelegramError("network", type(exc).__name__) from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code == 200 and body.get("ok"):
        return body.get("result")
    description = router.scrub(str(body.get("description") or (r.text or "")[:200]), account.token)
    retry = (body.get("parameters") or {}).get("retry_after")
    raise TelegramError(classify(r.status_code, description), description[:300], retry_after=retry)


def test_connection(account) -> dict:
    """getMe + getChat + getChatMember: is the token valid, does the channel exist, can the bot post there."""
    try:
        me = call(account, "getMe")
        chat = call(account, "getChat", {"chat_id": account.channel_id})
        member = call(
            account, "getChatMember", {"chat_id": account.channel_id, "user_id": str(me["id"])}
        )
    except TelegramError as exc:
        return {"ok": False, "kind": exc.kind, "error": exc.message}
    can_post = member.get("status") == "creator" or bool(member.get("can_post_messages"))
    out = {
        "ok": can_post,
        "bot": me.get("username", ""),
        "channel": chat.get("title") or chat.get("username") or "",
        "type": chat.get("type", ""),
    }
    if not can_post:
        out.update(kind="not_admin", error=f"status={member.get('status', '')}")
    return out


# ---------------------------------------------------------------- slides and the rich message
@dataclass(frozen=True)
class Slide:
    scene: str
    sha256: str  # of the PNG the user saw in the preview
    data: bytes  # what is uploaded (the PNG, or a JPEG when the PNG is too big)
    mime: str
    ext: str


def slide_from_png(scene: str, raw: bytes) -> Slide:
    sha = hashlib.sha256(raw).hexdigest()
    if len(raw) <= MAX_PHOTO_BYTES:
        return Slide(scene, sha, raw, "image/png", "png")
    buf = io.BytesIO()
    Image.open(io.BytesIO(raw)).convert("RGB").save(buf, "JPEG", quality=92, optimize=True)
    return Slide(scene, sha, buf.getvalue(), "image/jpeg", "jpg")


def _escape(caption: str) -> str:
    """Rich Markdown reads $...$ as a formula and '#' at a line start as a heading: keep prices and hashtags literal."""
    return re.sub(r"(?m)^#(?=\S)", r"\\#", caption.replace("$", r"\$"))


def build_rich_message(scenes: list[str], caption: str) -> dict:
    """InputRichMessage: the slides as one carousel (or one photo), then the caption. Files are attached by id."""
    refs = "\n".join(f"![](tg://photo?id={s})" for s in scenes)
    media = refs if len(scenes) == 1 else f"<tg-slideshow>\n\n{refs}\n\n</tg-slideshow>"
    return {
        "markdown": f"{media}\n\n{_escape(caption)}",
        "media": [{"id": s, "media": {"type": "photo", "media": f"attach://{s}"}} for s in scenes],
    }


def send_rich(account, slides: list[Slide], caption: str) -> dict:
    rich = build_rich_message([s.scene for s in slides], caption)
    files = {s.scene: (f"{s.scene}.{s.ext}", s.data, s.mime) for s in slides}
    data = {
        "chat_id": account.channel_id,
        "rich_message": json.dumps(rich, ensure_ascii=False),
    }
    return call(account, "sendRichMessage", data, files, timeout=180.0)
```

## گام ۳ — سرویس انتشار

**`apps/social/publish.py`**

```python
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
```

## گام ۴ — ابزار Orchestrator و پرامپت

### `apps/workflows/prompts.py`

بعد از ثابت `ARTICLE_RULES` این ثابت را اضافه کن:

```python
PUBLISH_RULES = """

PUBLISHING TO TELEGRAM
- publish_telegram prepares a post for the user's Telegram channel: the slides you choose, in the order you give, as one carousel, plus a caption. It does NOT publish. It shows the user a preview card (slides and caption) and ends your turn; the post goes out only when the user presses the approve button on that card. Never say that something was published until a message from the user tells you so.
- Ask first. If the user did not clearly ask you to publish, ask ONE short question (publish now? which slides?) and end your turn; call the tool only after they say yes. If they clearly asked ("publish it", "send slides 1 to 4 to the channel"), call it straight away: the card is their final confirmation.
- Choose the slides yourself: only built slides with status ok that tell the story in reading order (at most 10). Look at them before you publish (list_slides, then view_slide or look_slide if unsure). Leave out slides that need attention. If the tool says a slide has no render, build it first.
- Caption: plain text in the language of the deck, up to 3500 characters. First line is the hook, then short paragraphs, then at most a few hashtags. **bold** and line breaks are allowed. No HTML, no tables, no images, no links that start with tg://. Use only facts that are in the slides or in the user's inputs.
- If the user rejects the preview, change only what they asked (slides, order or caption) and call the tool again: the new preview replaces the old one. After an approval do not publish the same post again unless they ask.
- If the tool answers ERROR about the account, tell the user to fill in the bot token and the channel in the panel (page 'شبکه اجتماعی') and stop. Do not retry.
"""
```

تابع `orchestrator_prompt` را با این نسخه جایگزین کن:

```python
def orchestrator_prompt(one_builder: bool) -> str:
    """The Orchestrator's system prompt: the team text (adapted when ONE builder does the deck) + article and publishing rules."""
    if not one_builder:
        return ORCHESTRATOR + ARTICLE_RULES + PUBLISH_RULES
    return (
        ORCHESTRATOR.replace(TEAM_LINE, ONE_BUILDER_LINE).replace(STEP5_LINE, ONE_BUILDER_STEP5)
        + ONE_BUILDER_RULES
        + ARTICLE_RULES
        + PUBLISH_RULES
    )
```

### تست‌های موجود پرامپت

با `grep -rn "ARTICLE_RULES" tests/` پیدا کن. در هر جا که پرامپت مورد انتظار با `ORCHESTRATOR + ARTICLE_RULES` ساخته شده، `PUBLISH_RULES` را هم از `apps.workflows.prompts` import و اضافه کن (`+ PUBLISH_RULES`). چیز دیگری در آن تست‌ها عوض نشود.

### `apps/workflows/orchestrate.py`

۱. import، کنار importهای `apps.llm`، قبل از `apps.workflows`:

```python
from apps.social import publish as social_publish
```

۲. کلاس آرگومان، کنار `ReadArticleArgs`:

```python
class PublishTelegramArgs(BaseModel):
    slides: list[SceneId] = Field(
        min_length=1,
        max_length=social_publish.MAX_SLIDES,
        description="Built slides to publish, in publishing order (the order of the carousel)",
    )
    caption: str = Field(
        max_length=social_publish.MAX_CAPTION,
        description="Plain-text caption in the language of the deck: a hook first line, short paragraphs, a few "
        "hashtags at the end. **bold** and line breaks only; no HTML, tables, images or tg:// links",
    )
```

۳. تابع ابزار، بعد از `read_article`:

```python
def publish_telegram(ctx: Ctx, a: PublishTelegramArgs) -> ToolOutput:
    """Prepare the post and stop: only the user's click on the preview card sends it."""
    try:
        post = social_publish.propose(ctx.run_id, a.slides, a.caption)
    except social_publish.PublishError as exc:
        return ToolOutput(f"ERROR: {exc}")
    return ToolOutput(
        f"پیش‌نمایش پست تلگرام ({len(post.slides)} اسلاید) آماده است. اسلایدها و کپشن را در کارت "
        "پایین ببین و تایید یا رد کن؛ تا تایید نکنی چیزی در کانال منتشر نمی‌شود."
    )
```

۴. در لیست `tools()` بعد از ToolSpec مربوط به `read_article` و قبل از `LIST_ASSETS_TOOL`:

```python
(
    ToolSpec(
        "publish_telegram",
        "Prepare a post for the user's Telegram channel: the slides (built, in this order) as one carousel "
        "plus a caption. It publishes NOTHING: it shows the user a preview card and ends your turn; the "
        "post is sent only when the user presses approve. Call it only after the user asked to publish or "
        "said yes when you asked.",
        PublishTelegramArgs,
        publish_telegram,
        pauses=True,
    ),
)
```

## گام ۵ — تغییرهای کوچک در فایل‌های موجود

### `apps/workflows/guards.py`

در `_secrets()` توکن‌های شبکه‌ی اجتماعی هم باید در `scrub` بیایند:

```python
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
```

### `apps/panel/labels.py`

۱. در دیکشنری `TOOL_FA` بعد از `"list_assets": "فهرست تصویرها",`:

```python
    "publish_telegram": "آماده‌سازی پست تلگرام",
```

۲. بعد از تابع `key_error_fa`:

```python
SOCIAL_ERRORS = {
    "auth": "توکن نامعتبر است یا آدرس پروکسی اشتباه است",
    "chat": "کانال پیدا نشد؛ شناسه‌ی کانال را بررسی کن",
    "forbidden": "بات اجازه‌ی دسترسی به کانال ندارد",
    "not_admin": "بات ادمین کانال نیست یا اجازه‌ی ارسال پیام ندارد",
    "rate_limit": "تلگرام محدودیت سرعت اعمال کرد؛ کمی بعد دوباره تلاش کن",
    "network": "اتصال به تلگرام برقرار نشد؛ آدرس پروکسی و شبکه را بررسی کن",
    "timeout": "پاسخی از تلگرام نیامد (timeout)",
    "server": "خطای سمت تلگرام یا پروکسی؛ بعداً دوباره تلاش کن",
    "bad_request": "تلگرام درخواست را رد کرد",
    "unknown": "خطای ناشناخته",
}


def social_error_fa(kind: str) -> str:
    return SOCIAL_ERRORS.get(kind or "", SOCIAL_ERRORS["unknown"])
```

## گام ۶ — پنل: فرم، viewها، آدرس‌ها

### `apps/panel/forms.py`

بالای فایل بعد از `import json` اضافه کن: `import re`. در انتهای فایل:

```python
TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,50}")
CHANNEL_RE = re.compile(r"@[A-Za-z][A-Za-z0-9_]{3,31}|-?\d{5,}")


class TelegramAccountForm(forms.Form):
    """An empty token keeps the stored one (it is never shown again)."""

    token = forms.CharField(
        required=False,
        label="توکن بات",
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
    )
    channel_id = forms.CharField(max_length=120, label="شناسه‌ی کانال")
    base_url = forms.URLField(required=False, label="آدرس پروکسی")

    def __init__(self, *args, has_token: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_token = has_token

    def clean_token(self):
        token = (self.cleaned_data.get("token") or "").strip()
        if token and not TOKEN_RE.fullmatch(token):
            raise forms.ValidationError("قالب توکن درست نیست؛ آن را عیناً از BotFather کپی کن")
        if not token and not self.has_token:
            raise forms.ValidationError("توکن بات را وارد کن")
        return token

    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip()
        if not CHANNEL_RE.fullmatch(value):
            raise forms.ValidationError(
                "شناسه‌ی کانال باید @نام_کاربری یا عدد (مثل -1001234567890) باشد"
            )
        return value

    def clean_base_url(self):
        url = (self.cleaned_data.get("base_url") or "").strip().rstrip("/")
        if url and re.search(r"/bot\d", url):
            raise forms.ValidationError("فقط ریشه‌ی آدرس را بنویس، بدون /bot...")
        return url
```

### `apps/panel/views_social.py`

```python
"""Social networks page (settings) and the actions of the publish preview card."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_POST

from apps.panel import labels
from apps.panel.forms import TelegramAccountForm
from apps.panel.htmx import toast
from apps.panel.views import _flow_response, staff
from apps.social import publish, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import runner
from apps.workflows.models import Run, RunMessage

TG = SocialAccount.Platform.TELEGRAM
CARD = "panel/_social_telegram.html"


def _account() -> SocialAccount | None:
    return SocialAccount.objects.filter(platform=TG).first()


def _ctx(form=None, result=None) -> dict:
    acc = _account()
    if form is None:
        form = TelegramAccountForm(
            initial={
                "channel_id": acc.channel_id if acc else "",
                "base_url": acc.base_url if acc else "",
            },
            has_token=bool(acc and acc.token),
        )
    return {"account": acc, "form": form, "result": result}


@staff
def social(request):
    return render(request, "panel/social.html", {"page": "social", **_ctx()})


@staff
@require_POST
def telegram_save(request):
    acc = _account()
    form = TelegramAccountForm(request.POST, has_token=bool(acc and acc.token))
    if not form.is_valid():
        return render(request, CARD, _ctx(form=form))
    acc = acc or SocialAccount(platform=TG)
    acc.channel_id = form.cleaned_data["channel_id"]
    acc.base_url = form.cleaned_data["base_url"]
    if form.cleaned_data["token"]:
        acc.token = form.cleaned_data["token"]
    acc.save()
    return toast(render(request, CARD, _ctx()), "تنظیمات تلگرام ذخیره شد", "success")


@staff
@require_POST
def telegram_test(request):
    acc = _account()
    if not acc or not acc.token or not acc.channel_id:
        return toast(HttpResponse(status=422), "اول توکن و شناسه‌ی کانال را ذخیره کن", "error")
    result = telegram.test_connection(acc)
    if not result["ok"]:
        result["fa_error"] = labels.social_error_fa(result.get("kind", ""))
    return render(request, CARD, _ctx(result=result))


# ------------------------------------------------------------ preview card actions
def _refuse(text: str):
    return toast(HttpResponse(status=409), text, "warning")


def _open_run(pk):
    run = get_object_or_404(Run, pk=pk)
    runner.heal_busy(run)
    return run, bool(run.busy or run.status != Run.Status.DONE)


def _tell_orchestrator(run, text: str) -> None:
    """The user's decision becomes one message of the Orchestrator's own conversation."""
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=run.pk).update(busy=True)  # before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)


@staff
@require_POST
def publish_approve(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    post = publish.claim(post_id, run.pk)
    if post is None:
        return _refuse("این پست منتظر تایید نیست یا در حال انتشار است")
    post = publish.send(post)
    if post.status != SocialPost.Status.SENT:
        return toast(
            _flow_response(request, run, force=True),
            "انتشار ناموفق بود؛ دلیل روی کارت نوشته شده است",
            "error",
        )
    _tell_orchestrator(run, publish.approved_message(post))
    return toast(_flow_response(request, run, force=True), "پست در کانال منتشر شد", "success")


@staff
@require_POST
def publish_reject(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    feedback = request.POST.get("feedback", "").strip()[:500]
    if publish.reject(post_id, run.pk, feedback) is None:
        return _refuse("این پست منتظر تایید نیست")
    _tell_orchestrator(run, publish.rejected_message(feedback))
    return toast(_flow_response(request, run, force=True), "پیش‌نمایش رد شد", "info")
```

### `apps/panel/urls.py`

import را به این شکل عوض کن: `from apps.panel import api, api_runs, views, views_social`. داخل `urlpatterns` بعد از خط `path("network/<str:action>/", ...)`:

```python
(path("social/", views_social.social, name="panel-social"),)
(path("social/telegram/save/", views_social.telegram_save, name="panel-social-telegram-save"),)
(path("social/telegram/test/", views_social.telegram_test, name="panel-social-telegram-test"),)
(
    path(
        "runs/<uuid:pk>/publish/<int:post_id>/approve/",
        views_social.publish_approve,
        name="panel-publish-approve",
    ),
)
(
    path(
        "runs/<uuid:pk>/publish/<int:post_id>/reject/",
        views_social.publish_reject,
        name="panel-publish-reject",
    ),
)
```

### `apps/panel/views.py` (چهار تغییر کوچک)

۱. import (کنار importهای `apps.services`):

```python
from apps.social import publish as social_publish
```

۲. تابع `flow_version` را با این نسخه جایگزین کن:

```python
def flow_version(run, orphan: bool) -> str:
    ev = RunEvent.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    ms = RunMessage.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    lc = LLMCall.objects.filter(run_id=run.pk).aggregate(m=Max("id"))["m"] or 0
    sp = social_publish.version(run.pk)
    return f"{ev}.{ms}.{lc}.{run.status}.{int(run.busy)}.{int(orphan)}.{sp}"
```

۳. در `_workspace_ctx`:

```python
        **_telemetry_ctx(run),
        **approval_ctx,
        **social_publish.card_ctx(run),
    }
```

۴. در `_flow_response` بعد از خط `ctx["with_approval"] = ...`:

```python
    ctx["with_publish"] = force or (q.get("pp") == "1") != bool(ctx.get("publish"))
```

## گام ۷ — قالب‌ها و CSS

**`_nav.html`** — بعد از آیتم اسکیل‌ها (گروه «ابزار»):

```html
  <a class="nav-item {% if page == 'social' %}is-active{% endif %}" href="/panel/social/">{% icon "share-2" %}شبکه اجتماعی</a>
```

**`social.html`**

```html
{% extends "panel/base.html" %}
{% load panel_extras %}
{% block title %}شبکه اجتماعی{% endblock %}
{% block content %}
{% include "panel/_page_header.html" with title="شبکه اجتماعی" subtitle="حساب‌هایی که Orchestrator می‌تواند اسلایدها را در آن‌ها منتشر کند؛ هر انتشار اول پیش‌نمایش می‌شود و فقط با تایید شما می‌رود." %}
{% include "panel/_social_telegram.html" %}
{% endblock %}
```

**`_social_telegram.html`**

```html
{% load panel_extras %}
<div id="social-telegram" class="surface p-4">
  <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
    <div class="flex items-center gap-2">
      {% icon "send" "size-5" %}
      <h2 class="text-base font-semibold">تلگرام</h2>
      {% if account and account.token and account.channel_id %}<span class="chip" data-s="ok">ذخیره شده</span>{% else %}<span class="chip" data-s="needs_attention">ناقص</span>{% endif %}
    </div>
    {% if account and account.token %}<span class="ltr mono text-xs text-3">{{ account.masked }}</span>{% endif %}
  </div>

  <form class="grid gap-3 md:grid-cols-2" hx-post="{% url 'panel-social-telegram-save' %}" hx-target="#social-telegram" hx-swap="outerHTML" hx-disabled-elt="find button">
    <div class="md:col-span-2">
      <label for="tg-token" class="mb-1 block text-xs text-2">توکن بات (از BotFather)</label>
      <input id="tg-token" type="password" name="token" autocomplete="off" class="input input-bordered w-full ltr"
             placeholder="{% if account and account.token %}{{ account.masked }} (برای تغییر، توکن تازه را بنویس){% else %}123456789:AA...{% endif %}">
      {% for e in form.token.errors %}<div class="mt-1 text-xs text-error">{{ e }}</div>{% endfor %}
    </div>
    <div>
      <label for="tg-channel" class="mb-1 block text-xs text-2">شناسه‌ی کانال</label>
      <input id="tg-channel" name="channel_id" value="{{ form.channel_id.value|default_if_none:'' }}" class="input input-bordered w-full ltr" placeholder="@mychannel">
      {% for e in form.channel_id.errors %}<div class="mt-1 text-xs text-error">{{ e }}</div>{% endfor %}
    </div>
    <div>
      <label for="tg-base" class="mb-1 block text-xs text-2">آدرس پروکسی Bot API (اختیاری)</label>
      <input id="tg-base" name="base_url" value="{{ form.base_url.value|default_if_none:'' }}" class="input input-bordered w-full ltr" placeholder="https://tg.example.com">
      {% for e in form.base_url.errors %}<div class="mt-1 text-xs text-error">{{ e }}</div>{% endfor %}
    </div>
    <p class="md:col-span-2 text-xs text-3">بات باید ادمین کانال با اجازه‌ی ارسال پیام باشد. آدرس پروکسی فقط ریشه است (بدون /bot...)؛ خالی یعنی آدرس رسمی تلگرام.</p>
    <div class="md:col-span-2">
      <button class="btn btn-primary btn-sm">ذخیره</button>
    </div>
  </form>

  <div class="mt-4 border-t border-base-300 pt-4">
    <button type="button" class="btn btn-sm" hx-post="{% url 'panel-social-telegram-test' %}" hx-target="#social-telegram" hx-swap="outerHTML" hx-disabled-elt="this"{% if not account or not account.token %} disabled{% endif %}>{% icon "plug" %}تست اتصال</button>
    {% if result %}
    <div class="mt-3 rounded-[8px] border border-base-300 p-3 text-sm">
      {% if result.ok %}
        <div class="flex flex-wrap items-center gap-x-4 gap-y-1">
          {% include "panel/_status.html" with s="ok" %}
          <span class="ltr mono">@{{ result.bot }}</span>
          <span>{{ result.channel }}</span>
        </div>
      {% else %}
        <div class="text-error">{{ result.fa_error }}</div>
        {% if result.error %}
        <details class="mt-1 text-xs text-3">
          <summary class="cursor-pointer">جزئیات فنی</summary>
          <div class="ltr mono break-all">{{ result.error }}</div>
        </details>
        {% endif %}
      {% endif %}
    </div>
    {% endif %}
  </div>
</div>
```

**`_publish_card.html`** (کارت پیش‌نمایش در ستون وسط)

```html
{% load panel_extras %}
<div id="publish-card" class="surface p-4" data-publish-card>
  <div class="flex flex-wrap items-center justify-between gap-2 border-b border-base-300 pb-3">
    <div class="flex items-center gap-2">
      {% icon "send" "size-4 text-[var(--color-accent)]" %}
      <h3 class="font-semibold">پیش‌نمایش پست تلگرام</h3>
    </div>
    <div class="flex flex-wrap items-center gap-3 text-xs text-2">
      <span class="ltr mono">{{ publish_channel }}</span>
      <span><span class="num">{{ publish_slides|length }}</span> اسلاید</span>
    </div>
  </div>

  <div class="pub-row mt-3">
    {% for s in publish_slides %}
    <button type="button" class="pub-slide" data-preview="file:renders/main/{{ s.scene }}.png" title="{{ s.scene }}">
      <img src="/panel/media/{{ run.pk }}/renders/main/{{ s.scene }}.png?v={{ s.v }}" alt="{{ s.scene }}" loading="lazy">
      <span class="pub-num num">{{ forloop.counter }}</span>
    </button>
    {% endfor %}
  </div>

  <div class="pub-caption markdown-body mt-3" dir="auto" data-md>{{ publish.caption }}</div>

  {% if publish.error %}
  <div class="alert alert-error mt-3 text-xs">{{ publish.error }}</div>
  {% endif %}

  <form class="mt-3 space-y-3">
    <div>
      <label for="pub-feedback" class="mb-1 block text-xs text-2">اگر رد می‌کنی، چه چیزی عوض شود؟ (اختیاری)</label>
      <textarea id="pub-feedback" name="feedback" rows="2" class="textarea textarea-bordered w-full text-sm" placeholder="مثلاً: اسلاید ۳ حذف شود یا کپشن کوتاه‌تر باشد"></textarea>
    </div>
    <div class="flex flex-wrap gap-2">
      <button type="button" class="btn btn-primary" hx-post="{% url 'panel-publish-approve' run.pk publish.pk %}" hx-swap="none" hx-disabled-elt="this">{% icon "send" %}تایید و انتشار</button>
      <button type="button" class="btn btn-outline" hx-post="{% url 'panel-publish-reject' run.pk publish.pk %}" hx-swap="none" hx-disabled-elt="this">{% icon "x" %}رد</button>
    </div>
  </form>
</div>
```

**`run_detail.html`** — دو تغییر:

۱. در `hx-vals` پولر، بعد از `ap: ...` اضافه کن. خط کامل:

```html
             hx-vals='js:{v: flowParam("flow", "data-v"), tv: flowParam("tree", "data-tv"), ap: document.getElementById("approval-card") ? "1" : "", pp: document.getElementById("publish-card") ? "1" : ""}'></div>
```

۲. بعد از خط `<div id="approval-slot" ...>...</div>` داخل `.ws-col`:

```html
          <div id="publish-slot" class="mt-4">{% if publish %}{% include "panel/_publish_card.html" %}{% endif %}</div>
```

**`_flow_oob.html`** — بعد از خط `{% if with_approval %}...{% endif %}`:

```html
{% if with_publish %}<div id="publish-slot" class="mt-4" hx-swap-oob="true">{% if publish %}{% include "panel/_publish_card.html" %}{% endif %}</div>{% endif %}
```

**`panel.css`** — انتهای فایل (رنگ فقط از توکن‌ها):

```css
/* ------------------------------------------------------------ publish preview */
.pub-row { display: flex; gap: 12px; overflow-x: auto; padding-bottom: 8px; }
.pub-slide { position: relative; flex: none; display: block; }
.pub-slide img { display: block; height: 14rem; width: auto; border-radius: 8px; border: 1px solid var(--color-base-300); background: var(--raised); transition: border-color .15s; }
.pub-slide:hover img { border-color: var(--text-3); }
.pub-num { position: absolute; top: 8px; inset-inline-start: 8px; display: flex; align-items: center; justify-content: center; min-width: 24px; height: 24px; padding: 0 6px; border-radius: 6px; font-size: .75rem; color: var(--color-base-content); background: var(--color-base-100); border: 1px solid var(--color-base-300); }
.pub-caption { padding: 12px; border-radius: 8px; background: var(--raised); font-size: .875rem; line-height: 1.9; max-height: 18rem; overflow-y: auto; }
```

## گام ۸ — تست‌ها

**`tests/test_social.py`**: اگر تستی به‌خاطر تفاوت fixtureهای مخزن شکست خورد، خود تست را اصلاح کن، نه رفتار منبع را، و در `STATUS.md` بنویس.

```python
"""Phase 34: social accounts (Telegram) and publishing slides only after the user's approval."""

import json
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from django.contrib.auth.models import User
from django.db import connection
from PIL import Image

from apps.social import publish, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import guards, orchestrate, prompts, runner
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Run, RunMessage
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db

TOKEN = "123456789:AAH-testtesttesttesttesttesttesttest12"
SAVE = "/panel/social/telegram/save/"


@pytest.fixture
def env(settings, tmp_path):
    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    return tmp_path


@pytest.fixture
def owner(client, env):
    user = User.objects.create_user("owner", password="x", is_staff=True)
    client.force_login(user)
    return client


@pytest.fixture
def acc(env):
    return SocialAccount.objects.create(
        platform="telegram", token=TOKEN, channel_id="@mychannel", base_url="https://tg.example.com"
    )


def make_run(env, scenes=("s1", "s2")):
    run = Run.objects.create(
        workflow="slides", title="t", status=Run.Status.DONE, input={}, output={}
    )
    d = runner.workspace_root(run.id) / "renders" / "main"
    d.mkdir(parents=True)
    for i, sid in enumerate(scenes):
        Image.new("RGB", (108, 135), (10 * i, 40, 80)).save(d / f"{sid}.png")
    return run


class FakeTg:
    def __init__(self):
        self.calls = []

    def __call__(self, account, method, data=None, files=None, timeout=60.0):
        self.calls.append({"method": method, "data": data, "files": files})
        return {"message_id": 77, "chat": {"id": -100, "username": "mychannel"}}


@pytest.fixture
def chat_calls(monkeypatch):
    started = []
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda run_id, text, user_message_id=None: started.append((run_id, text)),
    )
    return started


# ------------------------------------------------------------------ settings page
def test_save_encrypts_token_and_never_renders_it(owner):
    r = owner.post(
        SAVE, {"token": TOKEN, "channel_id": "@mychannel", "base_url": "https://tg.example.com/"}
    )
    assert r.status_code == 200 and TOKEN not in r.content.decode()
    acc = SocialAccount.objects.get(platform="telegram")
    assert acc.token == TOKEN and acc.base_url == "https://tg.example.com"
    with connection.cursor() as cur:
        cur.execute("select token from social_socialaccount")
        assert TOKEN not in cur.fetchone()[0]
    # a blank token keeps the stored one
    owner.post(SAVE, {"token": "", "channel_id": "-1001234567890", "base_url": ""})
    acc.refresh_from_db()
    assert acc.token == TOKEN and acc.channel_id == "-1001234567890" and acc.base_url == ""
    assert TOKEN not in owner.get("/panel/social/").content.decode()


def test_form_rejects_bad_values(owner):
    r = owner.post(
        SAVE,
        {
            "token": "abc",
            "channel_id": "mychannel",
            "base_url": "https://x.example.com/bot123456:AAAA",
        },
    )
    assert set(r.context["form"].errors) == {"token", "channel_id", "base_url"}
    assert SocialAccount.objects.count() == 0
    r = owner.post(SAVE, {"token": "", "channel_id": "@mychannel", "base_url": ""})
    assert set(r.context["form"].errors) == {"token"}


def test_connection_ok_and_bot_not_admin(acc, monkeypatch):
    member = {"status": "administrator", "can_post_messages": True}

    def fake(account, method, data=None, files=None, timeout=60.0):
        return {
            "getMe": {"id": 5, "username": "mybot"},
            "getChat": {"title": "Chan", "type": "channel"},
            "getChatMember": member,
        }[method]

    monkeypatch.setattr(telegram, "call", fake)
    ok = telegram.test_connection(acc)
    assert ok["ok"] and ok["bot"] == "mybot" and ok["channel"] == "Chan"
    member["can_post_messages"] = False
    bad = telegram.test_connection(acc)
    assert not bad["ok"] and bad["kind"] == "not_admin"


def test_test_endpoint_renders_result(owner, acc, monkeypatch):
    monkeypatch.setattr(
        telegram,
        "test_connection",
        lambda a: {"ok": False, "kind": "network", "error": "ConnectError"},
    )
    r = owner.post("/panel/social/telegram/test/")
    assert r.status_code == 200 and r.context["result"]["fa_error"]


# --------------------------------------------------------------------- telegram client
def test_call_uses_proxy_base_and_scrubs_token(acc, monkeypatch):
    seen = {}

    def fake_post(url, data=None, files=None, timeout=None):
        seen["url"] = url
        return SimpleNamespace(
            status_code=401,
            text="",
            json=lambda: {"ok": False, "description": f"Unauthorized {TOKEN}"},
        )

    monkeypatch.setattr(telegram.httpx, "post", fake_post)
    with pytest.raises(telegram.TelegramError) as e:
        telegram.call(acc, "getMe")
    assert seen["url"] == f"https://tg.example.com/bot{TOKEN}/getMe"
    assert e.value.kind == "auth" and TOKEN not in e.value.message and "***" in e.value.message


def test_network_error_message_has_no_token(acc, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError(f"failed {TOKEN}")

    monkeypatch.setattr(telegram.httpx, "post", boom)
    with pytest.raises(telegram.TelegramError) as e:
        telegram.call(acc, "getMe")
    assert e.value.kind == "network" and TOKEN not in str(e.value)


def test_build_rich_message_and_escape():
    one = telegram.build_rich_message(["s1"], "cap")
    assert one["markdown"] == "![](tg://photo?id=s1)\n\ncap"
    many = telegram.build_rich_message(["s1", "s2"], "cap")
    assert many["markdown"].startswith("<tg-slideshow>")
    assert many["markdown"].index("id=s1") < many["markdown"].index("id=s2")
    assert [m["id"] for m in many["media"]] == ["s1", "s2"]
    assert many["media"][0]["media"] == {"type": "photo", "media": "attach://s1"}
    assert telegram._escape("قیمت $5\n#تگ") == "قیمت \\$5\n\\#تگ"


# -------------------------------------------------------------------- propose and tool
def test_propose_validations_and_superseding(env, acc):
    run = make_run(env)
    for scenes, caption in [
        (["s9"], "x"),
        (["s1"], "<b>x</b>"),
        (["s1"], "![](tg://photo?id=s1)"),
        (["s1"], "  "),
        (["s1"], "x" * (publish.MAX_CAPTION + 1)),
        ([], "x"),
    ]:
        with pytest.raises(publish.PublishError):
            publish.propose(run.id, scenes, caption)
    first = publish.propose(run.id, ["s1", "s2"], "one")
    second = publish.propose(run.id, ["s2"], "two")
    first.refresh_from_db()
    assert first.status == "superseded" and second.status == "pending"
    assert [s["scene"] for s in second.slides] == ["s2"] and len(second.slides[0]["sha256"]) == 64
    SocialAccount.objects.all().delete()
    with pytest.raises(publish.PublishError):
        publish.propose(run.id, ["s1"], "x")


def test_tool_pauses_and_only_prepares(env, acc, monkeypatch):
    run = make_run(env)
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    spec = next(t for t in orchestrate.tools() if t.name == "publish_telegram")
    assert spec.pauses
    ctx = Ctx(
        run.id, "orchestrator", Workspace(runner.workspace_root(run.id), SCOPES["orchestrator"]), {}
    )
    out = spec.fn(ctx, spec.args(slides=["s1", "s2"], caption="متن"))
    assert not out.text.startswith("ERROR") and fake.calls == []
    assert SocialPost.objects.get(run=run).status == "pending"
    assert spec.fn(ctx, spec.args(slides=["s7"], caption="x")).text.startswith("ERROR:")


def test_orchestrator_prompt_has_publish_rules_in_both_modes():
    for one_builder in (False, True):
        text = prompts.orchestrator_prompt(one_builder)
        assert "publish_telegram" in text and "Ask first" in text


# ---------------------------------------------------------------- approve / reject
def test_approve_sends_once_and_tells_the_orchestrator(owner, env, acc, monkeypatch, chat_calls):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "کپشن **تست**")
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    url = f"/panel/runs/{run.id}/publish/{post.id}/approve/"
    assert owner.post(url).status_code == 200
    post.refresh_from_db()
    assert post.status == "sent" and post.remote_id == "77"
    assert post.remote_url == "https://t.me/mychannel/77"
    sent = fake.calls[0]
    assert sent["method"] == "sendRichMessage" and sent["data"]["chat_id"] == "@mychannel"
    assert set(sent["files"]) == {"s1", "s2"}
    assert "<tg-slideshow>" in json.loads(sent["data"]["rich_message"])["markdown"]
    assert len(chat_calls) == 1 and "منتشر شد" in chat_calls[0][1]
    assert RunMessage.objects.filter(run=run, role="user").count() == 1
    assert owner.post(url).status_code == 409  # a second click sends nothing
    assert len(fake.calls) == 1 and len(chat_calls) == 1


def test_approve_refuses_when_a_slide_changed_after_the_preview(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1"], "x")
    Image.new("RGB", (108, 135), (250, 0, 0)).save(
        runner.workspace_root(run.id) / "renders" / "main" / "s1.png"
    )
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    owner.post(f"/panel/runs/{run.id}/publish/{post.id}/approve/")
    post.refresh_from_db()
    assert post.status == "pending" and "s1" in post.error
    assert fake.calls == [] and chat_calls == []


def test_telegram_failure_keeps_the_post_pending_and_retry_works(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1"], "x")
    url = f"/panel/runs/{run.id}/publish/{post.id}/approve/"

    def boom(*a, **k):
        raise telegram.TelegramError("network", "ConnectError")

    monkeypatch.setattr(telegram, "call", boom)
    owner.post(url)
    post.refresh_from_db()
    assert post.status == "pending" and "ConnectError" in post.error and chat_calls == []
    monkeypatch.setattr(telegram, "call", FakeTg())
    owner.post(url)
    post.refresh_from_db()
    assert post.status == "sent" and post.error == "" and len(chat_calls) == 1


def test_reject_records_feedback_and_tells_the_orchestrator(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "x")
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    url = f"/panel/runs/{run.id}/publish/{post.id}/reject/"
    assert owner.post(url, {"feedback": "اسلاید ۲ حذف شود"}).status_code == 200
    post.refresh_from_db()
    assert post.status == "rejected" and post.feedback == "اسلاید ۲ حذف شود"
    assert "اسلاید ۲ حذف شود" in chat_calls[0][1] and fake.calls == []
    assert owner.post(url).status_code == 409


def test_run_page_and_flow_show_the_preview_card(owner, env, acc):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "کپشن تست")
    html = owner.get(f"/panel/runs/{run.id}/").content.decode()
    assert 'id="publish-card"' in html and "کپشن تست" in html
    assert "renders/main/s1.png" in html and "renders/main/s2.png" in html
    assert f"/publish/{post.id}/approve/" in html
    flow = owner.get(f"/panel/runs/{run.id}/flow/").content.decode()
    assert 'id="publish-slot"' in flow and 'id="publish-card"' in flow
    publish.reject(post.id, run.id, "")
    gone = owner.get(f"/panel/runs/{run.id}/flow/", {"pp": "1"}).content.decode()
    assert 'id="publish-slot"' in gone and 'id="publish-card"' not in gone


def test_social_token_is_scrubbed_from_errors(acc):
    assert guards.safe_error(RuntimeError(f"boom {TOKEN}")) == "RuntimeError: boom ***"
```

## گام ۹ — اسناد

**`CLAUDE.md`**

۱. در بخش «ساختار» یک خط اضافه کن:

```
apps/social/       SocialAccount (توکن رمزنگاری‌شده)، SocialPost، telegram.py (کلاینت REST و پیام Rich)، publish.py (propose/claim/send)
```

۲. بعد از قانون ۴۱:

```
- **۴۲. شبکه اجتماعی:** توکن هر شبکه فقط در `SocialAccount.token` (رمزنگاری‌شده؛ در UI فقط `masked`؛ روی آن فیلتر SQL نزن) و در `guards._secrets` هست. هر درخواست به تلگرام فقط از `telegram.call`؛ URL آن توکن دارد: لاگر `httpx` روی WARNING بماند و پیام خطا فقط از `scrub` و نام کلاس استثنا ساخته شود.
- **۴۳. انتشار = تایید کاربر:** Orchestrator فقط `publish_telegram` را دارد که **فقط** `SocialPost(pending)` می‌سازد و نوبت را تمام می‌کند (`pauses`). ارسال واقعی تنها در view تایید (`panel-publish-approve`) با `publish.claim` + `publish.send` انجام می‌شود و فقط اگر `sha256` اسلایدها با پیش‌نمایش یکی باشد. هیچ مسیر دیگری `sendRichMessage` را صدا نمی‌زند. تصمیم کاربر (تایید یا رد) یک `RunMessage` برای Orchestrator می‌شود.
- **۴۴. پیام Rich:** اسلایدها فقط از `renders/main/<scene>.png` (با `Workspace.resolve`) خوانده و آپلود می‌شوند؛ کپشن بدون HTML، `![` و `tg://`؛ `$` و `#` ابتدای خط در `_escape` می‌گریزند.
```

۳. در «دام‌های شناخته‌شده»:

```
- پیام Rich در کلاینت‌های قدیمی تلگرام ممکن است درست نمایش داده نشود؛ روی کانال واقعی با نسخه‌ی تازه‌ی کلاینت بررسی کن. فرم دقیق فیلدهای رسانه‌ی `sendRichMessage` از مستندات رسمی گرفته شده (STATUS.md، فاز ۳۴).
```

**`STATUS.md`:** یک ردیف به جدول فازها، سربرگ (تاریخ امروز، فاز جاری ۳۴، شمار تست‌ها) و بخش «سشن بعدی» را به‌روز کن. نتیجه‌ی گام ۰ زیر «یافته‌های فاز ۳۴» نوشته شود.

```
| ۳۴ | شبکه اجتماعی (تلگرام) و انتشار اسلاید | ⚠ تمام ولی مورد باز دارد | `apps/social` (`SocialAccount`، `SocialPost`، `telegram.py`، `publish.py`)، صفحه‌ی `/panel/social/`، ابزار `publish_telegram` (فقط پیش‌نمایش می‌سازد و `pauses` است)، کارت پیش‌نمایش/تایید در ستون وسط، ارسال با `sendRichMessage` فقط بعد از تایید، بررسی `sha256` اسلایدها، `PUBLISH_RULES` در پرامپت، توکن در `guards._secrets`، `tests/test_social.py` |
```

موارد «روی ماشین خودت» (بعد از تیک‌خوردن هرکدام را علامت بزن):

- [ ] **روی ماشین خودت (فاز ۳۴):** بات را ادمین کانال کن (اجازه‌ی ارسال پیام). در `/panel/social/` توکن، شناسه‌ی کانال و در صورت نیاز آدرس پروکسی را بگذار؛ «تست اتصال» باید `آماده` و نام بات و کانال را نشان بدهد. با پروکسی اشتباه باید پیام فارسی بیاید.
- [ ] پروژه‌ای با اسلایدهای ساخته‌شده؛ بنویس «اسلایدها را در کانال تلگرام منتشر کن». کارت پیش‌نمایش با اسلایدها (به ترتیب) و کپشن در ستون وسط بیاید و تا تایید نکرده‌ای چیزی در کانال نباشد.
- [ ] بدون درخواست صریح (مثلاً «حالا چه کار کنیم؟») Orchestrator اول بپرسد و ابزار را بی‌اجازه صدا نزند.
- [ ] رد با توضیح («اسلاید ۳ حذف شود»): پیش‌نمایش جدید جای قبلی را بگیرد و فقط همان تغییر را داشته باشد.
- [ ] تایید: در کانال یک پیام Rich با کاروسل اسلایدها به ترتیب و کپشن دیده شود؛ پیام Orchestrator لینک پست را بدهد و دوباره منتشر نکند.
- [ ] بعد از ساخت پیش‌نمایش، یک اسلاید را دوباره رندر کن و تایید بزن: باید رد شود و دلیل روی کارت باشد.
- [ ] وسط ارسال شبکه را قطع کن: کارت `pending` بماند، دلیل را نشان بدهد و تلاش دوباره کار کند.
- [ ] کلاینت‌های موبایل و دسکتاپ تلگرام: نمایش کاروسل و کپشن فارسی (راست‌چین، قیمت‌ها و هشتگ‌ها) درست باشد.

**`docs/README.md`:** ردیف جدول فازها:

```
| ۳۴ | شبکه اجتماعی (تلگرام) و انتشار اسلاید | صفحه‌ی `/panel/social/` (توکن بات، کانال، پروکسی)، ابزار `publish_telegram` که فقط پیش‌نمایش می‌سازد، کارت تایید در روند کار، ارسال با `sendRichMessage` پس از تایید | [phase-34](phases/phase-34-social-telegram.md) |
```

**`docs/architecture-agents.md`:** در انتها، قبل از «۱۴. محدودیت‌ها»:

```
## ۱۱.۱۳ انتشار در تلگرام (فاز ۳۴)
`publish_telegram` ابزار Orchestrator است و `pauses`: فقط یک `SocialPost(pending)` با فهرست مرتب اسلایدها (شناسه‌ی اسلاید + sha256 رندر) و کپشن می‌سازد و نوبت را تمام می‌کند. پنل کارت پیش‌نمایش را زیر روند کار (ستون وسط) نشان می‌دهد؛ «تایید و انتشار» `publish.claim` (اتمی) و `publish.send` را اجرا می‌کند: PNGها دوباره خوانده و با sha256 پیش‌نمایش مقایسه می‌شوند و یک پیام Rich (کاروسل `tg-slideshow` + کپشن) با `sendRichMessage` به کانال می‌رود. شکست ارسال پست را `pending` نگه می‌دارد. نتیجه‌ی تایید یا رد به‌صورت یک پیام به رشته‌ی Orchestrator می‌رسد. توکن بات فقط در `SocialAccount` (رمزنگاری‌شده) است؛ URL درخواست توکن دارد و هرگز لاگ یا ذخیره نمی‌شود.
```

## ترتیب اجرا (از صفر تا صد)

```bash
git status --short                                   # باید خالی باشد
# گام ۰: خواندن مستندات رسمی با WebFetch و نوشتن یافته‌ها در STATUS.md
# گام ۱: ساخت فایل‌های apps/social/*، افزودن "apps.social" به INSTALLED_APPS
uv run python manage.py makemigrations social        # apps/social/migrations/0001_initial.py
uv run python manage.py migrate
# گام ۲ و ۳: telegram.py و publish.py
# گام ۴: PUBLISH_RULES، orchestrator_prompt، ابزار در orchestrate.py
grep -rn "ARTICLE_RULES" tests/ apps/                # هر تستی که عبارت پرامپت را می‌سازد، + PUBLISH_RULES
# گام ۵: guards.py و labels.py
# گام ۶ و ۷: forms.py، views_social.py، urls.py، تغییرهای views.py، قالب‌ها، panel.css
# گام ۸: tests/test_social.py
uv run pytest tests/test_social.py -q
make lint
make test
uv run python manage.py doctor
# گام ۹: CLAUDE.md، STATUS.md، docs/README.md، docs/architecture-agents.md
git add -A
git commit -m "phase-34: social accounts (telegram) + publish_telegram tool with approval preview"
```

## معیار پذیرش

- [ ] `tests/test_social.py` و کل `make test` سبز، `make lint` بدون خطا و همه‌ی چک‌های `doctor` OK.
- [ ] تست‌های `test_panel_shell.py` و `test_utf8_io.py` سبز (بدون ایموجی یا پیکان در قالب‌ها، همه‌ی خواندن/نوشتن متنی با `encoding="utf-8"`).
- [ ] نتیجه‌ی گام ۰ در `STATUS.md` ثبت شده و `build_rich_message`/`send_rich` با مستندات رسمی هم‌خوان است.
- [ ] هیچ فایلی خارج از جدول «فایل‌های مجاز» تغییر نکرده است (`git diff --stat` را بررسی کن).
- [ ] هیچ توکنی در گزارش‌ها، لاگ‌ها، `RunEvent`، پاسخ HTML یا ستون خام دیتابیس به‌صورت متن ساده نیست (تست‌ها پوشش می‌دهند).
- [ ] موارد «روی ماشین خودت» در `STATUS.md` ثبت شده‌اند. تیک‌خوردنشان کار توست.

## دام‌ها

- فرم دقیق رسانه‌ی پیام Rich (نام فیلد `media`، قالب `id` و `attach://`) از روی مستندات رسمی تایید می‌شود. تا قبل از گام ۰ آن را قطعی فرض نکن.
- آدرس درخواست تلگرام توکن دارد. لاگر `httpx` عمداً روی `WARNING` است. در `telegram.call` پیام استثنای `httpx` را هرگز در خطا نگذار، فقط نام کلاس را.
- `sending` فقط یک قفل کوتاه است. اگر پروسه وسط ارسال بمیرد، کلیک بعدی بعد از ۱۰ دقیقه آن را دوباره برمی‌دارد.
- پیام پیش‌نمایش فقط وقتی `Run.status == done` و `busy=False` است قابل تایید است. وقتی Orchestrator مشغول است کلیک رد می‌شود (۴۰۹).
- کارت پیش‌نمایش مثل کارت تایید سناریو فقط هنگام ظاهر یا ناپدید شدن با پولر عوض می‌شود (`pp` در `hx-vals`)، تا متن توضیح رد در حین نوشتن پاک نشود.
- پیش‌نمایش کپشن در پنل با `marked` ساخته می‌شود و با سینتکس Rich تلگرام (مثل `==marked==`) یکی نیست. فقط یک تقریب است.