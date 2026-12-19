# فاز ۳۶ — انتشار چندشبکه‌ای و اینستاگرام

**هدف:** ایجنت (Orchestrator در `team`/`one_builder`، یا ایجنت Chat در `solo`) خودش تصمیم بگیرد اسلایدها به کدام شبکه‌ها بروند و برای هر شبکه کپشن جدا بنویسد. کاربر برای هر شبکه یک کارت پیش‌نمایش جدا می‌بیند و هرکدام را جدا تایید یا رد می‌کند. ارسال‌ها خطی‌اند (یک کلیک = یک شبکه). اینستاگرام به شبکه‌ها اضافه می‌شود.
**پیش‌نیاز:** فاز ۳۴ (و کد بله/روبیکا/ایتا که در `apps/social` هست).
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## ممیزی کد فعلی (چرا همین‌طوری نمی‌شود)

1. `publish.propose` همه‌ی پست‌های `pending` آن اجرا را `superseded` می‌کند، بدون توجه به شبکه. دو شبکه هم‌زمان ممکن نیست.
2. `card_ctx` و `version` فقط جدیدترین پست را می‌بینند. یک کارت و یک وضعیت.
3. فقط ابزار `publish_telegram` هست. فرستنده‌های بله، روبیکا و ایتا در `publish.send` هستند ولی هیچ ایجنتی به آن‌ها نمی‌رسد. ایجنت Chat (`solo`) اصلاً ابزار انتشار ندارد.
4. هر تایید یا رد یک نوبت LLM شروع می‌کند (`_tell_orchestrator`) و تایید نیاز به «اجرای بیکار» دارد. با دو کارت، کارت دوم «اجرا هنوز مشغول است» می‌گیرد.
5. `check_caption` یک سقف برای همه‌ی شبکه‌ها دارد. اینستاگرام سقف و قواعد خودش را دارد.
6. `PUBLISH_RULES` فقط تلگرام را می‌شناسد.
7. اینستاگرام عکس را آپلود نمی‌گیرد و خودش از یک آدرس **عمومی** دانلود می‌کند. پروژه هیچ مسیر عمومی ندارد و `load_slides` فقط PNG می‌خواند.

## تصمیم‌های قطعی

- **یک ابزار، چند شبکه:** `publish_social(slides, posts=[{platform, caption}])`. اسلایدها بین شبکه‌های همان فراخوانی مشترک‌اند و کپشن جدا است. ابزار `list_social_accounts` می‌گوید کدام شبکه آماده است و قوانینش چیست. هر دو ابزار برای Orchestrator و ایجنت Chat یکی‌اند (`tools_social.py`).
- **انتخاب شبکه با ایجنت:** اگر کاربر شبکه‌ای نام برد همان‌ها، وگرنه همه‌ی شبکه‌های آماده‌ای که دک شرایطشان را دارد. کارت هر شبکه تایید نهایی کاربر است.
- **موفقیت جزئی:** شبکه‌ای که شرطش را ندارد (حساب تنظیم نشده، دک ۹:۱۶ برای اینستاگرام، …) رد می‌شود و دلیلش در متن برگشتی می‌آید. بقیه پیش‌نمایش می‌گیرند. فقط اگر **همه** رد شوند `ERROR:` برمی‌گردد و ایجنت نوبتش را ادامه می‌دهد.
- **superseded فقط هم‌شبکه:** پیش‌نمایش جدید تلگرام فقط پیش‌نمایش pending تلگرام را عوض می‌کند.
- **ارسال خطی:** هر کلیک تایید فقط همان پست را `claim` و `send` می‌کند. دکمه‌های بقیه‌ی کارت‌ها تا پایان آن درخواست غیرفعال می‌شوند.
- **خبر به ایجنت:** وقتی هیچ پستی منتظر نیست **یک** پیام (`publish.take_report`) با نتیجه‌ی همه‌ی شبکه‌ها می‌رود. اگر کاربر وسط کار پیام چت بدهد، تصمیم‌های خبرداده‌نشده بی‌صدا (بدون تماس مدل) به رشته‌ی ایجنت اضافه می‌شوند (`threads.note`)، تا ایجنت هیچ‌وقت بی‌خبر از انتشارها جواب ندهد.
- **اینستاگرام:** REST با httpx. توکن فقط در هدر `Authorization: Bearer` است، نه URL. عکس‌ها از یک مسیر عمومی امضاشده (`/public/slide/<token>.jpg`) با اعتبار ۱ ساعت و وابسته به sha256 رندر داده می‌شوند و PNG در لحظه به JPEG تبدیل می‌شود. `PUBLIC_BASE_URL` در `.env` الزامی است و خالی بودنش یعنی اینستاگرام پیش‌نمایش نمی‌گیرد.
- **شناسه‌ی کانتینر اینستاگرام:** پیش از `media_publish` در `SocialPost.remote_id` ذخیره می‌شود. اگر جواب `media_publish` گم شود (قطع شبکه یا فیلترشکن)، تلاش دوباره از همان کانتینر ادامه می‌دهد و پست دوم نمی‌سازد.
- **توکن:** تمدید خودکار توکن نداریم. خطای `auth` یعنی توکن تازه در پنل بگذار.
- **در این فاز نیست (عمدی):** «تایید همه» با یک کلیک، زمان‌بندی، استوری/ریلز، تغییر فرستنده‌های موجود تلگرام/بله/روبیکا/ایتا.

## قوانین این فاز (ضد اضافه‌کاری، قانون ۵۳)

فقط فایل‌ها و ویرایش‌های همین سند. هیچ فایل، مدل، فیلد، endpoint، تنظیم، وابستگی (`httpx` و `Pillow` موجودند) یا تست دیگری نساز. هیچ refactor بی‌ربط و هیچ فرمت‌دهی کد دست‌نخورده نکن. ایده‌ی جدید فقط در `STATUS.md`. هر تست جدیدی که در بخش «تست‌ها» نیست ممنوع است. چیزی را موکول نکن؛ اگر این سند با مستندات رسمی در یک **واقعیت API** فرق داشت، همان‌جا اصلاحش کن و در STATUS بنویس (گام ۰).

## گام ۰ — تحقیق در مستندات رسمی اینستاگرام (قبل از کدنویسی)

مستندات: `developers.facebook.com/documentation/instagram-platform` (Overview، Content Publishing، `ig-user/media`، `ig-container`، `content_publishing_limit`، Changelog). هر مورد را تایید کن. اگر مقدار فرق داشت **فقط** ثابت یا پارامتر همان ماژول را عوض کن، نه معماری را. نتیجه (فقط موارد فرق‌کرده) را در بخش «یافته‌های فاز ۳۶» در `STATUS.md` بنویس.

