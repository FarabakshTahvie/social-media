# فاز ۱۳ — سیستم طراحی و پوسته‌ی پنل (unslop)

**هدف:** پنل از «صفحه‌ی دیباگ مهندسی» به یک ابزار استودیویی تبدیل شود: تم روشن و تیره‌ی درست، آیکون Lucide، ناوبری سایدبار، toast، و یک زبان بصری واحد. این فاز فقط **پوسته و اجزای مشترک** را می‌سازد؛ بازطراحی هر صفحه در فازهای ۱۴ تا ۱۷ است.
**پیش‌نیاز:** فاز ۱۲.
**وضعیت کد این سند:** اجرا شد (فاز ۱۳). lucide روی `1.88.0` pin شد؛ توکن‌ها و رفتار drawer در RTL با Chromium روی ماشین خودمان وارسی شد.

## ممیزی (طبق `unslop/references/signs.md`)

- **آیکون:** ایموجی‌های پراکنده در `_event.html` و کاراکترهای `↑ ↓ ✓ ✗ ⏸ →` در `_profile.html`، `_event.html` و `_events.html`؛ هیچ مجموعه‌ی آیکونی نیست.
- **رنگ و سطح:** تداخل `github-markdown.css` با `data-theme="light"` (فاز ۱۲)؛ سایه روی همه‌ی کارت‌ها؛ بج‌های رنگی کنار هم (`badge-primary` ، `badge-success` ...)؛ هیچ تم تیره نیست.
- **تایپ و عدد:** نبود `tabular-nums`؛ برچسب‌های انگلیسی در پنل فارسی (`LLM calls`, `input tokens`, `cost (est.)`).
- **چیدمان:** ناوبری افقی شلوغ در بالا؛ هیچ ساختاری برای «کجا شروع کنم».
- **Template look:** دموی خام daisyUI با کارت‌های سفید تکراری.

## جهت‌گیری (Direction)

- **Product:** استودیوی شخصی چندایجنتی برای پژوهش موضوع یا صوت، نوشتن سناریو، یافتن تصویر، ساخت و ویرایش اسلایدهای فارسی، با کنترل کامل مدل، کلید، مهارت و هزینه.
- **Character:** دقیق، آرام، استودیویی.
- **World:** میز نور صفحه‌آرایی و چاپ؛ نمونه‌ها کنار هم، خط‌کش و حاشیه‌ی دقیق، سطوح خنثی graphite با یک رنگ جوهری (کبالت).
- **Moments:** (۱) گالری اسلایدهای پروژه (فاز ۱۴)؛ (۲) کارت تایید سناریو با نمونه‌ی واقعی پالت (فاز ۱۴). بقیه‌ی پنل آرام می‌ماند.
- **Signature:** نقطه‌ی وضعیت ریز + برچسب‌های مونو و `tabular-nums` برای تله‌متری توکن، کش و هزینه.

## قواعد این فاز

1. هیچ ایموجی در قالب‌ها؛ آیکون فقط با `{% icon "name" %}`.
2. رنگ فقط از توکن‌ها (متغیرهای CSS)؛ هیچ gradient، glow یا shadow رنگی. عمق از پله‌ی سطح و hairline.
3. سه نقش متن (`base-content`، `--text-2`، `--text-3`) و یک accent که کم استفاده می‌شود.
4. دکمه‌ی اصلی در تیره: خاکستری روشن با متن تیره؛ accent فقط برای انتخاب، لینک و فوکوس.
5. برچسب‌ها فارسی و sentence case؛ عددها همیشه با `.num`.
6. فقط transition برای رنگ، سطح، border، opacity و transform؛ حرکت loop فقط برای «در حال اجرا».
7. همه‌ی CDNها pin‌شده (قاعده‌ی ۹ و ۱۰ `CLAUDE.md`).

## توکن‌ها

مقدارها از `unslop/references/tokens.md` (graphite). accent را با آزمون کنتراست خودت بسنج.

