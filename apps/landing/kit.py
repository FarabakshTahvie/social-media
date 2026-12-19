"""Landing page Markdown parser, linter and FaraBakhsh JSON converter."""

import re
import shlex
from pathlib import Path
from typing import Literal

import nh3
from markdown_it import MarkdownIt
from mdit_py_plugins.container import container_plugin
from pydantic import BaseModel, Field

from apps.resume import kit as resume_kit
from apps.sync.media import image_payload, webp_variants

NAMES = ("hero", "section", "features", "stats", "steps", "gallery", "faq", "cta", "slot")
SLOT_NAMES = ("services", "products", "articles", "contact")
ACTIONS = ("resume", "phone", "login", "products", "services", "articles")
# Exact same 15 icons as FaraBakhsh website/landing.py
ICONS = (
    "fan",
    "snowflake",
    "flame",
    "wind",
    "thermometer",
    "wrench",
    "building-2",
    "map-pin",
    "clock",
    "phone",
    "truck",
    "shield-check",
    "check-circle",
    "users",
    "package",
)
MAX_BLOCKS = 16
MAX_CTAS_PER_BLOCK = 3
MAX_PROBLEMS = 20

INLINE_TAGS = {"p", "br", "strong", "em", "a", "ul", "ol", "li", "blockquote", "h3"}
INLINE_ATTRS = {"a": {"href", "title"}}
URL_SCHEMES = {"http", "https", "mailto", "tel"}
ID_RE = re.compile(r"^img_[0-9a-f]{8}$")
CTA_LINK_RE = re.compile(r"\[([^\]]+)\]\(cta:([a-z]+)\)")
IMG_LINE_RE = re.compile(r'^!\[([^\]]*)\]\(([^)\s]+)(?:\s+"([^"]*)")?\)$')
BAD_SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
RAW_HTML_RE = re.compile(r"<[a-zA-Z/!][^>]*>")


def _md() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
    for n in NAMES:
        md.use(container_plugin, name=n, marker=":")
    return md


def _clean_html(raw: str) -> str:
    return nh3.clean(raw, tags=INLINE_TAGS, attributes=INLINE_ATTRS, url_schemes=URL_SCHEMES)


def _render_inline(text: str) -> str:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False})
    return _clean_html(md.renderInline(text.strip()))


def _render_blocks_html(text: str) -> str:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False})
    return _clean_html(md.render(text.strip()))


