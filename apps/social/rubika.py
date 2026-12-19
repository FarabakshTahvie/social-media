import logging

import httpx

from apps.llm import router

logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_BASE = "https://botapi.rubika.ir/v3"
MAX_PHOTO_BYTES = 10 * 1024 * 1024  # 10MB


class RubikaError(Exception):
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


def call(account, method: str, data: dict | None = None, timeout: float = 60.0):
    base = (account.base_url or DEFAULT_BASE).strip().rstrip("/")
    url = f"{base}/{account.token}/{method}"
    try:
        r = httpx.post(url, json=data or {}, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise RubikaError("timeout", type(exc).__name__) from exc
    except httpx.HTTPError as exc:
        raise RubikaError("network", type(exc).__name__) from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    if (
        r.status_code == 200
        and isinstance(body, dict)
        and (body.get("ok", True) if "ok" in body else True)
        and not body.get("err")
    ):
        # Rubika v3 returns data directly or in result
        return body.get("result", body)
    description = router.scrub(
        str(body.get("description") or body.get("err") or (r.text or "")[:200]), account.token
    )
    raise RubikaError(classify(r.status_code, description), description[:300])


def upload_file(
    account, filename: str, file_bytes: bytes, mime: str, file_type: str = "Image"
) -> str:
    """Two-step upload: 1) requestSendFile -> upload_url 2) POST file -> file_id."""
    req_data = {"type": file_type}
    res = call(account, "requestSendFile", req_data)
    upload_url = res.get("upload_url") if isinstance(res, dict) else None
    if not upload_url:
        raise RubikaError("server", "دریافت آدرس آپلود فایل با خطا مواجه شد")

    files = {"file": (filename, file_bytes, mime)}
    try:
        r = httpx.post(upload_url, files=files, timeout=120.0)
        up_res = r.json()
    except httpx.TimeoutException as exc:
        raise RubikaError("timeout", type(exc).__name__) from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise RubikaError("network", type(exc).__name__) from exc

    file_id = up_res.get("file_id") or (
        up_res.get("result", {}).get("file_id") if isinstance(up_res.get("result"), dict) else None
    )
    if not file_id:
        raise RubikaError("server", "شناسه فایل آپلود شده دریافت نشد")
    return str(file_id)


def test_connection(account) -> dict:
    try:
        me = call(account, "getMe")
        chat = call(account, "getChat", {"chat_id": account.channel_id})
    except RubikaError as exc:
        return {"ok": False, "kind": exc.kind, "error": exc.message}

    bot_info = me.get("bot", me) if isinstance(me, dict) else {}
    chat_info = chat.get("chat", chat) if isinstance(chat, dict) else {}

    return {
        "ok": True,
        "bot": bot_info.get("username", bot_info.get("bot_title", "")),
        "channel": chat_info.get("title") or chat_info.get("username") or "",
        "type": chat_info.get("chat_type", ""),
    }


def send_slides(account, slides: list, caption: str) -> dict:
    """Rubika Bot API does not have native media group / album. Send slides sequentially."""
    last_res = None
    for i, s in enumerate(slides):
        file_id = upload_file(account, f"{s.scene}.{s.ext}", s.data, s.mime, file_type="Image")
        payload = {
            "chat_id": account.channel_id,
            "file_id": file_id,
        }
        if i == 0 and caption:
            payload["text"] = caption
        last_res = call(account, "sendFile", payload, timeout=120.0)
    return last_res or {}