| نقش | روشن | تیره |
| --- | --- | --- |
| زمینه‌ی صفحه (`base-200`) | `#fafafa` | `#141415` |
| کارت (`base-100`) | `#ffffff` | `#19191b` |
| سطح بالا آمده (`--raised`) | `#f4f4f5` | `#232325` |
| سایدبار (`--sidebar`) | `#ffffff` | `#0f0f10` |
| hairline (`base-300`) | `#e4e4e7` | `#2a2a2c` |
| متن اصلی | `#171717` | `#ededed` |
| متن دوم (`--text-2`) | `#525252` | `#a1a1a6` |
| متن کم‌رنگ (`--text-3`) | `#737373` | `#85858b` |
| دکمه‌ی اصلی | پر `#171717` با متن `#fafafa` | پر `#ededed` با متن `#141415` |
| accent | `#2f55d4` (متن سفید روی آن ≈ ۶:۱) | `#7b97ff` (روی `#141415` ≈ ۶٫۷:۱) |
| مثبت / منفی | `#16a34a` / `#dc2626` | `#4cc38a` / `#e5484d` |
| هشدار | `#b45309` | `#e0a43a` |

شعاع: کنترل ۸px، کارت ۱۲ تا ۱۴px، برچسب ۶px. فونت: وزیرمتن برای همه‌چیز؛ برای مونو فقط پشته‌ی سیستم (`ui-monospace, SFMono-Regular, Menlo, Consolas`)، بدون CDN تازه.

## وظایف

1. `apps/panel/static/panel/panel.css` و `panel.js` (کد پایین). `STATIC_URL` از قبل هست و finder اپ‌ها فایل را پیدا می‌کند؛ `asgi.py` در حالت DEBUG استاتیک را سرو می‌کند.
2. بازنویسی `base.html` و ساخت `_nav.html`، `_page_header.html`، `_empty.html`، `_status.html`.
3. `templatetags/panel_extras.py`: تگ `icon` و فیلترهای `status_fa`، `slide_status_fa`.
4. `apps/panel/htmx.py`: تابع `toast()`.
5. جایگزینی همه‌ی ایموجی و کاراکترهای پیکان‌مانند در قالب‌های موجود با آیکون (جدول پایین).
6. تست guard.

## کد مرجع

**`base.html`** (خلاصه‌ی ساختار؛ بقیه‌ی بلوک‌ها مثل قبل)

