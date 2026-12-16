import random
import threading
import time
from dataclasses import dataclass, field
from datetime import timedelta
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import charset_normalizer
import httpx
import trafilatura
from django.conf import settings
from django.db.models import F
from django.utils import timezone

from apps.leads.models import DomainState
from apps.services import clients
from apps.services.keys import NoKeyAvailable, ServiceError, candidates
from apps.workflows import assets

MIN_TEXT = 300
BLOCK_TEXT_MAX = 1500
MAX_HTML_BYTES = 3 * 1024 * 1024
HTTP_TIMEOUT = 20
RETRY_SLEEPS = (2, 6)
RETRY_AFTER_MAX = 30
MIN_GAP_S = 2.0
ROBOTS_TTL_H = 24
FIRECRAWL_MAX_AGE_MS = 21600000

_BLOCK_PHRASES = (
    "just a moment",
    "checking your browser",
    "enable javascript",
    "access denied",
    "attention required",
    "cf-chl",
    "captcha",
    "are you a robot",
    "403 forbidden",
    "request blocked",
    "دسترسی غیرمجاز",
    "دسترسی شما محدود",
    "کپچا",
    "تایید هویت ربات",
)
_LOGIN_PHRASES = (
    "sign in to continue",
    "log in to continue",
    "لطفا وارد شوید",
    "لطفاً وارد شوید",
    "ورود به حساب",
)
_ALLOWED_TYPES = {"text/html", "application/xhtml+xml", "text/plain"}

_THROTTLE_LOCK = threading.Lock()
_LAST_HIT: dict[str, float] = {}
sleep = time.sleep


@dataclass
class FetchResult:
    status: str  # ok | blocked | login | not_found | transient | skipped
    http_status: int | None = None
    text: str = ""
    title: str = ""
    links: list[str] = field(default_factory=list)
    by: str = ""
    error: str = ""


class _LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.anchors: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self._href = href
                self._buf = []

    def handle_data(self, data):
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href is not None:
            text = " ".join("".join(self._buf).split())[:120]
            self.anchors.append((self._href, text))
            self._href = None
            self._buf = []


def looks_blocked(text: str) -> bool:
    t = (text or "").strip()
    if len(t) >= BLOCK_TEXT_MAX:
        return False
    low = t.lower()
    return any(p in low for p in _BLOCK_PHRASES)


def looks_login(text: str) -> bool:
    t = (text or "").strip()
    if len(t) >= BLOCK_TEXT_MAX:
        return False
    low = t.lower()
    return any(p in low for p in _LOGIN_PHRASES)


def _extract_links(html: str, base_url: str) -> list[str]:
    p = _LinkParser()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    seen: set[str] = set()
    for href, _ in p.anchors:
        u = urljoin(base_url, href)
        if urlparse(u).scheme in ("http", "https") and u not in seen:
            seen.add(u)
            out.append(u)
    return out


def extract_anchors(html: str, base_url: str) -> list[tuple[str, str]]:
    p = _LinkParser()
    try:
        p.feed(html)
    except Exception:  # noqa: BLE001
        return []
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for href, label in p.anchors:
        u = urljoin(base_url, href)
        if urlparse(u).scheme in ("http", "https") and u not in seen:
            seen.add(u)
            out.append((u, label))
    return out


def _throttle(domain: str):
    wait = 0.0
    with _THROTTLE_LOCK:
        now = time.monotonic()
        prev = _LAST_HIT.get(domain, 0.0)
        if prev and now - prev < MIN_GAP_S:
            wait = MIN_GAP_S - (now - prev)
        _LAST_HIT[domain] = now + wait
    if wait > 0:
        sleep(wait)


def _decode_html(raw: bytes) -> str:
    best = charset_normalizer.from_bytes(raw).best()
    if best is not None:
        return str(best)
    return raw.decode("utf-8", errors="replace")


def _parse_html(html: str, url: str) -> tuple[str, str, list[str]]:
    text = (
        trafilatura.extract(html, output_format="markdown", include_tables=True, favor_recall=True)
        or ""
    )
    meta = trafilatura.extract_metadata(html)
    title = (meta.title or "") if meta else ""
    links = _extract_links(html, url)
    return text, title, links


