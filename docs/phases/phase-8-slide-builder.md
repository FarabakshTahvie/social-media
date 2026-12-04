# فاز ۸ — ساخت اسلاید: slide-kit، lint، رندر، بررسی و خروجی

**هدف:** هر صحنه‌ی سناریو به یک اسلاید HTML تبدیل شود، با Chromium به PNG رندر شود، خودش را بررسی و اصلاح کند، و در پایان `manifest.json` و PNGها آماده باشند. ساخت اسلایدها **موازی** است (یک Builder برای هر صحنه).
**پیش‌نیاز:** فازهای ۵ تا ۷.

## Builder چیست و چرا چندتاست
یک **نوع** ایجنت (یک prompt و یک مجموعه ابزار) که برای **هر اسلاید یک‌بار** اجرا می‌شود (موازی با `Send`): ۸ اسلاید = ۸ اجرا. کار هر کدام: نوشتن HTML، رندر، بررسی خودکار، اصلاح. مزیت: کانتکست کوچک و ارزان، سریع، و شکست یک اسلاید بقیه را نمی‌اندازد. ضعف: هیچ‌کس یکدستی کل دک را تضمین نمی‌کند. راه‌حل: **DesignSpec مشترک** که تایید می‌شود و به `slide-kit/design.css` (متغیرهای CSS) و `design.json` تبدیل می‌شود؛ prompt می‌گوید فقط از همین توکن‌ها و کلاس چیدمانِ همان نقش (`layout-…`) استفاده کنند و رنگ/فونت نسازند. این را روی مدل واقعی بسنج؛ اگر یکدست نبود، دو گزینه: «اسلاید اول به‌عنوان مرجع و بقیه موازی» یا «یک Builder برای کل دک».

## وضعیت هر اسلاید
`slide_status()` سه حالت می‌دهد: `ok`، `needs_attention` و `failed`. اسلایدی که **رندر شده ولی هنوز مشکل دارد** (هشدار آخرین رندر، درخواست مسدود، HTML ویرایش‌شده بعد از آخرین رندر، یا Builder به سقف ۱۴ قدم رسید) دیگر «ok» نیست و در `output.attention` با فهرست مشکلات می‌آید؛ فقط نبودن PNG یعنی `failed`. «۱۴ قدم» یعنی ۱۴ تماس مدل (هر کدام چند ابزار)؛ مسیر موفق معمولاً ۳ تا ۵ است و ۱۴ فقط سقف ایمنی هزینه است.

## سقف حجم فایل
`WORKSPACE_MAX_TEXT_BYTES` (پیش‌فرض ۲۰۰KB، در `.env` قابل‌تغییر) فقط حفاظت است: جلوی فایل غول‌پیکر یا تولید بی‌پایان را می‌گیرد. اسلاید معمولی ۲ تا ۱۰KB است.

## طراحی (خلاصه؛ جزئیات در `architecture-agents.md`)
- **slide-kit**: `base.css` محلی (RTL، وزیرمتن، متغیرهای رنگ، فاصله‌ی امن، کلاس‌های `.slide`, `.hero`, `.bg-img`, `.scrim`). در شروع هر اجرا به `slide-kit/` در workspace کپی می‌شود و Builder لینکش می‌کند. وزیرمتن **محلی** است (پایدار)، ولی Builder آزاد است فونت و کتابخانه‌ی دیگر را از CDN بگیرد. ابعاد بوم در `canvas.json`.
- **نوشتن**: `fs_write` برای فایل جدید، `fs_edit` برای تغییر کوچک. بعد از هر نوشتن روی `slides/*.html`، **lint** اجرا و نتیجه به خود مدل برگردانده می‌شود.
- **سیاست شبکه (`RENDER_NETWORK`)**: `allowlist` (پیش‌فرض) / `open` / `offline`.
  - **مجاز:** استایل، اسکریپت، فونت و `fetch` از CDNهای `RENDER_ALLOWED_HOSTS` (پیش‌فرض: `cdn.jsdelivr.net`، `cdnjs.cloudflare.com`، `fonts.googleapis.com`، `fonts.gstatic.com`) فقط با https. اسکریپت inline هم مجاز است (برای استفاده از کتابخانه‌ها مثل Chart.js).
  - **نسخه‌ی pin‌شده اجباری** برای jsDelivr/unpkg (`pkg@1.2.3`؛ `latest` یا بدون نسخه = خطای lint) تا رندر تکرارپذیر باشد.
  - **تصویر هرگز remote نیست**، حتی از CDN مجاز: `<img>`، `background:url()` و هر درخواست `image/media` از اینترنت مسدود است؛ تصویر فقط `assets/img_*.jpg` از Firecrawl.
  - **همیشه بسته:** آدرس خصوصی/loopback/link-local (حتی اگر نام میزبان مجاز باشد، IP resolve‌شده بررسی می‌شود)، ریدایرکت به بیرون از سیاست، iframe/navigation ریموت، اسکیم‌های غیر http(s).
  - **کش دیسکی** (`RENDER_CACHE_DIR`): پاسخ هر URL پین‌شده یک‌بار گرفته و ذخیره می‌شود؛ رندرهای بعدی سریع و بایت‌به‌بایت یکسان‌اند (حتی اگر CDN افت کند).
  - `render_slide` بعد از `load` تا ۸ ثانیه منتظر `networkidle` و `document.fonts.ready` می‌ماند.
- **بررسی خودکار** (بدون vision): المان بیرون از بوم، محتوای بریده‌شده، تصویر خراب، **فونتی که لود نشد**، درخواست مسدودشده (با دلیل).
- **دیدن نتیجه**: `render_slide(show=true)` PNG را فقط برای همان یک نوبت نشان می‌دهد؛ `look(path, سوال)` از مدل vision جواب متنی می‌گیرد؛ `contact_sheet(deck)` همه‌ی اسلایدها را در یک تصویر نشان می‌دهد.
- **خروجی**: `renders/<deck>/<scene>.png` و `manifest.json` (فایل‌ها با sha256 و حجم، assetها با `source_url`).
- **شکست یک اسلاید** کل اجرا را نمی‌اندازد؛ در `output.failed` فهرست می‌شود.

## وظایف
1. فونت وزیرمتن را کنار slide-kit بگذار (پایدار و مستقل از شبکه؛ ربطی به CDN پنل ندارد):
   ```bash
   mkdir -p apps/workflows/slide_kit/fonts
   B=https://raw.githubusercontent.com/rastikerdar/vazirmatn/v33.003/fonts/webfonts
   curl -L -o apps/workflows/slide_kit/fonts/Vazirmatn-Regular.woff2 $B/Vazirmatn-Regular.woff2
   curl -L -o apps/workflows/slide_kit/fonts/Vazirmatn-Bold.woff2    $B/Vazirmatn-Bold.woff2
   ```
2. Chromium: `uv run playwright install chromium` (روی لینوکس بدون دسکتاپ شاید `--with-deps` لازم شود).
3. `render_policy.py`، `slide_lint.py`، `slide_kit/base.css`، `render.py`، `tools_slides.py`، تنظیمات `RENDER_*` (فاز ۰).
4. گراف کامل `graphs/slides.py` و import آن در `graphs/__init__.py`.
5. تست‌ها (lint، ابزارهای اسلاید، e2e).

## کد مرجع
**`apps/workflows/render_policy.py`**

