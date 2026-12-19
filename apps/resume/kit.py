"""Markdown -> branded A4 PDF.

The look lives in apps/resume/md2pdf/ (copied from MD2PDF, never edited). This module holds the pure
helpers (HTML building, lint) and ONE Chromium job that runs on the shared render-worker thread (no ORM inside).
"""

import base64
import hashlib
import html
import io
import os
import re
import uuid
from functools import lru_cache
from pathlib import Path

import yaml
from django.conf import settings
from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt
from markupsafe import Markup
from mdit_py_plugins.tasklists import tasklists_plugin
from PIL import Image
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound
from pypdf import PdfReader, PdfWriter

from apps.workflows import render
from apps.workflows.render_policy import decide

KIT = Path(__file__).resolve().parent / "md2pdf"
RENDER_REV = (
    2  # bump when the logic of this module changes the output: it is part of the PDF cache key
)
PRINT_MAX_SIDE, PRINT_QUALITY = 1600, 82
DEFAULT_THEME = "architectural-navy"
THEMES = {
    "architectural-navy": {"class": "architectural", "name": "معماری سرمه‌ای"},
    "editorial-serif": {"class": "editorial", "name": "نشریه رسمی"},
    "executive-band": {"class": "executive", "name": "نوار اجرایی"},
    "minimal-thermal": {"class": "minimal", "name": "ساده حرارتی"},
    "modern-split": {"class": "split", "name": "اسپلیت مدرن"},
}
META_KEYS = {
    "title",
    "subtitle",
    "edition",
    "cover_image",
    "split_image_1",
    "split_image_2",
    "stats",
}
MAX_GROUP, MAX_TABLE_ROWS, MAX_CODE_LINES = 6, 16, 30
MIME = {".svg": "image/svg+xml", ".woff2": "font/woff2"}
FRONT = re.compile(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n?", re.DOTALL)


def images_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "images"


def pdf_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "pdf"


def work_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "work"


def pages_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "pages"


def public_dir() -> Path:
    return Path(settings.MEDIA_ROOT) / "resume" / "public"


def print_copy(path: Path) -> Path:
    """Smaller copy only for PDF rendering (the library keeps the original file untouched)."""
    out = work_dir() / "print" / f"{path.stem}-{PRINT_MAX_SIDE}{path.suffix}"
    if out.is_file():
        return out
    with Image.open(path) as im:
        if max(im.size) <= PRINT_MAX_SIDE:
            return path
        im.thumbnail((PRINT_MAX_SIDE, PRINT_MAX_SIDE), Image.Resampling.LANCZOS)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + f".{uuid.uuid4().hex[:6]}.tmp")
        if im.mode in ("RGBA", "LA", "P"):
            im.save(tmp, "PNG", optimize=True)
        else:
            im.convert("RGB").save(
                tmp, "JPEG", quality=PRINT_QUALITY, optimize=True, progressive=True
            )
        os.replace(tmp, out)
    return out


@lru_cache(maxsize=1)
def company() -> dict:
    return yaml.safe_load((KIT / "company.yaml").read_text(encoding="utf-8"))["company"]


@lru_cache(maxsize=1)
def digest() -> str:
    """Fingerprint of everything that decides how a PDF looks (part of the cache key)."""
    h = hashlib.sha256(str(RENDER_REV).encode())
    files = [*KIT.glob("*.css"), *KIT.glob("*.html"), *KIT.glob("*.yaml"), KIT / "logo.svg"]
    for p in sorted([*files, *(KIT / "themes").glob("*.css")]):
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def split_frontmatter(text: str) -> tuple[dict, str]:
    m = FRONT.match(text)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"front matter خراب است: {str(exc)[:200]}") from exc
    if not isinstance(meta, dict):
        raise ValueError("front matter باید فهرست «کلید: مقدار» باشد")
    return meta, text[m.end() :]


# ------------------------------------------------------------------ Markdown -> HTML
def _data_uri(path: Path) -> str:
    return f"data:{MIME[path.suffix.lower()]};base64," + base64.b64encode(path.read_bytes()).decode(
        "ascii"
    )


def _uri(path: Path | None) -> str:
    return path.resolve().as_uri() if path else ""