def _robots_allowed(domain: str, url: str, client: httpx.Client) -> bool:
    now = timezone.now()
    st, _ = DomainState.objects.get_or_create(domain=domain)
    if not st.robots_at or st.robots_at < now - timedelta(hours=ROBOTS_TTL_H):
        robots_url = f"https://{domain}/robots.txt"
        txt = ""
        try:
            assets.check_public_url(robots_url)
            r = client.get(robots_url, timeout=10)
            if r.status_code == 200 and len(r.content) <= 200_000:
                txt = r.text
        except Exception:  # noqa: BLE001
            txt = ""
        DomainState.objects.filter(pk=st.pk).update(robots_text=txt, robots_at=now)
        st.robots_text = txt
    if not st.robots_text.strip():
        return True
    rp = RobotFileParser()
    rp.parse(st.robots_text.splitlines())
    return rp.can_fetch(settings.LEADS_USER_AGENT, url)


def _retry_after_seconds(headers) -> float | None:
    raw = headers.get("retry-after")
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _record_domain_outcome(domain: str, status: str, err: str = ""):
    now = timezone.now()
    DomainState.objects.get_or_create(domain=domain)
    if status == "ok":
        DomainState.objects.filter(domain=domain).update(fail_streak=0, last_error="")
    elif status == "blocked":
        DomainState.objects.filter(domain=domain).update(
            fail_streak=F("fail_streak") + 1, last_error=err[:200]
        )
        DomainState.objects.filter(domain=domain, fail_streak__gte=2).update(
            blocked_until=now + timedelta(days=7)
        )
    elif status == "transient":
        DomainState.objects.filter(domain=domain).update(
            fail_streak=F("fail_streak") + 1, last_error=err[:200]
        )
        DomainState.objects.filter(domain=domain, fail_streak__gte=3).update(
            blocked_until=now + timedelta(hours=6)
        )


def _firecrawl_fallback(url: str) -> FetchResult:
    try:
        sc = clients.firecrawl_scrape(url, want_links=True, max_age_ms=FIRECRAWL_MAX_AGE_MS)
    except (NoKeyAvailable, ServiceError) as exc:
        return FetchResult("transient", error=str(exc)[:200], by="firecrawl")
    code = sc.status_code if sc.status_code is not None else 200
    if code in (404, 410):
        return FetchResult("not_found", http_status=code, by="firecrawl", error=sc.error[:200])
    if code == 401:
        return FetchResult("login", http_status=code, by="firecrawl", error=sc.error[:200])
    if code in (429,) or code >= 500:
        return FetchResult("transient", http_status=code, by="firecrawl", error=sc.error[:200])
    if code == 403 or looks_blocked(sc.markdown) or len(sc.markdown.strip()) < MIN_TEXT:
        return FetchResult(
            "blocked",
            http_status=code,
            text=sc.markdown,
            title=sc.title,
            links=sc.links,
            by="firecrawl",
            error=sc.error[:200],
        )
    return FetchResult(
        "ok",
        http_status=code,
        text=sc.markdown,
        title=sc.title,
        links=sc.links,
        by="firecrawl",
    )


def _http_get_with_redirects(url: str, client: httpx.Client):
    cur = url
    for _ in range(5):
        assets.check_public_url(cur)
        domain = (urlparse(cur).hostname or "").lower()
        _throttle(domain)
        with client.stream("GET", cur) as r:
            if r.is_redirect and r.headers.get("location"):
                cur = urljoin(cur, r.headers["location"])
                continue
            ctype = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
            if ctype and ctype not in _ALLOWED_TYPES:
                return r.status_code, r.headers, ctype, b"", cur
            buf = bytearray()
            for chunk in r.iter_bytes():
                buf.extend(chunk)
                if len(buf) >= MAX_HTML_BYTES:
                    del buf[MAX_HTML_BYTES:]
                    break
            return r.status_code, r.headers, ctype, bytes(buf), cur
    raise httpx.TooManyRedirects("too many redirects")