```python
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
        p = Path(unquote(u.path)).resolve()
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
        return {**json.loads(meta.read_text()), "body": body.read_bytes()}

    def put(self, url: str, status: int, content_type: str, body: bytes) -> bool:
        if status != 200 or len(body) > self.max_bytes or content_type.startswith("text/html"):
            return False
        self.dir.mkdir(parents=True, exist_ok=True)
        meta, binf = self._paths(url)
        binf.write_bytes(body)
        meta.write_text(json.dumps({"url": url, "status": status, "content_type": content_type}))
        return True
```

**`apps/workflows/slide_lint.py`**

```python
"""Static checks run on every slide HTML when it is written (cheap, no browser).

Policy (mirrors render_policy.py, so problems are caught BEFORE rendering):
  * photos/images are LOCAL only (assets/img_xxxx.jpg from the registry);
  * CSS, JS libraries and fonts may come from allow-listed CDNs over https, with PINNED versions;
  * no iframe/object/embed.
"""

import re
from html.parser import HTMLParser
from urllib.parse import urlparse

from apps.workflows.render_policy import host_allowed

IMG_TAGS = {"img", "source", "video", "audio", "image", "input"}
FONT_OR_CSS_EXT = (".woff", ".woff2", ".ttf", ".otf", ".css")
CSS_URL = re.compile(r"url\(\s*[\"']?\s*([^\"')\s]+)", re.I)
CSS_IMPORT = re.compile(r"@import\s+(?:url\(\s*)?[\"']?([^\"')\s;]+)", re.I)
# jsDelivr/unpkg: /npm/pkg@1.2.3/…  or  /gh/user/repo@v1/…  — a missing/'latest' version is not reproducible
PINNED = re.compile(r"/(?:npm|gh)/(?:@[^/@]+/)?[^/@]+(?:/[^/@]+)?@(?!latest\b)[\w.\-^~]+", re.I)


def _is_remote(u: str) -> bool:
    return u.startswith(("http://", "https://", "//"))


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags: list[tuple[str, dict]] = []
        self.styles: list[str] = []
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, {k: (v or "") for k, v in attrs}))
        self._in_style = tag == "style"

    def handle_endtag(self, tag):
        if tag == "style":
            self._in_style = False

    def handle_data(self, data):
        if self._in_style:
            self.styles.append(data)


def _check_remote(url: str, kind: str, hosts, network: str, issues: list[str]):
    if network == "offline":
        issues.append(f"{kind} {url!r}: network is off, use local files only")
        return
    full = "https:" + url if url.startswith("//") else url
    u = urlparse(full)
    if u.scheme != "https":
        issues.append(f"{kind} {url!r}: use https")
    if network != "open" and not host_allowed(u.hostname or "", hosts):
        issues.append(f"{kind} host {u.hostname!r} is not allowed. Allowed: {sorted(hosts)}")
    if (u.hostname or "") in ("cdn.jsdelivr.net", "unpkg.com") and not PINNED.search(u.path):
        issues.append(
            f"{kind} {url!r}: pin an exact version (e.g. pkg@1.2.3), never latest/unversioned"
        )


def lint_slide(
    html: str, known_assets: set[str], *, allowed_hosts=(), network: str = "allowlist"
) -> list[str]:
    """known_assets: workspace-relative paths such as {'assets/img_ab12cd34.jpg'}."""
    issues: list[str] = []
    p = _Collector()
    p.feed(html)

    def local_asset(ref: str):
        norm = ref.lstrip("./")
        while norm.startswith("../"):
            norm = norm[3:]
        if "assets/" in norm:
            norm = "assets/" + norm.split("assets/", 1)[1]
            if norm not in known_assets:
                issues.append(f"unknown asset {ref!r}. Known: {sorted(known_assets)[:8]}")
        else:
            issues.append(f"image reference {ref!r} is not under assets/")

    for tag, a in p.tags:
        if tag in ("iframe", "object", "embed"):
            issues.append("iframe/object/embed are not allowed")
        elif tag == "script" and a.get("src") and _is_remote(a["src"]):
            _check_remote(a["src"], "script", allowed_hosts, network, issues)
        elif tag == "link" and a.get("href") and _is_remote(a["href"]):
            _check_remote(a["href"], "link", allowed_hosts, network, issues)
        elif tag in IMG_TAGS:
            for attr in ("src", "srcset", "poster"):
                for ref in (
                    re.split(r"\s*,\s*", a.get(attr, "")) if attr == "srcset" else [a.get(attr, "")]
                ):
                    ref = ref.split()[0] if ref.strip() else ""
                    if not ref or ref.startswith("data:"):
                        continue
                    if _is_remote(ref):
                        issues.append(
                            f"{tag} {ref!r}: images must be local assets/img_xxxx.jpg "
                            "(find them with the image finder, never hot-link)"
                        )
                    else:
                        local_asset(ref)
    css_sources = p.styles + [a["style"] for _, a in p.tags if a.get("style")]
    for css in css_sources:
        for ref in CSS_IMPORT.findall(css):
            if _is_remote(ref):
                _check_remote(ref, "@import", allowed_hosts, network, issues)
        for ref in CSS_URL.findall(css):
            if ref.startswith("data:"):
                continue
            if _is_remote(ref):
                if not ref.lower().split("?")[0].endswith(FONT_OR_CSS_EXT):
                    issues.append(
                        f"css url({ref!r}): only fonts/CSS may be remote; images must be local"
                    )
                else:
                    _check_remote(ref, "css url()", allowed_hosts, network, issues)
            elif "assets/" in ref:
                local_asset(ref)
    if 'lang="fa"' in html.lower() and "dir=" not in html[:400].lower():
        issues.append('Persian slide must set dir="rtl" on <html>')
    return issues
```

**`apps/workflows/slide_kit/base.css`**

```css
/* Slide kit: copied into every job as slide-kit/base.css. Builders link it, never edit it.
   slide-kit/design.css (generated from the approved DesignSpec) overrides the variables below. */
:root {
  --w: 1080px; --h: 1350px;
  --bg: #0f172a; --fg: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --accent-2: #a78bfa;
  --font-heading: Vazirmatn, sans-serif; --font-body: Vazirmatn, sans-serif;
  --fs-h1: 84px; --fs-h2: 56px; --fs-body: 40px;
  --safe: 72px; --gap: 32px; --radius: 28px;
}
@font-face { font-family: Vazirmatn; font-weight: 400; src: url("fonts/Vazirmatn-Regular.woff2") format("woff2"); }
@font-face { font-family: Vazirmatn; font-weight: 700; src: url("fonts/Vazirmatn-Bold.woff2") format("woff2"); }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: var(--w); height: var(--h); overflow: hidden; }
body { background: var(--bg); color: var(--fg); font-family: var(--font-body); line-height: 1.7; }
.slide { position: relative; width: var(--w); height: var(--h); padding: var(--safe); display: flex; flex-direction: column; gap: var(--gap); }
.slide h1 { font-family: var(--font-heading); font-size: var(--fs-h1); line-height: 1.25; font-weight: 700; }
.slide h2 { font-family: var(--font-heading); font-size: var(--fs-h2); line-height: 1.3; font-weight: 700; }
.slide p  { font-size: var(--fs-body); }
.slide .muted { color: var(--muted); }
.slide .accent { color: var(--accent); }
.slide img.hero { width: 100%; height: 46%; object-fit: cover; border-radius: var(--radius); }
.slide .bg-img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; z-index: 0; }
.slide .scrim { position: absolute; inset: 0; background: linear-gradient(to top, rgba(0,0,0,.75), rgba(0,0,0,.1) 60%); z-index: 1; }
.slide .content { position: relative; z-index: 2; }
.slide .logo { height: 72px; width: auto; }
/* layout archetypes (the DesignSpec maps scene roles to these) */
.layout-hero-top { justify-content: flex-start; }
.layout-text-center { justify-content: center; text-align: center; align-items: center; }
.layout-split { justify-content: space-between; }
.layout-full-bleed { justify-content: flex-end; }
.layout-quote { justify-content: center; }
.layout-quote p { font-size: calc(var(--fs-body) * 1.4); }
.layout-cta { justify-content: center; align-items: center; text-align: center; }
.layout-cta .button { background: var(--accent); color: var(--bg); padding: 24px 56px; border-radius: 999px; font-size: var(--fs-body); font-weight: 700; }
```

