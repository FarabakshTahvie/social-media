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
