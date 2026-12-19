# فاز ۳۷ — رزومه‌ی شرکت

**هدف:** بخش «رزومه» در پنل با یک رزومه و یک لوگو. رزومه‌ساز یک ایجنت پایدار است که با Markdown کار می‌کند و ابزارهای بینایی، اسکیل، رونویسی و ایجنت تصویر را دارد. رزومه با هر پنج قالب MD2PDF قابل پیش‌نمایش و دانلود است و یک قالب پیش‌فرض دارد. نسخه‌ها فقط‌افزودنی‌اند. هر تغییر یک پیش‌نویس است و فقط با تایید کاربر منتشر می‌شود. کاربر هم می‌تواند دستی ویرایش کند.
**پیش‌نیاز:** فازهای ۰ تا ۳۶. در ابتدای سشن کاربر مسیر پروژه‌ی `MD2PDF` را می‌دهد (در این سند `$MD2PDF`). اگر ندادند بپرس.

## قوانین سخت (ضد اضافه‌کاری، فقط برای همین فاز)

1. فقط چیزی بساز که این سند می‌گوید. هر فایل، مدل، فیلد، endpoint، صفحه، ابزار، کتابخانه، migration و تست خارج از سند ممنوع است. `admin.py` برای `apps/resume` نساز.
2. به قالب‌ها، CSS تم‌ها، `base.css` و فونت‌های MD2PDF دست نزن. فقط دقیقاً همین تبدیل‌های گام ۰ مجازند. «بهتر کردن» طراحی ممنوع است.
3. مسیر عمومی تازه ممنوع است (قاعده‌ی ۵۴). همه‌ی آدرس‌های رزومه پشت ورود پنل‌اند. `/panel/resume/` همان «آدرس رزومه» است.
4. async، SSE، کتابخانه‌ی JS تازه، refactor بی‌ربط و فرمت‌دهی کد بی‌ربط ممنوع است. تنها ویرایش‌های فایل‌های موجود همان‌هایی‌اند که در گام ۹ و ۱۰ نوشته شده.
5. فقط تست‌های گام ۱۳. تست دیگری ننویس. هر `read_text`/`write_text`/`open` متنی `encoding="utf-8"` صریح دارد (قاعده‌ی ۳۴).
6. هیچ بخشی به بعد موکول نمی‌شود. اگر نام یا امضای کدی با کد واقعی نخواند، کد واقعی را بخوان و کوچک‌ترین سازگاری را بده. اگر ابهام تصمیم‌گیری بود بپرس.
7. آخر کار: `make lint && make test && uv run python manage.py doctor`، سپس STATUS.md را به‌روز کن و با پیام `phase-37: resume` commit کن.

## تصمیم‌های قطعی

- **منبع حقیقت رزومه دیتابیس است** (`ResumeVersion`). فایل `resume/resume.md` در workspace هر گفتگو فقط نسخه‌ی کاری همان نوبت است. اول هر نوبت از جدیدترین نسخه بازنویسی می‌شود و آخر نوبتِ **کامل** (نه خطا و لغو) اگر عوض شده باشد یک `draft` می‌شود.
- **حداکثر یک draft و یک published** (قید یکتایی شرطی دیتابیس). نسخه‌ی قبلی هیچ‌وقت دست‌کاری نمی‌شود. ایجنت ابزار انتشار، حذف و بازگردانی ندارد. انتشار، رد و بازگردانی فقط در view پنل است و حین کار یک گفتگوی رزومه (`busy`) رد می‌شود.
- **هر گفتگوی رزومه یک `Run` با `workflow="resume"` است.** گراف و `registry` لازم نیست. Run مستقیم `DONE` ساخته می‌شود و پیام‌ها از `run_chat` می‌روند، پس صفحه‌ی پروژه، پولر روند کار، پیوست، ضبط صوت و هزینه‌ها بدون کار تازه کار می‌کنند.
- **تصویر رزومه همیشه `asset_id`** (`img_<sha8>`) است: `![کپشن](img_ab12cd34)`. کتابخانه‌ی `ResumeImage` عمومی است (`media/resume/images/`). هر گفتگو نسخه‌ی خودش را `Asset(found_by="resume")` می‌بیند تا `look`/`view_image`/`list_assets` کار کنند. تصویری که گفتگو پیدا کرده یا گرفته و رزومه استفاده کرده، هنگام ساخت draft به کتابخانه می‌رود.
- **PDF با Chromium** (همان خروجی دانلود) روی `render-worker` ساخته می‌شود و روی دیسک کش است. پیش‌نمایش در `<iframe>` همان PDF است.
- Markdown با `html=False` رندر می‌شود. در `document.html` `| safe` نمی‌ماند: مقدارها به‌صورت `Markup` از پایتون می‌آیند.
- لوگو و هویت شرکت ثابت‌اند (`company.yaml`). ایجنت نمی‌تواند عوضشان کند.
- **نمونه‌ی `profile.md` به‌صورت پیش‌نویس v1 وارد می‌شود، نه منتشرشده.** در این فاز هیچ چیزی بدون تایید کاربر منتشر نمی‌شود، حتی ورودی اولیه.

## گام ۰ — کپی kit از `$MD2PDF` به `apps/resume/md2pdf/`

پوشه‌ی `apps/resume/md2pdf/` (نه `kit/`، تا با ماژول `kit.py` یکی نشود) با این محتوا:

| مقصد | مبدأ | تغییر |
| --- | --- | --- |
| `base.css` | `templates/base.css` | بدون تغییر |
| `themes/*.css` | `templates/themes/*.css` | بدون تغییر |
| `document.html` | `templates/document.html` | فقط حذف چهار `\| safe` (`fonts_css`، `base_css`، `theme_css`، `body_html`) |
| `fonts.css` | `templates/fonts.css` | پوشش پایتونی (docstring بالا و `BASE_FONTS = """` و `"""` پایانی) حذف و CSS خالص شود؛ `url("assets/fonts/` ← `url("fonts/`؛ پنج بلوک `IBM Plex Sans Arabic` حذف شوند (هیچ تمی استفاده‌شان نمی‌کند) |
| `fonts/*.woff2` | `assets/fonts/` | فقط ۲۳ فایلی که `fonts.css` بعد از حذف بالا ارجاع می‌دهد: Vazirmatn (Light، FD-NL-Regular/Medium/SemiBold/Bold، ExtraBold)، Estedad (Medium تا Black)، Sahel (SemiBold/Bold/Black)، Shabnam (Medium/Bold)، Mikhak (SemiBold/Bold/ExtraBold)، Parastoo (Regular/Bold)، IBM-Plex-Mono (Regular/Medium) |
| `logo.svg`، `company.yaml`، `profile.md` | ریشه‌ی MD2PDF | بدون تغییر |
| `images/*.jpg` | `assets/images/` | بدون تغییر (۱۲ عکس نمونه؛ منبع seed) |

اگر `fonts.css` فایلی را ارجاع می‌دهد که در `assets/fonts` نیست، متوقف شو و بپرس.

## گام ۱ — وابستگی‌ها و app

```bash
uv add "markdown-it-py[linkify]>=3.0.0" "mdit-py-plugins>=0.4.2" "pygments>=2.18.0" "jinja2>=3.1.4"
```

`uv.lock` را commit کن. فایل‌های `apps/resume/__init__.py` (خالی) و `apps/resume/apps.py`:

```python
from django.apps import AppConfig


class ResumeConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.resume"
    label = "resume"
```

در `config/settings.py` به `INSTALLED_APPS` بعد از `"apps.leads"` اضافه کن: `"apps.resume"`. در `apps/core/management/commands/doctor.py` به `PACKAGES` اضافه کن: `"markdown_it"`, `"mdit_py_plugins"`, `"jinja2"`, `"pygments"`.

## گام ۲ — `apps/resume/models.py`

```python
from django.db import models
from django.db.models import Q


class ResumeVersion(models.Model):
    """One immutable text of the resume. A change is always a NEW version; the body never changes."""

    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        PUBLISHED = "published", "منتشرشده"
        SUPERSEDED = "superseded", "جایگزین‌شده"
        REJECTED = "rejected", "ردشده"

    class Source(models.TextChoices):
        AGENT = "agent", "رزومه‌ساز"
        USER = "user", "ویرایش دستی"
        IMPORT = "import", "ورودی اولیه"
        RESTORE = "restore", "بازگردانی"

    number = models.PositiveIntegerField(unique=True)
    body = models.TextField()
    sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    source = models.CharField(max_length=10, choices=Source.choices)
    note = models.CharField(max_length=300, blank=True)
    feedback = models.CharField(max_length=500, blank=True)
    base = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    run_id = models.UUIDField(
        null=True, blank=True
    )  # the resume chat that made it (not a FK: chats may go)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["status"], condition=Q(status="draft"), name="uniq_resume_one_draft"
            ),
            models.UniqueConstraint(
                fields=["status"], condition=Q(status="published"), name="uniq_resume_one_published"
            ),
        ]

    @property
    def chip(self) -> str:
        return {
            "published": "done",
            "draft": "waiting_input",
            "rejected": "rejected",
            "superseded": "disabled",
        }[self.status]


class ResumeImage(models.Model):
    """The picture library of the resume. The id is img_<sha8> of the stored bytes, like every Asset."""

    asset_id = models.CharField(max_length=20, unique=True)
    file = models.CharField(
        max_length=300
    )  # relative to MEDIA_ROOT: resume/images/<asset_id>.<ext>
    sha256 = models.CharField(max_length=64)
    mime = models.CharField(max_length=40)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    caption = models.CharField(max_length=300, blank=True)
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class ResumeSettings(models.Model):  # singleton: pk=1
    default_theme = models.CharField(max_length=30, default="architectural-navy")
```

## گام ۳ — `apps/resume/kit.py`

تبدیل Markdown به HTML و PDF، به‌علاوه‌ی `lint`. منطق از `build.py` گرفته شده و فقط این تفاوت‌ها را دارد:

- `html=False` است.
- تصویر فقط با `asset_id` می‌آید.
- Chromium روی `render-worker` اجرا می‌شود و هر درخواستش از `render_policy.decide` می‌گذرد.