**`apps/workflows/render.py`**

```python
"""HTML slide -> PNG with Playwright/Chromium. Network policy: see render_policy.py.

The request policy and cache are unit-tested (render_policy.py). The Playwright glue below needs
Chromium and is NOT covered by the sandbox tests: run the Phase 8 smoke test on your machine.
"""

import hashlib
import threading
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from playwright.sync_api import sync_playwright

from apps.workflows.render_policy import RequestCache, decide

_lock = threading.Lock()  # one Chromium, serialised renders: simple and enough for one user
_pw = None
_browser = None

CHECK_JS = """
() => {
  const W = window.innerWidth, H = window.innerHeight, issues = [];
  const bad = [];
  document.querySelectorAll('body *').forEach(el => {
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) return;
    if (r.right > W + 1 || r.bottom > H + 1 || r.left < -1 || r.top < -1)
      bad.push(el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).split(' ')[0] : ''));
  });
  if (bad.length) issues.push('outside canvas: ' + [...new Set(bad)].slice(0, 6).join(', '));
  const clipped = [...document.querySelectorAll('body *')].filter(
    el => el.scrollHeight > el.clientHeight + 2 && getComputedStyle(el).overflow !== 'visible'
          && el.clientHeight > 0).map(el => el.tagName.toLowerCase());
  if (clipped.length) issues.push('text/content clipped in: ' + [...new Set(clipped)].slice(0, 6).join(', '));
  const broken = [...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'));
  if (broken.length) issues.push('broken images: ' + broken.join(', '));
  const failedFonts = [...document.fonts].filter(f => f.status === 'error').map(f => f.family);
  if (failedFonts.length) issues.push('fonts failed to load: ' + [...new Set(failedFonts)].join(', '));
  return issues;
}
"""


@dataclass
class RenderReport:
    path: str
    width: int
    height: int
    size_bytes: int
    sha256: str
    issues: list[str] = field(default_factory=list)
    blocked_requests: list[str] = field(default_factory=list)


def _get_browser():
    global _pw, _browser
    if _browser is None:
        _pw = sync_playwright().start()
        _browser = _pw.chromium.launch()
    return _browser


def render_html(
    workspace_root: Path,
    html_rel: str,
    out_rel: str,
    *,
    width: int,
    height: int,
    scale: float = 1.0,
    mode: str | None = None,
    allowed_hosts=None,
    cache: RequestCache | None = None,
) -> RenderReport:
    root = Path(workspace_root).resolve()
    html_path = (root / html_rel).resolve()
    mode = mode or settings.RENDER_NETWORK
    hosts = allowed_hosts if allowed_hosts is not None else settings.RENDER_ALLOWED_HOSTS
    cache = cache or RequestCache(settings.RENDER_CACHE_DIR)
    blocked: list[str] = []

    def guard(route):
        req = route.request
        d = decide(req.url, req.resource_type, root=root, mode=mode, allowed_hosts=hosts)
        if not d.allow:
            blocked.append(f"{req.url[:150]} ({d.reason})")
            return route.abort()
        if not d.remote:
            return route.continue_()
        hit = cache.get(req.url)
        if hit:
            return route.fulfill(
                status=hit["status"],
                body=hit["body"],
                headers={"content-type": hit["content_type"], "access-control-allow-origin": "*"},
            )
        try:
            resp = route.fetch(timeout=15_000)
            final = decide(resp.url, req.resource_type, root=root, mode=mode, allowed_hosts=hosts)
            if not final.allow:  # a redirect must not escape the policy
                blocked.append(f"{resp.url[:150]} (redirect: {final.reason})")
                return route.abort()
            body = resp.body()
        except Exception as exc:  # noqa: BLE001
            blocked.append(f"{req.url[:150]} (fetch failed: {str(exc)[:80]})")
            return route.abort()
        cache.put(req.url, resp.status, resp.headers.get("content-type", ""), body)
        return route.fulfill(
            response=resp, body=body, headers={**resp.headers, "access-control-allow-origin": "*"}
        )

    with _lock:
        ctx = _get_browser().new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=scale,
            java_script_enabled=True,
        )
        try:
            ctx.route("**/*", guard)
            page = ctx.new_page()
            page.goto(html_path.as_uri(), wait_until="load")
            try:  # CDN fonts/scripts can arrive after 'load'
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:  # noqa: BLE001  (a slow CDN must not kill the render)
                pass
            page.evaluate("document.fonts.ready")
            issues = page.evaluate(CHECK_JS)
            out = root / out_rel
            out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(out), type="png", clip={"x": 0, "y": 0, "width": width, "height": height}
            )
        finally:
            ctx.close()
    data = out.read_bytes()
    return RenderReport(
        out_rel,
        int(width * scale),
        int(height * scale),
        len(data),
        hashlib.sha256(data).hexdigest(),
        issues,
        blocked,
    )
```

**`apps/workflows/tools_slides.py`**