| # | چه چیزی | اثر |
| --- | --- | --- |
| ۱ | نام پارامترهای ساخت کانتینر تک‌عکس (`image_url`, `caption`)، آیتم کروسل (`is_carousel_item`)، کروسل (`media_type=CAROUSEL`, `children`)، `creation_id`؛ حداقل و حداکثر آیتم کروسل | `_make_container`، `publish` |
| ۲ | مقادیر `status_code` (`FINISHED`, `PUBLISHED`, `ERROR`, `EXPIRED`, `IN_PROGRESS`) و اینکه `fields=status_code,status` پیام خطا می‌دهد | `wait_ready` |
| ۳ | الزام‌های عکس: فقط JPEG؟ حداکثر حجم، بازه‌ی نسبت ابعاد فید، حداقل و حداکثر عرض | `MIN_RATIO`, `MAX_RATIO`, `MAX_WIDTH`, `MAX_JPEG_BYTES`، `jpeg_from_png` |
| ۴ | سقف کپشن (۲۲۰۰؟)، سقف هشتگ (۳۰؟) | `MAX_CAPTION`, `MAX_HASHTAGS` |
| ۵ | سقف انتشار API در ۲۴ ساعت (راهنمای محتوا ۱۰۰ و صفحه‌ی مرجع قدیمی ۵۰ می‌گفت) و شکل پاسخ `content_publishing_limit` (`data[0].quota_usage`, `config.quota_total`) | `test_connection` |
| ۶ | قالب خطای Graph (`error.code`, `error_subcode`, `error_user_msg`) و کدهای توکن منقضی (۱۹۰)، مجوز (۱۰ و ۲۰۰ تا ۲۹۹)، محدودیت نرخ (۴، ۱۷، ۳۲، ۶۱۳، ۸۰۰۰۲)، و خطاهای رایج Content Publishing | `classify` |
| ۷ | برای اپی که **امروز** برای یک مالک تنها ساخته می‌شود: کدام نوع توکن/میزبان (Unified Login روی `graph.facebook.com` با `instagram_basic` و `instagram_content_publish`؛ Instagram Login روی `graph.instagram.com`)، اینکه در Development mode با حساب خودِ مالک (Instagram Tester) بدون App Review کار می‌کند، و اینکه هدر `Authorization: Bearer` روی هر دو میزبان جواب می‌دهد. جدیدترین نسخه‌ی Graph (در تحقیق قبلی `v27.0` دیده شد) | `VERSION`، متن راهنمای `_social_instagram.html` |
| ۸ | کار کردن `GET /{media-id}?fields=permalink` و `GET /{ig-id}/media?fields=id,permalink&limit=1` | `publish`, `_latest` |
| ۹ | آیا آپلود مستقیم عکس (بدون URL عمومی) وجود دارد؟ فقط گزارش بده؛ معماری این فاز عوض نمی‌شود | — |
| ۱۰ | سقف کپشن در مستندات داخل مخزن: `docs/iranian_messengers_official_api_docs/{bale,rubika,eitaa}`. فقط اگر سند صریحاً سقف داده، `CAPTION_MAX` همان شبکه را عوض کن | `CAPTION_MAX` |

آنچه از مستندات رسمی قبلاً تایید شده است: جریان دو مرحله‌ای کانتینر ← `media_publish`؛ کروسل تا ۱۰ آیتم؛ هدر `Authorization: Bearer`؛ میزبان‌های `graph.facebook.com` و `graph.instagram.com`؛ اپ‌های تازه نمی‌توانند Instagram Login را راه بیندازند (Unified Login جایگزین است)؛ توکن Instagram Login ۶۰ روزه است؛ endpoint `content_publishing_limit`؛ فیلد `config_issue` در پاسخ publish. اگر Claude Code به وب دسترسی ندارد، مقدارهای این سند را نگه دارد و در STATUS «تایید نشده» بنویسد.

## وظایف

### ۱. مدل و migration

**`apps/social/models.py`**
- `SocialAccount.Platform` یک عضو تازه: `INSTAGRAM = "instagram", "اینستاگرام"`.
- `SocialPost` یک فیلد تازه: `reported_at = models.DateTimeField(null=True, blank=True)` (زمانی که نتیجه‌ی این پست به ایجنت گفته شد).
- `uv run python manage.py makemigrations social -n instagram_and_report` را اجرا و commit کن. اگر `choices` فیلدهای دیگر (بله/روبیکا/ایتا) هم در migration آمد، طبیعی است.

### ۲. `apps/social/instagram.py` (فایل تازه)

