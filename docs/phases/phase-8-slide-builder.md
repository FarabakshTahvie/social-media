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
1. فونت وزیرمتن را کنار slide-kit بگذار (پایدار و مستقل از شبکه؛ ربطی به CDN پنل ندارد): پوشه‌ی `apps/workflows/slide_kit/fonts/` ساخته می‌شود و دو فایل `Vazirmatn-Regular.woff2` و `Vazirmatn-Bold.woff2` با `curl -L` از تگ `v33.003` مخزن `rastikerdar/vazirmatn` (مسیر `fonts/webfonts` روی `raw.githubusercontent.com`) گرفته می‌شود.
2. Chromium: `uv run playwright install chromium` (روی لینوکس بدون دسکتاپ شاید `--with-deps` لازم شود).
3. `render_policy.py`، `slide_lint.py`، `slide_kit/base.css`، `render.py`، `tools_slides.py`، تنظیمات `RENDER_*` (فاز ۰).
4. گراف کامل `graphs/slides.py` و import آن در `graphs/__init__.py`.
5. تست‌ها (lint، ابزارهای اسلاید، e2e).

## فایل‌های پیاده‌سازی
**`apps/workflows/render_policy.py`** — تصمیم‌گیری درباره‌ی این‌که یک اسلاید هنگام رندر چه درخواستی می‌تواند بزند. توابع خالص و کامل یونیت‌تست‌شده؛ هر درخواست از `decide()` رد می‌شود.
- `Decision` یک dataclass فریزشده با `allow`، `reason=""` و `remote=False` است. `remote=True` یعنی درخواست واقعاً به بیرون می‌رود و در نتیجه قابل‌کش‌شدن است؛ درخواست‌های محلی با `remote=False` برمی‌گردند.
- دو مجموعه‌ی ثابت: `LOCAL_ONLY_TYPES = {"image", "media"}` و `REMOTE_TYPES = {"stylesheet", "script", "font", "fetch", "xhr", "other", "manifest", "texttrack"}`. `document` و `iframe` عمداً در هیچ‌کدام نیستند.
- `host_is_public(host)` با `lru_cache(maxsize=512)`: `socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)`؛ `gaierror` یعنی `False` (نام resolve‌نشده رد می‌شود). همه‌ی IPهای برگشتی چک می‌شوند و اگر یکی private/loopback/link-local/reserved/multicast/unspecified بود → `False`. یعنی نام میزبان مجاز هم با IP واقعی دوباره سنجیده می‌شود.
- `host_allowed(host, allowed)`: تطابق دقیق یا زیردامنه (`host == h` یا `endswith("." + h)`)، بدون حساسیت به حروف. همین تابع در lint هم استفاده می‌شود تا دو سیاست از هم جدا نشوند.
- ترتیب چک‌های `decide(url, resource_type, *, root, mode, allowed_hosts, public_check=host_is_public)` خودش سیاست است: `data:`/`blob:`/`about:blank` مجاز؛ `file:` فقط با `unquote`+`resolve` و `is_relative_to(root)` («file outside the job workspace» برای `../secret.txt`)؛ اسکیم غیر http(s) یا بدون hostname → «scheme … not allowed»؛ `offline` → «offline mode: only local files»؛ `image`/`media` → «images/media must be local assets (Firecrawl -> assets/)»؛ نوع خارج از `REMOTE_TYPES` → «remote … requests are not allowed»؛ میزبان غیرمجاز (غیر `open`) → «host … is not in the allow-list»؛ `public_check` → «… resolves to a private/unresolvable address»؛ وگرنه allow با `remote=True`.
- چک نوع درخواست **قبل** از چک میزبان است؛ به همین دلیل ناوبری/iframe ریموت حتی در حالت `open` هم به بهانه‌ی «remote document requests are not allowed» رد می‌شود.
- `RequestCache(directory, max_bytes=8_000_000)`: کلید = sha256 آدرس، دو فایل `<hash>.json` (url/status/content_type) و `<hash>.bin` (بدنه). `get` با هر دو موجود، dict متادیتا + `body` می‌دهد وگرنه `None`. `put` در سه حالت `False` می‌دهد و نمی‌نویسد: status غیر ۲۰۰، بدنه‌ی بزرگ‌تر از `max_bytes`، و content-type با شروع `text/html` (سند هرگز کش نمی‌شود). ساخت پوشه فقط هنگام نوشتن.

