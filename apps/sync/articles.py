"""Convert workspace Markdown articles into sanitized placeholder HTML for FaraBakhsh."""

import hashlib
import re
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

import nh3
from markdown_it import MarkdownIt
from markdown_it.token import Token

from apps.workflows import articles as wf_articles
from apps.workflows import runner

from .media import media_item_for, sha256_file, webp_variants

MAX_VIDEO_BYTES = 300 * 1024 * 1024
MAX_TITLE_CHARS = 250  # the destination rejects longer titles
VIDEO_EXTS = ("mp4", "webm")
IMAGE_EXTS = ("jpg", "jpeg", "png", "webp")
# Persian punctuation that linkify would otherwise swallow into a bare URL
TRAILING_PUNCT = "،؛؟»«”“…"
# links that still work on the public site; "/..." is a page of the site itself
SAFE_HREF = re.compile(r"(?i)^(https?://|mailto:|tel:|#|/)")
ARTICLE_TAGS = {
    "h2",
    "h3",
    "h4",
    "p",
    "br",
    "hr",
    "ul",
    "ol",
    "li",
    "strong",
    "em",
    "b",
    "i",
    "s",
    "blockquote",
    "code",
    "pre",
    "a",
    "img",
    "figure",
    "figcaption",
    "video",
    "source",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}
ARTICLE_ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "video": {"controls", "preload", "poster", "src", "playsinline"},
    "source": {"src", "type"},
    "ol": {"start"},
    "th": {"scope", "style"},
    "td": {"colspan", "rowspan", "style"},
}


def external_id(run_id: str, rel: str) -> str:
    return hashlib.sha1(f"{run_id}:{rel}".encode()).hexdigest()[:16]


def is_article_path(root: Path, rel: str) -> bool:
    """True only for an existing file directly inside article/. `rel` comes from the browser."""
    if not re.fullmatch(rf"{wf_articles.DIR}/[^/\\]+\.md", rel or ""):
        return False
    fp = root / rel
    return fp.is_file() and fp.resolve().parent == (root / wf_articles.DIR).resolve()


def _resolve_local(root: Path, rel_article: str, ref: str) -> Path | None:
    if not ref or "://" in ref or ref.startswith(("data:", "mailto:", "/")):
        return None
    base_dir = (root / rel_article).parent
    candidate = (base_dir / ref).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


def _media_for(path: Path, media_by_sha: dict):
    ext = path.suffix.lstrip(".").lower()
    if ext in VIDEO_EXTS:
        it = media_item_for(path, ext)
        media_by_sha[it.sha256] = it
        return it
    if ext in IMAGE_EXTS:
        vs = webp_variants(path, widths=(1280,))
        if vs:
            it = vs[-1]["item"]
            media_by_sha[it.sha256] = it
            return it
    return None


@lru_cache(maxsize=512)
def _file_digest(path: str, size: int, mtime_ns: int) -> str:
    """sha256 of one file; size and mtime are only the cache key, so an identical re-render keeps the hash."""
    return sha256_file(Path(path))


def content_hash(root: Path, rel: str, text: str | None = None) -> str:
    """Identity of one article version: the Markdown text plus the bytes of every local file it uses.

    For an article without local media this equals sha256(text).
    """
    if text is None:
        if not is_article_path(root, rel):
            return ""
        text = (root / rel).read_text(encoding="utf-8")
    h = hashlib.sha256(text.encode("utf-8"))
    for ref in dict.fromkeys(wf_articles.refs(text)):
        path = _resolve_local(root, rel, ref)
        if path is None:
            continue
        info = path.stat()
        digest = _file_digest(str(path), info.st_size, info.st_mtime_ns)
        h.update(f"\0{ref}\0{digest}".encode())
    return h.hexdigest()


def status_signature(run_id) -> str:
    """Changes whenever the site status of one of the run's articles changes.

    Needed because QuerySet.update() does not touch updated_at.
    """
    from .models import SyncRecord

    rows = (
        SyncRecord.objects.filter(kind=SyncRecord.Kind.ARTICLE, meta__run_id=str(run_id))
        .order_by("pk")
        .values_list("pk", "status", "content_sha")
    )
    return ";".join(f"{pk}:{status}:{sha[:8]}" for pk, status, sha in rows)


