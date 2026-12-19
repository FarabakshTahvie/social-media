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
VERSION = "v27.0"  # VERIFY: latest Graph API version as of Nov 4, 2026
MAX_CAPTION = 2200  # VERIFY: error-codes doc confirms 2,200 chars
MAX_HASHTAGS = 30  # VERIFY: error-codes doc confirms 30 hashtags
MIN_RATIO, MAX_RATIO = 0.8, 1.91  # width / height of a feed picture, 4:5 .. 1.91:1. VERIFY
MAX_WIDTH = 1440  # VERIFY: ig-user/media doc confirms 1440px max width
MAX_JPEG_BYTES = 8 * 1024 * 1024  # VERIFY: ig-user/media doc confirms 8 MB max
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
    err = body.get("error")
    err_dict = err if isinstance(err, dict) else {}
    text = str(err_dict.get("error_user_msg") or err_dict.get("message") or (r.text or "")[:200])
    raise InstagramError(
        classify(r.status_code, err_dict.get("code")), router.scrub(text, account.token)[:300]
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
