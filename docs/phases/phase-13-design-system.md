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

1. `apps/panel/static/panel/panel.css` و `panel.js`. `STATIC_URL` از قبل هست و finder اپ‌ها فایل را پیدا می‌کند؛ `asgi.py` در حالت DEBUG استاتیک را سرو می‌کند.
2. بازنویسی `base.html` و ساخت `_nav.html`، `_page_header.html`، `_empty.html`، `_status.html`.
3. `templatetags/panel_extras.py`: تگ `icon` و فیلترهای `status_fa`، `slide_status_fa`.
4. `apps/panel/htmx.py`: تابع `toast()`.
5. جایگزینی همه‌ی ایموجی و کاراکترهای پیکان‌مانند در قالب‌های موجود با آیکون (جدول پایین).
6. تست guard.

## فایل‌های پیاده‌سازی

**`base.html`** — `lang="fa" dir="rtl"`:
- `htmx-config`: `204` بی‌swap · `[23]..` swap · `409` swap · `[45]..` بی‌swap با `error`.
- تم **پیش از** رنگ‌آمیزی: `localStorage["theme"]` یا `prefers-color-scheme` → `documentElement.dataset.theme = "slidegen-" + t` (ضد چشمک).
- CDNهای pin: وزیرمتن `v33.003` · daisyUI `5.8.0` · highlight.js `11.12.0` (`github.min.css` با id `hl-light`، `github-dark.min.css` با id `hl-dark` و `disabled`) · Tailwind browser `4.3.5` · htmx `2.0.11` · marked `18.2.0` · dompurify `3.4.18` · lucide با نسخه‌ی دقیق (با `npm view lucide version`؛ نه قدیمی‌تر از ۱۴ روز) · `panel/panel.css` از static.
- `@theme` تیلویند فقط `--font-sans` روی وزیرمتن.
- ساختار: `body` با `bg-base-200 text-base-content` و `hx-headers` حاوی `X-CSRFToken` · `drawer lg:drawer-open` + `input#nav-toggle` · هدر `navbar lg:hidden` با لیبل `menu` · `main` با `max-w-[1440px] p-4 lg:p-8` · `drawer-side z-30` + لیبل overlay + include `_nav.html` · `#modal-slot` · `#toast-slot` (`toast toast-top toast-start z-50`) · `panel.js` · `scripts`.
- RTL: اگر daisyUI سایدبار را چپ گذاشت، `[dir=rtl] .drawer-side` را در `panel.css` اصلاح کن.

**`_nav.html`** — `aside` با `w-60`، `border-e`، `bg-[var(--sidebar)]`، `p-3`؛ برند «Slidegen» با `layers`؛ سه گروه `nav-label` (استودیو/ابزار/تنظیمات) و آیتم‌ها به شکل آیکون/کلید `page`/مسیر: `plus`/`home`/`/panel/` · `folder-kanban`/`runs`/`/panel/runs/` · `flask-conical`/`lab`/`/panel/lab/` · `book-open`/`skills`/`/panel/skills/` · `key-round`/`keys`/`/panel/keys/` · `sliders-horizontal`/`models`/`/panel/models/` · `gauge`/`usage`/`/panel/usage/`. برابری `page` → کلاس `is-active`؛ ته سایدبار (`mt-auto`): `/admin/` و دکمه‌ی `data-theme-toggle` با `sun-moon`. ردیف ۳۶px، فاصله ۲px، برچسب بخش ۲۴px بالا و ۸px پایین.

**`panel.css`**
- دو بلوک `:root[data-theme="slidegen-light"]` و `slidegen-dark`: `color-scheme` + همه‌ی `--color-*` (base-100/200/300/content، primary، secondary، accent، neutral، info، success، warning، error و `-content`ها) با مقادیر جدول توکن‌ها + `--raised`، `--text-2`، `--text-3`، `--sidebar`.
- `:root`: `--radius-selector: .375rem`، `--radius-field: .5rem`، `--radius-box: .875rem`، `--depth: 0`، `--noise: 0`.
- ابزارها: `.ltr` · `.num` (`direction: ltr`، `unicode-bidi: isolate`، `tabular-nums`) · `.mono` (پشته‌ی سیستم) · `.text-2`/`.text-3` · `.surface` (`base-100` + border یک‌پیکسلی `base-300` + `--radius-box`) · `.raised` · `.card` (سایه صفر + border).
- ناوبری: `.nav-label` (padding `24px 8px 8px`، `.75rem`، `--text-3`)؛ `.nav-item` (gap ۱۰px، ارتفاع ۳۶px، شعاع ۸px، `--text-2`، transition فقط رنگ ۰٫۱۵s؛ hover و `.is-active` با `--raised` و متن اصلی، active با حلقه‌ی inset `base-300`؛ آیکون ۱۶px و `flex: none`).
- وضعیت: `.chip` جای بج رنگی، نقطه‌ی `.5rem` از `::before` با `var(--dot, var(--text-3))`؛ `running`→accent + `chip-pulse` ۱٫۶s · `waiting_input`/`needs_attention`→warning · `done`/`ok`/`approved`→success · `failed`/`rejected`→error. `chip-pulse` فقط opacity را در ۵۰٪ به ۰٫۳۵ می‌برد و `prefers-reduced-motion` خاموشش می‌کند.
- `:where(a, button, input, select, textarea):focus-visible` → outline دوپیکسلی accent با offset ۲px. بلوک `.markdown-body` فاز ۱۲ به همین فایل منتقل می‌شود.