```html
{% load static panel_extras %}
<!doctype html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="htmx-config" content='{"responseHandling":[{"code":"204","swap":false},{"code":"[23]..","swap":true},{"code":"409","swap":true},{"code":"[45]..","swap":false,"error":true}]}'>
  <title>{% block title %}Slidegen{% endblock %}</title>
  <script>
    // تم پیش از اولین رنگ‌آمیزی، تا چشمک نزند
    (function () {
      var t = localStorage.getItem("theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      document.documentElement.dataset.theme = "slidegen-" + t;
    })();
  </script>
  <link href="https://cdn.jsdelivr.net/gh/rastikerdar/vazirmatn@v33.003/Vazirmatn-font-face.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/daisyui@5.8.0/daisyui.css" rel="stylesheet">
  <link id="hl-light" href="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.12.0/styles/github.min.css" rel="stylesheet">
  <link id="hl-dark" href="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.12.0/styles/github-dark.min.css" rel="stylesheet" disabled>
  <link href="{% static 'panel/panel.css' %}" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4.3.5"></script>
  <script src="https://cdn.jsdelivr.net/npm/htmx.org@2.0.11/dist/htmx.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/marked@18.2.0/lib/marked.umd.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/dompurify@3.4.18/dist/purify.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.12.0/highlight.min.js"></script>
  <!-- نسخه را با `npm view lucide version` بگیر؛ قدیمی‌تر از ۱۴ روز و دقیقاً pin‌شده. -->
  <script src="https://cdn.jsdelivr.net/npm/lucide@PINNED_VERSION/dist/umd/lucide.min.js"></script>
  <style type="text/tailwindcss">@theme { --font-sans: Vazirmatn, ui-sans-serif, system-ui, sans-serif; }</style>
</head>
<body class="min-h-screen bg-base-200 text-base-content" hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'>
  <div class="drawer lg:drawer-open">
    <input id="nav-toggle" type="checkbox" class="drawer-toggle">
    <div class="drawer-content flex min-w-0 flex-col">
      <header class="navbar border-b border-base-300 bg-base-100 lg:hidden">
        <label for="nav-toggle" class="btn btn-ghost btn-square" aria-label="منو">{% icon "menu" "size-5" %}</label>
        <span class="font-medium">Slidegen</span>
      </header>
      <main class="mx-auto w-full max-w-[1440px] p-4 lg:p-8">{% block content %}{% endblock %}</main>
    </div>
    <div class="drawer-side z-30">
      <label for="nav-toggle" class="drawer-overlay"></label>
      {% include "panel/_nav.html" %}
    </div>
  </div>
  <div id="modal-slot"></div>
  <div id="toast-slot" class="toast toast-top toast-start z-50"></div>
  <script src="{% static 'panel/panel.js' %}"></script>
  {% block scripts %}{% endblock %}
</body>
</html>
```
در RTL، `drawer-side` باید در سمت راست (start) بنشیند؛ اگر daisyUI آن را چپ گذاشت، `[dir=rtl] .drawer-side` را در `panel.css` اصلاح کن.

**`_nav.html`**

```html
{% load panel_extras %}
<aside class="flex h-full w-60 flex-col gap-1 border-e border-base-300 bg-[var(--sidebar)] p-3">
  <a href="/panel/" class="mb-3 flex items-center gap-2 px-2 py-2 text-base font-medium">{% icon "layers" "size-5" %}Slidegen</a>
  <p class="nav-label">استودیو</p>
  <a class="nav-item {% if page == 'home' %}is-active{% endif %}" href="/panel/">{% icon "plus" %}پروژه‌ی جدید</a>
  <a class="nav-item {% if page == 'runs' %}is-active{% endif %}" href="/panel/runs/">{% icon "folder-kanban" %}پروژه‌ها</a>
  <p class="nav-label">ابزار</p>
  <a class="nav-item {% if page == 'lab' %}is-active{% endif %}" href="/panel/lab/">{% icon "flask-conical" %}آزمایشگاه مدل‌ها</a>
  <a class="nav-item {% if page == 'skills' %}is-active{% endif %}" href="/panel/skills/">{% icon "book-open" %}اسکیل‌ها</a>
  <p class="nav-label">تنظیمات</p>
  <a class="nav-item {% if page == 'keys' %}is-active{% endif %}" href="/panel/keys/">{% icon "key-round" %}کلیدها</a>
  <a class="nav-item {% if page == 'models' %}is-active{% endif %}" href="/panel/models/">{% icon "sliders-horizontal" %}مدل‌ها و پروفایل‌ها</a>
  <a class="nav-item {% if page == 'usage' %}is-active{% endif %}" href="/panel/usage/">{% icon "gauge" %}مصرف</a>
  <div class="mt-auto flex items-center justify-between px-2 pt-3 text-xs text-[var(--text-3)]">
    <a href="/admin/" class="hover:underline">ادمین</a>
    <button type="button" class="btn btn-ghost btn-xs btn-square" data-theme-toggle aria-label="تغییر تم">{% icon "sun-moon" "size-4" %}</button>
  </div>
</aside>
```
ردیف ناوبری ۳۶px، فاصله‌ی ۲px، برچسب بخش ۲۴px بالا و ۸px پایین (قاعده‌ی ناوبری در unslop).

**`panel.css`**