**`apps/workflows/slide_lint.py`** — چک استاتیک روی هر نوشتن، بدون مرورگر و ارزان، آینه‌ی `render_policy` تا مشکل قبل از رندر پیدا شود.
- ورودی `lint_slide(html, known_assets, *, allowed_hosts=(), network="allowlist")` و خروجی فهرست رشته‌ای ایرادها. `known_assets` مسیرهای نسبی workspace مثل `assets/img_ab12cd34.jpg` است.
- `_Collector(HTMLParser)` با `convert_charrefs=True` تگ‌ها و attributeها (مقدار خالی برای None) و متن `<style>`ها را جمع می‌کند.
- `iframe`/`object`/`embed` همیشه ایراد می‌دهند. `script` با `src` ریموت و `link` با `href` ریموت از `_check_remote` رد می‌شوند.
- تصویر: تگ‌های `IMG_TAGS` (`img`, `source`, `video`, `audio`, `image`, `input`) و attributeهای `src`/`srcset`/`poster`؛ `srcset` با کاما شکانده می‌شود و از هر بخش فقط اولین توکن (`ref.split()[0]`) گرفته می‌شود؛ مقدار خالی و `data:` رد می‌شوند. ریموت بودن تصویر پیام «images must be local assets/img_xxxx.jpg (find them with the image finder, never hot-link)» می‌دهد.
- ارجاع محلی: `./` حذف و `../`های ابتدایی بریده می‌شوند؛ اگر `assets/` در مسیر بود به `assets/<باقی>` نرمال و عضویت در `known_assets` چک می‌شود («unknown asset … Known: …» که فقط ۸ مورد اول را نشان می‌دهد)، وگرنه «image reference … is not under assets/».
- `_check_remote(url, kind, hosts, network, issues)`: در `offline` → «network is off, use local files only»؛ آدرس `//host/...` با https کامل می‌شود؛ اسکیم غیر https → «use https»؛ در حالت غیر `open` میزبان غیرمجاز → «host … is not allowed. Allowed: …»؛ و برای `cdn.jsdelivr.net`/`unpkg.com` اگر نسخه pin نشده باشد «pin an exact version (e.g. pkg@1.2.3), never latest/unversioned». الگوی `PINNED` نسخه‌های `/npm/pkg@1.2.3/…` و `/gh/user/repo@v1/…` را می‌پذیرد و `@latest` را نه.
- CSS: محتوای `<style>`ها به‌علاوه‌ی attributeهای `style`؛ `@import` ریموت چک می‌شود؛ `url()` ریموت فقط اگر پسوندش در `FONT_OR_CSS_EXT` (`.woff`, `.woff2`, `.ttf`, `.otf`, `.css`) باشد مجاز است وگرنه «only fonts/CSS may be remote; images must be local»؛ `url()` محلیِ شامل `assets/` هم به همان `local_asset` می‌رود.
- نکته‌ی غیربدیهی: آدرس `//host/x.png` هم «remote» حساب می‌شود، پس تصویر protocol-relative هم رد می‌شود. و چک RTL فقط وقتی `lang="fa"` وجود دارد و در ۴۰۰ کاراکتر اول `dir=` نیست پیام 'Persian slide must set dir="rtl" on <html>' می‌دهد — اسلاید انگلیسی بی‌دلیل جریمه نمی‌شود.