```python
"""Instagram Content Publishing API (Graph API) over REST (httpx): one photo or a carousel of up to 10.

Instagram does not take uploaded pictures: it downloads each one from a PUBLIC URL (apps/social/media.py).
The token travels in the Authorization header, never in the URL, and no error text carries it (rule 42).
Constants marked VERIFY were checked against the official docs in step 0 of phase 36.
"""

import io
import logging
import re
import time

import httpx
from PIL import Image

from apps.llm import router

logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_BASE = (
    "https://graph.facebook.com"  # an Instagram Login token uses https://graph.instagram.com
)
VERSION = "v27.0"  # VERIFY
MAX_CAPTION = 2200  # VERIFY
MAX_HASHTAGS = 30  # VERIFY
MIN_RATIO, MAX_RATIO = 0.8, 1.91  # width / height of a feed picture, 4:5 .. 1.91:1. VERIFY
MAX_WIDTH = 1440  # VERIFY
MAX_JPEG_BYTES = 8 * 1024 * 1024  # VERIFY
POLL_EVERY_S, POLL_MAX_S = 2, 90
RULES = (
    "a carousel of up to 10 slides (one slide = a single photo); every slide must be between 4:5 and "
    f"1.91:1 wide (a 9:16 deck cannot go to the feed); plain-text caption, at most {MAX_CAPTION} "
    f"characters and {MAX_HASHTAGS} hashtags; the server must be reachable from the internet"
)
sleep = time.sleep  # tests replace this


class InstagramError(Exception):
    """kind: auth permission rate_limit server network timeout media bad_request."""

    def __init__(self, kind: str, message: str = ""):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message = kind, message


def classify(status: int, code) -> str:  # VERIFY the codes
    if code == 190 or status == 401:
        return "auth"
    if code in (4, 17, 32, 613, 80002) or status == 429:
        return "rate_limit"
    if code == 10 or (isinstance(code, int) and 200 <= code <= 299) or status == 403:
        return "permission"
    if status >= 500 or code in (1, 2):
        return "server"
    return "bad_request"


def call(
    account, method: str, path: str, params: dict | None = None, timeout: float = 60.0
) -> dict:
    """{base}/{VERSION}/{path}; returns the JSON body. The token goes in a header, errors are scrubbed."""
    base = (account.base_url or DEFAULT_BASE).strip().rstrip("/")
    url = f"{base}/{VERSION}/{path}"
    headers = {"Authorization": f"Bearer {account.token}"}
    try:
        if method == "GET":
            r = httpx.get(url, params=params, headers=headers, timeout=timeout)
        else:
            r = httpx.post(url, data=params, headers=headers, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise InstagramError("timeout", type(exc).__name__) from exc
    except httpx.HTTPError as exc:  # only the class name: the message may hold the URL
        raise InstagramError("network", type(exc).__name__) from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    if not isinstance(body, dict):
        body = {}
    if r.status_code < 400 and "error" not in body:
        return body
    err = body.get("error") if isinstance(body.get("error"), dict) else {}
    text = str(err.get("error_user_msg") or err.get("message") or (r.text or "")[:200])
    raise InstagramError(
        classify(r.status_code, err.get("code")), router.scrub(text, account.token)[:300]
    )


# ------------------------------------------------------------------ checks and pictures
def plain(caption: str) -> str:
    """Instagram shows no markdown: the preview must show exactly what is sent."""
    return caption.replace("**", "")


def caption_problem(caption: str) -> str:
    n = len(re.findall(r"#\w+", caption))
    return f"کپشن {n} هشتگ دارد؛ سقف اینستاگرام {MAX_HASHTAGS}" if n > MAX_HASHTAGS else ""


def slides_problem(slides) -> str:
    for s in slides:
        w, h = Image.open(io.BytesIO(s.data)).size
        if not MIN_RATIO <= w / h <= MAX_RATIO:
            return (
                f"اسلاید {s.scene} با ابعاد {w}x{h} در فید اینستاگرام جا نمی‌شود "
                "(نسبت مجاز ۴:۵ تا ۱٫۹۱:۱)؛ دک ۹:۱۶ را نمی‌توان به فید فرستاد"
            )
    return ""


def jpeg_from_png(raw: bytes) -> bytes:
    """What Instagram downloads: the slide as an RGB JPEG within the size limits."""
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.width > MAX_WIDTH:
        im = im.resize(
            (MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)), Image.Resampling.LANCZOS
        )
    buf = io.BytesIO()
    for quality in (92, 85, 75, 60):
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() <= MAX_JPEG_BYTES:
            break
    return buf.getvalue()


# ------------------------------------------------------------------ publishing
def _id(res: dict) -> str:
    out = str(res.get("id") or "")
    if not out:
        raise InstagramError("bad_request", "پاسخ اینستاگرام شناسه نداشت")
    return out


def wait_ready(account, container: str) -> str:
    """Poll until the container can be published. Returns FINISHED or PUBLISHED."""
    waited = 0
    while True:
        body = call(account, "GET", container, {"fields": "status_code,status"})
        status = str(body.get("status_code") or "")
        if status in ("FINISHED", "PUBLISHED"):
            return status
        if status in ("ERROR", "EXPIRED"):
            raise InstagramError("media", str(body.get("status") or status))
        if waited >= POLL_MAX_S:
            raise InstagramError(
                "timeout", f"container still {status or 'unknown'} after {POLL_MAX_S}s"
            )
        sleep(POLL_EVERY_S)
        waited += POLL_EVERY_S


def _make_container(account, urls: list[str], caption: str) -> str:
    ig = account.channel_id
    if len(urls) == 1:
        return _id(call(account, "POST", f"{ig}/media", {"image_url": urls[0], "caption": caption}))
    children = []
    for url in urls:
        child = _id(
            call(account, "POST", f"{ig}/media", {"image_url": url, "is_carousel_item": "true"})
        )
        wait_ready(account, child)
        children.append(child)
    params = {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption}
    return _id(call(account, "POST", f"{ig}/media", params))


def _latest(account) -> dict:
    """The container was already PUBLISHED (an earlier answer got lost): find the newest post."""
    params = {"fields": "id,permalink", "limit": "1"}
    rows = call(account, "GET", f"{account.channel_id}/media", params).get("data") or [{}]
    return {"id": str(rows[0].get("id") or ""), "permalink": str(rows[0].get("permalink") or "")}


def publish(
    account, urls: list[str], caption: str, *, container: str = "", on_container=None
) -> dict:
    """Create (or reuse) the container, wait for it, publish it -> {"id": media id, "permalink": url or ''}.

    `container` is what an earlier attempt left behind: a lost answer to media_publish must not become a
    second post. `on_container(id)` is called as soon as the final container exists, before publishing.
    """
    status = ""
    if container:
        try:
            status = wait_ready(account, container)
        except InstagramError as exc:
            if exc.kind != "media":
                raise
            container = ""  # expired or broken: start again
    if not container:
        container = _make_container(account, urls, caption)
        if on_container:
            on_container(container)
        status = wait_ready(account, container)
    if status == "PUBLISHED":
        found = _latest(account)
        return {"id": found["id"] or container, "permalink": found["permalink"]}
    res = call(
        account,
        "POST",
        f"{account.channel_id}/media_publish",
        {"creation_id": container},
        timeout=120.0,
    )
    media_id = _id(res)
    permalink = ""
    try:
        permalink = str(
            call(account, "GET", media_id, {"fields": "permalink"}).get("permalink") or ""
        )
    except InstagramError:
        pass  # the post is live; a missing link must not turn it into a failure
    return {"id": media_id, "permalink": permalink}


def test_connection(account) -> dict:
    """Valid token, reachable account, publish permission, and how much of the 24-hour quota is used."""
    try:
        me = call(account, "GET", account.channel_id, {"fields": "username"})
        limit = call(
            account,
            "GET",
            f"{account.channel_id}/content_publishing_limit",
            {"fields": "quota_usage,config"},
        )
    except InstagramError as exc:
        return {"ok": False, "kind": exc.kind, "error": exc.message}
    row = (limit.get("data") or [{}])[0]
    used, total = row.get("quota_usage"), (row.get("config") or {}).get("quota_total")
    quota = f"سهمیه‌ی ۲۴ ساعت: {used} از {total}" if used is not None and total is not None else ""
    return {"ok": True, "bot": me.get("username", ""), "channel": quota, "type": "instagram"}
```

### ۳. مسیر عمومی اسلاید (قانون ۵۴)