```python
"""Markdown -> branded A4 PDF.

The look lives in apps/resume/md2pdf/ (copied from MD2PDF, never edited). This module holds the pure
helpers (HTML building, lint) and ONE Chromium job that runs on the shared render-worker thread (no ORM inside).
"""

import base64
import hashlib
import html
import io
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
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound
from pypdf import PdfReader, PdfWriter

from apps.workflows import render
from apps.workflows.render_policy import decide

KIT = Path(__file__).resolve().parent / "md2pdf"
RENDER_REV = (
    1  # bump when the logic of this module changes the output: it is part of the PDF cache key
)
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
    page, co, meta, logo_uri = build_html(text, theme, images)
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
```

## گام ۴ — `apps/resume/service.py`

تنها ماژولی که `ResumeVersion` و `ResumeImage` را می‌نویسد. توجه: importها شامل `IntegrityError` و `AssetError` است و `ensure_seed` نمونه را به‌صورت **پیش‌نویس v1** وارد می‌کند، نه منتشرشده.

```python
"""Versions, pictures and PDFs of the company resume. The ONLY writer of ResumeVersion / ResumeImage."""

import hashlib
import os
import re
import shutil
import time
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.resume import kit
from apps.resume.models import ResumeImage, ResumeSettings, ResumeVersion
from apps.workflows import runner, skill_runtime
from apps.workflows.assets import AssetError, process_image
from apps.workflows.models import Asset, Run, RunMessage

V = ResumeVersion.Status
FILE = "resume/resume.md"  # the working copy inside every resume chat's workspace
RASTER = ("image/jpeg", "image/png")
ID_RE = re.compile(r"img_[0-9a-f]{8}")
PDF_KEEP_DAYS = 30


class ResumeError(Exception):
    """The message is Persian and is shown to the user and to the agent."""


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").strip() + "\n"


def published() -> ResumeVersion | None:
    return ResumeVersion.objects.filter(status=V.PUBLISHED).first()


def draft() -> ResumeVersion | None:
    return ResumeVersion.objects.filter(status=V.DRAFT).first()


def latest() -> ResumeVersion | None:
    """The version the next change starts from: the draft waiting for the user, else the published one."""
    return draft() or published()


# ------------------------------------------------------------------ pictures
def image_path(im: ResumeImage) -> Path:
    return Path(settings.MEDIA_ROOT) / im.file


def store_image(
    asset_id, data: bytes, *, ext, mime, width, height, meta, caption=""
) -> ResumeImage:
    """Store bytes AS THEY ARE under a given id (the id is the hash of exactly these bytes)."""
    existing = ResumeImage.objects.filter(asset_id=asset_id).first()
    if existing:
        return existing
    rel = f"resume/images/{asset_id}.{ext}"
    target = Path(settings.MEDIA_ROOT) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return ResumeImage.objects.create(
        asset_id=asset_id,
        file=rel,
        sha256=hashlib.sha256(data).hexdigest(),
        mime=mime,
        width=width,
        height=height,
        size_bytes=len(data),
        caption=caption[:300],
        meta=meta,
    )


SRC = ResumeVersion.Source
GREETING = (
    "رزومه‌ی شرکت آماده‌ی ویرایش است. بنویس چه چیزی عوض شود؛ می‌توانی سند، PDF، صوت یا تصویر هم پیوست کنی. "
    "هر تغییر یک پیش‌نویس تازه می‌شود و تا وقتی در صفحه‌ی رزومه تایید نکنی منتشر نمی‌شود."
)


class LintError(ResumeError):
    def __init__(self, problems: list[str]):
        super().__init__("؛ ".join(problems[:3]))
        self.problems = problems


# ------------------------------------------------------------------ settings and pictures
def default_theme() -> str:
    row = ResumeSettings.objects.filter(pk=1).first()
    return row.default_theme if row and row.default_theme in kit.THEMES else kit.DEFAULT_THEME


def set_default_theme(theme: str) -> None:
    if theme not in kit.THEMES:
        raise ResumeError("قالب ناشناخته است")
    ResumeSettings.objects.update_or_create(pk=1, defaults={"default_theme": theme})


def add_image(raw: bytes, caption: str = "") -> ResumeImage:
    """A picture from the user (panel upload, seed): verified and re-encoded; id = img_<sha8> of the stored bytes."""
    try:
        data, ext, w, h, meta = process_image(raw)
    except AssetError as exc:
        raise ResumeError("فایل تصویر معتبر نیست (png، jpg، webp یا gif)") from exc
    asset_id = f"img_{hashlib.sha256(data).hexdigest()[:8]}"
    mime = "image/png" if ext == "png" else "image/jpeg"
    return store_image(
        asset_id, data, ext=ext, mime=mime, width=w, height=h, meta=meta, caption=caption
    )


def library_ids() -> set[str]:
    return set(ResumeImage.objects.values_list("asset_id", flat=True))


def image_map() -> dict[str, Path]:
    return {im.asset_id: image_path(im) for im in ResumeImage.objects.all()}


def known_for_run(run_id) -> set[str]:
    """Picture ids a chat may write: the library plus the raster pictures this chat received or found."""
    mine = Asset.objects.filter(run_id=run_id, mime__in=RASTER).values_list("asset_id", flat=True)
    return library_ids() | set(mine)


# ------------------------------------------------------------------ the lock
def chat_busy() -> bool:
    for run in Run.objects.filter(workflow="resume", busy=True):
        runner.heal_busy(run)  # a chat thread that died with the server must not lock the page
    return Run.objects.filter(workflow="resume", busy=True).exists()


def ensure_idle() -> None:
    if chat_busy():
        raise ResumeError("یک گفتگوی رزومه در حال کار است؛ بعد از پایانش دوباره تلاش کن")


# ------------------------------------------------------------------ versions
def _next_number() -> int:
    return (ResumeVersion.objects.aggregate(m=Max("number"))["m"] or 0) + 1


@transaction.atomic
def create_draft(
    text: str,
    *,
    source: str,
    note: str = "",
    run_id=None,
    base_number: int | None = None,
    known: set[str] | None = None,
) -> ResumeVersion:
    """A NEW draft. A waiting draft only becomes `superseded`; no version is ever edited or deleted."""
    text = normalize(text)
    if problems := kit.lint(text, library_ids() if known is None else known):
        raise LintError(problems)
    cur = latest()
    if base_number is not None and (cur.number if cur else None) != base_number:
        raise ResumeError("رزومه در این فاصله عوض شد؛ از نسخه‌ی تازه دوباره شروع کن")
    if cur and cur.sha256 == sha(text):
        raise ResumeError("متن با نسخه‌ی فعلی یکی است؛ چیزی تغییر نکرده")
    ResumeVersion.objects.filter(status=V.DRAFT).update(
        status=V.SUPERSEDED, decided_at=timezone.now()
    )
    return ResumeVersion.objects.create(
        number=_next_number(),
        body=text,
        sha256=sha(text),
        status=V.DRAFT,
        source=source,
        note=note[:300],
        base=cur,
        run_id=run_id,
    )


def save_manual(text: str, base_number: int | None, note: str = "") -> ResumeVersion:
    ensure_idle()
    return create_draft(text, source=SRC.USER, note=note or "ویرایش دستی", base_number=base_number)


@transaction.atomic
def publish(number: int) -> ResumeVersion:
    ensure_idle()
    v = ResumeVersion.objects.filter(number=number, status=V.DRAFT).first()
    if v is None:
        raise ResumeError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    now = timezone.now()
    ResumeVersion.objects.filter(status=V.PUBLISHED).update(status=V.SUPERSEDED, decided_at=now)
    ResumeVersion.objects.filter(pk=v.pk).update(status=V.PUBLISHED, decided_at=now)
    v.refresh_from_db()
    return v


def reject(number: int, feedback: str = "") -> ResumeVersion:
    ensure_idle()
    n = ResumeVersion.objects.filter(number=number, status=V.DRAFT).update(
        status=V.REJECTED, feedback=feedback.strip()[:500], decided_at=timezone.now()
    )
    if not n:
        raise ResumeError("این نسخه پیش‌نویسِ منتظر تایید نیست")
    return ResumeVersion.objects.get(number=number)


def restore(number: int) -> ResumeVersion:
    """An old version comes back as a NEW draft (the old one is untouched)."""
    ensure_idle()
    old = ResumeVersion.objects.filter(number=number).first()
    if old is None:
        raise ResumeError("این نسخه وجود ندارد")
    return create_draft(old.body, source=SRC.RESTORE, note=f"بازگردانی نسخه‌ی {old.number}")


def ensure_seed() -> None:
    """First time: the sample profile.md of MD2PDF becomes DRAFT v1 and its pictures become the library."""
    if ResumeVersion.objects.exists():
        return
    try:
        with transaction.atomic():
            ids: dict[str, str] = {}
            for p in sorted((kit.KIT / "images").glob("*.jpg")):
                im = add_image(p.read_bytes(), caption=p.stem.replace("-", " "))
                ids[f"assets/images/{p.name}"] = im.asset_id
            text = (kit.KIT / "profile.md").read_text(encoding="utf-8")
            for path, asset_id in ids.items():
                text = text.replace(path, asset_id)
            create_draft(
                text,
                source=SRC.IMPORT,
                note="نمونه‌ی اولیه‌ی MD2PDF؛ پیش از تایید، متن و آمار را بازبینی کن",
            )
    except IntegrityError:
        return  # another request seeded at the same moment


# ------------------------------------------------------------------ resume chats
def new_chat() -> Run:
    ensure_seed()
    run = Run.objects.create(
        workflow="resume",
        title=f"رزومه {timezone.localtime():%m/%d %H:%M}",
        status=Run.Status.DONE,
        skills=skill_runtime.snapshot(),
    )
    RunMessage.objects.create(run=run, role="assistant", content=GREETING)
    return run


def sync_run(run_id) -> None:
    """Every library picture becomes an Asset of this chat, so look / view_image / list_assets work."""
    root = runner.workspace_root(run_id)
    (root / "assets").mkdir(parents=True, exist_ok=True)
    have = set(Asset.objects.filter(run_id=run_id).values_list("asset_id", flat=True))
    for im in ResumeImage.objects.exclude(asset_id__in=have):
        rel = f"assets/{im.asset_id}{Path(im.file).suffix}"
        dst = root / rel
        if not dst.exists():
            try:
                os.link(image_path(im), dst)
            except OSError:
                shutil.copyfile(image_path(im), dst)
        Asset.objects.create(
            run_id=run_id,
            asset_id=im.asset_id,
            path=rel,
            sha256=im.sha256,
            mime=im.mime,
            width=im.width,
            height=im.height,
            size_bytes=im.size_bytes,
            source_url=f"https://resume.local/{im.asset_id}",
            caption=im.caption,
            meta=im.meta,
            found_by="resume",
        )


def import_used(run_id, text: str) -> None:
    """Pictures this chat received or found and the resume now uses go to the library (same id, same bytes)."""
    root = runner.workspace_root(run_id)
    used = set(ID_RE.findall(text)) - library_ids()
    for a in Asset.objects.filter(run_id=run_id, asset_id__in=used, mime__in=RASTER):
        data = (root / a.path).read_bytes()
        if hashlib.sha256(data).hexdigest()[:8] != a.asset_id.removeprefix("img_"):
            continue  # not the processed bytes: never invent an id
        store_image(
            a.asset_id,
            data,
            ext=Path(a.path).suffix.lstrip("."),
            mime=a.mime,
            width=a.width,
            height=a.height,
            meta=a.meta,
            caption=a.caption,
        )


def prepare(run_id) -> ResumeVersion:
    """Start of a chat turn: library pictures visible, working copy = the newest version."""
    ensure_seed()
    sync_run(run_id)
    cur = latest()
    f = runner.workspace_root(run_id) / FILE
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(cur.body, encoding="utf-8")
    return cur


def finish(run_id, base: ResumeVersion, summary: str) -> str:
    """End of a turn that ended normally. Returns one Persian line for the reply ('' = nothing changed)."""
    f = runner.workspace_root(run_id) / FILE
    text = normalize(f.read_text(encoding="utf-8")) if f.is_file() else base.body
    if sha(text) == base.sha256:
        return ""
    import_used(run_id, text)
    try:
        v = create_draft(
            text,
            source=SRC.AGENT,
            note=" ".join(summary.split())[:300],
            run_id=run_id,
            base_number=base.number,
        )
    except LintError as exc:
        return "پیش‌نویس ساخته نشد؛ رزومه هنوز این مشکل‌ها را دارد: " + "؛ ".join(exc.problems[:3])
    except ResumeError as exc:
        return f"تغییر ذخیره نشد: {exc}"
    return f"پیش‌نویس نسخه‌ی {v.number} ساخته شد؛ در صفحه‌ی رزومه پیش‌نمایشش را ببین و تایید یا رد کن."


# ------------------------------------------------------------------ PDF
def prune_pdfs() -> None:
    cutoff = time.time() - PDF_KEEP_DAYS * 86400
    for p in kit.pdf_dir().glob("*.pdf"):
        if p.stat().st_mtime < cutoff:
            p.unlink(missing_ok=True)


def pdf_for(version: ResumeVersion, theme: str) -> Path:
    """The PDF of one version in one theme; cached on disk by (text, theme, look of the kit)."""
    if theme not in kit.THEMES:
        raise ResumeError("قالب ناشناخته است")
    key = hashlib.sha256(f"{version.sha256}:{theme}:{kit.digest()}".encode()).hexdigest()[:24]
    out = kit.pdf_dir() / f"{key}.pdf"
    if out.is_file():
        return out
    data = kit.render_pdf(version.body, theme, image_map())
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(out)
    prune_pdfs()
    return out
```