**`apps/workflows/slide_kit/base.css`** — استایل پایه‌ی هر اسلاید؛ در هر اجرا کپی می‌شود و Builder فقط لینکش می‌کند، ویرایشش نمی‌کند.
- متغیرهای `:root`: ابعاد `--w: 1080px` و `--h: 1350px`؛ رنگ‌ها `--bg #0f172a`, `--fg #f8fafc`, `--muted #94a3b8`, `--accent #38bdf8`, `--accent-2 #a78bfa`؛ `--font-heading` و `--font-body` هر دو Vazirmatn؛ اندازه‌ها `--fs-h1 84px`, `--fs-h2 56px`, `--fs-body 40px`؛ `--safe 72px`, `--gap 32px`, `--radius 28px`.
- دو `@font-face` (وزن ۴۰۰ و ۷۰۰) با مسیر نسبی `fonts/Vazirmatn-Regular.woff2` و `fonts/Vazirmatn-Bold.woff2` — پس پوشه‌ی `fonts/` باید کنار `base.css` کپی شود، وگرنه فونت محلی لود نمی‌شود.
- reset، سپس `html, body` با ابعاد ثابت و `overflow: hidden` (بدون اسکرول، بدون سرریز)؛ `.slide` فلکس ستونی با padding `--safe` و gap؛ h1/h2/p از متغیرها؛ `.muted`, `.accent`؛ `img.hero` ارتفاع ۴۶٪ با `object-fit: cover`؛ `.bg-img` با `inset: 0` و z-index 0، `.scrim` گرادیان z-index 1، `.content` z-index 2 — ترتیب لایه‌ها در همین فایل قفل است.
- کلاس‌های چیدمان (نقش صحنه به این‌ها نگاشت می‌شود): `layout-hero-top`, `layout-text-center`, `layout-split`, `layout-full-bleed`, `layout-quote` (پاراگراف ۱.۴ برابر `--fs-body`), `layout-cta` به‌همراه `.button` با پس‌زمینه‌ی accent و radius 999px.
- `slide-kit/design.css` که از DesignSpec تاییدشده ساخته می‌شود، فقط همین متغیرها را override می‌کند؛ هیچ قاعده‌ی چیدمانی را بازنویسی نمی‌کند.

**`apps/workflows/render.py`** — HTML به PNG با Playwright/Chromium؛ سیاست شبکه از `render_policy` می‌آید.
- یک Chromium سراسری با `_lock = threading.Lock()` و `_pw`/`_browser` سطح ماژول؛ رندرها سریالی‌اند (یک کاربر، ساده و کافی).
- امضای `render_html(workspace_root, html_rel, out_rel, *, width, height, scale=1.0, mode=None, allowed_hosts=None, cache=None) -> RenderReport`. پیش‌فرض‌ها از settings می‌آیند: `RENDER_NETWORK`، `RENDER_ALLOWED_HOSTS` و `RequestCache(settings.RENDER_CACHE_DIR)`.
- `guard(route)` روی `**/*` نصب می‌شود: `decide`؛ رد → `route.abort()` و ثبت `"<url[:150]> (<reason>)"` در `blocked_requests`؛ درخواست محلی → `continue_`؛ درخواست ریموت → اول کش (fulfill با همان status/body و هدر content-type به‌همراه `access-control-allow-origin: *`)، بعد `route.fetch(timeout=15_000)`.
- پاسخ نهاییِ fetch **دوباره** با `decide(resp.url, …)` سنجیده می‌شود تا ریدایرکت از سیاست فرار نکند (ثبت با پیشوند «redirect:»)؛ هر استثنا در fetch هم به «fetch failed: …» (۸۰ کاراکتر) و abort تبدیل می‌شود، نه کرش.
- `CHECK_JS` در مرورگر چهار دسته ایراد می‌سازد: «outside canvas» (المان‌های دارای ابعاد که با تلورانس ۱ پیکسل از بوم بیرون‌اند؛ ددپلیکیت و حداکثر ۶ مورد با شکل `tag.class`)، «text/content clipped in» (شرط `scrollHeight > clientHeight + 2` با overflow نامرئی و ارتفاع مثبت)، «broken images» (`!complete` یا `naturalWidth === 0`) و «fonts failed to load» (فونت‌های `document.fonts` با `status === "error"`).
- ترتیب گام‌ها: `goto` با `wait_until="load"`، بعد `wait_for_load_state("networkidle", timeout=8_000)` داخل try/except (CDN کند نباید رندر را بکشد)، بعد `document.fonts.ready`، بعد `CHECK_JS`، بعد اسکرین‌شات PNG با clip دقیق بوم، و `ctx.close()` در `finally`.
- context با `viewport={width, height}`, `device_scale_factor=scale`, `java_script_enabled=True` ساخته می‌شود. `RenderReport` شامل `path`, `width`, `height`, `size_bytes`, `sha256`, `issues`, `blocked_requests` است و ابعادش `int(width*scale)`/`int(height*scale)` — یعنی اندازه‌ی واقعی PNG نه CSS px.
- این فایل در تست‌های sandbox پوشش ندارد (Chromium لازم دارد)؛ فقط سیاست و کش یونیت‌تست شده‌اند و glue باید با smoke test روی ماشین خودت سنجیده شود.