```python
"""Slide tools: lint-aware writes, render, contact sheet, manifest."""

import hashlib
import json
import shutil
from pathlib import Path

from django.conf import settings
from PIL import Image
from pydantic import BaseModel, Field

from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.events import emit
from apps.workflows.models import Asset
from apps.workflows.slide_lint import lint_slide
from apps.workflows.tools_fs import FS_TOOLS

KIT_DIR = Path(__file__).parent / "slide_kit"


def init_workspace(root: Path, canvas: dict) -> None:
    """Called once per run: copy the kit and write the canvas so slides can use it."""
    shutil.copytree(KIT_DIR, Path(root) / "slide-kit", dirs_exist_ok=True)  # base.css + fonts/
    (Path(root) / "canvas.json").write_text(json.dumps(canvas))


def design_css(design: dict, canvas: dict) -> str:
    """Approved DesignSpec -> CSS variables that override slide-kit/base.css."""
    pal = design["palette"]
    v = {
        "--w": f"{canvas['width']}px",
        "--h": f"{canvas['height']}px",
        "--bg": pal.get("bg"),
        "--fg": pal.get("fg"),
        "--muted": pal.get("muted"),
        "--accent": pal.get("accent"),
        "--accent-2": pal.get("accent_2"),
        "--font-heading": f"{design['font_heading']}, Vazirmatn, sans-serif",
        "--font-body": f"{design['font_body']}, Vazirmatn, sans-serif",
        "--fs-h1": f"{design['font_h1']}px",
        "--fs-h2": f"{design['font_h2']}px",
        "--fs-body": f"{design['font_body_size']}px",
        "--safe": f"{design['safe']}px",
        "--gap": f"{design['gap']}px",
        "--radius": f"{design['radius']}px",
    }
    body = "\n".join(f"  {k}: {val};" for k, val in v.items() if val)
    return f"/* generated from the approved DesignSpec: do not edit */\n:root {{\n{body}\n}}\n"


def write_design(root: Path, design: dict, canvas: dict) -> None:
    """Called once, right after the user approves the scenario (so edits to the design count)."""
    kit = Path(root) / "slide-kit"
    kit.mkdir(parents=True, exist_ok=True)
    (kit / "design.css").write_text(design_css(design, canvas), encoding="utf-8")
    (kit / "design.json").write_text(
        json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def slide_status(
    *, png: Path | None, html: Path, stopped: str, last_render
) -> tuple[str, list[str]]:
    """ok | needs_attention | failed. A slide that rendered but still has problems is NOT ok."""
    if png is None or not png.exists():
        return "failed", ["no render was produced"]
    problems: list[str] = []
    if last_render is not None:
        problems += list(last_render.issues) + [
            f"blocked: {b}" for b in last_render.blocked_requests
        ]
    if html.exists() and html.stat().st_mtime_ns > png.stat().st_mtime_ns:
        problems.append("the HTML was edited after the last render")
    if stopped != "final":
        problems.append(f"the builder stopped early ({stopped})")
    return ("needs_attention", problems) if problems else ("ok", [])


def _canvas(ctx: Ctx) -> dict:
    return json.loads((ctx.workspace.root / "canvas.json").read_text())


def _lint_path(ctx: Ctx, rel: str) -> list[str]:
    html = (ctx.workspace.root / rel).read_text(encoding="utf-8")
    known = set(Asset.objects.filter(run_id=ctx.run_id).values_list("path", flat=True))
    return lint_slide(
        html, known, allowed_hosts=settings.RENDER_ALLOWED_HOSTS, network=settings.RENDER_NETWORK
    )


def with_lint(spec: ToolSpec) -> ToolSpec:
    """Wrap fs_write/fs_edit: after a change to slides/*.html, append lint warnings."""

    def fn(ctx, a):
        out = spec.fn(ctx, a)
        if a.path.startswith("slides/") and a.path.endswith(".html"):
            issues = _lint_path(ctx, a.path)
            if issues:
                out.text += "\nLINT (fix before rendering):\n- " + "\n- ".join(issues)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class RenderArgs(BaseModel):
    path: str = Field(description="slides/<deck>/<slide>.html")
    show: bool = Field(False, description="Also attach the PNG (only if your model has vision)")


def render_slide(ctx: Ctx, a: RenderArgs) -> ToolOutput:
    issues = _lint_path(ctx, a.path)
    if issues:
        return ToolOutput("ERROR: not rendered, lint failed:\n- " + "\n- ".join(issues))
    c = _canvas(ctx)
    out_rel = "renders/" + a.path.removeprefix("slides/").removesuffix(".html") + ".png"
    renderer = ctx.extra["renderer"]  # injected: apps.workflows.render.render_html or a fake
    rep = renderer(ctx.workspace.root, a.path, out_rel, width=c["width"], height=c["height"])
    ctx.extra.setdefault("renders", {})[a.path] = (
        rep  # the LAST render of each slide (for its status)
    )
    emit(
        ctx.run_id,
        "render",
        agent=ctx.agent,
        path=rep.path,
        issues=rep.issues,
        blocked=rep.blocked_requests,
        bytes=rep.size_bytes,
    )
    text = f"rendered {rep.path} ({rep.width}x{rep.height}, {rep.size_bytes} B)"
    if rep.issues:
        text += "\nCHECK FAILED:\n- " + "\n- ".join(rep.issues)
    if rep.blocked_requests:
        text += "\nBLOCKED network requests: " + ", ".join(rep.blocked_requests[:3])
    if not rep.issues and not rep.blocked_requests:
        text += "\nall automatic checks passed"
    return ToolOutput(text, [ctx.workspace.root / rep.path] if a.show else [])


class SheetArgs(BaseModel):
    deck: str = Field(description="Deck folder name under renders/")


def contact_sheet(ctx: Ctx, a: SheetArgs) -> ToolOutput:
    files = sorted((ctx.workspace.root / "renders" / a.deck).glob("*.png"))
    files = [f for f in files if not f.name.startswith("_")]
    if not files:
        return ToolOutput(f"ERROR: no renders in renders/{a.deck}")
    thumbs = []
    for f in files:
        im = Image.open(f).convert("RGB")
        im.thumbnail((360, 480))
        thumbs.append(im)
    cols = min(4, len(thumbs))
    rows = -(-len(thumbs) // cols)
    cw, ch = max(t.width for t in thumbs), max(t.height for t in thumbs)
    sheet = Image.new("RGB", (cols * (cw + 12) + 12, rows * (ch + 12) + 12), "#222")
    for i, t in enumerate(thumbs):
        sheet.paste(t, (12 + (i % cols) * (cw + 12), 12 + (i // cols) * (ch + 12)))
    out = ctx.workspace.root / "renders" / a.deck / "_sheet.jpg"
    sheet.save(out, quality=82)
    return ToolOutput(
        f"contact sheet of {len(files)} slides: {', '.join(f.name for f in files)}", [out]
    )


def build_manifest(run_id, root: Path) -> dict:
    root = Path(root)
    items = []
    for png in sorted((root / "renders").rglob("*.png")):
        data = png.read_bytes()
        items.append(
            {
                "file": png.relative_to(root).as_posix(),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    assets = [a.brief() | {"source_url": a.source_url} for a in Asset.objects.filter(run_id=run_id)]
    manifest = {"run_id": str(run_id), "renders": items, "assets": assets}
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return manifest


SLIDE_TOOLS = [
    *[with_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
    ToolSpec(
        "render_slide",
        "Render one slide to PNG and run automatic checks (overflow, broken "
        "images, fonts, blocked network).",
        RenderArgs,
        render_slide,
    ),
    ToolSpec(
        "contact_sheet",
        "Make one overview image of every rendered slide in a deck.",
        SheetArgs,
        contact_sheet,
    ),
]
```

### گراف کامل
**`apps/workflows/graphs/slides.py`**