```css
:root[data-theme="slidegen-light"] {
  color-scheme: light;
  --color-base-100: #ffffff; --color-base-200: #fafafa; --color-base-300: #e4e4e7; --color-base-content: #171717;
  --color-primary: #171717; --color-primary-content: #fafafa;
  --color-secondary: #f4f4f5; --color-secondary-content: #171717;
  --color-accent: #2f55d4; --color-accent-content: #ffffff;
  --color-neutral: #171717; --color-neutral-content: #fafafa;
  --color-info: #2f55d4; --color-info-content: #ffffff;
  --color-success: #16a34a; --color-success-content: #ffffff;
  --color-warning: #b45309; --color-warning-content: #ffffff;
  --color-error: #dc2626; --color-error-content: #ffffff;
  --raised: #f4f4f5; --text-2: #525252; --text-3: #737373; --sidebar: #ffffff;
}
:root[data-theme="slidegen-dark"] {
  color-scheme: dark;
  --color-base-100: #19191b; --color-base-200: #141415; --color-base-300: #2a2a2c; --color-base-content: #ededed;
  --color-primary: #ededed; --color-primary-content: #141415;
  --color-secondary: #232325; --color-secondary-content: #ededed;
  --color-accent: #7b97ff; --color-accent-content: #141415;
  --color-neutral: #232325; --color-neutral-content: #ededed;
  --color-info: #7b97ff; --color-info-content: #141415;
  --color-success: #4cc38a; --color-success-content: #141415;
  --color-warning: #e0a43a; --color-warning-content: #141415;
  --color-error: #e5484d; --color-error-content: #ffffff;
  --raised: #232325; --text-2: #a1a1a6; --text-3: #85858b; --sidebar: #0f0f10;
}
:root { --radius-selector: .375rem; --radius-field: .5rem; --radius-box: .875rem; --depth: 0; --noise: 0; }

.ltr { direction: ltr; text-align: left; }
.num { direction: ltr; unicode-bidi: isolate; font-variant-numeric: tabular-nums; }
.mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }
.text-2 { color: var(--text-2); } .text-3 { color: var(--text-3); }
.surface { background: var(--color-base-100); border: 1px solid var(--color-base-300); border-radius: var(--radius-box); }
.raised { background: var(--raised); }
.card { box-shadow: none; border: 1px solid var(--color-base-300); }

.nav-label { padding: 24px 8px 8px; font-size: .75rem; color: var(--text-3); }
.nav-item { display: flex; align-items: center; gap: 10px; height: 36px; padding: 0 8px; border-radius: 8px; color: var(--text-2); transition: background-color .15s, color .15s; }
.nav-item:hover { background: var(--raised); color: var(--color-base-content); }
.nav-item.is-active { background: var(--raised); color: var(--color-base-content); box-shadow: inset 0 0 0 1px var(--color-base-300); }
.nav-item [data-lucide], .nav-item svg { width: 16px; height: 16px; flex: none; }

/* وضعیت: نقطه‌ی ریز + متن، نه بج رنگی */
.chip { display: inline-flex; align-items: center; gap: .4rem; font-size: .75rem; line-height: 1rem; color: var(--text-2); }
.chip::before { content: ""; width: .5rem; height: .5rem; border-radius: 999px; background: var(--dot, var(--text-3)); }
.chip[data-s="running"] { --dot: var(--color-accent); }
.chip[data-s="running"]::before { animation: chip-pulse 1.6s ease-in-out infinite; }
.chip[data-s="waiting_input"], .chip[data-s="needs_attention"] { --dot: var(--color-warning); }
.chip[data-s="done"], .chip[data-s="ok"], .chip[data-s="approved"] { --dot: var(--color-success); }
.chip[data-s="failed"], .chip[data-s="rejected"] { --dot: var(--color-error); }
@keyframes chip-pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { .chip[data-s="running"]::before { animation: none; } }

:where(a, button, input, select, textarea):focus-visible { outline: 2px solid var(--color-accent); outline-offset: 2px; }

/* + بلوک .markdown-body فاز ۱۲ اینجا منتقل می‌شود */
```