**`apps/workflows/tools_slides.py`** — ابزارهای اسلاید: نوشتن همراه با lint، رندر، contact sheet، manifest.
- `KIT_DIR` پوشه‌ی `slide_kit` کنار همین ماژول است. `init_workspace(root, canvas)` با `copytree(..., dirs_exist_ok=True)` کیت را به `slide-kit/` کپی و `canvas.json` را می‌نویسد؛ یک‌بار در شروع هر اجرا.
- `design_css(design, canvas)` نگاشت DesignSpec به متغیرهای CSS است: `palette.bg/fg/muted/accent/accent_2`، `font_heading`/`font_body` با `, Vazirmatn, sans-serif` چسبیده به انتها (fallback)، `font_h1`/`font_h2`/`font_body_size` با `px`، `safe`/`gap`/`radius` با `px`، و `--w`/`--h` از canvas. مقدارهای خالی حذف می‌شوند؛ خروجی `:root {…}` با کامنت «generated from the approved DesignSpec: do not edit».
- `write_design(root, design, canvas)` هر دو فایل `slide-kit/design.css` و `slide-kit/design.json` را می‌نویسد (`ensure_ascii=False`, `indent=1`). زمان فراخوانی مهم است: درست بعد از تایید انسانی، تا ویرایش طرح در پنل هم اثر کند.
- `slide_status(*, png, html, stopped, last_render)` جفت `(status, problems)` می‌دهد. نبودن PNG → `("failed", ["no render was produced"])`. وگرنه مشکلات = `last_render.issues` + «blocked: …» برای هر درخواست مسدود + اگر mtime نانوثانیه‌ای HTML از PNG جدیدتر باشد «the HTML was edited after the last render» + اگر `stopped != "final"` «the builder stopped early (…)»؛ هر مشکلی بودن یعنی `needs_attention`.
- `with_lint(spec)` ابزار `fs_write`/`fs_edit` را می‌پیچد: اگر مسیر با `slides/` شروع و به `.html` ختم شود، بعد از خروجی موفق، `LINT (fix before rendering):` و بولت‌های `lint_slide` به متن اضافه می‌شود. این هشدار نوشتن را بلاک نمی‌کند؛ بلاک واقعی در `render_slide` است.
- `_lint_path(ctx, rel)` فایل را می‌خواند و `known_assets` را از `Asset.objects.filter(run_id=…).values_list("path", flat=True)` می‌سازد؛ یعنی رجیستری دیتابیس منبع حقیقت تصاویر است نه فایل‌سیستم.
- `render_slide` با آرگومان‌های `path` (`slides/<deck>/<slide>.html`) و `show` (پیش‌فرض `False`). اول lint؛ ایراد → `ERROR: not rendered, lint failed:` و بدون رندر. مسیر خروجی `slides/<deck>/<x>.html` → `renders/<deck>/<x>.png`. رندرر از `ctx.extra["renderer"]` می‌آید (تزریقی، برای فیک در تست) و گزارش در `ctx.extra["renders"][path]` می‌نشیند — آخرین رندر هر اسلاید، مبنای وضعیتش. رویداد `render` با path/issues/blocked/bytes منتشر می‌شود. متن: «rendered … (WxH, N B)» + «CHECK FAILED:» + حداکثر ۳ درخواست مسدود، یا «all automatic checks passed». PNG فقط با `show=true` ضمیمه می‌شود.
- `contact_sheet(deck)` فایل‌های `renders/<deck>/*.png` را مرتب می‌کند، نام‌های شروع‌شده با `_` را دور می‌ریزد (تا خود `_sheet.jpg` دوباره وارد نشود)، هر کدام را به حداکثر ۳۶۰×۴۸۰ کوچک می‌کند، حداکثر ۴ ستون با فاصله‌ی ۱۲px روی پس‌زمینه‌ی `#222` می‌چیند و `renders/<deck>/_sheet.jpg` را با کیفیت ۸۲ می‌نویسد.
- `build_manifest(run_id, root)` روی `renders/**/*.png` می‌گردد و برای هر فایل `{file, bytes, sha256}` می‌سازد؛ assetها از `Asset.brief()` به‌علاوه‌ی `source_url`؛ سپس `manifest.json` با کلیدهای `run_id`, `renders`, `assets`.
- `SLIDE_TOOLS` = `FS_TOOLS` با `with_lint` روی `fs_write`/`fs_edit`، به‌علاوه‌ی دو ToolSpec جدید `render_slide` و `contact_sheet`.