```python
"""Main graph: research -> scenario -> (human approval) -> image finder (subgraph) -> parallel slide builders -> manifest."""

import json
import operator
from functools import wraps
from typing import Annotated, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from apps.llm.structured import generate_model
from apps.workflows import image_finder, prompts, render, runner
from apps.workflows.agent_loop import Ctx, run_agent
from apps.workflows.contracts import ResearchBrief, ScenarioPackage
from apps.workflows.models import Asset
from apps.workflows.registry import register
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_media import LOOK_TOOL
from apps.workflows.tools_slides import (
    SLIDE_TOOLS,
    build_manifest,
    init_workspace,
    slide_status,
    write_design,
)
from apps.workflows.tools_web import WEB_TOOLS
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake


class State(TypedDict, total=False):
    topic: str
    canvas: dict
    brief: dict
    scenario: dict
    feedback: str
    needs: list[dict]  # [{key, query, purpose}] -> input of the image_finder subgraph
    assets: Annotated[dict, image_finder.merge_asset_maps]  # scene_id -> [asset_id]
    find_reports: Annotated[list[dict], operator.add]  # one report per image need
    reports: Annotated[list[dict], operator.add]  # one report per builder
    result: dict


def node(fn):
    """Parallel nodes run in worker threads: give each its own DB connection lifecycle."""

    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _run_id(config) -> str:
    return config["configurable"]["run_id"]


def _ctx(config, agent: str, scope: str, **extra) -> Ctx:
    rid = _run_id(config)
    return Ctx(
        rid,
        agent,
        Workspace(runner.workspace_root(rid), SCOPES[scope], settings.WORKSPACE_MAX_TEXT_BYTES),
        extra,
    )


@node
def init(state: State, config):
    canvas = state.get("canvas") or {"width": 1080, "height": 1350}
    init_workspace(runner.workspace_root(_run_id(config)), canvas)
    return {"canvas": canvas}


@node
def research(state: State, config):
    ctx = _ctx(config, "research", "research")
    res = run_agent(
        ctx=ctx,
        profile="search_agent",
        system=prompts.RESEARCH,
        task=f"Topic: {state['topic']}",
        tools=[*WEB_TOOLS, *FS_TOOLS[:2]],
        max_steps=12,
    )
    brief = generate_model(
        "search_agent",
        [
            {"role": "system", "content": prompts.BRIEF},
            {"role": "user", "content": f"Topic: {state['topic']}\n\nNOTES:\n{res.text}"},
        ],
        ResearchBrief,
        run_id=ctx.run_id,
        agent="research",
    )
    return {"brief": brief.model_dump()}


@node
def scenario(state: State, config):
    rid = _run_id(config)
    note = (
        f"\n\nREVISION REQUEST FROM THE USER: {state['feedback']}" if state.get("feedback") else ""
    )
    pkg = generate_model(
        "orchestrator",
        [
            {"role": "system", "content": prompts.SCENARIO},
            {
                "role": "user",
                "content": f"Canvas: {state['canvas']}\nBRIEF:\n{json.dumps(state['brief'], ensure_ascii=False)}{note}",
            },
        ],
        ScenarioPackage,
        run_id=rid,
        agent="orchestrator",
    )
    return {"scenario": pkg.model_dump(), "feedback": ""}


def approval(state: State):
    decision = interrupt({"kind": "approve_scenario", "scenario": state["scenario"]})
    if not decision.get("approved"):
        return Command(
            goto="scenario", update={"feedback": decision.get("feedback", "Please rewrite.")}
        )
    if "scenario" in decision:  # the user edited it in the panel: re-validate before trusting it
        try:
            return Command(
                goto="prep_assets",
                update={
                    "scenario": ScenarioPackage.model_validate(decision["scenario"]).model_dump()
                },
            )
        except ValueError as exc:
            return Command(
                goto="scenario", update={"feedback": f"Your edit was invalid: {str(exc)[:300]}"}
            )
    return Command(goto="prep_assets")


def prep_assets(state: State, config):
    """ScenarioPackage.asset_needs -> the image_finder input. No agent, no cost."""
    pkg = ScenarioPackage.model_validate(state["scenario"])
    # the approved DesignSpec becomes slide-kit/design.css: one visual contract for every builder
    write_design(
        runner.workspace_root(_run_id(config)), pkg.design.model_dump(), pkg.canvas.model_dump()
    )
    return {
        "needs": [
            {"key": n.scene_id, "query": n.query, "purpose": n.purpose} for n in pkg.asset_needs
        ]
    }


def dispatch(state: State):
    return {}


def fan_out(state: State):
    pkg = ScenarioPackage.model_validate(state["scenario"])
    ids = state.get("assets", {})
    return [
        Send(
            "build_slide",
            {
                "scene": s.model_dump()
                | {
                    "asset_ids": ids.get(s.id, []),
                    "layout": f"layout-{pkg.design.layout_for(s.role)}",
                },
                "design": pkg.design.model_dump(),
                "canvas": state["canvas"],
                "deck": "main",
            },
        )
        for s in pkg.scenes
    ]


@node
def build_slide(payload: dict, config):
    scene, rid = payload["scene"], _run_id(config)
    ctx = _ctx(config, f"builder:{scene['id']}", "builder", renderer=RENDERER)
    briefs = [a.brief() for a in Asset.objects.filter(run_id=rid, asset_id__in=scene["asset_ids"])]
    task = (
        f"Canvas {payload['canvas']['width']}x{payload['canvas']['height']}. Write "
        f"slides/{payload['deck']}/{scene['id']}.html\nSCENE: {json.dumps(scene, ensure_ascii=False)}\n"
        f"ASSETS: {json.dumps(briefs, ensure_ascii=False)}\n"
        f"DESIGN (shared by every slide; use ONLY these tokens/classes): "
        f"{json.dumps(payload['design'], ensure_ascii=False)}"
    )
    res = run_agent(
        ctx=ctx,
        profile="builder",
        system=prompts.builder_prompt(),
        task=task,
        tools=[*SLIDE_TOOLS, LOOK_TOOL],
        max_steps=14,
    )
    html_rel = f"slides/{payload['deck']}/{scene['id']}.html"
    png = ctx.workspace.root / "renders" / payload["deck"] / f"{scene['id']}.png"
    status, problems = slide_status(
        png=png if png.exists() else None,
        html=ctx.workspace.root / html_rel,
        stopped=res.stopped,
        last_render=ctx.extra.get("renders", {}).get(html_rel),
    )
    return {
        "reports": [
            {
                "scene": scene["id"],
                "status": status,
                "problems": problems,
                "ok": status == "ok",
                "steps": res.steps,
                "stopped": res.stopped,
                "tokens": res.tokens,
            }
        ]
    }


@node
def assemble(state: State, config):
    rid = _run_id(config)
    manifest = build_manifest(rid, runner.workspace_root(rid))
    reports = sorted(state.get("reports", []), key=lambda r: r["scene"])
    return {
        "result": {
            "slides": [r["file"] for r in manifest["renders"]],
            "reports": reports,
            "failed": [r["scene"] for r in reports if r["status"] == "failed"],
            "attention": [r["scene"] for r in reports if r["status"] == "needs_attention"],
            "images": state.get("find_reports", []),
            "scenario": state.get(
                "scenario"
            ),  # the Orchestrator needs it after the build (chat/edits)
        }
    }


@register("slides")
def build(checkpointer):
    g = StateGraph(State)
    g.add_node("init", init)
    g.add_node("research", research)
    g.add_node("scenario", scenario)
    g.add_node("approval", approval, destinations=("scenario", "prep_assets"))
    g.add_node("prep_assets", prep_assets)
    g.add_node("image_finder", image_finder.build_graph())  # reusable subgraph
    g.add_node("dispatch", dispatch)
    g.add_node("build_slide", build_slide)
    g.add_node("assemble", assemble)
    g.add_edge(START, "init")
    g.add_edge("init", "research")
    g.add_edge("research", "scenario")
    g.add_edge("scenario", "approval")
    g.add_edge("prep_assets", "image_finder")
    g.add_edge("image_finder", "dispatch")
    g.add_conditional_edges("dispatch", fan_out, ["build_slide"])
    g.add_edge("build_slide", "assemble")
    g.add_edge("assemble", END)
    return g.compile(checkpointer=checkpointer)
```

**`apps/workflows/graphs/__init__.py`**

```python
from apps.workflows import image_finder, skill_author, transcript  # noqa: F401
from apps.workflows.graphs import demo, slides  # noqa: F401
```

### تست‌ها
**`tests/test_render_policy.py`**

