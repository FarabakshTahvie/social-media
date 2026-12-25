"""HTTP client for pushing public content to FaraBakhsh."""

from dataclasses import dataclass
from pathlib import Path

import httpx
from django.conf import settings

from apps.llm.router import scrub

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class MediaItem:
    path: Path
    sha256: str
    ext: str
    mime: str
    size: int


class SyncError(Exception):
    """Typed sync error.

    kind: config | auth | disabled | validation | missing_media | server | network | timeout | gone | stale | busy
    """

    def __init__(self, kind: str, message: str = "", *, status: int | None = None, payload=None):
        safe_msg = scrub(str(message or ""))
        super().__init__(f"{kind}: {safe_msg}" if safe_msg else kind)
        self.kind = kind
        self.message = safe_msg
        self.status = status
        self.payload = payload

    @property
    def is_fatal(self) -> bool:
        return self.kind in ("config", "auth", "disabled", "validation", "gone", "stale")


class Skip(Exception):
    """Nothing to push right now (not an error)."""


class FarabakhshClient:
    def __init__(
        self,
        base: str,
        token: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ):
        base = (base or "").strip().rstrip("/")
        token = (token or "").strip()
        if not (base and token):
            raise SyncError("config", "FARABAKHSH_BASE_URL یا FARABAKHSH_SYNC_TOKEN تنظیم نشده")
        self._token = token
        self.http = httpx.Client(
            base_url=f"{base}/api/content/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(60.0, read=300.0),
            transport=transport,
        )

    @classmethod
    def from_settings(cls, *, transport: httpx.BaseTransport | None = None) -> "FarabakhshClient":
        return cls(
            settings.FARABAKHSH_BASE_URL,
            settings.FARABAKHSH_SYNC_TOKEN,
            transport=transport,
        )

    def _scrub(self, text: str) -> str:
        out = scrub(str(text or ""))
        if self._token:
            out = out.replace(self._token, "***")
        return out[:500]

    def _check(self, r: httpx.Response) -> dict:
        if r.status_code == 200:
            try:
                data = r.json()
            except ValueError as exc:
                raise SyncError(
                    "server", self._scrub("پاسخ JSON نامعتبر"), status=r.status_code
                ) from exc
            return data if isinstance(data, dict) else {"ok": True, "data": data}

        payload = None
        try:
            payload = r.json()
        except ValueError:
            payload = None

        raw_msg = ""
        if isinstance(payload, dict):
            raw_msg = str(payload.get("error") or payload.get("code") or "")
            if payload.get("errors"):
                raw_msg = f"{raw_msg} {payload['errors']}"
        if not raw_msg:
            raw_msg = r.text[:200]
        msg = self._scrub(raw_msg)

        if r.status_code in (401, 403):
            raise SyncError("auth", msg, status=r.status_code, payload=payload)
        if r.status_code == 404:
            raise SyncError(
                "disabled",
                "API فرابخش خاموش است یا فرابخش هنوز به‌روز نشده",
                status=r.status_code,
                payload=payload,
            )
        if r.status_code == 409:
            raise SyncError("missing_media", msg, status=r.status_code, payload=payload)
        if r.status_code in (400, 413, 415):
            raise SyncError("validation", msg, status=r.status_code, payload=payload)
        if r.status_code >= 500:
            raise SyncError("server", msg, status=r.status_code, payload=payload)
        raise SyncError(
            "server", msg or f"HTTP {r.status_code}", status=r.status_code, payload=payload
        )

    def _request(self, method: str, url: str, **kwargs) -> dict:
        try:
            r = self.http.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise SyncError("timeout", self._scrub(type(exc).__name__)) from exc
        except httpx.HTTPError as exc:
            raise SyncError("network", self._scrub(f"{type(exc).__name__}: {exc}")) from exc
        return self._check(r)

    def ping(self) -> dict:
        data = self._request("GET", "ping/")
        if data.get("schema_version") != SCHEMA_VERSION:
            raise SyncError(
                "validation",
                f"نسخه‌ی API هم‌خوان نیست: {data.get('schema_version')}",
                payload=data,
            )
        return data

    def overview(self) -> dict:
        return self._request("GET", "overview/")

    def missing(self, items: list[MediaItem]) -> set[str]:
        if not items:
            return set()
        seen: dict[str, str] = {}
        for it in items:
            seen.setdefault(it.sha256, it.ext)
        pairs = [{"sha256": sha, "ext": ext} for sha, ext in seen.items()]
        missing: set[str] = set()
        for i in range(0, len(pairs), 200):
            data = self._request("POST", "media/missing/", json={"items": pairs[i : i + 200]})
            missing.update(data.get("missing") or [])
        return missing

    def put_media(self, item: MediaItem) -> dict:
        def body():
            with open(item.path, "rb") as fh:
                yield from iter(lambda: fh.read(1 << 20), b"")

        return self._request(
            "PUT",
            f"media/{item.sha256}.{item.ext}",
            content=body(),
            headers={
                "Content-Type": item.mime,
                "Content-Length": str(item.size),
            },
        )

    def post_json(self, path: str, payload: dict) -> dict:
        return self._request("POST", path, json=payload)

    def close(self):
        self.http.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