**`apps/social/media.py`** (فایل تازه)

```python
"""Short-lived public URLs of rendered slides, for networks that download the picture themselves (Instagram)."""

from django.conf import settings
from django.core import signing

SALT = "social-slide"
TTL_S = 3600


def public_url(run_id, scene: str, sha256: str) -> str:
    token = signing.dumps(
        {"r": str(run_id), "s": scene, "h": sha256[:16]}, salt=SALT, compress=True
    )
    return f"{settings.PUBLIC_BASE_URL}/public/slide/{token}.jpg"
```

**`apps/social/views.py`** (فایل تازه): تنها مسیر بدون ورود پروژه.

```python
"""The only public route of the project: a slide picture for a network that downloads it (Instagram)."""

import hashlib

from django.core import signing
from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET

from apps.social import instagram, media, publish
from apps.workflows import runner
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError


@require_GET
def slide_jpeg(request, token):
    try:
        d = signing.loads(token, salt=media.SALT, max_age=media.TTL_S)
        scene = d["s"]
    except (signing.BadSignature, KeyError, TypeError):
        raise Http404 from None
    if not publish.SCENE_RE.fullmatch(scene):
        raise Http404
    ws = Workspace(runner.workspace_root(d["r"]), SCOPES["orchestrator"])
    try:
        real, _ = ws.resolve(f"renders/{publish.DECK}/{scene}.png")
    except WorkspaceError:
        raise Http404 from None
    if not real.is_file():
        raise Http404
    raw = real.read_bytes()
    if hashlib.sha256(raw).hexdigest()[:16] != d["h"]:  # the slide changed after the preview
        raise Http404
    resp = HttpResponse(instagram.jpeg_from_png(raw), content_type="image/jpeg")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
```

**`config/urls.py`**: `from apps.social.views import slide_jpeg` و در `urlpatterns`:
`path("public/slide/<str:token>.jpg", slide_jpeg, name="public-slide"),`

**`config/settings.py`** (بخش «پروژه»):
```python
PUBLIC_BASE_URL = (
    env("PUBLIC_BASE_URL", default="").strip().rstrip("/")
)  # for networks that download pictures (Instagram)
```

**`.env.example`**: دو خط تازه:
```
# آدرس عمومی سرور برای شبکه‌هایی که عکس را خودشان دانلود می‌کنند (اینستاگرام). میزبانش را به DJANGO_ALLOWED_HOSTS هم اضافه کن.
PUBLIC_BASE_URL=
```

### ۴. `apps/social/publish.py` (جایگزینی کامل فایل)

```python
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
    P.BALE: 3500,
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
```

(توابع `approved_message` و `rejected_message` حذف می‌شوند؛ جایگزینشان `take_report` است.)

### ۵. `apps/workflows/threads.py`: تابع تازه

```python
def note(run_id, key: str, text: str) -> None:
    """Add a system note to an agent's conversation WITHOUT calling the model.

    run_agent merges a trailing user message into the next task, so the agent reads it with the next message.
    """
    messages = load(run_id, key)
    if (
        messages
        and messages[-1].get("role") == "user"
        and isinstance(messages[-1].get("content"), str)
    ):
        messages[-1] = {**messages[-1], "content": messages[-1]["content"] + "\n\n" + text}
    else:
        messages.append({"role": "user", "content": text})
    save(run_id, key, messages)
```

### ۶. ابزارهای ایجنت

**`apps/workflows/tools_social.py`** (فایل تازه؛ مشترک بین Orchestrator و ایجنت Chat):

```python
"""Social publishing tools of the Orchestrator and of the solo Chat agent (one definition, two users)."""

from typing import Literal

from pydantic import BaseModel, Field

from apps.social import publish
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.orchestrator_chat import NoArgs, SceneId


class PostTarget(BaseModel):
    platform: Literal[*publish.PLATFORMS]
    caption: str = Field(
        max_length=publish.MAX_CAPTION,
        description="Caption for THIS network only, in the deck's language: a hook first line, short paragraphs, a few "
        "hashtags at the end. Plain text; only Telegram may use **bold**. No HTML, tables, images or tg:// links. "
        "Respect the network's maximum length (see list_social_accounts).",
    )


class PublishSocialArgs(BaseModel):
    slides: list[SceneId] = Field(
        min_length=1,
        max_length=publish.MAX_SLIDES,
        description="Built slides to publish, in publishing order; the same slides go to every network of this call",
    )
    posts: list[PostTarget] = Field(
        min_length=1,
        max_length=len(publish.PLATFORMS),
        description="One entry per network you chose, each with its own caption",
    )


def list_social_accounts(ctx: Ctx, a: NoArgs) -> ToolOutput:
    return ToolOutput("\n".join(publish.describe_accounts()))


def publish_social(ctx: Ctx, a: PublishSocialArgs) -> ToolOutput:
    """Prepare the posts and stop: only the user's click on a network's own card sends that post."""
    platforms = [p.platform for p in a.posts]
    if len(set(platforms)) != len(platforms):
        return ToolOutput("ERROR: a network is listed twice")
    posts, errors = publish.propose_many(
        ctx.run_id, a.slides, [(p.platform, p.caption) for p in a.posts]
    )
    if not posts:
        return ToolOutput(
            "ERROR: " + "؛ ".join(f"{publish.platform_name(k)}: {v}" for k, v in errors.items())
        )
    names = "، ".join(p.get_platform_display() for p in posts)
    text = (
        f"پیش‌نمایش برای {names} آماده است ({len(posts[0].slides)} اسلاید). هر شبکه کارت جدا دارد: "
        "هرکدام را در کارت پایین تایید یا رد کن؛ تایید هر کارت فقط همان شبکه را منتشر می‌کند و "
        "تا تایید نکنی چیزی منتشر نمی‌شود."
    )
    if errors:
        text += "\nآماده نشد: " + "؛ ".join(
            f"{publish.platform_name(k)}: {v}" for k, v in errors.items()
        )
    return ToolOutput(text)


TOOLS = [
    ToolSpec(
        "list_social_accounts",
        "Which social networks are set up for publishing, with the rules of each (caption length, slide limits, "
        "format). Call it before publish_social.",
        NoArgs,
        list_social_accounts,
    ),
    ToolSpec(
        "publish_social",
        "Prepare posts for the user's social networks: the slides (built, in this order) plus ONE caption per "
        "network. It publishes NOTHING: it shows the user one preview card per network and ends your turn; each "
        "post is sent only when the user presses approve on ITS card. Call it only after the user asked to publish "
        "or said yes when you asked.",
        PublishSocialArgs,
        publish_social,
        pauses=True,
    ),
]
```