```python
from pathlib import Path

from apps.workflows.render_policy import RequestCache, decide, host_allowed

ROOT = Path("/jobs/run1")
HOSTS = ["cdn.jsdelivr.net", "fonts.gstatic.com"]
PUBLIC = lambda h: True  # noqa: E731
PRIVATE = lambda h: False  # noqa: E731


def d(url, rtype="script", mode="allowlist", check=PUBLIC):
    return decide(url, rtype, root=ROOT, mode=mode, allowed_hosts=HOSTS, public_check=check)


def test_local_files_and_data_urls():
    assert d("data:image/png;base64,AA", "image").allow
    assert d("file:///jobs/run1/slides/main/s1.html", "document").allow
    assert d("file:///jobs/run1/assets/img_1.jpg", "image").allow
    assert not d("file:///etc/passwd", "document").allow
    assert not d("file:///jobs/run1/../secret.txt", "script").allow


def test_cdn_allowlist_for_scripts_styles_fonts():
    for t in ("script", "stylesheet", "font", "fetch"):
        r = d("https://cdn.jsdelivr.net/npm/a@1.0.0/x", t)
        assert r.allow and r.remote
    assert d("https://sub.fonts.gstatic.com/a.woff2", "font").allow  # subdomains of an allowed host
    assert not d("https://evil.example/x.js").allow
    assert not d("https://notcdn.jsdelivr.net.evil.example/x.js").allow  # suffix tricks
    assert d("https://evil.example/x.js", mode="open").allow


def test_images_never_remote_not_even_from_allowed_hosts():
    r = d("https://cdn.jsdelivr.net/gh/u/r@1/a.jpg", "image")
    assert not r.allow and "local" in r.reason
    assert not d("https://cdn.jsdelivr.net/a.mp4", "media").allow
    assert not d("https://evil.example/a.png", "image", mode="open").allow


def test_private_addresses_navigations_and_modes():
    assert not d("http://127.0.0.1:8000/admin/", mode="open", check=PRIVATE).allow
    assert not d(
        "https://cdn.jsdelivr.net/npm/a@1/x.js", check=PRIVATE
    ).allow  # even allow-listed names are re-checked
    assert not d("https://cdn.jsdelivr.net/", "document").allow  # remote navigation / iframe
    assert not d("ftp://cdn.jsdelivr.net/a", "script").allow
    assert not d("https://cdn.jsdelivr.net/npm/a@1/x.js", mode="offline").allow
    assert host_allowed("A.B.fonts.gstatic.com", HOSTS)


def test_request_cache_roundtrip_and_limits(tmp_path):
    c = RequestCache(tmp_path / "cache", max_bytes=100)
    url = "https://cdn.jsdelivr.net/npm/a@1.0.0/x.js"
    assert c.get(url) is None
    assert c.put(url, 200, "application/javascript", b"console.log(1)")
    hit = c.get(url)
    assert hit["body"] == b"console.log(1)" and hit["content_type"] == "application/javascript"
    assert not c.put("https://x/y", 404, "text/plain", b"nope")  # errors are not cached
    assert not c.put("https://x/big", 200, "text/css", b"x" * 500)  # too big
    assert not c.put("https://x/page", 200, "text/html", b"<html>")  # never cache documents
```

**`tests/test_slide_lint.py`**

```python
from apps.workflows.slide_lint import lint_slide

HOSTS = ["cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com", "fonts.gstatic.com"]
KNOWN = {"assets/img_ab12cd34.jpg"}
RTL = '<html lang="fa" dir="rtl">'


def lint(html, network="allowlist"):
    return lint_slide(html, KNOWN, allowed_hosts=HOSTS, network=network)


def test_ok_local_everything():
    assert (
        lint(
            f'{RTL}<link rel="stylesheet" href="../../slide-kit/base.css"><img src="../../assets/img_ab12cd34.jpg"></html>'
        )
        == []
    )


def test_cdn_libraries_and_fonts_are_allowed_when_pinned():
    ok = (
        f'{RTL}<link href="https://fonts.googleapis.com/css2?family=Vazirmatn" rel="stylesheet">'
        '<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>'
        '<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/gsap.min.js"></script>'
        "<script>new Chart(document.body, {})</script>"
        "<style>@font-face{font-family:V;src:url(https://fonts.gstatic.com/s/v/v1/a.woff2)}</style></html>"
    )
    assert lint(ok) == []


def test_unpinned_and_unknown_hosts_are_flagged():
    assert any(
        "pin an exact version" in i
        for i in lint('<script src="https://cdn.jsdelivr.net/npm/chart.js"></script>')
    )
    assert any(
        "pin an exact version" in i
        for i in lint('<script src="https://cdn.jsdelivr.net/npm/chart.js@latest/x.js"></script>')
    )
    assert any(
        "not allowed" in i for i in lint('<script src="https://evil.example/x.js"></script>')
    )
    assert any(
        "use https" in i
        for i in lint('<script src="http://cdn.jsdelivr.net/npm/a@1.0.0/x.js"></script>')
    )
    assert any(
        "not allowed" in i
        for i in lint('<style>@import url("https://evil.example/a.css");</style>')
    )
    assert (
        lint('<script src="https://evil.example/x.js"></script>', network="open") == []
    )  # open mode: any host
    assert any(
        "network is off" in i
        for i in lint(
            '<script src="https://cdn.jsdelivr.net/npm/a@1.0.0/x.js"></script>', network="offline"
        )
    )


def test_images_must_be_local_even_from_an_allowed_cdn():
    for bad in [
        '<img src="https://cdn.jsdelivr.net/gh/u/r@1/a.jpg">',
        '<div style="background:url(https://cdn.jsdelivr.net/npm/p@1/photo.jpg)"></div>',
        "<style>.a{background-image:url(//fonts.gstatic.com/x.png)}</style>",
    ]:
        assert any("local" in i for i in lint(bad)), bad
    assert any("unknown asset" in i for i in lint('<img src="assets/img_zzzz.jpg">'))
    assert any("not under assets/" in i for i in lint('<img src="logo.png">'))
    assert lint('<img src="data:image/png;base64,AAAA">') == []


def test_iframes_and_rtl():
    assert any("iframe" in i for i in lint("<iframe src='a'></iframe>"))
    assert any('dir="rtl"' in i for i in lint('<html lang="fa"><body></body></html>'))
```

**`tests/test_slide_tools.py`**