### گراف کامل
**`apps/workflows/graphs/slides.py`** — `RENDERER = render.render_html` در سطح ماژول تعریف می‌شود تا تست‌ها فقط همین یک نام را عوض کنند.
- `State` یک `TypedDict` با `total=False`: `topic`, `canvas`, `brief`, `scenario`, `feedback`, `needs` (لیست `{key, query, purpose}` = ورودی زیرگراف تصویر), `assets` با reducer `image_finder.merge_asset_maps` (نقشه‌ی scene_id → لیست asset_id), `find_reports` و `reports` با `operator.add` (چون نودها موازی‌اند), و `result`.
- `node(fn)` دکوراتور `close_old_connections()` را قبل و در `finally` صدا می‌زند، چون نودهای موازی در تردهای کارگر اجرا می‌شوند.
- `init`: canvas پیش‌فرض ۱۰۸۰×۱۳۵۰ و `init_workspace`.
- `research`: `run_agent` با پروفایل `search_agent`، پرامپت `RESEARCH`، ابزار `WEB_TOOLS` به‌علاوه‌ی **فقط دو ابزار اول** `FS_TOOLS` (`FS_TOOLS[:2]`) و `max_steps=12`؛ بعد `generate_model` با `ResearchBrief` نوت‌ها را به brief تبدیل می‌کند.
- `scenario`: پروفایل `orchestrator` و `ScenarioPackage`؛ اگر `feedback` باشد، «REVISION REQUEST FROM THE USER: …» به پیام کاربر اضافه می‌شود و بازگشت، `feedback` را خالی می‌کند.
- `approval`: `interrupt({"kind": "approve_scenario", "scenario": …})`. رد → `Command(goto="scenario", update={"feedback": …})` با پیش‌فرض «Please rewrite.». اگر پنل سناریو را ویرایش کرده باشد، **قبل از اعتماد دوباره `ScenarioPackage.model_validate` می‌شود**؛ خطای اعتبارسنجی → برگشت به `scenario` با «Your edit was invalid: …» (۳۰۰ کاراکتر)؛ فقط مسیر معتبر به `prep_assets` می‌رود.
- `prep_assets`: بدون ایجنت و بدون هزینه؛ `write_design` را صدا می‌زند (طرح تاییدشده → یک قرارداد بصری مشترک برای همه‌ی Builderها) و `asset_needs` را به لیست `needs` نگاشت می‌کند (`scene_id` → `key`).
- `dispatch`: نودی که فقط `{}` برمی‌گرداند و نقش نقطه‌ی fan-out را دارد.
- `fan_out`: برای هر صحنه یک `Send("build_slide", …)` با scene به‌علاوه‌ی `asset_ids` (از `assets.get(s.id, [])`) و `layout` = `layout-<نقش>` از `pkg.design.layout_for(s.role)`، و همچنین `design`, `canvas` و `deck="main"`.
- `build_slide`: ctx با اسکوپ `builder` و `renderer=RENDERER`؛ brief دارایی‌ها از `Asset.objects.filter(run_id=…, asset_id__in=scene["asset_ids"])`؛ تسک شامل ابعاد بوم، مسیر هدف `slides/<deck>/<scene>.html`، و SCENE/ASSETS/DESIGN به‌صورت JSON با جمله‌ی «use ONLY these tokens/classes». `run_agent` با پروفایل `builder`، `prompts.builder_prompt()`، `SLIDE_TOOLS + LOOK_TOOL` و `max_steps=14`. خروجی یک آیتم `reports` با `scene/status/problems/ok/steps/stopped/tokens` است.
- `assemble`: `build_manifest`، گزارش‌های مرتب‌شده بر اساس `scene`، و `result` با `slides` (فایل‌های manifest)، `reports`، `failed`، `attention`، `images` و `scenario` (اورکستراتور بعد از ساخت به آن نیاز دارد).
- `build(checkpointer)` با `@register("slides")`: نودهای `init`, `research`, `scenario`, `approval` (با `destinations=("scenario", "prep_assets")` چون Command برمی‌گرداند), `prep_assets`, `image_finder` (= `image_finder.build_graph()` به‌عنوان زیرگراف قابل استفاده‌ی مجدد), `dispatch`, `build_slide`, `assemble`. یال‌ها: START→init→research→scenario→approval و prep_assets→image_finder→dispatch؛ fan-out با `add_conditional_edges("dispatch", fan_out, ["build_slide"])`؛ build_slide→assemble→END. چون همه‌ی Builderها به همان `assemble` می‌رسند، جمع‌شدن `reports` به reducer `operator.add` وابسته است.