**`apps/workflows/orchestrate.py`**
- حذف `from apps.social import publish as social_publish`، کلاس `PublishTelegramArgs` و تابع `publish_telegram`.
- اضافه‌کردن `tools_social` به import بلوک `from apps.workflows import (...)`.
- در `tools()` بلوک `ToolSpec("publish_telegram", ...)` با `*tools_social.TOOLS,` عوض شود (جای قبلی، بعد از `read_article`).

**`apps/workflows/solo.py`**
- `tools_social` به import `from apps.workflows import ...` اضافه شود.
- در `solo_tools()` آخر لیست: `*tools_social.TOOLS`.

**`apps/workflows/prompts.py`**
- ثابت `PUBLISH_RULES` (همین نام) با متن زیر جایگزین شود:

```python
PUBLISH_RULES = """

PUBLISHING TO SOCIAL NETWORKS
- publish_social prepares posts for the user's social networks: the slides you choose, in your order, plus ONE caption per network. It does NOT publish. It shows the user one preview card per network and ends your turn; a post goes out only when the user presses approve on ITS card, one network at a time. Never say that something was published until a message from the user tells you so.
- YOU decide which networks. Call list_social_accounts first: it shows which networks are set up and the rules of each. If the user named networks, use exactly those. If they only asked to publish, use every network that is set up and whose rules this deck satisfies, and say in your reply which ones you left out and why (for example a 9:16 deck cannot go to the Instagram feed). Each card is the user's final confirmation, so choose boldly: they reject what they do not want.
- Ask first. If the user did not clearly ask you to publish, ask ONE short question (publish now? where? which slides?) and end your turn; call the tool only after they say yes. If they clearly asked ("publish it", "send slides 1 to 4 to the channel"), call it straight away.
- Choose the slides yourself: only built slides with status ok that tell the story in reading order (at most 10). Look at them before you publish (list_slides, then view_slide or look_slide if unsure). Leave out slides that need attention. If the tool says a slide has no render, build it first. The same slides go to every network of one call.
- Captions: one per network, written for that network, in the language of the deck. Telegram may use **bold**; every other network gets plain text with no markdown. Each network has its own maximum length. First line is the hook, then short paragraphs, then a few hashtags (Instagram: at most 30). No HTML, no tables, no images, no links that start with tg://. Use only facts that are in the slides or in the user's inputs.
- When the user has decided on every card you get ONE message that lists, per network, what was published (with its link) or rejected (with their feedback). For a rejected network with feedback, change only what they asked and call publish_social again with ONLY that network: it replaces just that network's preview. Never publish again what was already published unless they ask.
- If the tool says an account is not set up, tell the user to fill in the token and the channel in the panel (page 'شبکه اجتماعی') and stop. Do not retry."""
```
- در `solo_prompt()` انتهای رشته‌ی برگشتی `+ PUBLISH_RULES` اضافه شود.

**`apps/panel/labels.py`**
- در `TOOL_FA`: کلید `"publish_telegram"` حذف و این دو اضافه شود:
  `"publish_social": "آماده‌سازی پست شبکه‌های اجتماعی",` و `"list_social_accounts": "فهرست شبکه‌های اجتماعی",`
- در `SOCIAL_ERRORS` دو کلید تازه و اصلاح یک متن:
```python
    "auth": "توکن نامعتبر یا منقضی است، یا آدرس پایه/پروکسی اشتباه است",
    "permission": "توکن مجوز لازم را ندارد (اینستاگرام: instagram_basic و instagram_content_publish)",
    "media": "اینستاگرام عکس را نپذیرفت یا پردازش نکرد؛ دسترسی عمومی آدرس سرور و اندازه‌ی عکس را بررسی کن",
```

### ۷. پنل

**`apps/panel/forms_social.py`**: کلاس تازه (بعد از `EitaaAccountForm`):

```python
class InstagramAccountForm(BaseMessengerForm):
    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip()
        if not re.fullmatch(r"\d{8,25}", value):
            raise forms.ValidationError(
                "شناسه‌ی حساب اینستاگرام یک عدد بلند است (Instagram account ID)، نه نام کاربری"
            )
        return value

    def clean_base_url(self):
        url = super().clean_base_url()
        if url and not url.startswith("https://"):
            raise forms.ValidationError("آدرس باید با https:// شروع شود (توکن در هدر می‌رود)")
        return url
```

**`apps/panel/views_social.py`**
- import: `from apps.panel.forms_social import (..., InstagramAccountForm, ...)` و `from apps.social import bale, eitaa, instagram, publish, rubika, telegram`.
- در `PLATFORMS` یک ورودی:
```python
    SocialAccount.Platform.INSTAGRAM: {
        "form_class": InstagramAccountForm,
        "module": instagram,
        "template": "panel/_social_instagram.html",
        "name": "اینستاگرام",
    },
```
- دو view مثل بقیه (`instagram_save` ← `_messenger_save(request, SocialAccount.Platform.INSTAGRAM)` و `instagram_test` ← `_messenger_test(...)`) با `@staff` و `@require_POST`.
- `_tell_orchestrator` می‌ماند. دو view بخش «کارت‌های پیش‌نمایش» با این کد جایگزین شوند:

```python
def _report_if_done(run) -> None:
    """When no post waits any more, tell the agent ONCE what the user decided on every network."""
    if text := publish.take_report(run.pk):
        _tell_orchestrator(run, text)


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
    _report_if_done(run)
    return toast(
        _flow_response(request, run, force=True),
        f"پست در {post.get_platform_display()} منتشر شد",
        "success",
    )


@staff
@require_POST
def publish_reject(request, pk, post_id):
    run, busy = _open_run(pk)
    if busy:
        return _refuse("اجرا هنوز مشغول است")
    feedback = request.POST.get("feedback", "").strip()[:500]
    if publish.reject(post_id, run.pk, feedback) is None:
        return _refuse("این پست منتظر تایید نیست")
    _report_if_done(run)
    return toast(_flow_response(request, run, force=True), "پیش‌نمایش رد شد", "info")
```

**`apps/panel/urls.py`**: بعد از مسیرهای eitaa:
```python
(path("social/instagram/save/", views_social.instagram_save, name="panel-social-instagram-save"),)
(path("social/instagram/test/", views_social.instagram_test, name="panel-social-instagram-test"),)
```