def _fonts_css() -> str:
    css = (KIT / "fonts.css").read_text(encoding="utf-8")
    return re.sub(
        r'url\("(fonts/[^"]+)"\)', lambda m: f'url("{(KIT / m.group(1)).resolve().as_uri()}")', css
    )


def _highlight(code: str, lang: str) -> str:
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    return highlight(code, lexer, HtmlFormatter(nowrap=True))


def _md(images: dict[str, Path]) -> MarkdownIt:
    md = MarkdownIt("gfm-like", {"html": False, "linkify": True, "typographer": False})
    md.use(tasklists_plugin, enabled=False, label=False, label_after=False)
    md.enable("table")
    md.enable("strikethrough")

    def render_fence(self, tokens, idx, options, env):
        tok = tokens[idx]
        lang = (tok.info or "").strip().split()[0] if tok.info else ""
        cls = f' class="language-{html.escape(lang)}"' if lang else ""
        return f'<pre class="codehilite"><code{cls}>{_highlight(tok.content, lang)}</code></pre>\n'

    def render_image(self, tokens, idx, options, env):
        tok = tokens[idx]
        path = images.get(tok.attrGet("src") or "")
        if path is None:  # lint refuses unknown ids; a PDF must still render
            return ""
        title = tok.attrGet("title") or ""
        title_attr = f' title="{html.escape(title)}"' if title else ""
        return f'<img src="{html.escape(_uri(path))}" alt="{html.escape(tok.content or "")}"{title_attr}>'

    md.add_render_rule("fence", render_fence)
    md.add_render_rule("image", render_image)
    return md


_IMG_RUN = re.compile(r"(?:<p>\s*(?:<img\b[^>]*>\s*(?:<br\s*/?>\s*)?)+</p>\s*)+", re.I)
_IMG = re.compile(r"<img\b([^>]*)>", re.I)
_ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


def _caption(img: dict) -> str:
    c = img.get("title") or img.get("alt") or ""
    return f"<figcaption>{c}</figcaption>" if c else ""


def _card(img: dict) -> str:
    return (
        '<figure class="img-card">'
        f'<div class="img-frame"><img src="{img.get("src", "")}" alt="{img.get("alt", "")}"></div>'
        f"{_caption(img)}</figure>"
    )


def _single(img: dict) -> str:
    return (
        f'<figure class="img-single"><img src="{img.get("src", "")}" alt="{img.get("alt", "")}">'
        f"{_caption(img)}</figure>"
    )


def _rows(n: int) -> list[int]:
    """Row sizes of a group of n pictures: 4 -> 2+2, 5 -> 3+2, 6 -> 3+3, 7 -> 3+2+2 ..."""
    rows, left = [], n
    while left:
        if left == 4:
            rows += [2, 2]
            break
        rows.append(min(3, left))
        left -= rows[-1]
    return rows


def _group(m: re.Match) -> str:
    imgs = [{k.lower(): v for k, v in _ATTR.findall(a)} for a in _IMG.findall(m.group(0))]
    if not imgs:
        return m.group(0)
    if len(imgs) == 1:
        return _single(imgs[0]) + "\n"
    if len(imgs) <= 3:
        return f'<div class="img-grid cols-{len(imgs)}">{"".join(map(_card, imgs))}</div>\n'
    out, i = [], 0
    for size in _rows(len(imgs)):
        cards = "".join(map(_card, imgs[i : i + size]))
        out.append(f'<div class="img-grid-row cols-{size}">{cards}</div>')
        i += size
    return f'<div class="img-grid">{"".join(out)}</div>\n'


def _enhance(body: str) -> str:
    body = _IMG_RUN.sub(_group, body)
    body = re.sub(
        r"(<table\b.*?</table>)", r'<div class="table-wrap">\1</div>', body, flags=re.S | re.I
    )
    body = re.sub(
        r'<input[^>]*class="task-list-item-checkbox"[^>]*checked[^>]*>',
        '<span class="task-check checked">✓</span>',
        body,
    )
    return re.sub(
        r'<input[^>]*class="task-list-item-checkbox"[^>]*>',
        '<span class="task-check"></span>',
        body,
    )