def fetch(url: str, *, client: httpx.Client | None = None) -> FetchResult:
    try:
        assets.check_public_url(url)
    except assets.AssetError as exc:
        return (
            FetchResult("skipped", error="unsafe", title="", by="httpx")
            if str(exc)
            else FetchResult("skipped", error="unsafe")
        )

    domain = (urlparse(url).hostname or "").lower()
    now = timezone.now()
    st = DomainState.objects.filter(domain=domain).first()
    if st and st.blocked_until and st.blocked_until > now:
        return FetchResult("blocked", error="domain gated")

    own_client = client is None
    if own_client:
        client = httpx.Client(
            timeout=HTTP_TIMEOUT,
            follow_redirects=False,
            headers={
                "User-Agent": settings.LEADS_USER_AGENT,
                "Accept-Language": "fa,en;q=0.8",
            },
        )
    try:
        if not _robots_allowed(domain, url, client):
            return FetchResult("skipped", error="robots")

        result: FetchResult | None = None
        for attempt in range(len(RETRY_SLEEPS) + 1):
            try:
                status_code, headers, ctype, raw, final_url = _http_get_with_redirects(url, client)
            except assets.AssetError:
                return FetchResult("skipped", error="unsafe")
            except (httpx.TimeoutException, httpx.HTTPError, OSError) as exc:
                if attempt < len(RETRY_SLEEPS):
                    sleep(RETRY_SLEEPS[attempt] + random.uniform(0, 0.5))
                    continue
                result = FetchResult("transient", error=type(exc).__name__, by="httpx")
                break

            if ctype and ctype not in _ALLOWED_TYPES:
                return FetchResult(
                    "skipped", http_status=status_code, error="unsupported", by="httpx"
                )

            if status_code in (404, 410):
                return FetchResult("not_found", http_status=status_code, by="httpx")
            if status_code == 401:
                return FetchResult("login", http_status=status_code, by="httpx")
            if status_code == 429 or status_code >= 500:
                ra = _retry_after_seconds(headers)
                if ra is not None and ra > RETRY_AFTER_MAX:
                    result = FetchResult(
                        "transient", http_status=status_code, error=f"retry-after {ra}", by="httpx"
                    )
                    break
                if attempt < len(RETRY_SLEEPS):
                    delay = ra if ra is not None else RETRY_SLEEPS[attempt] + random.uniform(0, 0.5)
                    sleep(delay)
                    continue
                result = FetchResult(
                    "transient", http_status=status_code, error=f"HTTP {status_code}", by="httpx"
                )
                break

            if status_code in (403, 451):
                result = (
                    _firecrawl_fallback(url)
                    if candidates("firecrawl")
                    else FetchResult(
                        "blocked", http_status=status_code, by="httpx", error=f"HTTP {status_code}"
                    )
                )
                break

            html = _decode_html(raw)
            text, title, links = _parse_html(html, final_url)
            if looks_login(text) or looks_login(html if len(text) < MIN_TEXT else ""):
                return FetchResult(
                    "login", http_status=status_code, text=text, title=title, by="httpx"
                )
            if looks_blocked(text) or (len(text.strip()) < MIN_TEXT and looks_blocked(html)):
                result = (
                    _firecrawl_fallback(url)
                    if candidates("firecrawl")
                    else FetchResult(
                        "blocked", http_status=status_code, text=text, title=title, by="httpx"
                    )
                )
                break
            if 200 <= status_code < 300 and len(text.strip()) < MIN_TEXT:
                result = (
                    _firecrawl_fallback(url)
                    if candidates("firecrawl")
                    else FetchResult(
                        "blocked",
                        http_status=status_code,
                        text=text,
                        title=title,
                        links=links,
                        by="httpx",
                    )
                )
                break
            if 200 <= status_code < 300:
                result = FetchResult(
                    "ok", http_status=status_code, text=text, title=title, links=links, by="httpx"
                )
                break
            result = FetchResult(
                "transient", http_status=status_code, error=f"HTTP {status_code}", by="httpx"
            )
            break

        assert result is not None
        if result.status in ("ok", "blocked", "transient"):
            _record_domain_outcome(domain, result.status, result.error)
        return result
    finally:
        if own_client:
            client.close()
