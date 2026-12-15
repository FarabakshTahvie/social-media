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