**`panel.js`**

```js
(function () {
  function renderMarkdown(root) {
    root.querySelectorAll("[data-md]:not([data-done])").forEach((el) => {
      el.dataset.done = "1";
      el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent));
    });
    root.querySelectorAll("pre code:not([data-hl])").forEach((c) => { c.dataset.hl = "1"; hljs.highlightElement(c); });
  }
  function enhance(root) {
    root = root || document;
    renderMarkdown(root);
    if (window.lucide) lucide.createIcons({ attrs: { "stroke-width": 1.5 } });
  }
  function applyTheme(t) {
    document.documentElement.dataset.theme = "slidegen-" + t;
    localStorage.setItem("theme", t);
    document.getElementById("hl-light").disabled = t === "dark";
    document.getElementById("hl-dark").disabled = t !== "dark";
  }
  window.toast = function (text, kind) {
    const el = document.createElement("div");
    el.className = "alert " + ({ error: "alert-error", success: "alert-success", warning: "alert-warning" }[kind] || "");
    el.textContent = text;
    document.getElementById("toast-slot").appendChild(el);
    setTimeout(() => el.remove(), 6000);
  };
  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "dark" : "light");
    enhance();
  });
  document.body.addEventListener("htmx:afterSettle", () => enhance());
  document.body.addEventListener("toast", (e) => window.toast(e.detail.text, e.detail.kind));
  document.body.addEventListener("htmx:responseError", (e) => window.toast("خطا " + e.detail.xhr.status, "error"));
  document.body.addEventListener("htmx:sendError", () => window.toast("ارتباط با سرور برقرار نشد", "error"));
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-theme-toggle]")) applyTheme(document.documentElement.dataset.theme.endsWith("dark") ? "light" : "dark");
  });
})();
```

**`panel_extras.py`** (اضافه به فایل موجود)

```python
from django.utils.html import format_html

STATUS_FA = {
    "queued": "در صف",
    "running": "در حال اجرا",
    "waiting_input": "منتظر تایید شما",
    "done": "تمام شد",
    "failed": "ناموفق",
    "cancelled": "لغو شد",
    "interrupted": "قطع شد",
    "ok": "آماده",
    "needs_attention": "نیاز به بررسی",
    "draft": "پیش‌نویس",
    "approved": "تاییدشده",
    "rejected": "ردشده",
    "cooldown": "در انتظار",
    "disabled": "غیرفعال",
}


@register.simple_tag
def icon(name: str, css: str = "size-4") -> str:
    return format_html('<i data-lucide="{}" class="{}" aria-hidden="true"></i>', name, css)


@register.filter
def status_fa(value):
    return STATUS_FA.get(value, value)
```
`_status.html`: `<span class="chip" data-s="{{ s }}">{{ s|status_fa }}</span>`.

**`apps/panel/htmx.py`**

```python
import json


def toast(resp, text: str, kind: str = "info"):
    # هدرها latin-1 هستند: ensure_ascii=True یعنی \uXXXX، و htmx با JSON.parse آن را می‌خواند
    resp["HX-Trigger"] = json.dumps({"toast": {"kind": kind, "text": text}})
    return resp
```
با `ensure_ascii=False` متن فارسی در هدر MIME-encode می‌شود و htmx آن را رمزگشایی نمی‌کند.

## جایگزینی ایموجی و پیکان

| فعلی | آیکون Lucide | کجا |
| --- | --- | --- |
| 🔧 (tool_call) | `wrench` | `_event.html` |
| ✓ / ✗ نتیجه‌ی ابزار | `circle-check` / `circle-x` | `_event.html` |
| 📄 فایل | `file-diff` | `_event.html` |
| 🖼 رندر | `image` | `_event.html` |
| 🔎 image finder | `search` | `_event.html` |
| ⏸ نیاز به تایید | `pause` | `_event.html` |
| ⚠ هشدار | `triangle-alert` | `_event.html` |
| ↑ ↓ ترتیب گام | `arrow-up` ، `arrow-down` | `_profile.html` |
| → ادامه (در RTL) | `arrow-left` | همه‌جا |
| `→ tools:` در متن | `arrow-left` (کوچک) یا حذف | `_event.html` |