def build_html(text: str, theme: str, images: dict[str, Path]) -> tuple[str, dict, dict, str]:
    """-> (full HTML, company, meta, logo data URI). `images`: asset_id -> file on disk."""
    meta, body_md = split_frontmatter(text)
    co = company()
    body = _enhance(_md(images).render(body_md))
    logo_uri = _data_uri(KIT / co.get("logo", "logo.svg"))
    cover = images.get(str(meta.get("cover_image") or ""))
    s1, s2 = (images.get(str(meta.get(k) or ""), cover) for k in ("split_image_1", "split_image_2"))
    env = Environment(loader=FileSystemLoader(str(KIT)), autoescape=select_autoescape(["html"]))
    page = env.get_template("document.html").render(
        company=co,
        meta=meta,
        theme_id=theme,
        theme_class=THEMES[theme]["class"],
        fonts_css=Markup(_fonts_css()),
        base_css=Markup((KIT / "base.css").read_text(encoding="utf-8")),
        theme_css=Markup((KIT / "themes" / f"{theme}.css").read_text(encoding="utf-8")),
        logo_uri=logo_uri,
        cover_image_uri=_uri(cover),
        split_img_1_uri=_uri(s1),
        split_img_2_uri=_uri(s2),
        body_html=Markup(body),
    )
    return page, co, meta, logo_uri


# ------------------------------------------------------------------ PDF
def header_footer(co: dict, logo_uri: str, title: str) -> tuple[str, str]:
    reg = _data_uri(KIT / "fonts" / "Vazirmatn-FD-NL-Regular.woff2")
    bold = _data_uri(KIT / "fonts" / "Vazirmatn-FD-NL-Bold.woff2")
    face = (
        f'@font-face{{font-family:"VazH";src:url("{reg}") format("woff2");font-weight:400;font-style:normal;}}'
        f'@font-face{{font-family:"VazH";src:url("{bold}") format("woff2");font-weight:700;font-style:normal;}}'
    )
    esc = html.escape
    header = f"""
    <style>{face}</style>
    <div dir="rtl" style="
      width:100%; margin:0 16mm; padding-bottom:6px;
      border-bottom:1px solid rgba(19,51,93,0.16);
      display:flex; justify-content:space-between; align-items:center;
      font-family:'VazH', sans-serif; font-size:7.5pt; color:#64748b;
      -webkit-print-color-adjust:exact;
    ">
      <div style="display:flex; align-items:center; gap:7px;">
        <img src="{logo_uri}" style="width:16px; height:16px; object-fit:contain;" />
        <strong style="color:#13335d; font-weight:700; font-size:8pt;">{esc(co["name"])}</strong>
        <span style="color:#cbd5e1;">|</span>
        <span>{esc(co["document_type"])}</span>
      </div>
      <div style="color:#64748b; font-size:7.2pt;">{esc(title)}</div>
    </div>
    """
    footer = f"""
    <style>{face}</style>
    <div dir="rtl" style="
      width:100%; margin:0 16mm; padding-top:6px;
      border-top:1px solid rgba(19,51,93,0.14);
      display:flex; justify-content:space-between; align-items:center;
      font-family:'VazH', sans-serif; font-size:7.2pt; color:#64748b;
      -webkit-print-color-adjust:exact;
    ">
      <div style="display:flex; align-items:center; gap:8px;">
        <span style="display:inline-flex; height:3px; width:28px; overflow:hidden; border-radius:2px;">
          <span style="flex:1; background:#13335d;"></span>
          <span style="width:8px; background:#c82333;"></span>
          <span style="width:8px; background:#6469ff;"></span>
        </span>
        <span>{esc(co["website"])} · {esc(co["phone"])}</span>
      </div>
      <div style="color:#13335d; font-weight:700;">
        صفحه <span class="pageNumber"></span> از <span class="totalPages"></span>
      </div>
    </div>
    """
    return header, footer