def _parse_params(info: str, expected_name: str) -> dict[str, str]:
    tokens = shlex.split(info.strip())
    if not tokens or tokens[0] != expected_name:
        return {}
    params: dict[str, str] = {}
    for tok in tokens[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            params[k.strip()] = v.strip()
        elif expected_name == "slot" and "name" not in params:
            params["name"] = tok.strip()
    return params


class Seo(BaseModel):
    title: str = ""
    description: str = ""
    keywords: list[str] = Field(default_factory=list)
    og_image: str | None = None


class CtaItem(BaseModel):
    label: str
    action: str


class ImageRef(BaseModel):
    asset_id: str
    alt: str = ""
    caption: str = ""


class Block(BaseModel):
    type: Literal["hero", "section", "features", "stats", "steps", "gallery", "faq", "cta", "slot"]
    params: dict[str, str] = Field(default_factory=dict)
    raw: str = ""
    title: str = ""
    heading: str = ""
    subtitle: str = ""
    body: str = ""
    text: str = ""
    image: str | None = None
    image_alt: str = ""
    side: str = "end"
    name: str = ""
    ctas: list[CtaItem] = Field(default_factory=list)
    items: list[dict] = Field(default_factory=list)
    images: list[ImageRef] = Field(default_factory=list)


class LandingDoc(BaseModel):
    seo: Seo
    blocks: list[Block]


def _extract_ctas(lines: list[str]) -> tuple[list[CtaItem], list[str]]:
    ctas: list[CtaItem] = []
    rest: list[str] = []
    for line in lines:
        matches = list(CTA_LINK_RE.finditer(line))
        if matches:
            for m in matches:
                ctas.append(CtaItem(label=m.group(1).strip(), action=m.group(2).strip()))
            leftover = CTA_LINK_RE.sub("", line).strip()
            if leftover:
                rest.append(leftover)
        else:
            rest.append(line)
    return ctas, rest


def _parse_block(name: str, info: str, inner_lines: list[str]) -> Block:
    params = _parse_params(info, name)
    raw = "\n".join(inner_lines).strip()
    blk = Block(type=name, params=params, raw=raw)  # type: ignore[arg-type]

    if name == "slot":
        blk.name = params.get("name", "")
        blk.heading = params.get("heading", "")
        return blk

    if name == "hero":
        blk.image = params.get("image") or None
        blk.image_alt = params.get("alt", "")
        ctas, rest = _extract_ctas(inner_lines)
        blk.ctas = ctas
        sub_lines = []
        for line in rest:
            s = line.strip()
            if s.startswith("# ") and not blk.title:
                blk.title = s[2:].strip()
            elif s:
                sub_lines.append(s)
        blk.subtitle = " ".join(sub_lines).strip()
        return blk

    if name == "section":
        blk.image = params.get("image") or None
        blk.image_alt = params.get("alt", "")
        blk.side = params.get("side", "end") if params.get("side") in ("start", "end") else "end"
        body_lines = []
        for line in inner_lines:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            else:
                body_lines.append(line)
        blk.body = "\n".join(body_lines).strip()
        return blk

    if name == "features":
        for line in inner_lines:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            elif s.startswith("- "):
                parts = [p.strip() for p in s[2:].split("|")]
                if len(parts) >= 3:
                    blk.items.append({"icon": parts[0], "title": parts[1], "text": parts[2]})
                elif len(parts) == 2:
                    blk.items.append({"icon": "", "title": parts[0], "text": parts[1]})
                elif parts[0]:
                    blk.items.append({"icon": "", "title": parts[0], "text": ""})
        return blk

    if name == "stats":
        for line in inner_lines:
            s = line.strip()
            if s.startswith("- "):
                parts = [p.strip() for p in s[2:].split("|")]
                if len(parts) >= 2:
                    blk.items.append({"value": parts[0], "label": parts[1]})
        return blk

    if name == "steps":
        for line in inner_lines:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            elif s.startswith("- "):
                parts = [p.strip() for p in s[2:].split("|")]
                if len(parts) >= 2:
                    blk.items.append({"title": parts[0], "text": parts[1]})
        return blk

    if name == "gallery":
        for line in inner_lines:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            elif m := IMG_LINE_RE.match(s):
                blk.images.append(
                    ImageRef(
                        asset_id=m.group(2).strip(),
                        alt=m.group(1).strip(),
                        caption=(m.group(3) or "").strip(),
                    )
                )
        return blk

    if name == "faq":
        cur_q = ""
        cur_a: list[str] = []
        for line in inner_lines:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            elif s.startswith("### "):
                if cur_q:
                    blk.items.append({"q": cur_q, "a": "\n".join(cur_a).strip()})
                cur_q = s[4:].strip()
                cur_a = []
            elif cur_q and s:
                cur_a.append(s)
        if cur_q:
            blk.items.append({"q": cur_q, "a": "\n".join(cur_a).strip()})
        return blk

    if name == "cta":
        ctas, rest = _extract_ctas(inner_lines)
        blk.ctas = ctas
        text_lines = []
        for line in rest:
            s = line.strip()
            if s.startswith("## ") and not blk.heading:
                blk.heading = s[3:].strip()
            elif s:
                text_lines.append(s)
        blk.text = " ".join(text_lines).strip()
        return blk

    return blk


def _split_blocks(body: str) -> tuple[list[tuple[str, str, list[str]]], list[str]]:
    """Split body into top-level `::: name ...` blocks."""
    errors: list[str] = []
    blocks: list[tuple[str, str, list[str]]] = []
    cur_name: str | None = None
    cur_info = ""
    cur_lines: list[str] = []

    for lineno, line in enumerate(body.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith(":::"):
            rest = stripped[3:].strip()
            if not rest:
                if cur_name is None:
                    errors.append(f"خط {lineno}: بستن بلوک (:::) بدون باز شدن بلوک.")
                else:
                    blocks.append((cur_name, cur_info, cur_lines))
                    cur_name, cur_info, cur_lines = None, "", []
            else:
                if cur_name is not None:
                    errors.append(f"خط {lineno}: بلوک تودرتو مجاز نیست.")
                    continue
                first = rest.split()[0]
                if first not in NAMES:
                    errors.append(f"خط {lineno}: نوع بلوک ناشناخته است: {first}")
                    cur_name, cur_info, cur_lines = "__unknown__", rest, []
                else:
                    cur_name, cur_info, cur_lines = first, rest, []
        elif cur_name is not None:
            cur_lines.append(line)
        elif stripped:
            errors.append(f"خط {lineno}: متن خارج از بلوک مجاز نیست.")

    if cur_name is not None:
        errors.append("یک بلوک با ::: بسته نشده است.")
    return blocks, errors


def parse(text: str) -> LandingDoc:
    try:
        meta, body = resume_kit.split_frontmatter(text)
    except Exception as exc:
        raise ValueError(f"front matter نامعتبر است: {exc}") from exc
    if not isinstance(meta, dict):
        raise ValueError("front matter باید دیکشنری YAML باشد.")
    raw_kw = meta.get("keywords") or []
    keywords = [str(k).strip() for k in raw_kw] if isinstance(raw_kw, list) else []
    og = meta.get("og_image")
    seo = Seo(
        title=str(meta.get("title") or "").strip(),
        description=str(meta.get("description") or "").strip(),
        keywords=keywords,
        og_image=str(og).strip() if og else None,
    )
    raw_blocks, errors = _split_blocks(body)
    if errors:
        raise ValueError(errors[0])
    blocks = [
        _parse_block(name, info, lines) for name, info, lines in raw_blocks if name != "__unknown__"
    ]
    return LandingDoc(seo=seo, blocks=blocks)


def _check_links(text: str, issues: list[str], where: str) -> None:
    for m in re.finditer(r"\[[^\]]*\]\(([^)]+)\)", text):
        url = m.group(1).strip()
        if url.startswith("cta:") or url.startswith("/"):
            continue
        if sm := BAD_SCHEME_RE.match(url):
            scheme = sm.group(0)[:-1].lower()
            if scheme not in URL_SCHEMES:
                issues.append(f"{where}: لینک با پروتکل غیرمجاز ({scheme}:).")


def lint(text: str, known_ids: set[str]) -> list[str]:
    issues: list[str] = []
    try:
        meta, body = resume_kit.split_frontmatter(text)
    except Exception as exc:
        return [f"front matter نامعتبر است: {exc}"]

    if not isinstance(meta, dict):
        return ["front matter باید دیکشنری YAML باشد."]

    title = str(meta.get("title") or "").strip()
    desc = str(meta.get("description") or "").strip()
    keywords = meta.get("keywords") or []
    og_image = str(meta.get("og_image") or "").strip()

    if not title:
        issues.append("title در front matter الزامی است.")
    elif len(title) > 70:
        issues.append("title نباید بیشتر از ۷۰ نویسه باشد.")
    if not (70 <= len(desc) <= 160):
        issues.append("description باید بین ۷۰ تا ۱۶۰ نویسه باشد.")
    if not isinstance(keywords, list) or len(keywords) > 8:
        issues.append("keywords باید فهرستی با حداکثر ۸ مورد باشد.")
    if og_image and (not ID_RE.match(og_image) or og_image not in known_ids):
        issues.append(f"og_image ({og_image}) در کتابخانه‌ی تصویر نیست.")

    if "ي" in text or "ك" in text:
        issues.append("هشدار: حروف عربی ي/ك دیده شد؛ از ی/ک فارسی استفاده کن.")

    if RAW_HTML_RE.search(body):
        issues.append("HTML خام در متن لندینگ مجاز نیست.")

    raw_blocks, block_errs = _split_blocks(body)
    issues.extend(block_errs)

    if len(raw_blocks) > MAX_BLOCKS:
        issues.append(f"حداکثر {MAX_BLOCKS} بلوک مجاز است.")

    blocks = [_parse_block(n, info, lines) for n, info, lines in raw_blocks if n != "__unknown__"]
    if not blocks or blocks[0].type != "hero":
        issues.append("بلوک اول باید hero باشد.")
    if sum(1 for b in blocks if b.type == "hero") != 1:
        issues.append("دقیقاً یک بلوک hero لازم است.")

    slot_counts = {s: 0 for s in SLOT_NAMES}
    all_ctas: list[str] = []
    h1_count = 0

    for idx, b in enumerate(blocks, 1):
        where = f"بلوک {idx} ({b.type})"
        _check_links(b.raw, issues, where)

        # h1 count
        for line in b.raw.splitlines():
            if line.strip().startswith("# "):
                h1_count += 1
                if b.type != "hero":
                    issues.append(f"{where}: تیتر # فقط در بلوک hero مجاز است.")

        # cta rules
        if b.type not in ("hero", "cta") and CTA_LINK_RE.search(b.raw):
            issues.append(f"{where}: دکمه‌ی cta: فقط در hero و cta مجاز است.")
        if len(b.ctas) > MAX_CTAS_PER_BLOCK:
            issues.append(f"{where}: حداکثر {MAX_CTAS_PER_BLOCK} دکمه مجاز است.")
        for c in b.ctas:
            if c.action not in ACTIONS:
                issues.append(f"{where}: مقصد cta ناشناخته است: {c.action}")
            else:
                all_ctas.append(c.action)

        if b.type == "slot":
            if b.name not in SLOT_NAMES:
                issues.append(f"{where}: نام اسلات ناشناخته است: {b.name}")
            else:
                slot_counts[b.name] += 1
            if b.raw:
                issues.append(f"{where}: اسلات نباید محتوای داخلی داشته باشد.")
        elif b.type == "hero":
            if not b.title:
                issues.append(f"{where}: تیتر # الزامی است.")
            elif len(b.title) > 80:
                issues.append(f"{where}: تیتر hero نباید بیش از ۸۰ نویسه باشد.")
            if len(b.subtitle) > 200:
                issues.append(f"{where}: زیرعنوان hero نباید بیش از ۲۰۰ نویسه باشد.")
            if b.image:
                if not ID_RE.match(b.image) or b.image not in known_ids:
                    issues.append(f"{where}: تصویر {b.image} در کتابخانه‌ی تصویر نیست.")
                if len(b.image_alt) < 3:
                    issues.append(f"{where}: برای تصویر hero باید alt حداقل ۳ نویسه‌ای بدهی.")
        elif b.type == "section":
            if b.image:
                if not ID_RE.match(b.image) or b.image not in known_ids:
                    issues.append(f"{where}: تصویر {b.image} در کتابخانه‌ی تصویر نیست.")
                if len(b.image_alt) < 3:
                    issues.append(f"{where}: برای تصویر section باید alt حداقل ۳ نویسه‌ای بدهی.")
        elif b.type == "features":
            if not (3 <= len(b.items) <= 8):
                issues.append(f"{where}: تعداد آیتم‌های features باید بین ۳ تا ۸ باشد.")
            for it in b.items:
                if it.get("icon") and it["icon"] not in ICONS:
                    issues.append(f"{where}: آیکون ناشناخته است: {it['icon']}")
        elif b.type == "stats":
            if not (2 <= len(b.items) <= 4):
                issues.append(f"{where}: تعداد آیتم‌های stats باید بین ۲ تا ۴ باشد.")
        elif b.type == "steps":
            if not (3 <= len(b.items) <= 7):
                issues.append(f"{where}: تعداد آیتم‌های steps باید بین ۳ تا ۷ باشد.")
        elif b.type == "faq":
            if not (3 <= len(b.items) <= 10):
                issues.append(f"{where}: تعداد سوالات faq باید بین ۳ تا ۱۰ باشد.")
        elif b.type == "gallery":
            if not (3 <= len(b.images) <= 8):
                issues.append(f"{where}: تعداد تصاویر gallery باید بین ۳ تا ۸ باشد.")
            for img in b.images:
                if not ID_RE.match(img.asset_id) or img.asset_id not in known_ids:
                    issues.append(f"{where}: تصویر {img.asset_id} در کتابخانه نیست.")
                if len(img.alt) < 3:
                    issues.append(f"{where}: alt تصویر {img.asset_id} باید حداقل ۳ نویسه باشد.")

    if h1_count != 1:
        issues.append("دقیقاً یک تیتر اصلی (# ) در کل صفحه لازم است.")

    for s, cnt in slot_counts.items():
        if cnt != 1:
            issues.append(f"اسلات {s} باید دقیقاً یک بار باشد (فعلاً {cnt}).")

    if "resume" not in all_ctas:
        issues.append("حداقل یک دکمه‌ی cta:resume لازم است.")
    if "phone" not in all_ctas:
        issues.append("حداقل یک دکمه‌ی cta:phone لازم است.")

    return issues[:MAX_PROBLEMS]


def _build_image(
    asset_id: str, alt: str, library: dict[str, Path], media_by_sha: dict
) -> dict | None:
    if not asset_id or asset_id not in library:
        return None
    vs = webp_variants(library[asset_id], widths=(640, 1280, 1920))
    for v in vs:
        media_by_sha[v["sha256"]] = v["item"]
    return image_payload(alt, vs)


def to_site_doc(parsed: LandingDoc, library: dict[str, Path]) -> tuple[dict, list]:
    """Convert a parsed LandingDoc into FaraBakhsh JSON payload + list of MediaItems."""
    media_by_sha: dict = {}
    og = _build_image(
        parsed.seo.og_image or "", parsed.seo.title or "فرابخش تهویه", library, media_by_sha
    )
    out_blocks: list[dict] = []

    for b in parsed.blocks:
        if b.type == "hero":
            out_blocks.append(
                {
                    "type": "hero",
                    "title": b.title,
                    "subtitle_html": _render_blocks_html(b.subtitle),
                    "image": _build_image(b.image or "", b.image_alt, library, media_by_sha),
                    "ctas": [c.model_dump() for c in b.ctas],
                }
            )
        elif b.type == "section":
            out_blocks.append(
                {
                    "type": "section",
                    "heading": b.heading,
                    "body_html": _render_blocks_html(b.body),
                    "image": _build_image(b.image or "", b.image_alt, library, media_by_sha),
                    "side": b.side,
                }
            )
        elif b.type == "features":
            out_blocks.append(
                {
                    "type": "features",
                    "heading": b.heading,
                    "items": b.items,
                }
            )
        elif b.type == "stats":
            out_blocks.append({"type": "stats", "items": b.items})
        elif b.type == "steps":
            out_blocks.append({"type": "steps", "heading": b.heading, "items": b.items})
        elif b.type == "gallery":
            imgs = []
            for img in b.images:
                built = _build_image(img.asset_id, img.alt, library, media_by_sha)
                if built:
                    imgs.append(built)
            out_blocks.append({"type": "gallery", "heading": b.heading, "images": imgs})
        elif b.type == "faq":
            out_blocks.append(
                {
                    "type": "faq",
                    "heading": b.heading,
                    "items": [
                        {"q": it["q"], "a_html": _render_blocks_html(it["a"])} for it in b.items
                    ],
                }
            )
        elif b.type == "cta":
            out_blocks.append(
                {
                    "type": "cta",
                    "heading": b.heading,
                    "text": b.text,
                    "ctas": [c.model_dump() for c in b.ctas],
                }
            )
        elif b.type == "slot":
            out_blocks.append({"type": "slot", "name": b.name, "heading": b.heading})

    doc = {
        "schema_version": 1,
        "seo": {
            "title": parsed.seo.title,
            "description": parsed.seo.description,
            "keywords": parsed.seo.keywords,
            "og_image": og,
        },
        "blocks": out_blocks,
    }
    return doc, list(media_by_sha.values())