اگر نام آیکونی در نسخه‌ی pin‌شده نبود، `lucide.createIcons` چیزی رندر نمی‌کند و در کنسول هشدار می‌دهد؛ نام جدید را از lucide.dev بگیر. برچسب‌های آمار فارسی شوند: «فراخوانی مدل»، «توکن ورودی»، «توکن خروجی»، «کش‌شده»، «هزینه‌ی تخمینی»؛ همه‌ی اعداد با کلاس `num`.

## تست‌ها

**`tests/test_panel_shell.py`**

```python
import re
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

pytestmark = pytest.mark.django_db
TEMPLATES = Path("apps/panel/templates")
GLYPHS = re.compile("[\u2190-\u21ff\u2300-\u23ff\u2600-\u27bf\U0001f000-\U0001faff]")


def test_no_emoji_or_arrow_glyphs_in_templates():
    bad = {}
    for p in TEMPLATES.rglob("*.html"):
        found = set(GLYPHS.findall(p.read_text(encoding="utf-8")))
        if found:
            bad[p.name] = found
    assert not bad, bad


def test_cdn_urls_are_pinned_and_icons_loaded():
    html = Path(TEMPLATES / "panel/base.html").read_text(encoding="utf-8")
    assert "@latest" not in html and "github-markdown" not in html
    assert re.search(r"lucide@\d+\.\d+\.\d+/", html), "pin an exact lucide version"


def test_shell_renders_nav_and_theme():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    html = c.get("/panel/keys/").content.decode()
    for needle in [
        "panel/panel.css",
        "panel.js",
        'data-lucide="key-round"',
        "toast-slot",
        "htmx-config",
    ]:
        assert needle in html
```

## معیار پذیرش
- [ ] تست‌های بالا و تست‌های قبلی پنل سبز (آن‌هایی که به متن `badge` یا `/panel/playground/` وابسته‌اند را اصلاح کن).
- [ ] **روی ماشین خودت:** تم روشن و تیره هر دو درست‌اند؛ پاسخ مدل در هر دو خوانا است؛ تغییر تم بعد از رفرش می‌ماند و چشمک نمی‌زند.
- [ ] **روی ماشین خودت:** همه‌ی آیکون‌ها نمایش داده می‌شوند، حتی در تکه‌هایی که htmx هر ثانیه عوض می‌کند (تایم‌لاین اجرا).
- [ ] **روی ماشین خودت:** سایدبار در RTL سمت راست است و روی موبایل drawer می‌شود.
- [ ] کنتراست accent و متن‌های دوم و سوم ≥ ۴٫۵:۱ (با افزونه‌ی مرورگر بسنج).

## دام‌ها
- `lucide.createIcons()` فقط عنصرهای `<i data-lucide>` پردازش‌نشده را عوض می‌کند، پس بعد از هر swap صدا زده شود (در `htmx:afterSettle` هست).
- اگر کلاس‌های Tailwind روی خروجی تگ `icon` اعمال نشد، `class` عنصر `<i>` به `<svg>` منتقل می‌شود؛ اندازه را با `size-4` بده، نه با `width` درون‌خطی.
- نبود `themes.css` عمدی است؛ تم‌ها با متغیرهای `panel.css` تعریف می‌شوند. اگر کامپوننتی بی‌رنگ ماند، متغیر `--color-*` همان کامپوننت را به بلوک تم اضافه کن.
- کنترل «تم» را روی `<html>` نگه دار؛ `data-theme` روی `<body>` با `drawer` تداخل می‌کند.