def chromium_pdf(html_file: Path, header: str, footer: str) -> tuple[bytes, bytes]:
    """(cover pdf, body pdf) from ONE Chromium job on the render-worker thread. Always offline."""
    uri = html_file.resolve().as_uri()
    roots = (KIT, images_dir(), work_dir())
    zero = {"top": "0mm", "bottom": "0mm", "left": "0mm", "right": "0mm"}

    def guard(route):
        req = route.request
        ok = any(
            decide(req.url, req.resource_type, root=r, mode="offline", allowed_hosts=()).allow
            for r in roots
        )
        return route.continue_() if ok else route.abort()

    def job(browser):
        ctx = browser.new_context()
        try:
            ctx.route("**/*", guard)
            cover_page = ctx.new_page()
            cover_page.goto(uri, wait_until="load")
            cover_page.evaluate("() => document.fonts.ready")
            cover_page.wait_for_timeout(300)
            cover_page.add_style_tag(content=".content-page { display: none !important; }")
            cover = cover_page.pdf(
                format="A4", print_background=True, display_header_footer=False, margin=zero
            )
            body_page = ctx.new_page()
            body_page.goto(uri, wait_until="load")
            body_page.evaluate("() => document.fonts.ready")
            body_page.wait_for_timeout(300)
            body_page.add_style_tag(
                content=(
                    ".cover-page { display: none !important; } "
                    "@page { margin: 20mm 16mm 18mm 16mm; } "
                    "@page :first { margin: 20mm 16mm 18mm 16mm; }"
                )
            )
            body = body_page.pdf(
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template=header,
                footer_template=footer,
                margin={"top": "20mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
            )
            return cover, body
        finally:
            ctx.close()

    return render.run_on_browser(job)


PDF_RENDERER = chromium_pdf  # tests replace this


def render_pdf(text: str, theme: str, images: dict[str, Path]) -> bytes:
    sized = {k: print_copy(p) for k, p in images.items() if p.is_file()}
    page, co, meta, logo_uri = build_html(text, theme, sized)
    head, foot = header_footer(co, logo_uri, str(meta.get("title") or co["document_type"]))
    work_dir().mkdir(parents=True, exist_ok=True)
    f = work_dir() / f"{uuid.uuid4().hex}.html"
    f.write_text(page, encoding="utf-8")
    try:
        cover, body = PDF_RENDERER(f, head, foot)
    finally:
        f.unlink(missing_ok=True)
    writer = PdfWriter()
    for blob in (cover, body):
        for pg in PdfReader(io.BytesIO(blob)).pages:
            writer.add_page(pg)
    writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)
    writer.add_metadata(
        {
            "/Title": f"{meta.get('title', '')} - {co['name']}",
            "/Author": co["legal_name"],
            "/Subject": co["document_type"],
            "/Creator": "Slidegen resume",
        }
    )
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ------------------------------------------------------------------ lint
IMG_TOKEN = r'!\[[^\]\n]*\]\(\s*[^)\s]+(?:\s+"[^"\n]*")?\s*\)'
IMG_LINE = re.compile(rf"(?:{IMG_TOKEN}[ \t]*)+")
IMG_SRC = re.compile(r"!\[[^\]\n]*\]\(\s*([^)\s]+)")
IMG_ID = re.compile(r"img_[0-9a-f]{8}")
FENCE = re.compile(r"^\s{0,3}(```|~~~)")
H1, H5 = re.compile(r"^#\s"), re.compile(r"^#{5,}\s")
HTML_TAG = re.compile(r"<(?!https?://|mailto:)[A-Za-z/!]")
SCHEME = re.compile(r"\]\(\s*([A-Za-z][A-Za-z0-9+.\-]*):")


def _lint_meta(meta: dict, known: set[str]) -> list[str]:
    out = [f"کلید ناشناخته در front matter: {k}" for k in meta if k not in META_KEYS]
    for k in ("title", "subtitle"):
        if not isinstance(meta.get(k), str) or not meta[k].strip():
            out.append(f'{k} در front matter لازم است و باید متن باشد (داخل " ")')
    if "edition" in meta and not isinstance(meta["edition"], str):
        out.append('edition باید متن باشد (داخل " ")')
    for k in ("cover_image", "split_image_1", "split_image_2"):
        if (k == "cover_image" or k in meta) and str(meta.get(k)) not in known:
            out.append(f"{k}: شناسه‌ی تصویر موجود نیست ({meta.get(k)!r}); از list_assets بگیر")
    stats = meta.get("stats", [])
    ok = (
        isinstance(stats, list)
        and len(stats) <= 4
        and all(
            isinstance(s, dict)
            and isinstance(s.get("value"), str)
            and isinstance(s.get("label"), str)
            for s in stats
        )
    )
    if not ok:
        out.append('stats حداکثر ۴ مورد است و هر مورد value و label متنی (داخل " ") دارد')
    return out