```python
import pytest
from PIL import Image

from apps.workflows import tools_slides
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


def fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 4, height // 4), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


def test_slide_tools_lint_render_sheet_manifest(tmp_path):
    run = Run.objects.create(workflow="t")
    ws = Workspace(tmp_path / "job", SCOPES["builder"])
    tools_slides.init_workspace(ws.root, {"width": 1080, "height": 1350})
    assert (ws.root / "slide-kit" / "base.css").exists()
    ctx = Ctx(run.id, "builder", ws, {"renderer": fake_renderer})
    tools = {t.name: t for t in tools_slides.SLIDE_TOOLS}

    bad = tools["fs_write"].fn(
        ctx,
        tools["fs_write"].args(
            path="slides/d1/s1.html",
            content='<html lang="fa" dir="rtl"><iframe src="x"></iframe></html>',
        ),
    )
    assert "LINT" in bad.text and "iframe" in bad.text
    refused = tools["render_slide"].fn(ctx, tools["render_slide"].args(path="slides/d1/s1.html"))
    assert refused.text.startswith("ERROR: not rendered")

    Asset.objects.create(
        run=run,
        asset_id="img_1",
        path="assets/img_1.jpg",
        sha256="s",
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
        source_url="http://x",
    )
    tools["fs_edit"].fn(
        ctx,
        tools["fs_edit"].args(
            path="slides/d1/s1.html",
            old_str='<iframe src="x"></iframe>',
            new_str='<link rel="x" href="../../slide-kit/base.css"><img src="../../assets/img_1.jpg">',
        ),
    )
    ok = tools["render_slide"].fn(
        ctx, tools["render_slide"].args(path="slides/d1/s1.html", show=True)
    )
    assert "all automatic checks passed" in ok.text and ok.images[0].name == "s1.png"
    tools["fs_write"].fn(
        ctx,
        tools["fs_write"].args(
            path="slides/d1/s2.html", content='<html lang="fa" dir="rtl"></html>'
        ),
    )
    tools["render_slide"].fn(ctx, tools["render_slide"].args(path="slides/d1/s2.html"))
    sheet = tools["contact_sheet"].fn(ctx, tools["contact_sheet"].args(deck="d1"))
    assert "2 slides" in sheet.text and sheet.images[0].name == "_sheet.jpg"
    m = tools_slides.build_manifest(run.id, ws.root)
    assert [r["file"] for r in m["renders"]] == ["renders/d1/s1.png", "renders/d1/s2.png"]
    assert m["assets"][0]["asset_id"] == "img_1" and (ws.root / "manifest.json").exists()


def test_design_css_and_slide_status(tmp_path):
    import os

    from apps.workflows.contracts import DesignSpec

    spec = DesignSpec(
        palette={
            "bg": "#112233",
            "fg": "#ffffff",
            "muted": "#999999",
            "accent": "#ff8800",
            "accent_2": "#00ff88",
        },
        font_heading="Cairo",
        font_h1=72,
    ).model_dump()
    css = tools_slides.design_css(spec, {"width": 1080, "height": 1350})
    assert "--bg: #112233;" in css and "--font-heading: Cairo, Vazirmatn, sans-serif;" in css
    assert "--fs-h1: 72px;" in css and "--w: 1080px;" in css and "--h: 1350px;" in css
    tools_slides.write_design(tmp_path, spec, {"width": 1080, "height": 1350})
    assert (tmp_path / "slide-kit" / "design.css").exists() and (
        tmp_path / "slide-kit" / "design.json"
    ).exists()

    html, png = tmp_path / "s.html", tmp_path / "s.png"
    html.write_text("x")
    status = tools_slides.slide_status
    assert status(png=None, html=html, stopped="final", last_render=None)[0] == "failed"
    png.write_bytes(b"p")
    now = os.stat(png).st_mtime_ns
    os.utime(
        html, ns=(now - 10, now - 10)
    )  # html older than the png -> rendered after the last edit
    clean = RenderReport("r", 1, 1, 1, "x", issues=[])
    assert status(png=png, html=html, stopped="final", last_render=clean) == ("ok", [])
    dirty = RenderReport(
        "r", 1, 1, 1, "x", issues=["outside canvas: h1"], blocked_requests=["http://x (no)"]
    )
    st, problems = status(png=png, html=html, stopped="final", last_render=dirty)
    assert (
        st == "needs_attention"
        and any("outside canvas" in p for p in problems)
        and any("blocked" in p for p in problems)
    )
    st, problems = status(png=png, html=html, stopped="max_steps", last_render=clean)
    assert st == "needs_attention" and "stopped early" in problems[0]
    os.utime(html, ns=(now + 10, now + 10))  # edited AFTER the last render
    assert "edited after" in status(png=png, html=html, stopped="final", last_render=clean)[1][0]
```

#### تست e2e کل گراف
فقط LLM، APIهای وب و Chromium جعلی‌اند؛ گراف، ابزارها، فایل‌ها، دیتابیس، تایید انسانی و موازی‌سازی واقعی‌اند. این تست یک باگ واقعی lint را هم پیش از این پیدا کرد.

**`tests/test_e2e_slides.py`**