**`apps/workflows/graphs/__init__.py`** — فقط importها: `image_finder`, `skill_author`, `transcript` و `demo`, `slides`. همین import تزئین‌گر `@register` را اجرا می‌کند، پس بدون آن گراف در runner پیدا نمی‌شود.

## تست‌ها
**`tests/test_render_policy.py`** — بدون دیتابیس؛ ریشه‌ی ثابت `/jobs/run1`، میزبان‌های `cdn.jsdelivr.net` و `fonts.gstatic.com`، و `public_check` با دو لامبدای `PUBLIC`/`PRIVATE` تا resolve واقعی لازم نباشد.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_local_files_and_data_urls` | `data:` و فایل داخل workspace مجازند؛ `/etc/passwd` و `run1/../secret.txt` رد می‌شوند (نرمال‌سازی مسیر واقعی است). |
| `test_cdn_allowlist_for_scripts_styles_fonts` | `script`/`stylesheet`/`font`/`fetch` از jsDelivr پین‌شده مجاز و `remote=True`؛ زیردامنه‌ی مجاز قبول؛ `evil.example` و ترفند `notcdn.jsdelivr.net.evil.example` رد؛ در `open` هر میزبان مجاز. |
| `test_images_never_remote_not_even_from_allowed_hosts` | تصویر از CDN مجاز رد می‌شود و دلیلش «local» است؛ `media` هم همین‌طور؛ حتی `open` تصویر ریموت را باز نمی‌کند. |
| `test_private_addresses_navigations_and_modes` | `127.0.0.1` در `open` رد؛ نام مجاز با IP خصوصی رد؛ `https://cdn.jsdelivr.net/` به‌عنوان `document` رد؛ `ftp:` و `offline` رد؛ `host_allowed` به حروف حساس نیست. |
| `test_request_cache_roundtrip_and_limits` | با `max_bytes=100`: miss برمی‌گرداند `None`؛ ذخیره/بازخوانی بدنه و content-type درست؛ ۴۰۴ کش نمی‌شود؛ بدنه‌ی بزرگ‌تر از سقف کش نمی‌شود؛ `text/html` هرگز کش نمی‌شود. |

