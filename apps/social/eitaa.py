import logging

import httpx

from apps.llm import router

logging.getLogger("httpx").setLevel(logging.WARNING)

DEFAULT_BASE = "https://eitaayar.ir/api"


class EitaaError(Exception):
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
    if "not found" in description.lower():
        return "chat"
    return "bad_request"


def call(
    account, method: str, data: dict | None = None, files: dict | None = None, timeout: float = 60.0
):
    base = (account.base_url or DEFAULT_BASE).strip().rstrip("/")
    url = f"{base}/{account.token}/{method}"
    try:
        if files:
            r = httpx.post(url, data=data or {}, files=files, timeout=timeout)
        else:
            r = httpx.post(url, json=data or {}, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise EitaaError("timeout", type(exc).__name__) from exc
    except httpx.HTTPError as exc:
        raise EitaaError("network", type(exc).__name__) from exc
    try:
        body = r.json()
    except ValueError:
        body = {}
    if r.status_code == 200 and isinstance(body, dict) and body.get("ok"):
        return body.get("result")
    description = router.scrub(str(body.get("description") or (r.text or "")[:200]), account.token)
    raise EitaaError(classify(r.status_code, description), description[:300])


def test_connection(account) -> dict:
    try:
        me = call(account, "getMe")
    except EitaaError as exc:
        return {"ok": False, "kind": exc.kind, "error": exc.message}

    return {
        "ok": True,
        "bot": me.get("username", me.get("first_name", "")),
        "channel": account.channel_id,
        "type": "channel",
    }


def send_slides(account, slides: list, caption: str) -> dict:
    """Eitaayar API: sendMessage or sendFile for each slide sequentially."""
    last_res = None
    for i, s in enumerate(slides):
        file_tuple = (f"{s.scene}.{s.ext}", s.data, s.mime)
        data = {
            "chat_id": account.channel_id,
        }
        if i == 0 and caption:
            data["caption"] = caption
        files = {"file": file_tuple}
        last_res = call(account, "sendFile", data=data, files=files, timeout=120.0)
    return last_res or {}
