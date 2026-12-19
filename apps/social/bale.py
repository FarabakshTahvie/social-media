import json
import logging

import httpx

from apps.llm import router

logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_BASE = "https://tapi.bale.ai"
MAX_PHOTO_BYTES = 10 * 1024 * 1024  # 10MB


class BaleError(Exception):
    def __init__(self, kind: str, message: str = "", *, retry_after: int | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message, self.retry_after = kind, message, retry_after


def classify(status: int, description: str) -> str:
    if status in (401, 404):
        return "auth"
    if status == 403:
        return "forbidden"
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "server"
    if "chat not found" in description.lower() or "not found" in description.lower():
        return "chat"
    return "bad_request"


def call(
    account, method: str, data: dict | None = None, files: dict | None = None, timeout: float = 60.0
):
    base = (account.base_url or DEFAULT_BASE).strip().rstrip("/")
    url = f"{base}/bot{account.token}/{method}"
    try:
        r = httpx.post(url, data=data or {}, files=files or None, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise BaleError("timeout", type(exc).__name__) from exc
    except httpx.HTTPError as exc:
        raise BaleError("network", type(exc).__name__) from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code == 200 and body.get("ok"):
        return body.get("result")
    description = router.scrub(str(body.get("description") or (r.text or "")[:200]), account.token)
    retry = (body.get("parameters") or {}).get("retry_after")
    raise BaleError(classify(r.status_code, description), description[:300], retry_after=retry)


def test_connection(account) -> dict:
    try:
        me = call(account, "getMe")
        chat = call(account, "getChat", {"chat_id": account.channel_id})
        member = call(
            account, "getChatMember", {"chat_id": account.channel_id, "user_id": str(me["id"])}
        )
    except BaleError as exc:
        return {"ok": False, "kind": exc.kind, "error": exc.message}
    status = member.get("status")
    can_post = status in ("creator", "administrator") and bool(
        member.get("can_post_messages", True)
    )
    out = {
        "ok": can_post,
        "bot": me.get("username", ""),
        "channel": chat.get("title") or chat.get("username") or "",
        "type": chat.get("type", ""),
    }
    if not can_post:
        out.update(kind="not_admin", error=f"status={status}")
    return out


def send_media_group(account, slides: list, caption: str) -> dict:
    # Bale supports sendMediaGroup with InputMediaPhoto
    media_list = []
    files = {}
    for i, s in enumerate(slides):
        attach_name = f"slide_{i}"
        media_list.append(
            {
                "type": "photo",
                "media": f"attach://{attach_name}",
                "caption": caption if i == 0 else "",
            }
        )
        files[attach_name] = (f"{s.scene}.{s.ext}", s.data, s.mime)

    data = {
        "chat_id": account.channel_id,
        "media": json.dumps(media_list, ensure_ascii=False),
    }
    return call(account, "sendMediaGroup", data, files, timeout=120.0)
