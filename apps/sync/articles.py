"""Convert workspace Markdown articles into sanitized placeholder HTML for FaraBakhsh."""

import hashlib
from pathlib import Path

import nh3
from markdown_it import MarkdownIt

from apps.workflows import articles as wf_articles
from apps.workflows import runner

from .media import media_item_for, webp_variants

MAX_VIDEO_BYTES = 300 * 1024 * 1024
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
    "th": {"scope"},
    "td": {"colspan", "rowspan"},
}


def external_id(run_id: str, rel: str) -> str:
    return hashlib.sha1(f"{run_id}:{rel}".encode()).hexdigest()[:16]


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
    if ext in ("mp4", "webm"):
        it = media_item_for(path, ext)
        media_by_sha[it.sha256] = it
        return it
    if ext in ("jpg", "jpeg", "png", "webp"):
        vs = webp_variants(path, widths=(1280,))
        if vs:
            it = vs[-1]["item"]
            media_by_sha[it.sha256] = it
            return it
    return None


def _md_to_html_tokens(text: str) -> tuple[str, str]:
    md = MarkdownIt("commonmark", {"html": True, "linkify": True}).enable("table")
    tokens = md.parse(text)
    title = ""
    out_tokens = []
    i = 0
    seen_first_h1 = False
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open" and tok.tag == "h1":
            if not seen_first_h1 and i + 2 < len(tokens):
                seen_first_h1 = True
                title = tokens[i + 1].content.strip()
                i += 3
                continue
            tok.tag = "h2"
            if i + 2 < len(tokens) and tokens[i + 2].type == "heading_close":
                tokens[i + 2].tag = "h2"
        out_tokens.append(tok)
        i += 1
    return title, md.renderer.render(out_tokens, md.options, {})


def to_site_html(run_obj, rel: str, text: str) -> tuple[str, str, dict, dict | None]:
    """Return (title, sanitized_html, media_items_by_sha, cover_payload)."""
    root = runner.workspace_root(run_obj.pk)
    title, raw_html = _md_to_html_tokens(text)
    media_by_sha: dict = {}
    cover_payload = None

    def _rewrite(tag: str, attr: str, value: str):
        nonlocal cover_payload
        if attr in ("src", "poster"):
            local_path = _resolve_local(root, rel, value)
            if local_path is None:
                return None
            it = _media_for(local_path, media_by_sha)
            if it is None:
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
        return value

    cleaned = nh3.clean(
        raw_html,
        tags=ARTICLE_TAGS,
        attributes=ARTICLE_ATTRS,
        url_schemes={"http", "https", "mailto"},
        attribute_filter=_rewrite,
    )
    return title, cleaned, media_by_sha, cover_payload


def _problems(run_obj, rel: str, text: str) -> list[str]:
    issues: list[str] = []
    if not any(line.startswith("# ") for line in text.splitlines()):
        issues.append("مقاله تیتر اصلی (# ) ندارد.")
    root = runner.workspace_root(run_obj.pk)
    md = MarkdownIt("commonmark", {"html": False, "linkify": False})
    for tok in md.parse(text):
        if tok.children:
            for ch in tok.children:
                if ch.type == "image":
                    src = str(ch.attrGet("src") or "")
                    alt = (ch.content or "").strip()
                    if not alt:
                        issues.append(f"تصویر {src} متن جایگزین (alt) ندارد.")
                    local = _resolve_local(root, rel, src)
                    if local is None:
                        issues.append(f"رسانه‌ی محلی {src} پیدا نشد.")
                    elif local.stat().st_size > MAX_VIDEO_BYTES:
                        issues.append(f"حجم فایل {src} بیش از سقف ۳۰۰ مگابایت است.")
    return issues


def quick_sha(root: Path, rel: str) -> str:
    """Fast content hash for tree status badges (matches content_sha text part)."""
    fp = root / rel
    if not fp.is_file():
        return ""
    return hashlib.sha256(fp.read_text(encoding="utf-8").encode("utf-8")).hexdigest()


def state(run_obj, rel: str) -> dict:
    root = runner.workspace_root(run_obj.pk)
    fp = root / rel
    if not fp.is_file():
        return {
            "exists": False,
            "external_id": external_id(str(run_obj.pk), rel),
            "title": "",
            "excerpt": "",
            "content_sha": "",
            "problems": ["فایل مقاله در فضای کاری پروژه پیدا نشد."],
            "status": "missing",
        }
    text = fp.read_text(encoding="utf-8")
    meta = wf_articles.meta(root, rel)
    title, html, media_by_sha, cover = to_site_html(run_obj, rel, text)
    content_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    problems = _problems(run_obj, rel, text)
    ext_id = external_id(str(run_obj.pk), rel)
    from .models import SyncRecord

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
        "title": title or (meta.get("title") if isinstance(meta, dict) else "") or fp.stem,
        "excerpt": (meta.get("excerpt") if isinstance(meta, dict) else "") or "",
        "word_count": len(text.split()),
        "body_html": html,
        "media_by_sha": media_by_sha,
        "cover": cover,
        "content_sha": content_sha,
        "problems": problems,
        "status": site_status,
        "remote_url": rec.remote_url if rec else "",
    }