**`apps/panel/views.py`** (دو ویرایش)
1. در `_flow_response`، خط مربوط به `with_publish` این شود:
```python
    ctx["with_publish"] = force or (q.get("pp") or "") != ctx.get("publish_sig", "")
```
2. در `run_chat`، درست قبل از `msg = RunMessage.objects.create(run=run, role="user", content=text, attachments=attachments)`:
```python
    if note := social_publish.take_report(run.pk, wait_for_all=False):
        threads.note(run.pk, solo.SOLO_THREAD if run.is_solo else orchestrate.THREAD, note)
```

**قالب‌ها**
- `social.html`: بعد از include ایتا: `{% include "panel/_social_instagram.html" with account=instagram_account form=instagram_form %}`
- `run_detail.html`: در `hx-vals` پولر، `pp: document.getElementById("publish-card") ? "1" : ""` با `pp: flowParam("publish-card", "data-sig")` عوض شود؛ و `{% if publish %}` در `#publish-slot` به `{% if publish_posts %}`.
- `_flow_oob.html`: در خط `with_publish`، `{% if publish %}` ← `{% if publish_posts %}`.
- `_publish_card.html` (جایگزینی کامل):

```html
{% load panel_extras %}
<div id="publish-card" class="surface space-y-4 p-4" data-publish-card data-sig="{{ publish_sig }}">
  <div class="flex flex-wrap items-center justify-between gap-2 border-b border-base-300 pb-3">
    <div class="flex items-center gap-2">
      {% icon "send" "size-4 text-[var(--color-accent)]" %}
      <h3 class="font-semibold">پیش‌نمایش انتشار</h3>
    </div>
    <span class="text-xs text-2"><span class="num">{{ publish_posts|length }}</span> شبکه؛ هر شبکه جدا تایید می‌شود و ارسال‌ها پشت‌سرهم‌اند</span>
  </div>
  {% for it in publish_posts %}
  <section class="space-y-3{% if not forloop.first %} border-t border-base-300 pt-4{% endif %}">
    <div class="flex flex-wrap items-center gap-3 text-sm">
      <span class="font-medium">{{ it.post.get_platform_display }}</span>
      <span class="ltr mono text-xs text-3">{{ it.channel }}</span>
      <span class="text-xs text-3"><span class="num">{{ it.slides|length }}</span> اسلاید</span>
    </div>
    {% if it.show_slides %}
    <div class="pub-row">
      {% for s in it.slides %}
      <button type="button" class="pub-slide" data-preview="file:renders/main/{{ s.scene }}.png" title="{{ s.scene }}">
        <img src="/panel/media/{{ run.pk }}/renders/main/{{ s.scene }}.png?v={{ s.v }}" alt="{{ s.scene }}" loading="lazy">
        <span class="pub-num num">{{ forloop.counter }}</span>
      </button>
      {% endfor %}
    </div>
    {% endif %}
    <div class="pub-caption markdown-body" dir="auto" data-md>{{ it.post.caption }}</div>
    {% if it.post.error %}<div class="alert alert-error text-xs">{{ it.post.error }}</div>{% endif %}
    <form class="space-y-3">
      <div>
        <label for="pub-feedback-{{ it.post.pk }}" class="mb-1 block text-xs text-2">اگر رد می‌کنی، چه چیزی عوض شود؟ (اختیاری)</label>
        <textarea id="pub-feedback-{{ it.post.pk }}" name="feedback" rows="2" class="textarea textarea-bordered w-full text-sm" placeholder="مثلاً: اسلاید ۳ حذف شود یا کپشن کوتاه‌تر باشد"></textarea>
      </div>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" hx-post="{% url 'panel-publish-approve' run.pk it.post.pk %}" hx-swap="none" hx-disabled-elt="#publish-card button">{% icon "send" %}تایید و انتشار در {{ it.post.get_platform_display }}</button>
        <button type="button" class="btn btn-outline" hx-post="{% url 'panel-publish-reject' run.pk it.post.pk %}" hx-swap="none" hx-disabled-elt="#publish-card button">{% icon "x" %}رد</button>
      </div>
    </form>
  </section>
  {% endfor %}
</div>
```

- `_social_instagram.html` (فایل تازه؛ ساختار `_social_telegram.html`، با `id="social-instagram"`، آیکون `camera`، عنوان «اینستاگرام»، و URLها `panel-social-instagram-save` و `panel-social-instagram-test`). فیلدها و متن راهنما:
  - `token` (password): برچسب «توکن دسترسی»، راهنما: «از داشبورد Meta (Use cases ← Instagram ← API setup) برای حساب حرفه‌ای خودت بساز؛ مجوزها: `instagram_basic` و `instagram_content_publish`.»
  - `channel_id`: برچسب «شناسه‌ی حساب اینستاگرام (عدد)»، placeholder `17841400000000000`، راهنما: «عدد حساب حرفه‌ای، نه نام کاربری (از `GET /me/assigned_instagram_accounts` یا `GET /me` با همان توکن).»
  - `base_url`: برچسب «آدرس پایه API (اختیاری)»، placeholder `https://graph.facebook.com`، راهنما: «خالی = `https://graph.facebook.com`. برای توکن Instagram Login: `https://graph.instagram.com`. اگر پروکسی داری ریشه‌ی آن را بنویس.»
  - زیر فرم: «اینستاگرام عکس‌ها را از سرور تو دانلود می‌کند: `PUBLIC_BASE_URL` را در `.env` بگذار، سرور را از اینترنت قابل دسترس کن و میزبانش را به `DJANGO_ALLOWED_HOSTS` هم اضافه کن. خطای `auth` یعنی توکن تازه لازم است (تمدید خودکار نداریم).»
  - بخش «تست اتصال» عیناً مثل تلگرام (نام کاربری با `@` و خط `result.channel` که سهمیه‌ی ۲۴ ساعته را نشان می‌دهد).
  - متن راهنما اگر در گام ۰ با واقعیت مستندات (بند ۷) فرق داشت، فقط واژه‌ها اصلاح شود.

### ۸. اسناد