def _plain_text(inline: Token) -> str:
    """Heading text without Markdown markers: '# **x**' -> 'x'."""
    parts = []
    for child in inline.children or []:
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type == "softbreak":
            parts.append(" ")
    return "".join(parts).strip()


def _trim_bare_links(md: MarkdownIt, tokens: list[Token]) -> None:
    """A linkified URL must not swallow the Persian punctuation that follows it."""
    for block in tokens:
        kids = block.children or []
        i = 0
        while i + 2 < len(kids):
            opening, label = kids[i], kids[i + 1]
            if opening.type == "link_open" and opening.markup == "linkify":
                url = label.content.rstrip(TRAILING_PUNCT)
                tail = label.content[len(url) :]
                if tail:
                    label.content = url
                    href = str(opening.attrGet("href")).removesuffix(md.normalizeLink(tail))
                    opening.attrSet("href", href)
                    extra = Token("text", "", 0)
                    extra.content = tail
                    kids.insert(i + 3, extra)  # after link_close
            i += 1


def _md_to_html_tokens(text: str) -> tuple[str, str]:
    md = MarkdownIt("commonmark", {"html": True, "linkify": True}).enable(["table", "linkify"])
    md.linkify.set({"fuzzy_link": False})  # full URLs only: "main.md" must not become a link
    tokens = md.parse(text)
    _trim_bare_links(md, tokens)
    title = ""
    out_tokens = []
    i = 0
    seen_first_h1 = False
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open" and tok.tag == "h1":
            if not seen_first_h1 and i + 2 < len(tokens):
                seen_first_h1 = True
                title = _plain_text(tokens[i + 1])
                i += 3
                continue
            tok.tag = "h2"
            if i + 2 < len(tokens) and tokens[i + 2].type == "heading_close":
                tokens[i + 2].tag = "h2"
        if tok.type in ("heading_open", "heading_close") and tok.tag in ("h5", "h6"):
            tok.tag = "h4"
        out_tokens.append(tok)
        i += 1
    return title, md.renderer.render(out_tokens, md.options, {})


def to_site_html(
    run_obj, rel: str, text: str, problems: list[str] | None = None
) -> tuple[str, str, dict, dict | None]:
    """Return (title, sanitized_html, media_items_by_sha, cover_payload).

    nh3 silently drops an attribute whose filter returns None or raises, so every drop made here
    is also appended to `problems`.
    """
    root = runner.workspace_root(run_obj.pk)
    title, raw_html = _md_to_html_tokens(text)
    media_by_sha: dict = {}
    cover_payload = None
    issues = problems if problems is not None else []

    def _media_url(tag: str, attr: str, value: str) -> str | None:
        nonlocal cover_payload
        name = value[:80]
        local_path = _resolve_local(root, rel, value)
        if local_path is None:
            issues.append(f"رسانه‌ی {name} در فایل‌های پروژه پیدا نشد.")
            return None
        if local_path.stat().st_size > MAX_VIDEO_BYTES:
            issues.append(f"حجم فایل {name} بیش از سقف ۳۰۰ مگابایت است.")
            return None
        it = _media_for(local_path, media_by_sha)
        if it is None:
            issues.append(f"فرمت {name} روی سایت پشتیبانی نمی‌شود (فقط jpg، png، webp، mp4 و webm).")
            return None
        wants_video = tag in ("video", "source") and attr == "src"
        if (it.ext in VIDEO_EXTS) != wants_video:
            issues.append(f"فایل {name} در تگ نادرست است (ویدیو در <video> و عکس در <img>).")
            return None
        if tag == "img" and cover_payload is None and it.ext == "webp":
            vs = webp_variants(local_path, widths=(640, 1280))
            for v in vs:
                media_by_sha[v["sha256"]] = v["item"]
            cover_payload = {
                "alt": title or "تصویر شاخص",
                "w": vs[-1]["w"],
                "h": vs[-1]["h"],
                "variants": [{"w": v["w"], "sha256": v["sha256"], "ext": v["ext"]} for v in vs],
            }
        return f"media/{it.sha256}.{it.ext}"

    def _rewrite(tag: str, attr: str, value: str):
        if tag == "a" and attr == "href" and not SAFE_HREF.match(value.strip()):
            issues.append(f"لینک {value[:80]} روی سایت کار نمی‌کند؛ آدرس کامل (https://) بنویس.")
            return None
        if attr not in ("src", "poster"):
            return value
        try:
            return _media_url(tag, attr, value)
        except Exception as exc:  # noqa: BLE001 - nh3 swallows exceptions, so report them ourselves
            issues.append(f"پردازش رسانه‌ی {value[:80]} ناموفق بود ({type(exc).__name__}).")
            return None

    cleaned = nh3.clean(
        raw_html,
        tags=ARTICLE_TAGS,
        attributes=ARTICLE_ATTRS,
        url_schemes={"http", "https", "mailto", "tel"},
        attribute_filter=_rewrite,
        filter_style_properties={"text-align"},  # table column alignment only
    )
    return title, cleaned, media_by_sha, cover_payload