**`tests/test_slide_lint.py`** — چهار میزبان پیش‌فرض، `KNOWN = {"assets/img_ab12cd34.jpg"}` و یک HTML پایه‌ی `lang="fa" dir="rtl"`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_ok_local_everything` | `slide-kit/base.css` نسبی + تصویر از `assets/` → فهرست ایراد خالی. |
| `test_cdn_libraries_and_fonts_are_allowed_when_pinned` | Google Fonts css2، `chart.js@4.4.7`، `gsap@3.12.5`، اسکریپت inline و `@font-face` از gstatic همه مجازند. |
| `test_unpinned_and_unknown_hosts_are_flagged` | نسخه‌ی نبوده/`@latest` → «pin an exact version»؛ میزبان ناشناس → «not allowed»؛ `http://` → «use https»؛ `@import` ریموت ناشناس رد؛ در `open` همان میزبان قبول؛ در `offline` → «network is off». |
| `test_images_must_be_local_even_from_an_allowed_cdn` | تصویر jsDelivr، `background:url()` در style، و `url(//fonts.gstatic.com/x.png)` هر سه «local» می‌گیرند؛ asset ناشناس → «unknown asset»؛ `logo.png` → «not under assets/»؛ تصویر `data:` مجاز. |
| `test_iframes_and_rtl` | `iframe` ایراد دارد؛ `lang="fa"` بدون `dir` هم ایراد دارد. |

**`tests/test_slide_tools.py`** — با `pytest.mark.django_db` و یک `fake_renderer` که PNG واقعی با `Image.new` (عرض/۴) می‌سازد و `RenderReport` با `issues=[]` برمی‌گرداند.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_slide_tools_lint_render_sheet_manifest` | `init_workspace` فایل `slide-kit/base.css` را می‌سازد؛ `fs_write` با `iframe` → «LINT» و «iframe»؛ `render_slide` → `ERROR: not rendered`؛ پس از اصلاح با `fs_edit` و ثبت یک `Asset`، رندر با `show=True` → «all automatic checks passed» و `s1.png`؛ `contact_sheet` → «2 slides» و `_sheet.jpg`؛ `build_manifest` دقیقاً `renders/d1/s1.png` و `renders/d1/s2.png`، `assets[0]["asset_id"] == "img_1"`، و `manifest.json` موجود. |
| `test_design_css_and_slide_status` | با `DesignSpec` (پالت مشخص، `font_heading="Cairo"`, `font_h1=72`) خروجی شامل `--bg: #112233;`، `--font-heading: Cairo, Vazirmatn, sans-serif;`، `--fs-h1: 72px;` و `--w/--h` از canvas؛ `write_design` هر دو `design.css` و `design.json` را می‌سازد. `slide_status`: بدون PNG → `failed`؛ HTML قدیمی‌تر از PNG با گزارش پاک → `ok`؛ گزارش دارای `outside canvas` + درخواست مسدود → `needs_attention` با هر دو مشکل؛ `stopped="max_steps"` → «stopped early»؛ HTML جدیدتر → «edited after». |