- **`CLAUDE.md`**
  - خط `apps/social/` در «ساختار»: `apps/social/   SocialAccount (توکن رمزنگاری‌شده)، SocialPost، telegram.py/bale.py/rubika.py/eitaa.py/instagram.py (کلاینت هر شبکه)، media.py + views.py (مسیر عمومی اسلاید)، publish.py (propose/claim/send/take_report)`.
  - قاعده‌ی ۴۳ با این متن جایگزین شود:
    «**۴۳. انتشار = تایید کاربر:** ایجنت (Orchestrator یا تک‌نفره) فقط `publish_social` را دارد که برای هر شبکه‌ی انتخاب‌شده‌ی خودش یک `SocialPost(pending)` با کپشن همان شبکه می‌سازد و نوبت را تمام می‌کند (`pauses`)؛ `list_social_accounts` شبکه‌های آماده و قوانین‌شان را می‌گوید. ارسال واقعی تنها در view تایید (`panel-publish-approve`) با `publish.claim` + `publish.send` است، برای یک پست در هر کلیک (پس چند شبکه خطی می‌روند) و فقط اگر `sha256` اسلایدها با پیش‌نمایش یکی باشد. هیچ مسیر دیگری `send` را صدا نمی‌زند.»
  - در انتهای قاعده‌ی ۴۲ اضافه شود: «توکن اینستاگرام فقط در هدر `Authorization` می‌رود، هرگز در URL.»
  - دو قاعده‌ی تازه بعد از ۵۳:
    «**۵۴. مسیر عمومی اسلاید:** تنها مسیر بدون ورود پروژه `/public/slide/<token>.jpg` است: توکن امضاشده (`django.core.signing`، salt `social-slide`، ۱ ساعت) وابسته به sha256 رندر؛ فقط `renders/main/<scene>.png` را به‌صورت JPEG می‌دهد. مسیر عمومی دیگری اضافه نکن. `PUBLIC_BASE_URL` خالی یعنی اینستاگرام پیش‌نمایش نمی‌گیرد.»
    «**۵۵. چندشبکه:** `propose` فقط پست‌های pending **همان شبکه** را superseded می‌کند. هر کارت جدا تایید می‌شود و هر کلیک فقط یک پست می‌فرستد. ایجنت فقط وقتی خبر می‌شود که هیچ پستی منتظر نیست (`publish.take_report`)، یا بی‌صدا پیش از پیام بعدی کاربر (`threads.note`). کانتینر نیمه‌کاره‌ی اینستاگرام در `SocialPost.remote_id` می‌ماند تا تلاش دوباره پست دوم نسازد.»
  - در «دام‌های شناخته‌شده» این موارد: اینستاگرام عکس را از `PUBLIC_BASE_URL` دانلود می‌کند، پس میزبان باید در `DJANGO_ALLOWED_HOSTS` و از بیرون قابل دسترس باشد (از بیرون `curl -I <PUBLIC_BASE_URL>/health/` را بزن)؛ توکن Instagram Login هر ۶۰ روز منقضی می‌شود و تمدید خودکار نداریم؛ سقف انتشار API در ۲۴ ساعت با «تست اتصال» دیده می‌شود.
- **`docs/README.md`**: ردیف تازه بعد از ۳۵:
  `| ۳۶ | انتشار چندشبکه‌ای و اینستاگرام | ایجنت با `publish_social` برای چند شبکه کارت جدا می‌سازد؛ تایید و ارسال خطی؛ اینستاگرام با آدرس عمومی امضاشده‌ی اسلاید | [phase-36](phases/phase-36-social-multi.md) |`
- **`docs/architecture-agents.md`**: متن §۱۱.۱۳ با این جایگزین شود: «`publish_social` ابزار Orchestrator و ایجنت Chat است: شبکه‌ها را خود ایجنت انتخاب می‌کند (`list_social_accounts` وضعیت و قوانین هر شبکه را می‌گوید) و برای هر شبکه یک `SocialPost(pending)` با کپشن جدا می‌سازد و نوبت را تمام می‌کند. پنل برای هر پست یک کارت می‌دهد؛ «تایید» همان پست را `claim` و `send` می‌کند (هر کلیک یک شبکه، پس ارسال‌ها خطی‌اند و دکمه‌های بقیه تا پایان آن غیرفعال می‌شوند). وقتی هیچ پستی منتظر نیست یک پیام جمع‌بندی (منتشر شد با لینک، یا رد شد با بازخورد) به رشته‌ی ایجنت می‌رود؛ تصمیم‌های خبرداده‌نشده پیش از پیام بعدیِ کاربر بی‌صدا به رشته اضافه می‌شوند. اینستاگرام تصویر آپلود نمی‌گیرد: عکس‌ها از `/public/slide/<token>.jpg` (امضاشده، ۱ ساعت، وابسته به sha256) دانلود می‌شوند و کانتینر نیمه‌کاره در `remote_id` می‌ماند تا تلاش دوباره پست دوم نسازد.»
- **`STATUS.md`**: ردیف فاز ۳۶ (وضعیت ⚠ تمام ولی مورد باز دارد، با خلاصه‌ی همین سند و تعداد تست)، بخش «یافته‌های فاز ۳۶» (نتیجه‌ی گام ۰) و موارد «روی ماشین خودت» (بخش معیار پذیرش) و پاراگراف «سشن بعدی».

### ۹. تست‌ها (فقط همین‌ها)

**`tests/test_social_multi.py`**: از fixtureها و helperهای `tests/test_social.py` استفاده کن (ساخت Run، حساب‌ها، PNG رندرشده). تماس شبکه همیشه mock است.