## گام ۵ — `apps/resume/agent.py`

رزومه‌ساز یک ایجنت پایدار است (رشته‌ی `resume`). مرجع آموزش Markdown در `GUIDE` است. هر عددی که در آن آمده از CSS و قالب‌های `md2pdf/` محاسبه شده. اگر بعداً `kit.py` یا قالب‌ها عوض شد، `GUIDE` را هم بازبینی کن و `kit.RENDER_REV` را بالا ببر.

````python
"""The resume writer: ONE persistent agent per resume chat.

It edits resume/resume.md, the working copy of the newest version. When the turn ends normally the system
turns a changed, lint-clean file into a DRAFT (apps/resume/service.py). The agent can never publish.
"""

from pathlib import Path

from django.conf import settings
from pydantic import BaseModel, Field

from apps.llm import router
from apps.resume import kit, service
from apps.resume.models import ResumeVersion
from apps.workflows import image_agent, prompts, runner, skill_runtime
from apps.workflows.agent_loop import (
    IMAGES_ORCHESTRATOR,
    AgentResult,
    Ctx,
    ToolOutput,
    ToolSpec,
    run_agent,
)
from apps.workflows.guards import guarded
from apps.workflows.models import Run
from apps.workflows.tools_fs import FS_TOOLS
from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs
from apps.workflows.tools_media import LIST_ASSETS_TOOL, LOOK_TOOL, VIEW_TOOL
from apps.workflows.workspace import SCOPES, Workspace

PROFILE = "resume"
AGENT = THREAD = "resume"
IMAGES = "resume-image"
MAX_STEPS = 40
MAX_TOKENS = 16000
FINALIZE = (
    "Stop calling tools now. Reply to the user in their language, in two to four short sentences: what you "
    "changed and in which section, what you could not find, and that a draft waits for their approval on the "
    "resume page. No technical terms."
)

GUIDE = """You are the Resume writer of ONE company. The company has exactly one resume and one logo. The resume is a Markdown file that the system prints as a branded A4 PDF in Persian (right to left). You keep one conversation per chat and the user talks only to you.

YOUR JOB
Change the resume as the user asks, using their documents, PDFs, audio and pictures as the source of truth. Never invent a fact, number, name, date, client or project: what you cannot find in the inputs or in the current resume you leave out, or you end your turn with ONE short Persian question.

HOW YOUR WORK IS KEPT SAFE
- The resume lives in the database as numbered versions that never change. At the start of every task the file resume/resume.md is rewritten from the newest version. The task lists the latest versions; a rejected draft comes with the user's feedback: honour it. resume_versions lists versions or reads an old one (for example to bring back wording the user liked).
- You edit ONLY resume/resume.md. When your turn ends normally, the file changed and it has no LINT problems, the system saves it as a new DRAFT. You cannot publish, reject, delete or restore anything: only the user does that, on the resume page, after previewing the PDF. Never say the resume is published; say a draft waits for their approval.
- Change only what was asked. Small change: fs_edit with one unique snippet. fs_write with overwrite=true only when the user asks for a full rewrite. Everything else (words, tables, pictures, front matter) stays character for character.
- After every write you get LINT lines. Fix all of them before you finish: a draft with LINT problems is not saved.

WORKFLOW
1. Read the inputs. Documents and the pasted message: read_document in chunks (ATTACHED INPUT id). Audio: transcribe_audio, then read_document. Pictures: look (one question about up to 8 pictures at once, the answer is saved text) or view_image before you place a picture. SVG logos and videos cannot be printed in the resume: say so if the user attaches them.
2. fs_read the part of resume/resume.md you will change (400 lines per call).
3. Pictures: list_assets shows every usable picture with its id, size and aspect. Use only those ids. Pictures the user attached arrive as ATTACHED: img_xxxxxxxx and can be used at once. For a new photo call ask_image_agent (once, for everything you need).
4. Edit, read the LINT lines, fix.
5. Reply in 2-4 short sentences (see the end).

THE PRINTED DOCUMENT
- Page 1 is the COVER, generated from the front matter and the company data. It has no header or footer and is clipped to one page (it never continues): keep its texts short.
- Pages 2..n are the BODY (everything after the front matter): A4, text area 178 x 259 mm, running header (logo, company name, document type, the front-matter title) and footer (website, phone, "page x of y"). Body text is 9 pt, about 100 characters per line and about 45 lines per page, paragraphs justified.
- After the last body line the system prints a contact strip by itself (logo, legal name, address, phones, registration number, website, e-mail, LinkedIn). Do not write the company address/phone block unless asked.
- You cannot force a page break, use raw HTML, or change colors, fonts or the theme from Markdown. The user chooses one of five themes when previewing or downloading, so write theme-independent content.

FRONT MATTER (the file starts with it; YAML between two --- lines; put every text value in double quotes)
```yaml
---
title: "پروفایل و رزومه فنی شرکت"      # required; cover title and running header; at most about 70 characters
subtitle: "یک یا دو جمله"               # required; about 140 characters
edition: "ویرایش پاییز ۱۴۰۵"            # optional; empty = the company's default edition
cover_image: img_ab12cd34               # required; the cover photo
split_image_1: img_ab12cd34             # optional; only the modern-split theme shows it (default: the cover image)
split_image_2: img_ab12cd34             # optional; same
stats:                                  # optional; at most 4 items
  - value: "۱۷+"                        # at most 8 characters
    label: "سال سابقه اجرایی"            # at most 24 characters
---
```
No other keys are allowed.

THE FIVE COVERS (the same front matter feeds all of them; sizes are approximate)
- architectural-navy: white page; logo + name on top; the cover photo as a wide box about 174 x 112 mm (1.55:1) with a red/blue bar on its lower edge; tagline, title, subtitle; stats in 4 columns; navy band with legal name, registration and contact at the bottom.
- editorial-serif: cream paper with navy double rules; masthead; serif title; framed photo about 167 x 98 mm (1.7:1); stats in 4 columns with top rules; address line.
- executive-band: full navy page with a faint grid and a three-colour stripe; white logo badge; white title; photo about 174 x 104 mm (1.67:1); stats as 4 translucent cards.
- minimal-thermal: white page with a vertical navy/blue/red rail; title; photo about 158 x 92 mm (1.7:1); stats in a row.
- modern-split: right half navy panel (logo, title, subtitle, stats in 2 x 2); left half photos: the cover image as a TALL strip about 76 x 157 mm (0.5:1) and split_image_1 / split_image_2 as two wide frames about 76 x 53 mm. Choose a cover photo whose subject stands in the middle and survives a tall crop.
All photos are centre-cropped to their frame, so put the subject in the middle of the photo.

BODY ELEMENTS
- Headings: ## section, ### subsection, #### minor. Never # (the title is in the front matter) and never deeper than ####. Headings are laid out as flex rows: write PLAIN TEXT in them (no **bold**, links, code or pictures). A heading never stays alone at the bottom of a page.
- Paragraph: one idea, a blank line between paragraphs; lines inside a paragraph join. A paragraph placed right before a table, a code block or a picture group stays on the same page with it: use a one-line introduction.
- Inline: **bold**; *italic* is NOT slanted, it prints navy medium weight (use it for Latin terms and standard names like *ASHRAE*); `code` is a left-to-right mono chip (units, model numbers, codes); ~~strike~~; [text](https://...) links (only http, https, mailto). Bare domains and e-mail addresses become links automatically, so write one bare only when it should be a link.
- Lists: "- " unordered (navy bullets), "1. " ordered (navy bold numbers), nested by indenting. A list item is never split across pages. Checklist: "- [x] done" and "- [ ] open" print as little cards with a check box.
- Quote: "> text" is a tinted panel with a navy bar; use it for a quotation, a note or a highlight (for example "> **نکته:** ..."). Several > lines form one panel; keep it under about 8 lines; it is never split.
- Table: header row in a navy band with white text (header cells never wrap: at most 3 words), zebra rows, rounded border. At most 16 rows and about 6 columns; a table is never split, so a taller one jumps to the next page and leaves a white gap: split it into two tables with a sentence or heading between. Cells hold inline text only (no pictures, no lists). Write the separator row as | --- | --- |: alignment colons (:--- ---: :---:) add an inline style that overrides the theme alignment. Do not change the separators of existing tables unless asked.
- Code block: fenced with a language (yaml, json, python, bash ...); dark panel, left to right, 7.5 pt mono, coloured syntax; at most 30 lines; only for specs, configs and formulas.
- Horizontal rule ---: a thin line; use it rarely, between big parts (never as the first thing of the file).

PICTURES (this decides how the pages look)
Syntax: one picture per line, alone on its line, a blank line before and after the group:
![caption](img_ab12cd34)
- The text in [ ] is the alt text AND the caption printed under the picture; keep it under about 8 words; leave it empty for no caption. An optional title after the id replaces the printed caption: ![alt](img_ab12cd34 "caption").
- The id is the ONLY allowed source: img_ plus 8 hex digits, taken from list_assets. No paths, no URLs, no HTML.
- A picture can only be a stand-alone line in the body (not inside lists, tables, quotes, headings or paragraphs) or a front-matter key.
- GROUPING IS AUTOMATIC. All picture lines that follow each other form ONE group, even with blank lines between them; the number of pictures decides the layout. To get two separate groups put at least one text paragraph between them.
  1 picture: one full-width strip 178 mm wide and at most about 41 mm high (the picture is cropped to that, about 4.3:1; a more panoramic picture is shown whole), caption with a short navy dash.
  2 pictures: two columns, each frame about 88 x 55 mm (16:10).
  3 pictures: three columns, each frame about 58 x 43 mm (4:3).
  4 pictures: rows 2+2. 5 pictures: 3+2. 6 pictures: 3+3. More than 6 in a row is refused by lint.
- Every picture is centre-cropped to fill its frame (nothing is stretched). Use `aspect` from list_assets: for the single strip use wide pictures whose subject sits in the middle band; for 2 columns landscape 1.5 or wider; for 3 columns landscape 1.3 or wider. A portrait picture (aspect below 1) loses more than half in every frame: avoid it, or only use it with a centred subject.
- A group is never split: if it does not fit on the page it moves whole to the next page (a group is about 50-100 mm high with captions), leaving white space. Good rhythm: text, then ONE group, then text. Use as many pictures as the sections need and no more.

LINT (checked after every write)
No # heading; no raw HTML (it would print as text); picture ids must exist; every picture on its own line with blank lines around the group; at most 6 pictures in a row; tables at most 16 rows; code blocks at most 30 lines; fences closed; only http/https/mailto links; front matter with the keys above.

PERSIAN TEXT
- Persian letters ی and ک (never Arabic ي ك); the half-space (ZWNJ, U+200C) in می‌شود، پروژه‌ها، تأسیسات؛ quotes «»; punctuation ، ؛ ؟ ٪ ٫ ٬; Persian digits ۰-۹ in Persian text (48٬500 is written ۴۸٬۵۰۰). Keep one digit style in the whole file.
- Latin words and standards inside Persian sentences: wrap them in *...* or `...` and keep the punctuation outside. Avoid very long Latin strings (they cannot break and stretch justified lines).
- Formal, concise Persian in the voice of the existing sections. No hype, no padding.

COMPANY DATA (printed automatically; you cannot change it here)
If the user asks to change it, tell them it lives in apps/resume/md2pdf/company.yaml (and logo.svg) in the project.

FINAL REPLY
Two to four short sentences in the user's language: what you changed and where (section names), anything you could not find, and that a draft waits for their approval on the resume page. No technical terms."""