def _lint_body(body: str, offset: int, known: set[str]) -> list[str]:
    out: list[str] = []
    lines = body.split("\n")
    kinds: list[str] = []  # code | blank | image | text
    fence, fence_start = None, 0
    for i, line in enumerate(lines):
        n = offset + i + 1
        m = FENCE.match(line)
        if fence is None and m:
            fence, fence_start = m.group(1), i
            kinds.append("code")
            continue
        if fence is not None:
            kinds.append("code")
            if line.strip().startswith(fence):
                if i - fence_start - 1 > MAX_CODE_LINES:
                    out.append(
                        f"خط {offset + fence_start + 1}: بلوک کد بیش از {MAX_CODE_LINES} خط دارد؛ کوتاه‌ترش کن"
                    )
                fence = None
            continue
        if not line.strip():
            kinds.append("blank")
            continue
        if H1.match(line):
            out.append(f"خط {n}: عنوان سطح ۱ (# ) ممنوع است؛ عنوان سند در front matter است")
        elif H5.match(line):
            out.append(f"خط {n}: عنوان سطح ۵ و بالاتر استایل ندارد؛ از ### یا #### استفاده کن")
        probe = re.sub(r"`[^`\n]*`", "", line)
        if HTML_TAG.search(probe):
            out.append(f"خط {n}: HTML خام ممنوع است (به‌صورت متن چاپ می‌شود)؛ فقط Markdown")
        for sm in SCHEME.finditer(probe):
            if sm.group(1).lower() not in ("http", "https", "mailto"):
                out.append(
                    f"خط {n}: پیوند با پروتکل غیرمجاز {sm.group(1)}: ؛ فقط https، http و mailto"
                )
        if "![" in line:
            if IMG_LINE.fullmatch(line.rstrip()):
                kinds.append("image")
                for src in IMG_SRC.findall(line):
                    if not IMG_ID.fullmatch(src) or src not in known:
                        out.append(
                            f"خط {n}: شناسه‌ی تصویر {src!r} موجود نیست؛ شناسه‌ها را از list_assets بگیر"
                        )
                continue
            out.append(f"خط {n}: تصویر باید تنها در یک خط مستقل بیاید: ![کپشن](img_xxxxxxxx)")
        kinds.append("text")
    if fence is not None:
        out.append("بلوک کد بسته نشده است (``` ناجفت)")

    count, flagged = 0, False
    for i, k in enumerate(kinds):
        if k == "image":
            prev = kinds[i - 1] if i else "blank"
            nxt = kinds[i + 1] if i + 1 < len(kinds) else "blank"
            if prev not in ("blank", "image") or nxt not in ("blank", "image"):
                out.append(f"خط {offset + i + 1}: قبل و بعد از خط تصویر باید خط خالی باشد")
            count += len(IMG_SRC.findall(lines[i]))
            if count > MAX_GROUP and not flagged:
                flagged = True
                out.append(
                    f"خط {offset + i + 1}: بیش از {MAX_GROUP} تصویر پشت‌سرهم؛ گروه را با یک پاراگراف بشکن"
                )
        elif k != "blank":
            count, flagged = 0, False

    run = 0
    for i in range(len(lines) + 1):
        is_row = i < len(lines) and kinds[i] != "code" and lines[i].lstrip().startswith("|")
        if is_row:
            run += 1
            continue
        if run - 2 > MAX_TABLE_ROWS:
            out.append(
                f"خط {offset + i - run + 1}: جدول بیش از {MAX_TABLE_ROWS} ردیف دارد و در یک صفحه جا نمی‌شود؛ آن را به دو جدول بشکن"
            )
        run = 0
    return out


def lint(text: str, known: set[str]) -> list[str]:
    """Problems that would break or ruin the printed resume. [] = fine. `known`: usable picture ids."""
    try:
        meta, body = split_frontmatter(text)
    except ValueError as exc:
        return [str(exc)]
    issues = _lint_meta(meta, known) if meta else ["front matter ندارد: فایل باید با --- شروع شود"]
    issues += _lint_body(body, text.count("\n", 0, len(text) - len(body)), known)
    return issues[:20]