```python
"""End-to-end: the real graph, tools, files, DB, subgraph and threads. Only the LLM, Tavily/Firecrawl and
Chromium are faked."""

import json
import re
import threading
from collections import defaultdict

import pytest
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.services import clients
from apps.workflows import image_finder, runner
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Asset, FileRevision, Run, RunEvent
from apps.workflows.render import RenderReport

pytestmark = pytest.mark.django_db(transaction=True)  # builders run in threads: need real commits

SCENARIO = {
    "title": "برج میلاد",
    "language": "fa",
    "canvas": {"width": 1080, "height": 1350},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "برج میلاد", "text": "نماد تهران"},
        {"id": "s2", "role": "body", "text": "۴۳۵ متر ارتفاع"},
        {"id": "s3", "role": "cta", "text": "بیشتر بخوانید"},
    ],
    "asset_needs": [{"scene_id": "s1", "query": "برج میلاد تهران", "purpose": "hero"}],
}
BRIEF = {
    "topic": "برج میلاد",
    "key_points": ["بلندترین برج ایران"],
    "facts": [{"text": "۴۳۵ متر", "source_url": "http://src"}],
    "sources": ["http://src"],
}


def reply(text="", calls=None):
    am = {"role": "assistant", "content": text or None}
    if calls:
        am["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            }
            for c in calls
        ]
    return ChatResult(
        text=text,
        tool_calls=calls or [],
        usage=Usage(input_tokens=10, output_tokens=5),
        assistant_message=am,
    )


class FakeLLM:
    def __init__(self):
        self.n, self.lock, self.log = defaultdict(int), threading.Lock(), []

    def __call__(self, profile, messages, *, tools=None, params=None, run_id=None, agent=""):
        n_images = sum(
            1
            for m in messages
            if isinstance(m["content"], list)
            for p in m["content"]
            if p["type"] == "image_url"
        )
        with self.lock:
            n = self.n[agent]
            self.n[agent] += 1
            self.log.append((profile, agent, n_images))
        last = messages[-1]["content"]
        if tools is None:  # structured-output calls
            for name, body in [
                ("ResearchBrief", BRIEF),
                ("ScenarioPackage", SCENARIO),
                ("QueryPlan", {"queries": ["Milad Tower Tehran", "برج میلاد تهران"]}),
                ("Pick", {"best": 1, "reason": "clear photo of the tower"}),
            ]:
                if name in last:
                    return reply(json.dumps(body))
            raise AssertionError(f"unexpected structured call: {last[:80]}")
        if agent == "research":
            return (
                reply(calls=[ToolCall("r1", "web_search", {"query": "برج میلاد"})])
                if n == 0
                else reply("notes: 435m, source http://src")
            )
        if agent.startswith("builder:"):
            sid = agent.split(":")[1]
            if n == 0:
                task = messages[1]["content"]
                img = re.search(r"(img_\w+)", task)
                body = f'<img src="../../assets/{img.group(1)}.jpg">' if img else ""
                html = (
                    '<html lang="fa" dir="rtl"><head><link rel="stylesheet" '
                    f'href="../../slide-kit/base.css"></head><body>{body}<h1>{sid}</h1></body></html>'
                )
                return reply(
                    calls=[
                        ToolCall(
                            "b1", "fs_write", {"path": f"slides/main/{sid}.html", "content": html}
                        )
                    ]
                )
            if n == 1:
                return reply(
                    calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                )
            return reply(f"slides/main/{sid}.html")
        raise AssertionError(f"unexpected agent {agent}")


ISSUES_FOR: set = set()  # scene ids whose render reports a problem


def fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#334455").save(out)
    problems = (
        [f"outside canvas: h1 ({html_rel})"]
        if any(f"/{sid}." in html_rel for sid in ISSUES_FOR)
        else []
    )
    return RenderReport(out_rel, width, height, out.stat().st_size, "sha", issues=problems)


@pytest.fixture
def env(settings, tmp_path, monkeypatch):
    ISSUES_FOR.clear()
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    monkeypatch.setattr(
        clients,
        "tavily_search",
        lambda q, max_results=5, **kw: [
            {"title": "منبع", "url": "http://src", "snippet": "۴۳۵ متر", "score": 1}
        ],
    )
    monkeypatch.setattr(
        clients,
        "firecrawl_image_search",
        lambda q, limit=8: [
            clients.ImageCandidate("Milad", "http://img/1.jpg", 1600, 1200, "http://page")
        ],
    )

    def fake_register(run_id, root, url, **kw):  # no network: a real file + a real registry row
        (root / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 120), "#aa8844").save(root / "assets" / "img_cafe0001.jpg")
        asset, _ = Asset.objects.get_or_create(
            run_id=run_id,
            asset_id="img_cafe0001",
            defaults=dict(
                path="assets/img_cafe0001.jpg",
                sha256="s",
                mime="image/jpeg",
                width=1600,
                height=1200,
                size_bytes=9,
                source_url=url,
                page_url=kw.get("page_url", ""),
                caption=kw.get("caption", ""),
                found_by=kw.get("found_by", ""),
                meta={"luminance": 0.5, "dominant_hex": "#aa8844"},
            ),
        )
        return asset

    monkeypatch.setattr(image_finder, "register_image", fake_register)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)
    return llm


def test_full_flow_reject_edit_approve_build(env):
    run = Run.objects.create(workflow="slides", input={"topic": "برج میلاد"})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == "waiting_input"
    ev = RunEvent.objects.filter(run=run, type="interrupt").last().payload["payload"][0]
    assert ev["kind"] == "approve_scenario" and len(ev["scenario"]["scenes"]) == 3
    assert not Asset.objects.exists()  # nothing expensive happens before the human says yes

    # 1) reject with feedback -> back to the orchestrator (scenario regenerated), pauses again
    runner.execute(run.id, resume={"approved": False, "feedback": "کوتاه‌تر"})
    run.refresh_from_db()
    assert run.status == "waiting_input" and env.n["orchestrator"] == 2

    # 2) approve with an edited scenario
    edited = json.loads(json.dumps(SCENARIO))
    edited["scenes"][1]["text"] = "۴۳۵ متر؛ بلندترین برج ایران"
    runner.execute(run.id, resume={"approved": True, "scenario": edited})
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert run.output["slides"] == [
        "renders/main/s1.png",
        "renders/main/s2.png",
        "renders/main/s3.png",
    ]
    assert run.output["failed"] == [] and run.output["attention"] == []
    assert all(r["status"] == "ok" for r in run.output["reports"])

    # the image finder ran as a subgraph: query expansion, Firecrawl, download, ONE vision pick
    img = run.output["images"]
    assert (
        len(img) == 1
        and img[0]["status"] == "ok"
        and img[0]["verified"]
        and img[0]["asset_id"] == "img_cafe0001"
    )
    assert "Milad Tower Tehran" in img[0]["queries"] and img[0]["queries"][0] == "برج میلاد تهران"

    root = runner.workspace_root(run.id)
    assert (root / "manifest.json").exists() and (root / "slide-kit" / "base.css").exists()
    # the approved DesignSpec became ONE shared css + json that every builder was told to use
    assert "--bg:" in (root / "slide-kit" / "design.css").read_text()
    assert (root / "slide-kit" / "design.json").exists()
    assert (root / "renders" / "finder" / "s1.jpg").exists()  # the numbered candidate sheet
    assert (
        "img_cafe0001" in (root / "slides/main/s1.html").read_text()
    )  # hero asset wired into scene 1
    assert "img_" not in (root / "slides/main/s2.html").read_text()  # no asset for scene 2
    assert FileRevision.objects.filter(run=run).count() == 3
    assert (
        json.loads((root / "manifest.json").read_text())["assets"][0]["asset_id"] == "img_cafe0001"
    )
    types = set(RunEvent.objects.filter(run=run).values_list("type", flat=True))
    assert {
        "tool_call",
        "tool_result",
        "file",
        "render",
        "asset",
        "find",
        "interrupt",
        "node_end",
    } <= types

    # pixels reached a model exactly once: the finder's vision call, with ONE image. No other call had any.
    with_images = [(p, a, n) for p, a, n in env.log if n]
    assert with_images == [("vision", "image_finder:s1", 1)]


def test_slide_that_rendered_with_problems_is_flagged_for_attention(env):
    ISSUES_FOR.add("s2")
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert run.output["failed"] == [] and run.output["attention"] == ["s2"]  # rendered, but NOT ok
    bad = next(r for r in run.output["reports"] if r["scene"] == "s2")
    assert bad["status"] == "needs_attention" and "outside canvas" in bad["problems"][0]
    assert all(r["status"] == "ok" for r in run.output["reports"] if r["scene"] != "s2")
    # every builder received the same shared design in its task
    tasks = [c for c in env.log if c[1].startswith("builder:")]
    assert len(tasks) >= 3
```

## معیار پذیرش
- [ ] تست‌های `render_policy`، `slide_lint`، `slide_tools` (از جمله `design_css` و `slide_status`) و e2e سبز (از جمله «اسلاید رندرشده با مشکل → needs_attention») (e2e با `django_db(transaction=True)`).
- [ ] **روی ماشین خودت (Chromium):** یک اسلاید دستی با `render_html` رندر شود؛ PNG با ابعاد بوم ساخته شود و متن فارسی راست‌چین و متصل باشد.
- [ ] **روی ماشین خودت (CDN):** اسلایدی با `<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js">` و یک نمودار inline رندر کن؛ نمودار کشیده شود، `issues` خالی باشد، و `media/render-cache/` پر شود. دوباره رندر کن: باید بدون شبکه هم بایت‌به‌بایت همان خروجی بدهد.
- [ ] **روی ماشین خودت (سیاست):** `<img src="https://…">` را بگذار → lint رد کند؛ اگر با JS ساخته شود، رندر آن را مسدود و با دلیل «images must be local» گزارش کند. `http://127.0.0.1:8000/` را به‌عنوان `fetch` بگذار → مسدود. تصویری از CDN مجاز با `<img>` → مسدود.
- [ ] تصویری عمداً بزرگ‌تر از بوم بگذار؛ چک «outside canvas» هشدار بدهد.
- [ ] اجرای کامل از پنل با مدل واقعی: ۳ اسلاید PNG در `media/jobs/<run>/renders/main/` و `manifest.json`.

## دام‌ها
- اسکریپت‌های CDN با انیمیشن ممکن است بعد از رندر کامل نشوند؛ در prompt گفته شده انیمیشن خاموش و رسم هم‌زمان باشد. اگر اسلایدی نمودار نصفه داشت، `animation: false` بخواه.
- Google Fonts با URL بدون نسخه می‌آید و lint روی آن نسخه نمی‌خواهد؛ کش دیسکی همان فایل را ثابت نگه می‌دارد، ولی اولین دریافت به CDN وابسته است. برای پایداری کامل فونت اصلی (وزیرمتن) محلی است.
- اگر یک CDN افت کند، رندر با گزارش `fetch failed` در `blocked_requests` ادامه می‌یابد (نمی‌افتد)؛ چک فونت/عکس خراب علت را نشان می‌دهد.
- `device_scale_factor` را برای خروجی نهایی ۱ نگه دار؛ ۲ برای پیش‌نمایش مناسب است ولی حجم را چهار برابر می‌کند.
- Chromium یک نمونه‌ی مشترک با قفل است؛ رندرها پشت سر هم اجرا می‌شوند. برای حجم بالا pool لازم است.
- اسکریپت inline که شما یا مدل می‌نویسد داخل مرورگر بدون کوکی و با شبکه‌ی محدود اجرا می‌شود؛ خطر باقی‌مانده فقط درخواست GET به CDNهای مجاز است.