IMAGE_AGENT_RESUME = """

YOU ARE WORKING FOR THE COMPANY RESUME WRITER (a printed A4 resume, not slides). Pictures are centre-cropped into frames of 1:2 to 4.3:1, so choose real photographs with ONE clear subject near the centre and a landscape shape (aspect 1.3 or wider): equipment, plants, buildings or people at work for the subject the request names. No text overlays, logos, watermarks, stock-site marks, screenshots or collages. For each need report: the chosen asset_id (+ alternates), what is in the picture (for its caption), the aspect, and where the subject sits (centre, left, right). Never invent asset ids."""


def system_prompt() -> str:
    facts = "\n".join(f"- {k}: {v}" for k, v in kit.company().items() if k != "logo")
    return GUIDE.replace(
        "COMPANY DATA (printed automatically; you cannot change it here)\n",
        "COMPANY DATA (printed automatically; you cannot change it here)\n" + facts + "\n",
    )


def versions_text(limit: int = 8) -> str:
    rows = []
    for v in ResumeVersion.objects.all()[:limit]:
        line = f"v{v.number} [{v.status}] by {v.source}"
        if v.note:
            line += f": {v.note[:120]}"
        if v.feedback:
            line += f" | USER FEEDBACK: {v.feedback}"
        rows.append(line)
    return "\n".join(rows)


def with_resume_lint(spec: ToolSpec) -> ToolSpec:
    """fs_write / fs_edit: only resume/resume.md, and the lint answers in the same tool result."""

    def fn(ctx, a):
        rel = Path(a.path.strip().lstrip("/")).as_posix()
        if rel != service.FILE:
            return ToolOutput(f"ERROR: the only file you may write is {service.FILE}")
        out = spec.fn(ctx, a)
        if out.text.startswith("ERROR"):
            return out
        text = service.normalize((ctx.workspace.root / rel).read_text(encoding="utf-8"))
        if issues := kit.lint(text, service.known_for_run(ctx.run_id)):
            out.text += (
                "\nLINT (fix now; a draft with LINT problems is not saved):\n- "
                + "\n- ".join(issues)
            )
        else:
            out.text += "\nlint: ok"
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class VersionsArgs(BaseModel):
    number: int | None = Field(
        None, ge=1, description="Empty = list the versions; a number = read that version's Markdown"
    )
    start: int = Field(1, ge=1, description="First line to read (400 lines per call)")


class ImagesArgs(BaseModel):
    request: str = Field(
        description="Which pictures the resume needs: subject, mood, orientation (landscape), where they go. "
        "One request may ask for several."
    )


def resume_versions(ctx: Ctx, a: VersionsArgs) -> ToolOutput:
    if a.number is None:
        return ToolOutput(versions_text(30) or "no versions")
    v = ResumeVersion.objects.filter(number=a.number).first()
    if v is None:
        return ToolOutput(f"ERROR: no version {a.number}")
    lines = v.body.splitlines()
    end = min(len(lines), a.start + 399)
    body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(a.start, end + 1))
    if end < len(lines):
        body += f"\n... ({len(lines) - end} more lines; call again with start={end + 1})"
    return ToolOutput(f"v{v.number} [{v.status}]\n{body or '(start is past the end)'}")


def ask_image_agent(ctx: Ctx, a: ImagesArgs) -> ToolOutput:
    report = image_agent.run_image_agent(
        ctx.run_id,
        a.request,
        generate=ctx.extra.get("generate"),
        agent=IMAGES,
        thread=IMAGES,
        system=prompts.IMAGE_AGENT + IMAGE_AGENT_RESUME,
        role="resume_image",
    )
    return ToolOutput(report[:4000])