**`panel.js`** — `renderMarkdown(root)`: هر `[data-md]:not([data-done])` یک‌بار با `DOMPurify.sanitize(marked.parse(textContent))` پر و `pre code:not([data-hl])` را با `hljs.highlightElement` هایلایت می‌کند؛ `enhance()` همان دو + `lucide.createIcons({ attrs: { "stroke-width": 1.5 } })`؛ `applyTheme(t)` تم را روی `<html>` ست، در `localStorage` ذخیره و `hl-light`/`hl-dark` را سوییچ می‌کند؛ `window.toast(text, kind)` یک `div.alert` با `alert-error`/`alert-success`/`alert-warning` می‌سازد، به `#toast-slot` می‌چسباند، بعد از ۶۰۰۰ms حذف. اتصال‌ها: `DOMContentLoaded`→`applyTheme`+`enhance` · `htmx:afterSettle`→`enhance` · رویداد `toast`→`window.toast` · `htmx:responseError`→«خطا <status>» · `htmx:sendError`→«ارتباط با سرور برقرار نشد» · کلیک روی `[data-theme-toggle]` تم را عوض می‌کند.

**`templatetags/panel_extras.py`** — `STATUS_FA`: `queued`/در صف · `running`/در حال اجرا · `waiting_input`/منتظر تایید شما · `done`/تمام شد · `failed`/ناموفق · `cancelled`/لغو شد · `interrupted`/قطع شد · `ok`/آماده · `needs_attention`/نیاز به بررسی · `draft`/پیش‌نویس · `approved`/تاییدشده · `rejected`/ردشده · `cooldown`/در انتظار · `disabled`/غیرفعال. تگ `icon(name, css="size-4")` با `format_html` → `<i data-lucide="name" class="css" aria-hidden="true">`؛ فیلتر `status_fa` ناشناخته را دست‌نخورده. `_status.html`: `<span class="chip" data-s="{{ s }}">{{ s|status_fa }}</span>`.

**`apps/panel/htmx.py`** — `toast(resp, text, kind="info")`: هدر `HX-Trigger` را با `json.dumps({"toast": {"kind": kind, "text": text}})` پر می‌کند. هدرها latin-1 هستند: `ensure_ascii=True` (پیش‌فرض) فارسی را `\uXXXX` می‌کند و htmx با `JSON.parse` می‌خواندش؛ با `ensure_ascii=False` متن در هدر MIME-encode می‌شود و htmx رمزگشایی نمی‌کند.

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

**`tests/test_panel_shell.py`** — `pytest.mark.django_db`، ریشه‌ی `apps/panel/templates`، الگوی `GLYPHS` روی بازه‌های `\u2190-\u21ff`، `\u2300-\u23ff`، `\u2600-\u27bf`، `\U0001f000-\U0001faff`.

- `test_no_emoji_or_arrow_glyphs_in_templates` — هیچ `*.html` بازگشتی زیر قالب‌ها یک گلیف از این بازه‌ها ندارد؛ در خطا نام فایل و گلیف‌ها را می‌دهد.
- `test_cdn_urls_are_pinned_and_icons_loaded` — در `panel/base.html` نه `@latest` هست نه `github-markdown`، و الگوی `lucide@\d+\.\d+\.\d+/` پیدا می‌شود.
- `test_shell_renders_nav_and_theme` — با کاربر staff، پاسخ `GET /panel/keys/` شامل `panel/panel.css`، `panel.js`، `data-lucide="key-round"`، `toast-slot` و `htmx-config` است.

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