class _OutputCheck(HTMLParser):
    """Checks the cleaned HTML, i.e. exactly what the site will receive."""

    def __init__(self):
        super().__init__()
        self.problems: list[str] = []
        self.images = 0
        self.videos = 0
        self._video_has_src: bool | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "img":
            self.images += 1
            if not a.get("src"):
                self.problems.append(f"تصویر شماره‌ی {self.images} منبع (src) قابل ارسال ندارد.")
            if not (a.get("alt") or "").strip():
                self.problems.append(f"تصویر شماره‌ی {self.images} متن جایگزین (alt) ندارد.")
        elif tag == "video":
            self.videos += 1
            self._video_has_src = bool(a.get("src"))
        elif tag == "source" and a.get("src") and self._video_has_src is not None:
            self._video_has_src = True

    def handle_endtag(self, tag):
        if tag == "video" and self._video_has_src is not None:
            if not self._video_has_src:
                self.problems.append(f"ویدیوی شماره‌ی {self.videos} منبع (src) قابل ارسال ندارد.")
            self._video_has_src = None


def _output_problems(html: str) -> list[str]:
    check = _OutputCheck()
    check.feed(html)
    check.close()
    return check.problems


def state(run_obj, rel: str) -> dict:
    from .models import SyncRecord

    root = runner.workspace_root(run_obj.pk)
    ext_id = external_id(str(run_obj.pk), rel)
    if not is_article_path(root, rel):
        return {
            "exists": False,
            "external_id": ext_id,
            "title": "",
            "excerpt": "",
            "content_sha": "",
            "problems": ["فایل مقاله در فضای کاری پروژه پیدا نشد."],
            "status": "missing",
            "remote_url": "",
        }
    fp = root / rel
    text = fp.read_text(encoding="utf-8")
    # hash before rendering: a file that changes meanwhile then shows as "outdated", never as "published"
    content_sha = content_hash(root, rel, text)
    meta = wf_articles.meta(root, rel)
    problems: list[str] = []
    title, html, media_by_sha, cover = to_site_html(run_obj, rel, text, problems)
    if not title:
        problems.insert(0, "مقاله تیتر اصلی (# ) ندارد.")
    elif len(title) > MAX_TITLE_CHARS:
        problems.append(f"تیتر اصلی بیش از {MAX_TITLE_CHARS} نویسه است.")
    if any(r.startswith("data:") for r in wf_articles.refs(text)):
        problems.append("رسانه‌ی data: قابل ارسال نیست؛ از فایل‌های پروژه استفاده کن.")
    problems = list(dict.fromkeys(problems + _output_problems(html)))

    rec = SyncRecord.objects.filter(kind=SyncRecord.Kind.ARTICLE, key=ext_id).first()
    if rec is None or rec.status == SyncRecord.Status.IDLE:
        site_status = "none"
    elif rec.status == SyncRecord.Status.DONE and rec.content_sha == content_sha:
        site_status = "published"
    elif rec.status in (SyncRecord.Status.PENDING, SyncRecord.Status.RUNNING):
        site_status = "pending"
    elif rec.content_sha and rec.content_sha != content_sha:
        site_status = "outdated"
    else:
        site_status = rec.status
    return {
        "exists": True,
        "external_id": ext_id,
        "title": title or meta["title"] or fp.stem,
        "excerpt": meta["excerpt"],
        "word_count": len(text.split()),
        "body_html": html,
        "media_by_sha": media_by_sha,
        "cover": cover,
        "content_sha": content_sha,
        "problems": problems,
        "status": site_status,
        "remote_url": rec.remote_url if rec and rec.status != SyncRecord.Status.IDLE else "",
    }