### تست e2e کل گراف
فقط LLM، APIهای وب و Chromium جعلی‌اند؛ گراف، ابزارها، فایل‌ها، دیتابیس، تایید انسانی و موازی‌سازی واقعی‌اند. این تست یک باگ واقعی lint را هم پیش از این پیدا کرد. کل فایل با `pytest.mark.django_db(transaction=True)` علامت خورده، چون Builderها در ترد اجرا می‌شوند و commit واقعی لازم دارند.

**`tests/test_e2e_slides.py`**
- `FakeLLM` شمارنده‌ی per-agent با قفل دارد و `(profile, agent, n_images)` را لاگ می‌کند؛ تماس structured را از نام (`ResearchBrief`, `ScenarioPackage`, `QueryPlan`, `Pick`) در آخرین پیام می‌شناسد. `research` اول `web_search` و بعد نوت متن؛ `builder:<id>` اول HTML (با تصویر اگر `img_…` در تسک باشد)، بعد `render_slide`، بعد فقط نام فایل.
- `env` fixture: `LANGGRAPH_CHECKPOINTER="memory"`, `MEDIA_ROOT=tmp_path`, `runner._checkpointer=None`، و monkeypatch روی `router.generate`, `clients.tavily_search`, `clients.firecrawl_image_search`, `image_finder.register_image` (فایل واقعی + ردیف واقعی `Asset` با `img_cafe0001`) و `slides_graph.RENDERER`.
- `ISSUES_FOR` مجموعه‌ی scene idهایی است که رندرر فیک برایشان «outside canvas» گزارش می‌دهد و در هر تست خالی می‌شود.
- سناریوی تست سه صحنه دارد (`s1` نقش `hook`، `s2` نقش `body`، `s3` نقش `cta`) با یک `asset_need` برای `s1`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_full_flow_reject_edit_approve_build` | اجرا در `waiting_input` می‌ایستد، `interrupt` از نوع `approve_scenario` با ۳ صحنه ثبت می‌شود و **هیچ Assetی پیش از تایید ساخته نمی‌شود**. رد با بازخورد → دوباره `waiting_input` و شمارنده‌ی orchestrator روی ۲. تایید با سناریوی ویرایش‌شده → `done`؛ `output.slides` = سه PNG `renders/main/s1..s3.png`؛ `failed`/`attention` خالی و همه‌ی گزارش‌ها `ok`. زیرگراف تصویر یک گزارش `ok`/`verified` با `img_cafe0001` می‌دهد؛ کوئری اول فارسی و کوئری انگلیسی توسعه‌یافته هم در فهرست. `manifest.json`، `slide-kit/base.css`، `design.css` (با `--bg:`) و `design.json` ساخته می‌شوند؛ شیت کاندید `renders/finder/s1.jpg`؛ `s1.html` شامل `img_cafe0001` و `s2.html` بدون `img_`؛ `FileRevision` روی ۳؛ `manifest` همان asset را دارد؛ انواع رویداد شامل `tool_call`, `tool_result`, `file`, `render`, `asset`, `find`, `interrupt`, `node_end`. و **فقط یک تماس با تصویر** در کل اجرا: `("vision", "image_finder:s1", 1)`. |
| `test_slide_that_rendered_with_problems_is_flagged_for_attention` | با `ISSUES_FOR = {"s2"}` اجرا `done` است ولی `failed` خالی و `attention == ["s2"]`؛ گزارش `s2` وضعیت `needs_attention` و مشکل اول «outside canvas» دارد؛ بقیه `ok`؛ و هر سه Builder اجرا شده‌اند (هر کدام همان طرح مشترک را در تسک گرفته‌اند). |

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