def tools() -> list[ToolSpec]:
    return [
        *[with_resume_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
        ToolSpec(
            "resume_versions",
            "List the resume versions (status, who made them, the user's feedback) or read an old version's Markdown.",
            VersionsArgs,
            resume_versions,
        ),
        ToolSpec(
            "ask_image_agent",
            "Ask your own image agent for photos; it returns asset_ids with notes about each picture.",
            ImagesArgs,
            ask_image_agent,
        ),
        *[t for t in INPUT_TOOLS if t.name != "web_research"],
        LOOK_TOOL,
        VIEW_TOOL,
        LIST_ASSETS_TOOL,
    ]


def turn(run: Run, task: str, *, generate=None) -> AgentResult:
    """One chat turn. The caller (orchestrator_chat.run_turn) owns busy, errors and the RunMessages."""
    base = service.prepare(run.pk)
    bundle = skill_runtime.for_run(run.pk, "resume")
    ctx = Ctx(
        run.pk,
        AGENT,
        Workspace(
            runner.workspace_root(run.pk), SCOPES["resume"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"generate": generate, "skills": bundle.allowed, "inputs": run_inputs(run.pk)},
    )
    header = (
        f"WORKING COPY: {service.FILE} = version {base.number} ({base.status}), rewritten just now.\n"
        f"VERSIONS (newest first):\n{versions_text()}\n\n"
    )
    res = run_agent(
        ctx=ctx,
        profile=PROFILE,
        system=system_prompt() + bundle.system,
        task=header + task,
        tools=[*tools(), *bundle.tools],
        thread=THREAD,
        max_steps=MAX_STEPS,
        generate=guarded(generate or router.generate, MAX_TOKENS),
        finalize=FINALIZE,
        images=IMAGES_ORCHESTRATOR,
    )
    if line := service.finish(run.pk, base, res.text):
        res.text = f"{res.text.strip()}\n\n{line}".strip()
    return res
````

## گام ۶ — `apps/panel/views_resume.py`

```python
"""Company resume (rules 56-58 of CLAUDE.md): the page, versions, manual edit, picture library, PDF, chats."""

from pathlib import Path

from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST

from apps.llm.models import Profile
from apps.panel import setup
from apps.panel.htmx import toast
from apps.panel.views import staff
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.workflows import uploads
from apps.workflows.guards import failure_text
from apps.workflows.models import Run


def _num(value) -> int | None:
    return int(value) if value and str(value).isdigit() else None


def _refuse(text: str, kind: str = "warning"):
    resp = toast(HttpResponse(status=409), text, kind)
    resp["HX-Reswap"] = "none"  # a 409 body would otherwise replace the swap target
    return resp


def _version(number) -> ResumeVersion | None:
    if (n := _num(number)) is not None:
        return ResumeVersion.objects.filter(number=n).first()
    return service.published() or service.latest()


def _main_ctx(*, show=None, theme=None) -> dict:
    theme = theme if theme in kit.THEMES else service.default_theme()
    shown = _version(show)
    return {
        "published": service.published(),
        "draft": service.draft(),
        "shown": shown,
        "theme": theme,
        "default_theme": service.default_theme(),
        "themes": kit.THEMES,
        "versions": list(ResumeVersion.objects.all()[:50]),
        "busy": service.chat_busy(),
    }


def _editor_ctx(text=None, base=None) -> dict:
    cur = service.latest()
    return {
        "editor_text": text if text is not None else (cur.body if cur else ""),
        "base": base if base is not None else (cur.number if cur else ""),
    }


def _readiness() -> dict:
    p = Profile.objects.filter(slug="resume", is_active=True).first()
    return {"ready": bool(p) and setup.profile_ready(p)[0]}


def _reply(request, text: str = "", kind: str = "success", *, show=None, theme=None):
    resp = render(request, "panel/_resume_main.html", _main_ctx(show=show, theme=theme))
    return toast(resp, text, kind) if text else resp


@staff
def resume(request):
    service.ensure_seed()
    ctx = _main_ctx(show=request.GET.get("v"), theme=request.GET.get("theme"))
    ctx.update(
        page="resume",
        chats=list(Run.objects.filter(workflow="resume")[:20]),
        images=list(ResumeImage.objects.all()),
        **_editor_ctx(),
        **_readiness(),
    )
    return render(request, "panel/resume.html", ctx)


@staff
def resume_main(request):
    service.ensure_seed()
    return _reply(request, show=request.GET.get("v"), theme=request.GET.get("theme"))


@staff
@xframe_options_sameorigin  # the preview is this site's own PDF inside an <iframe>
def resume_pdf(request):
    service.ensure_seed()
    version = _version(request.GET.get("v"))
    theme = request.GET.get("theme") or service.default_theme()
    if version is None or theme not in kit.THEMES:
        raise Http404
    try:
        path = service.pdf_for(version, theme)
    except Exception as exc:  # noqa: BLE001  (an iframe must show the reason, not a blank page)
        return HttpResponse(
            f"ساخت PDF ناموفق بود:\n{failure_text(exc, 'resume pdf')}",
            status=502,
            content_type="text/plain; charset=utf-8",
        )
    resp = FileResponse(
        open(path, "rb"),
        content_type="application/pdf",
        as_attachment=request.GET.get("download") == "1",
        filename=f"farabakhsh-resume-v{version.number}-{theme}.pdf",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_theme(request):
    try:
        service.set_default_theme(request.POST.get("theme", ""))
    except service.ResumeError as exc:
        return _refuse(str(exc), "error")
    return _reply(
        request,
        "قالب پیش‌فرض عوض شد",
        show=request.POST.get("v"),
        theme=request.POST.get("theme"),
    )


@staff
@require_POST
def resume_version_action(request, number, action):
    try:
        if action == "approve":
            v = service.publish(number)
            return _reply(request, f"نسخه‌ی {v.number} منتشر شد", show=v.number)
        if action == "reject":
            service.reject(number, request.POST.get("feedback", ""))
            return _reply(request, "پیش‌نویس رد شد", "info")
        if action == "restore":
            v = service.restore(number)
            return _reply(
                request,
                f"نسخه‌ی {number} به‌عنوان پیش‌نویس تازه (نسخه‌ی {v.number}) برگشت",
                show=v.number,
            )
    except service.ResumeError as exc:
        return _refuse(str(exc))
    raise Http404


@staff
@require_POST
def resume_save(request):
    text, base = request.POST.get("body", ""), request.POST.get("base", "")
    note = request.POST.get("note", "").strip()[:200]
    try:
        v = service.save_manual(text, _num(base), note)
    except service.LintError as exc:
        ctx = {**_editor_ctx(text, base), "problems": exc.problems}
        return render(request, "panel/_resume_editor.html", ctx)
    except service.ResumeError as exc:
        return render(
            request, "panel/_resume_editor.html", {**_editor_ctx(text, base), "error": str(exc)}
        )
    ctx = {**_editor_ctx(), **_main_ctx(show=v.number), "oob": True}
    resp = render(request, "panel/_resume_editor.html", ctx)
    return toast(resp, f"پیش‌نویس نسخه‌ی {v.number} ساخته شد", "success")


@staff
@require_POST
def resume_image_upload(request):
    added, errors = 0, []
    for f in request.FILES.getlist("file")[:10]:
        if f.size > uploads.MAX_IMAGE:
            errors.append(f"{f.name}: بزرگ‌تر از ۱۵ مگابایت")
            continue
        try:
            service.add_image(f.read(), caption=Path(f.name).stem)
        except service.ResumeError as exc:
            errors.append(f"{f.name}: {exc}")
        else:
            added += 1
    resp = render(request, "panel/_resume_images.html", {"images": list(ResumeImage.objects.all())})
    text = f"{added} تصویر اضافه شد" + (("؛ ردشد: " + "؛ ".join(errors[:2])) if errors else "")
    kind = "error" if not added else ("warning" if errors else "success")
    return toast(resp, text, kind)


@staff
def resume_image(request, asset_id):
    im = get_object_or_404(ResumeImage, asset_id=asset_id)
    path = service.image_path(im)
    if not path.is_file():
        raise Http404
    resp = FileResponse(open(path, "rb"), content_type=im.mime)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@staff
@require_POST
def resume_chat_new(request):
    if not _readiness()["ready"]:
        return _refuse(
            "پروفایل «رزومه‌ساز» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار", "error"
        )
    run = service.new_chat()
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp
```

## گام ۷ — قالب‌ها (۱)

**`apps/panel/templates/panel/resume.html`**

```html
{% extends "panel/base.html" %}
{% load panel_extras %}
{% block title %}رزومه{% endblock %}
{% block content %}
{% include "panel/_page_header.html" with title="رزومه‌ی شرکت" subtitle="یک رزومه و یک لوگو؛ هر تغییر یک پیش‌نویس است و فقط با تایید تو منتشر می‌شود." %}

{% include "panel/_resume_main.html" %}

<div class="mt-6 grid gap-4 lg:grid-cols-5">
  <div class="space-y-4 lg:col-span-3">
    <details class="surface">
      <summary class="cursor-pointer p-4 text-base font-semibold">ویرایش دستی (Markdown)</summary>
      {% include "panel/_resume_editor.html" %}
    </details>
  </div>
  <div class="space-y-4 lg:col-span-2">
    <div class="surface p-4">
      <div class="mb-3 flex items-center justify-between gap-2">
        <h2 class="text-base font-semibold">گفتگوهای رزومه</h2>
        <button type="button" class="btn btn-sm btn-primary" hx-post="{% url 'panel-resume-chat-new' %}" hx-swap="none" hx-disabled-elt="this"{% if not ready %} disabled{% endif %}>{% icon "plus" %}گفتگوی تازه</button>
      </div>
      {% if not ready %}<p class="mb-3 text-xs text-warning">پروفایل «رزومه‌ساز» آماده نیست: <span class="ltr mono">seed_models</span> را اجرا کن و در صفحه‌ی کلیدها برای مدلش کلید بگذار.</p>{% endif %}
      {% for r in chats %}
      <a href="{% url 'panel-run' r.pk %}" class="flex items-center justify-between gap-2 rounded-[6px] px-2 py-1.5 text-sm hover:bg-[var(--raised)]">
        <span class="truncate">{{ r.title }}</span>
        {% if r.busy %}<span class="chip" data-s="running">در حال کار</span>{% endif %}
      </a>
      {% empty %}
      <p class="text-xs text-3">هنوز گفتگویی نداری. یک گفتگو شروع کن، سند یا صوت یا تصویر پیوست کن و بنویس چه چیزی عوض شود.</p>
      {% endfor %}
    </div>
    {% include "panel/_resume_images.html" %}
  </div>
</div>
{% endblock %}
```

**`apps/panel/templates/panel/_resume_main.html`**

```html
{% load panel_extras %}
<div id="resume-main" class="space-y-4"{% if oob %} hx-swap-oob="true"{% endif %}>
  {% if busy %}
  <div class="surface flex items-center gap-2 border-s-4 border-s-[var(--color-warning)] px-4 py-2.5 text-xs text-2">
    {% icon "loader" "size-4" %}یک گفتگوی رزومه در حال کار است؛ تایید، رد، بازگردانی و ذخیره‌ی دستی تا پایانش بسته‌اند.
  </div>
  {% endif %}

  {% if draft %}
  <div class="surface space-y-3 border-s-4 border-s-[var(--color-warning)] p-4">
    <div class="flex flex-wrap items-center gap-2">
      {% icon "pause" "size-4 text-warning" %}
      <h2 class="text-base font-semibold">پیش‌نویس نسخه‌ی <span class="num">{{ draft.number }}</span> منتظر تایید توست</h2>
      <span class="chip" data-s="waiting_input">{{ draft.get_source_display }}</span>
      <span class="flex-1"></span>
      <button type="button" class="btn btn-sm" hx-get="{% url 'panel-resume-main' %}?v={{ draft.number }}&amp;theme={{ theme }}" hx-target="#resume-main" hx-swap="outerHTML">{% icon "eye" %}پیش‌نمایش پیش‌نویس</button>
    </div>
    {% if draft.note %}<p class="text-sm text-2">{{ draft.note }}</p>{% endif %}
    <form class="space-y-3">
      <textarea name="feedback" rows="2" class="textarea textarea-bordered w-full text-sm" placeholder="اگر رد می‌کنی، چه چیزی عوض شود؟ (اختیاری)"></textarea>
      <div class="flex flex-wrap gap-2">
        <button type="button" class="btn btn-primary" hx-post="{% url 'panel-resume-version' draft.number 'approve' %}" hx-target="#resume-main" hx-swap="outerHTML" hx-confirm="این نسخه به‌عنوان رزومه‌ی رسمی منتشر شود؟" hx-disabled-elt="closest form button"{% if busy %} disabled{% endif %}>{% icon "check" %}تایید و انتشار</button>
        <button type="button" class="btn btn-outline" hx-post="{% url 'panel-resume-version' draft.number 'reject' %}" hx-include="closest form" hx-target="#resume-main" hx-swap="outerHTML" hx-disabled-elt="closest form button"{% if busy %} disabled{% endif %}>{% icon "x" %}رد</button>
      </div>
    </form>
  </div>
  {% elif not published %}
  <div class="surface px-4 py-3 text-sm text-2">هنوز نسخه‌ی منتشرشده‌ای نیست.</div>
  {% endif %}

  {% if shown %}
  <div class="flex flex-wrap items-center gap-2">
    {% for tid, t in themes.items %}
    <button type="button" class="btn btn-sm {% if tid == theme %}btn-primary{% else %}btn-outline{% endif %}" hx-get="{% url 'panel-resume-main' %}?v={{ shown.number }}&amp;theme={{ tid }}" hx-target="#resume-main" hx-swap="outerHTML">{{ t.name }}{% if tid == default_theme %} <span class="text-xs">(پیش‌فرض)</span>{% endif %}</button>
    {% endfor %}
    <span class="flex-1"></span>
    {% if theme != default_theme %}
    <button type="button" class="btn btn-sm" hx-post="{% url 'panel-resume-theme' %}" hx-vals='{"theme": "{{ theme }}", "v": "{{ shown.number }}"}' hx-target="#resume-main" hx-swap="outerHTML">پیش‌فرض کن</button>
    {% endif %}
    <a class="btn btn-sm" href="{% url 'panel-resume-pdf' %}?v={{ shown.number }}&amp;theme={{ theme }}&amp;download=1">{% icon "download" %}دانلود PDF</a>
  </div>
  <div class="text-xs text-2">در حال نمایش: نسخه‌ی <span class="num">{{ shown.number }}</span> · {{ shown.get_status_display }}</div>
  <div class="surface overflow-hidden p-0">
    <iframe src="{% url 'panel-resume-pdf' %}?v={{ shown.number }}&amp;theme={{ theme }}" class="h-[80vh] w-full border-0" title="پیش‌نمایش رزومه"></iframe>
  </div>
  <p class="text-xs text-3">ساخت PDF بار اول برای هر نسخه و قالب چند ثانیه طول می‌کشد؛ بعدش از کش می‌آید.</p>
  {% endif %}

  <div class="surface overflow-x-auto p-4">
    <h2 class="mb-3 text-base font-semibold">نسخه‌ها</h2>
    <table class="table table-sm">
      <thead><tr><th>نسخه</th><th>وضعیت</th><th>منبع</th><th>توضیح</th><th>زمان</th><th></th></tr></thead>
      <tbody>
        {% for v in versions %}
        <tr class="hover{% if shown and v.pk == shown.pk %} bg-[var(--raised)]{% endif %}">
          <td class="num mono">{{ v.number }}</td>
          <td><span class="chip" data-s="{{ v.chip }}">{{ v.get_status_display }}</span></td>
          <td class="text-xs text-2">{{ v.get_source_display }}</td>
          <td class="max-w-72 text-xs text-2">{{ v.note|truncatechars:70 }}{% if v.feedback %}<div class="text-3">بازخورد: {{ v.feedback|truncatechars:70 }}</div>{% endif %}</td>
          <td class="num text-xs text-3">{{ v.created_at|date:"m/d H:i" }}</td>
          <td class="whitespace-nowrap text-end">
            <button type="button" class="btn btn-xs" hx-get="{% url 'panel-resume-main' %}?v={{ v.number }}&amp;theme={{ theme }}" hx-target="#resume-main" hx-swap="outerHTML">نمایش</button>
            {% if v.status != "draft" %}
            <button type="button" class="btn btn-xs" hx-post="{% url 'panel-resume-version' v.number 'restore' %}" hx-target="#resume-main" hx-swap="outerHTML" hx-confirm="این نسخه به‌عنوان پیش‌نویس تازه برگردد؟"{% if busy %} disabled{% endif %}>بازگردانی</button>
            {% endif %}
          </td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>
</div>
```

## گام ۸ — قالب‌ها (۲)

**`apps/panel/templates/panel/_resume_editor.html`**

```html
{% load panel_extras %}
<div id="resume-editor" class="space-y-3 p-4 pt-0">
  <p class="text-xs text-2">متن را مستقیم ویرایش کن؛ ذخیره یک پیش‌نویس تازه می‌سازد و چیزی منتشر نمی‌شود. تصویر فقط با شناسه‌ی کتابخانه: <span class="ltr mono">![کپشن](img_xxxxxxxx)</span>.</p>
  {% if error %}<div class="alert alert-error text-sm">{% icon "triangle-alert" "size-4" %}<span>{{ error }}</span></div>{% endif %}
  {% if problems %}
  <div class="alert alert-error text-sm">
    {% icon "triangle-alert" "size-4" %}
    <ul class="list-disc ps-4">{% for p in problems %}<li>{{ p }}</li>{% endfor %}</ul>
  </div>
  {% endif %}
  <form class="space-y-3" hx-post="{% url 'panel-resume-save' %}" hx-target="#resume-editor" hx-swap="outerHTML" hx-disabled-elt="find button[type=submit]">
    <input type="hidden" name="base" value="{{ base }}">
    <textarea name="body" rows="26" dir="auto" spellcheck="false" class="textarea textarea-bordered mono w-full text-xs leading-6">{{ editor_text }}</textarea>
    <input name="note" class="input input-bordered input-sm w-full" placeholder="توضیح کوتاه (اختیاری)" maxlength="200">
    <button type="submit" class="btn btn-primary btn-sm">{% icon "save" %}ذخیره به‌عنوان پیش‌نویس</button>
  </form>
</div>
{% if oob %}{% include "panel/_resume_main.html" %}{% endif %}
```

**`apps/panel/templates/panel/_resume_images.html`**

```html
{% load panel_extras %}
<div id="resume-images" class="surface p-4">
  <div class="mb-3 flex items-center justify-between">
    <h2 class="text-base font-semibold">تصویرهای رزومه</h2>
    <span class="num text-xs text-3">{{ images|length }}</span>
  </div>
  <form class="mb-3 flex items-center gap-2" hx-post="{% url 'panel-resume-images' %}" hx-target="#resume-images" hx-swap="outerHTML" hx-encoding="multipart/form-data" hx-disabled-elt="find button">
    <input type="file" name="file" accept=".png,.jpg,.jpeg,.webp,.gif" multiple required class="file-input file-input-bordered file-input-sm min-w-0 flex-1">
    <button class="btn btn-sm btn-primary">{% icon "upload" %}افزودن</button>
  </form>
  <p class="mb-3 text-xs text-3">شناسه‌ی زیر هر تصویر را در Markdown بنویس؛ ایجنت هم همین‌ها را می‌بیند. تصویرها حذف نمی‌شوند چون نسخه‌های قدیمی به آن‌ها ارجاع دارند.</p>
  <div class="grid grid-cols-3 gap-2">
    {% for im in images %}
    <div class="min-w-0">
      <img src="{% url 'panel-resume-image' im.asset_id %}" alt="{{ im.caption }}" loading="lazy" class="aspect-[4/3] w-full rounded-[6px] border border-base-300 object-cover">
      <div class="ltr mono truncate text-[11px] text-3" title="{{ im.caption }}">{{ im.asset_id }}</div>
    </div>
    {% endfor %}
  </div>
</div>
```

## گام ۹ — ویرایش فایل‌های موجود (بک‌اند)

۱. **`apps/workflows/render.py`**: بعد از خط `_worker = BrowserWorker()` اضافه کن:

```python
def run_on_browser(fn, timeout: float = 240):
    """Run fn(browser) on the render-worker thread: the only thread that may touch Chromium."""
    return _worker.run(fn, timeout=timeout)
```

۲. **`apps/workflows/workspace.py`**: در `SCOPES` کلید تازه:

```python
    "resume": {"read": ["assets/", "resume/", "notes/"], "write": ["resume/"]},
```

۳. **`apps/workflows/skill_runtime.py`**: در `ROLES` دو نقش:

```python
    "resume": Role("رزومه‌ساز", True),
    "resume_image": Role("ایجنت تصویر رزومه", True),
```

۴. **`apps/llm/seed.py`**: در `PROFILES` بعد از `writer`:

```python
    "resume": ("Resume writer", "ordered", ["claude-sonnet-5-5", "gemini-3-6-flash"]),
```

۵. **`apps/workflows/orchestrator_chat.py`** (`run_turn`): این دو تکه را

```python
    step(run_id, "گفتگو با ایجنت Chat" if run.is_solo else "گفتگو با Orchestrator")
    try:
        if run.is_solo:
```

با این جایگزین کن:

```python
    is_resume = run.workflow == "resume"
    step(
        run_id,
        "گفتگو با رزومه‌ساز"
        if is_resume
        else "گفتگو با ایجنت Chat" if run.is_solo else "گفتگو با Orchestrator",
    )
    try:
        if is_resume:
            from apps.resume import agent as resume_agent  # lazy: it imports modules that import this one

            res = resume_agent.turn(run, task_text, generate=generate)
        elif run.is_solo:
```

شاخه‌ی `else: res = orchestrate.turn(...)` پایین بدون تغییر می‌ماند.

۶. **`apps/panel/labels.py`**:
- در `PROFILE_LABELS`: `"resume": ("رزومه‌ساز", "ویرایش رزومه‌ی شرکت با Markdown؛ مدل قوی با ابزار و vision"),`
- در `PROFILE_ORDER` بعد از `"writer"`: `"resume",`
- در `AGENT_LABELS`: `"resume": "رزومه‌ساز", "resume-image": "ایجنت تصویر رزومه",`
- در `TOOL_FA`: `"resume_versions": "خواندن نسخه‌های رزومه",`

## گام ۱۰ — ویرایش فایل‌های موجود (پنل)

۱. **`apps/panel/urls.py`**: `views_resume` را به import اضافه کن (`from apps.panel import api, api_runs, views, views_leads, views_resume, views_social`) و بعد از مسیرهای `leads/`، قبل از `runs/<uuid:pk>/publish/...`، این مسیرها را بگذار:

```python
(path("resume/", views_resume.resume, name="panel-resume"),)
(path("resume/main/", views_resume.resume_main, name="panel-resume-main"),)
(path("resume/pdf/", views_resume.resume_pdf, name="panel-resume-pdf"),)
(path("resume/theme/", views_resume.resume_theme, name="panel-resume-theme"),)
(path("resume/save/", views_resume.resume_save, name="panel-resume-save"),)
(
    path(
        "resume/versions/<int:number>/<str:action>/",
        views_resume.resume_version_action,
        name="panel-resume-version",
    ),
)
(path("resume/images/", views_resume.resume_image_upload, name="panel-resume-images"),)
(path("resume/image/<str:asset_id>/", views_resume.resume_image, name="panel-resume-image"),)
(path("resume/chat/", views_resume.resume_chat_new, name="panel-resume-chat-new"),)
```

۲. **`_nav.html`**: بعد از آیتم «مشتری‌یاب»:

```html
  <a class="nav-item {% if page == 'resume' %}is-active{% endif %}" href="/panel/resume/">{% icon "briefcase" %}رزومه</a>
```

۳. **`_run_head.html`**: بعد از `<span class="flex-1"></span>`:

```html
    {% if run.workflow == "resume" %}<a class="btn btn-ghost btn-sm" href="{% url 'panel-resume' %}">{% icon "briefcase" %}صفحه‌ی رزومه</a>{% endif %}
```

۴. **`_composer.html`** (حالت چت):
- در `aria-label` بعد از `{% elif run.is_solo %}...` شاخه‌ی تازه اضافه کن: `{% elif run.workflow == 'resume' %}پیام به رزومه‌ساز` (قبل از `{% elif run.is_solo %}`).
- در `placeholder` عبارت `{% else %}مثلاً: عنوان اسلاید ۲ را کوتاه‌تر کن{% endif %}` را با این عوض کن: `{% elif run.workflow == 'resume' %}مثلاً: پروژه‌ی برج نگار را به جدول پروژه‌های شاخص اضافه کن{% else %}مثلاً: عنوان اسلاید ۲ را کوتاه‌تر کن{% endif %}`.

۵. **`apps/panel/flow.py`** (`composer_state`): `return "idle" if run.workflow == "slides" else "closed"` ← `return "idle" if run.workflow in ("slides", "resume") else "closed"`.

۶. **`apps/panel/views.py`**:
- در `_workspace_ctx`: `"has_composer": run.workflow == "slides"` ← `"has_composer": run.workflow in ("slides", "resume")`.
- در `run_chat` خط `st = chat.cache_state(run.pk, agent=solo.SOLO_AGENT if run.is_solo else orchestrate.AGENT)` را با این جایگزین کن:

```python
        agent = (
            "resume"
            if run.workflow == "resume"
            else (solo.SOLO_AGENT if run.is_solo else orchestrate.AGENT)
        )
        st = chat.cache_state(run.pk, agent=agent)
```

## گام ۱۱ — مستندات

**`CLAUDE.md`**:
- در بخش «ساختار» یک خط: `apps/resume/` رزومه‌ی شرکت: `models.py` (`ResumeVersion`/`ResumeImage`/`ResumeSettings`)، `service.py` (تنها نویسنده)، `kit.py` (Markdown ← HTML/PDF و `lint`)، `agent.py` (رزومه‌ساز و `GUIDE`)، `md2pdf/` (کپی دست‌نخورده‌ی MD2PDF)؛ `apps/panel/views_resume.py` صفحه.
- در انتهای قوانین سخت:

```markdown
- **۵۶. رزومه:** منبع حقیقت `ResumeVersion` است و فقط `apps/resume/service.py` آن را می‌نویسد. بدنه‌ی هیچ نسخه‌ای عوض نمی‌شود؛ هر تغییر یک نسخه‌ی تازه است. حداکثر یک `draft` و یک `published` (قید دیتابیس). ایجنت `resume` ابزار انتشار، رد، حذف و بازگردانی ندارد: آخر نوبتی که عادی تمام شد (نه خطا و لغو)، اگر `resume/resume.md` عوض شده و lint سالم است، `service.finish` یک draft می‌سازد. تایید، رد، بازگردانی و ذخیره‌ی دستی فقط در view پنل و فقط وقتی هیچ گفتگوی رزومه `busy` نیست.
- **۵۷. تصویر و Markdown رزومه:** تصویر فقط `![کپشن](img_xxxxxxxx)` با `asset_id` از `ResumeImage` (حذف ندارد). Markdown با `html=False` رندر می‌شود و `| safe` در `document.html` نیست. `apps/resume/md2pdf/` عیناً از MD2PDF کپی شده و عوض نمی‌شود. `agent.GUIDE` باید با رفتار `kit.py` و قالب‌ها یکی بماند: هر تغییر آن‌ها یعنی بازبینی `GUIDE` و بالابردن `kit.RENDER_REV`.
- **۵۸. PDF و آدرس رزومه:** PDF فقط با `kit.render_pdf` روی `render-worker` (آفلاین، هر درخواست از `render_policy.decide`) و با کش دیسکی ساخته می‌شود. «آدرس رزومه» `/panel/resume/` است و مسیر عمومی تازه ممنوع است (قاعده‌ی ۵۴). هر گفتگوی رزومه یک `Run(workflow="resume")` با رشته‌ی پایدار `resume` است و فقط از `run_chat` می‌رود.
```

- در «دام‌های شناخته‌شده»:

```markdown
- PDF رزومه با دو صفحه‌ی Chromium ساخته می‌شود (جلد بدون header/footer، بدنه با header/footer) و با `pypdf` یکی می‌شود. اگر شماره‌ی صفحه‌ها یا شمارنده‌ی «از N» عجیب بود، همین دو مرحله را بررسی کن.
- پیش‌نمایش رزومه `<iframe>` همین سایت است، پس view PDF با `xframe_options_sameorigin` علامت‌گذاری شده؛ بدون آن Django (`X-Frame-Options: DENY`) آن را خالی نشان می‌دهد.
- علامت‌های تراز ستون جدول (`:---`) یک style درون‌خطی می‌گذارند و تراز قالب را بی‌اثر می‌کنند؛ `GUIDE` به ایجنت می‌گوید در جدول تازه از `| --- |` استفاده کند.
```

**`docs/README.md`**: ردیف جدول فازها:

```markdown
| ۳۷ | رزومه‌ی شرکت | صفحه‌ی `/panel/resume/` با ۵ قالب MD2PDF، قالب پیش‌فرض، نسخه‌های فقط‌افزودنی با پیش‌نویس و تایید، رزومه‌ساز پایدار با بینایی و اسکیل و رونویسی و ایجنت تصویر، کتابخانه‌ی تصویر، ویرایش دستی | [phase-37](phases/phase-37-resume.md) |
```

**`docs/architecture-agents.md`**: بخش تازه‌ی `## ۱۱.۱۵ رزومه‌ی شرکت (فاز ۳۷)`:

> رزومه یک فایل Markdown است که در دیتابیس به‌صورت نسخه‌های تغییرناپذیر می‌ماند (`ResumeVersion`: draft، published، superseded، rejected؛ حداکثر یک draft و یک published). هر گفتگوی رزومه یک `Run(workflow="resume")` است که فقط `resume/resume.md` را ویرایش می‌کند. ایجنت ابزار بینایی، اسکیل، رونویسی و ایجنت تصویر دارد ولی انتشار ندارد. آخر نوبت، اگر فایل عوض شده و lint سالم است، یک draft ساخته می‌شود. کاربر در `/panel/resume/` پیش‌نمایش PDF را با هر یک از ۵ قالب می‌بیند و تایید، رد یا بازگردانی می‌کند. PDF با Chromium روی `render-worker` ساخته و کش می‌شود. تصویرها فقط با `asset_id` از کتابخانه‌ی `ResumeImage` در متن می‌آیند.

## گام ۱۲ — migration و seed

```bash
uv run python manage.py makemigrations resume
uv run python manage.py migrate
uv run python manage.py seed_models
uv run python manage.py shell -c "from apps.resume import service; service.ensure_seed(); print(service.latest().number)"
```

دستور آخر باید `1` چاپ کند (پیش‌نویس v1 از نمونه‌ی MD2PDF). اگر `LintError` داد، متن خطا را بخوان و `kit.py` را درست کن، نه نمونه‌ی `profile.md` را. migration را commit کن.

## گام ۱۳ — تست‌ها

فقط همین یک فایل. هیچ تست دیگری ننویس.

**`tests/test_resume.py`**

```python
import io
import json
import re
import threading

import pytest
from django.contrib.auth import get_user_model
from pypdf import PdfWriter

from apps.llm.types import ChatResult, ToolCall
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.workflows import runner
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
COVER = "img_aaaaaaaa"
FRONT = f'---\ntitle: "عنوان"\nsubtitle: "زیرعنوان"\ncover_image: {COVER}\n---\n'


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def cover():
    return ResumeImage.objects.create(
        asset_id=COVER,
        file="resume/images/x.jpg",
        sha256="0" * 64,
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
    )


def doc(n: str) -> str:
    return FRONT + f"\n## بخش\n\nمتن {n}\n"


def scripted(*steps):
    it = iter(steps)

    def generate(profile, messages, **kw):
        calls_spec, text = next(it)
        calls = [
            ToolCall(id=f"c{n}", name=name, arguments=args)
            for n, (name, args) in enumerate(calls_spec)
        ]
        msg = {"role": "assistant", "content": text or None}
        if calls:
            msg["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in calls
            ]
        return ChatResult(text=text, tool_calls=calls, assistant_message=msg)

    return generate


def blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_sample_profile_passes_lint_and_print_breakers_are_caught():
    ids = {
        f"assets/images/{p.name}": f"img_{i:08x}"
        for i, p in enumerate(sorted((kit.KIT / "images").glob("*.jpg")))
    }
    text = (kit.KIT / "profile.md").read_text(encoding="utf-8")
    for path, asset_id in ids.items():
        text = text.replace(path, asset_id)
    assert kit.lint(text, set(ids.values())) == []

    rows = "\n".join(["| a | b |", "| --- | --- |", *["| 1 | 2 |"] * 20])
    pictures = "\n".join(f"![x]({COVER})" for _ in range(7))
    bad = f"{FRONT}# عنوان\n\n<script>x</script>\n\n![a](img_bbbbbbbb)\n{pictures}\n\n{rows}\n"
    issues = " ".join(kit.lint(bad, {COVER}))
    for fragment in (
        "عنوان سطح ۱",
        "HTML خام",
        "img_bbbbbbbb",
        "بیش از 6 تصویر",
        "جدول بیش از 16 ردیف",
    ):
        assert fragment in issues


def test_picture_groups_follow_the_documented_layout(tmp_path):
    imgs = {}
    for i in range(6):
        p = tmp_path / f"p{i}.jpg"
        p.write_bytes(b"x")
        imgs[f"img_{i:08x}"] = p

    def layout(n: int) -> list[str]:
        body = "\n".join(f"![c{i}](img_{i:08x})" for i in range(n))
        page, *_ = kit.build_html(FRONT + body + "\n", "architectural-navy", imgs)
        return re.findall(r'class="(img-single|img-grid cols-\d|img-grid-row cols-\d)"', page)

    assert layout(1) == ["img-single"]
    assert layout(2) == ["img-grid cols-2"]
    assert layout(3) == ["img-grid cols-3"]
    assert layout(4) == ["img-grid-row cols-2"] * 2
    assert layout(5) == ["img-grid-row cols-3", "img-grid-row cols-2"]
    assert layout(6) == ["img-grid-row cols-3"] * 2
    page, *_ = kit.build_html(FRONT + "<script>alert(1)</script>\n", "modern-split", imgs)
    assert "<script" not in page and "&lt;script&gt;" in page


def test_version_lifecycle_never_changes_old_versions(cover):
    v1 = service.create_draft(doc("یک"), source="import")
    service.publish(v1.number)
    v2 = service.create_draft(doc("دو"), source="agent", base_number=v1.number)
    v3 = service.create_draft(
        doc("سه"), source="user", base_number=v2.number
    )  # replaces the waiting draft
    assert ResumeVersion.objects.get(number=2).status == "superseded"
    assert (v3.status, service.published().number) == ("draft", 1)
    service.reject(v3.number, "کوتاه‌تر")
    assert service.draft() is None and service.latest().number == 1
    v4 = service.restore(2)
    assert (
        v4.number == 4
        and v4.source == "restore"
        and v4.body == ResumeVersion.objects.get(number=2).body
    )
    service.publish(4)
    got = [(v.number, v.status) for v in ResumeVersion.objects.order_by("number")]
    assert got == [(1, "superseded"), (2, "superseded"), (3, "rejected"), (4, "published")]
    assert ResumeVersion.objects.get(number=1).body == service.normalize(doc("یک"))
    with pytest.raises(service.ResumeError):  # the base is not the newest version any more
        service.create_draft(doc("پنج"), source="user", base_number=1)
    with pytest.raises(service.ResumeError):  # nothing changed
        service.create_draft(service.published().body, source="user")


def test_decisions_are_refused_while_a_resume_chat_is_busy(cover):
    v = service.create_draft(doc("یک"), source="user")
    chat = Run.objects.create(workflow="resume", status="done", busy=True)
    gate = threading.Event()
    t = threading.Thread(target=gate.wait, daemon=True)
    t.start()
    runner._chat_threads[str(chat.pk)] = t
    try:
        with pytest.raises(service.ResumeError):
            service.publish(v.number)
        with pytest.raises(service.ResumeError):
            service.reject(v.number, "")
        with pytest.raises(service.ResumeError):
            service.save_manual(doc("دو"), v.number)
    finally:
        gate.set()
        t.join()
        runner._chat_threads.pop(str(chat.pk), None)
    assert (
        service.publish(v.number).status == "published"
    )  # the dead chat thread no longer locks anything


def test_a_chat_turn_makes_one_draft_and_only_from_resume_md():
    from apps.resume import agent

    run = service.new_chat()  # seeds: draft v1 + the library
    edit = (
        "fs_edit",
        {"path": "resume/resume.md", "old_str": "## معرفی شرکت", "new_str": "## درباره‌ی شرکت"},
    )
    stray = ("fs_write", {"path": "slides/x.html", "content": "x"})
    res = agent.turn(
        run, "عنوان بخش اول را عوض کن", generate=scripted(([edit, stray], ""), ([], "انجام شد"))
    )
    assert res.stopped == "final" and "2 ساخته شد" in res.text
    v1, v2 = ResumeVersion.objects.order_by("number")
    assert (v1.status, v2.status, v2.source, v2.base_id) == ("superseded", "draft", "agent", v1.pk)
    assert "## معرفی شرکت" in v1.body and "## درباره‌ی شرکت" in v2.body
    assert not (runner.workspace_root(run.pk) / "slides").exists()
    agent.turn(run, "فقط بخوان", generate=scripted(([], "چیزی عوض نشد")))
    assert ResumeVersion.objects.count() == 2


def test_page_pdf_and_approve_views(client, monkeypatch):
    calls = []

    def fake(html_file, head, foot):
        calls.append(1)
        return blank_pdf(), blank_pdf()

    monkeypatch.setattr(kit, "PDF_RENDERER", fake)
    client.force_login(get_user_model().objects.create_user("u", password="x", is_staff=True))
    page = client.get("/panel/resume/")
    assert page.status_code == 200 and b'id="resume-main"' in page.content
    url = "/panel/resume/pdf/?theme=modern-split"
    r = client.get(url)
    assert r.status_code == 200 and r["Content-Type"] == "application/pdf"
    assert r["X-Frame-Options"] == "SAMEORIGIN"
    assert b"".join(r.streaming_content).startswith(b"%PDF")
    assert "attachment" in client.get(url + "&download=1")["Content-Disposition"]
    assert len(calls) == 1  # the second request came from the cache
    assert client.post("/panel/resume/versions/1/approve/").status_code == 200
    assert ResumeVersion.objects.get(number=1).status == "published"
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز است.
- [ ] **روی ماشین خودت:** `/panel/resume/` پیش‌نویس v1 را نشان می‌دهد. هر پنج قالب PDF می‌سازند و ظاهرشان (فونت‌ها، جلد، هدر و فوتر، گرید تصویر) با `$MD2PDF/output/profile__<theme>.pdf` یکی است. اولین ساخت چند ثانیه طول می‌کشد و دومی فوری است.
- [ ] **روی ماشین خودت:** تایید v1 آن را منتشر می‌کند. «پیش‌فرض کن» قالب را عوض می‌کند و بعد از رفرش `/panel/resume/` با همان قالب باز می‌شود. دانلود هر قالب فایل درست می‌دهد.
- [ ] **روی ماشین خودت:** یک گفتگوی رزومه بساز، یک PDF و یک عکس پیوست کن و بنویس «بخش پروژه‌ها را با این سند به‌روز کن». باید پیش‌نویس v2 با فقط همان تغییر بیاید. v1 دست‌نخورده می‌ماند. گزارش نهایی نگوید «منتشر شد».
- [ ] **روی ماشین خودت:** v2 را با بازخورد رد کن و در گفتگو بنویس «ادامه بده». ایجنت باید بازخورد را رعایت کند.
- [ ] **روی ماشین خودت:** یک عکس تازه از ایجنت تصویر بخواه. بعد از ساخت draft، همان عکس در «تصویرهای رزومه» دیده شود.
- [ ] **روی ماشین خودت:** ویرایش دستی با `# عنوان` یا شناسه‌ی تصویر ناموجود رد شود و فهرست مشکل‌ها زیر فرم بیاید. ذخیره‌ی درست یک draft بسازد. بازگردانی v1 یک draft تازه بسازد، نه تغییر در v1.
- [ ] **روی ماشین خودت:** وسط کار یک گفتگو، تایید و رد و ذخیره‌ی دستی در صفحه‌ی رزومه بسته باشند.
- [ ] **روی ماشین خودت:** عددهای `GUIDE` (ابعاد قاب‌های تصویر و ظرفیت صفحه) را با PDF واقعی بسنج. اگر فرق داشت، `GUIDE` را اصلاح کن و `kit.RENDER_REV` را بالا ببر.
- [ ] **روی ماشین خودت:** جلد modern-split با عکس عمودی و غیرعمودی دیده شود. ادعای `:---` را هم در PDF یک جدول واقعی بررسی کن.

## دام‌ها

- `kit.digest()` فقط CSS، HTML، YAML و لوگوی `md2pdf/` را در کلید کش می‌شمارد. تغییر در منطق `kit.py` فقط با بالابردن `RENDER_REV` کش را باطل می‌کند.
- `chat_busy()` فقط ثبت threadهای همین پروسه را می‌بیند (`runner.heal_busy`). با چند پروسه‌ی وب، قفل کامل نیست.
- پیش‌نمایش PDF حجیم است و در iframe هر بار که `#resume-main` عوض شود دوباره بارگذاری می‌شود (همین هدف است).
- seed فقط وقتی اجرا می‌شود که هیچ `ResumeVersion`ی نباشد. اگر بعداً همه‌ی نسخه‌ها را از ادمین پاک کنی، دوباره draft نمونه ساخته می‌شود.
- `import_used` فقط عکسی را به کتابخانه می‌برد که بایت ذخیره‌شده‌اش با شناسه‌اش بخواند. عکسی با شناسه‌ی ناسازگار رد می‌شود و lint در نوبت بعد خطا می‌دهد.

## پایان کار (قاعده‌ی ۷)

`STATUS.md` را به‌روز کن:
- تاریخ و «فاز جاری: ۳۷ تمام، منتظر تست روی ماشین خودت» و عدد `make test`.
- یک ردیف جدول: `| ۳۷ | رزومه‌ی شرکت | ⚠ تمام ولی مورد باز دارد | apps/resume (مدل‌ها، service، kit، agent، md2pdf)، صفحه‌ی /panel/resume/ با ۵ قالب و قالب پیش‌فرض، نسخه‌های فقط‌افزودنی و تایید، رزومه‌ساز پایدار، کتابخانه‌ی تصویر، ویرایش دستی، tests/test_resume.py |`
- موارد «روی ماشین خودت» بالا را زیر عنوان «فاز ۳۷» به لیست باز اضافه کن.

سپس commit با پیام `phase-37: resume`.
