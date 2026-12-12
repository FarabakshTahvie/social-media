"""Which requests may a slide make while it is rendered? Pure functions: fully unit-tested.

Rules (every request goes through decide()):
  * data:/blob: and files INSIDE the job workspace are always fine;
  * images/media must be LOCAL (the only image source is Firecrawl -> assets/);
  * stylesheet/script/font/fetch/xhr may go to https hosts in the allow-list (or any public host
    in 'open' mode), and never to private/loopback/link-local addresses;
  * navigations/iframes to remote pages and non-http(s) schemes are refused.
"""

import hashlib
import ipaddress
import json
import socket
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname

LOCAL_ONLY_TYPES = {"image", "media"}
REMOTE_TYPES = {"stylesheet", "script", "font", "fetch", "xhr", "other", "manifest", "texttrack"}


@dataclass(frozen=True)
class Decision:
    allow: bool
    reason: str = ""
    remote: bool = False  # True: the request really goes out (so it may be cached)


@lru_cache(maxsize=512)
def host_is_public(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def host_allowed(host: str, allowed: list[str] | tuple[str, ...]) -> bool:
    host = host.lower()
    return any(host == h or host.endswith("." + h) for h in (a.lower() for a in allowed))


def decide(
    url: str,
    resource_type: str,
    *,
    root: Path,
    mode: str,
    allowed_hosts,
    public_check=host_is_public,
) -> Decision:
    if url.startswith(("data:", "blob:")) or url == "about:blank":
        return Decision(True)
    u = urlparse(url)
    if u.scheme == "file":
        p = Path(url2pathname(unquote(u.path))).resolve()
        return (
            Decision(True)
            if p.is_relative_to(Path(root).resolve())
            else Decision(False, "file outside the job workspace")
        )
    if u.scheme not in ("http", "https") or not u.hostname:
        return Decision(False, f"scheme {u.scheme!r} not allowed")
    if mode == "offline":
        return Decision(False, "offline mode: only local files")
    if resource_type in LOCAL_ONLY_TYPES:
        return Decision(False, "images/media must be local assets (Firecrawl -> assets/)")
    if resource_type not in REMOTE_TYPES:
        return Decision(False, f"remote {resource_type} requests are not allowed")
    host = u.hostname.lower()
    if mode != "open" and not host_allowed(host, allowed_hosts):
        return Decision(False, f"host {host} is not in the allow-list")
    if not public_check(host):
        return Decision(False, f"{host} resolves to a private/unresolvable address")
    return Decision(True, remote=True)


class RequestCache:
    """On-disk cache of CDN responses: pinned URLs render identically, offline, and fast."""

    def __init__(self, directory: Path, max_bytes: int = 8_000_000):
        self.dir, self.max_bytes = Path(directory), max_bytes

    def _paths(self, url: str):
        h = hashlib.sha256(url.encode()).hexdigest()
        return self.dir / f"{h}.json", self.dir / f"{h}.bin"

    def get(self, url: str) -> dict | None:
        meta, body = self._paths(url)
        if not (meta.exists() and body.exists()):
            return None
        return {**json.loads(meta.read_text(encoding="utf-8")), "body": body.read_bytes()}

    def put(self, url: str, status: int, content_type: str, body: bytes) -> bool:
        if status != 200 or len(body) > self.max_bytes or content_type.startswith("text/html"):
            return False
        self.dir.mkdir(parents=True, exist_ok=True)
        meta, binf = self._paths(url)
        binf.write_bytes(body)
        meta.write_text(
            json.dumps({"url": url, "status": status, "content_type": content_type}),
            encoding="utf-8",
        )
        return True