| تست | چه چیزی را ثابت می‌کند |
| --- | --- |
| `test_each_network_has_its_own_pending_post` | با دو حساب (تلگرام و بله): `propose` هر دو را pending می‌گذارد. `propose` دوباره‌ی تلگرام فقط پست تلگرام قبلی را `superseded` می‌کند و بله pending می‌ماند. `card_ctx` دو آیتم و `publish_sig` دارد. |
| `test_publish_social_tool` | تلگرام آماده و اینستاگرام بدون حساب: خروجی با `ERROR` شروع نمی‌شود، هر دو شبکه را نام می‌برد و یک پست ساخته می‌شود. فقط اینستاگرام (بدون حساب) ← خروجی با `ERROR:` شروع می‌شود. شبکه‌ی تکراری ← `ERROR`. |
| `test_report_waits_for_the_last_decision_and_comes_once` | دو پست pending: `take_report()` خالی. بعد از SENT شدن یکی هنوز خالی. بعد از رد دومی با بازخورد، یک متن شامل هر دو شبکه و بازخورد؛ فراخوانی دوباره خالی. `take_report(wait_for_all=False)` با یک پست pending باقی‌مانده، تصمیم‌های گرفته‌شده را برمی‌گرداند. |
| `test_only_the_last_decision_starts_the_agent` | با دو کارت و `publish.send` و `runner.start_chat` جعلی: تایید اول `start_chat` را صدا نمی‌زند؛ تایید دوم یک بار صدا می‌زند و متن پیام هر دو شبکه را دارد. |
| `test_instagram_carousel_and_container_reuse` | `instagram.call` و `instagram.sleep` جعلی. کروسل ۳ اسلاید: سه ساخت با `is_carousel_item`، یک ساخت `media_type=CAROUSEL` با `children` ویرگول‌جدا، `on_container` پیش از `media_publish` صدا زده می‌شود، `creation_id` درست است، نتیجه `id` و `permalink` دارد. یک اسلاید: یک ساخت با `image_url` و `caption`. با `container` از قبل و `FINISHED`: هیچ ساختی نمی‌شود. با `PUBLISHED`: `media_publish` صدا نمی‌خورد. با `EXPIRED`: از نو ساخته می‌شود. |
| `test_instagram_rules` | دک ۹:۱۶ در `propose` رد می‌شود؛ کپشن بیش از ۲۲۰۰ نویسه یا ۳۱ هشتگ رد؛ `PUBLIC_BASE_URL` خالی رد؛ `**` از کپشن اینستاگرام حذف و پیش‌نمایش همان را نشان می‌دهد. |
| `test_instagram_call_keeps_the_token_out` | `httpx` جعلی: توکن فقط در هدر `Authorization` است نه URL، و متن خطای برگشتی (که توکن در آن آمده) scrub شده است. `classify`: `(400,190)→auth`، `(400,10)→permission`، `(400,4)→rate_limit`، `(500,None)→server`، `(400,100)→bad_request`. |
| `test_public_slide_route` | با `PUBLIC_BASE_URL` تنظیم‌شده، آدرس `media.public_url` را بدون ورود فراخوانی کن: ۲۰۰ و `image/jpeg` قابل‌باز با Pillow. بعد از عوض‌شدن PNG رندر ← ۴۰۴. توکن دست‌کاری‌شده ← ۴۰۴. با `media.TTL_S = -1` (monkeypatch) ← ۴۰۴. |
| `test_instagram_account_form_and_page` | `GET /panel/social/` کارت اینستاگرام را دارد. ذخیره با شناسه‌ی غیرعددی خطا می‌دهد؛ با شناسه‌ی عددی ذخیره می‌شود و توکن در پاسخ فقط به‌صورت ماسک‌شده می‌آید. |
| `test_note_merges_into_a_trailing_user_message` | `threads.note` روی رشته‌ای که آخرش پیام tool است یک پیام user اضافه می‌کند و روی رشته‌ای که آخرش user است به همان می‌چسباند. |

**تست‌های موجود که باید هم‌تراز شوند** (همان نیت، بدون تست تازه): در `tests/test_social.py` هرچه به `publish_telegram`، `approved_message`، `rejected_message`، کلیدهای `publish` و `publish_slides` و `publish_channel` در `card_ctx` وابسته است؛ و تست‌هایی که فهرست ابزارهای Orchestrator یا ایجنت Chat یا متن `solo_prompt()` را مقایسه می‌کنند.

### ۱۰. گیت نهایی

`uv run python manage.py makemigrations --check` بدون تغییر، `make lint && make test && uv run python manage.py doctor` سبز، `STATUS.md` به‌روز و commit با `phase-36: ...`.

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز؛ `ruff` و `doctor` سبز.
- [ ] **روی ماشین خودت (Meta):** یک اپ Meta برای حساب حرفه‌ای خودت بساز، توکن با `instagram_basic` و `instagram_content_publish` بگیر، شناسه‌ی حساب را بردار و در `/panel/social/` ذخیره کن. «تست اتصال» نام کاربری و سهمیه‌ی ۲۴ ساعته را نشان می‌دهد.
- [ ] **روی ماشین خودت (آدرس عمومی):** `PUBLIC_BASE_URL` را روی تونل یا سرور بگذار، میزبان را در `DJANGO_ALLOWED_HOSTS` بگذار، از بیرون `curl -I <PUBLIC_BASE_URL>/health/` بزن. بعد از ساخت پیش‌نمایش، آدرس عکس را از لاگ یا کارت بردار و با `curl -I` ببین `image/jpeg` است.
- [ ] **روی ماشین خودت (چندشبکه):** دکی ساخته‌شده بده و بنویس «در تلگرام و اینستاگرام منتشر کن». دو کارت جدا بیاید. اول اینستاگرام را تایید کن: پست در اینستاگرام باز شود و لینکش در پیام ایجنت بیاید. بعد تلگرام را تایید کن: ایجنت فقط بعد از کارت آخر یک پیام بدهد.
- [ ] **روی ماشین خودت (رد):** اینستاگرام را با بازخورد «کپشن کوتاه‌تر» رد کن. ایجنت فقط برای اینستاگرام دوباره پیش‌نمایش بسازد و تلگرام دست‌نخورده بماند.
- [ ] **روی ماشین خودت (انتخاب ایجنت):** دک ۹:۱۶ را بده و بنویس «همه‌جا منتشر کن»: اینستاگرام با دلیل کنار گذاشته شود و بقیه کارت بگیرند. همین را در حالت تک‌نفره هم امتحان کن.
- [ ] **روی ماشین خودت (قطع شبکه):** وسط `media_publish` شبکه یا فیلترشکن را قطع کن و دوباره تایید بزن: پست دوم ساخته نشود (کانتینر قبلی استفاده شود).
- [ ] **روی ماشین خودت (کلاینت‌ها):** سقف کپشن بله، روبیکا و ایتا را با کپشن بلند امتحان کن. اگر خطا داد، `CAPTION_MAX` را طبق مستندات مخزن عوض کن (گام ۰، بند ۱۰).

## دام‌ها
- اینستاگرام عکس را فقط از آدرس عمومی می‌گیرد. اگر Meta خطای دانلود داد، اول `DJANGO_ALLOWED_HOSTS` (پاسخ ۴۰۰ به Meta) و بعد دسترسی بیرونی تونل را بررسی کن.
- توکن Instagram Login ۶۰ روزه است؛ توکن Unified Login طبق پیکربندی اپ. تمدید خودکار ساخته نشده است. خطای `auth` یعنی توکن تازه در پنل بگذار.
- راهنمای محتوا سقف را ۱۰۰ پست در ۲۴ ساعت می‌گوید و صفحه‌ی مرجع قدیمی ۵۰. عددِ «تست اتصال» (`quota_total`) ملاک است، نه این سند.
- `remote_id` یک پست اینستاگرام تا موفقیت، شناسه‌ی کانتینر است و بعد شناسه‌ی پست. آن را به‌عنوان شناسه‌ی پست منتشرشده در UI نشان نده.
- دکمه‌های تایید و رد همه‌ی کارت‌ها تا پایان یک درخواست غیرفعال می‌شوند (`hx-disabled-elt="#publish-card button"`)؛ ارسال اینستاگرام با ۱۰ اسلاید ممکن است تا چند دقیقه طول بکشد.