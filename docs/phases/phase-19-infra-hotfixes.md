# فاز ۱۹ — رفع باگ‌های اجرا، `base_url` برای همه‌ی سرویس‌ها و مدیریت CDN

**هدف:** اجرای واقعی دیگر وسط کار نمی‌میرد (رندر، دانلود تصویر)، همه‌ی سرویس‌های خارجی (Gemini، Tavily، Firecrawl) از طریق gateway جدا قابل‌تنظیم‌اند، و CDNهای مجاز رندر از پنل مدیریت می‌شوند.
**پیش‌نیاز:** فازهای ۰ تا ۱۸.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. جاهایی که «ابهام» نوشته شده را با تست یا بررسی کوچک خودت قطعی کن و در `STATUS.md` بنویس چه تصمیمی گرفتی.

## قواعد کار (برای Claude Code)

1. فقط فایل‌هایی را بخوان که در همین سند نام برده شده‌اند: `apps/workflows/render.py`، `render_policy.py`، `image_finder.py`، `assets.py`، `tools_slides.py`، `prompts.py`، `skill_author.py` (فقط تابع `verify_draft`)، `apps/services/{models,clients,keytest,keys}.py`، `apps/llm/adapters/gemini.py`، `apps/llm/seed.py`، `apps/llm/management/commands/seed_models.py`، `apps/panel/{views,urls,setup}.py`، قالب‌های `keys.html`، `_provider_card.html`، `_nav.html`، `config/settings.py`. چیز دیگری را برای «فهمیدن» نگرد.
2. دستورهای مجاز: `uv run python manage.py makemigrations workflows services` ، `migrate`، `make lint`، `make test`، `uv run python manage.py doctor`، و فقط یک بررسی امضا برای تایید نام پارامتر SDKها (بخش ۳). دستور دیگری اجرا نکن.
3. اگر تست قدیمی با منطق جدید تداخل داشت، **بازنویسی‌اش کن، حذفش نکن**.
4. تست جدید فقط همان‌هایی که در بخش «تست‌ها» آمده. تست اضافه ننویس.
5. پایان کار: `make lint && make test && uv run python manage.py doctor`، سپس `STATUS.md`، قانون ۱۰ در `CLAUDE.md` و ردیف فاز ۱۹ در `docs/README.md` را به‌روز کن و commit با پیام `phase-19: ...`.

## ریشه‌ی خطاهای دیده‌شده

| نشانه | علت واقعی | بخش |
| --- | --- | --- |
| `SynchronousOnlyOperation` بعد از `render_slide` | `sync_playwright().start()` روی ترد سازنده یک event loop برای همان ترد باز نگه می‌دارد؛ اولین `RunEvent.objects.create(...)` بعد از رندر (در `emit`) توسط جنگو رد می‌شود. علاوه بر آن چند Builder موازی یک `_browser` مشترک را از تردهای مختلف صدا می‌زنند (قفل جلوی `greenlet.error` را نمی‌گیرد) | ۱ |
| `ConnectError: [SSL: UNEXPECTED_EOF...]` کل اجرا را `failed` کرد | `fetch_image_bytes` فقط `AssetError` تولید می‌کند و استثنای `httpx` (قطع اتصال، SSL، timeout) از `register_image` و `find_one` بیرون می‌زند؛ در حالی‌که قرارداد `find_one` «هیچ‌وقت استثنا نمی‌دهد» است. فیلترشکن فقط محرک بود، باگ در کد ماست | ۲ |
| `download_failed` با ۳۲ کاندیدا و ۰ دانلود | `rank(..., limit=4)` فقط ۴ کاندیدای اول را نگه می‌دارد؛ هر ۴ تا لینک crawler اینستاگرام/فیس‌بوک (`text/html`) بودند | ۲ |
| `firecrawl:rate_limit` | چند `image_finder` موازی با هر کدام تا ۴ کوئری پشت‌سرهم؛ کلید تکی به cooldown ۶۰ ثانیه می‌رود و بقیه‌ی کوئری‌ها «no usable key» می‌گیرند | ۲ |

---

## ۱. Playwright روی یک ترد اختصاصی (`apps/workflows/render.py`)

اصل: **Chromium و Playwright فقط روی یک ترد اختصاصی زندگی می‌کنند و آن ترد هرگز ORM جنگو را صدا نمی‌زند.** تردهای Builder فقط کار را به صف می‌دهند و منتظر نتیجه می‌مانند. همه‌ی خواندن‌های دیتابیس (سیاست شبکه، کش) **قبل از** فرستادن کار و در ترد فراخواننده انجام می‌شود.

کل فایل را با این ساختار بازنویس (متن `CHECK_JS` و `RenderReport` بدون تغییر بماند).

`_lock`، `_pw`، `_browser`، `_get_browser` حذف می‌شوند. فقط `setup.py:_chromium_ok` (با `with sync_playwright()`) دست‌نخورده بماند.

**ابهام:** اگر `route.fetch` داخل handler روی تردِ worker مشکل پیدا کرد، همان‌جا بررسی و رفع کن؛ قاعده‌ی «ORM نه» ثابت می‌ماند.

## ۲. دانلود و جستجوی تصویر (`assets.py`، `image_finder.py`، `services/clients.py`)

### `assets.py:fetch_image_bytes`
کل بدنه‌ی `with httpx.Client(...)` را داخل `try` بگذار.

(`AssetError` از `check_public_url` همان‌طور بیرون می‌رود.)

### `image_finder.py`

- در `rank(...)` داخل حلقه، کاندیدای `blocked(c)` را رد کن (پارامتر `limit` سر جایش بماند تا تست‌های فعلی نشکنند).
- در `find_one`: `ranked = rank(cands, need.purpose, canvas, POOL)` و حلقه‌ی دانلود **تا رسیدن به `max_candidates` تصویر سالم** ادامه یابد (نه فقط K تلاش اول).

- در نود `_find_one` یک `try/except Exception` بگذار تا هر خطای پیش‌بینی‌نشده فقط گزارش شود.

  (`status="error"` را به `SLIDE`/`status_fa` لازم نیست اضافه کنی؛ `_event.html` مقدار ناشناخته را خام نشان می‌دهد.)

### `services/clients.py` — فاصله‌ی حداقلی بین تماس‌های Firecrawl

اول بدنه‌ی `call(secret)` هر سه تابع Firecrawl (`web_search`، `image_search`، `scrape`) صدا زده شود.
در `services/keys.py:with_service_key` پیش‌فرض cooldown برای `rate_limit` از `60` به `15` ثانیه کم شود (کلید تکی نباید یک دقیقه کل کوئری‌ها را ببندد).

**ابهام:** اگر در اجرای واقعی باز هم `rate_limit` دیدی، یک بار انتظار-و-تکرار (حداکثر ۲۰ ثانیه، فقط وقتی کلید دیگری نمانده) به `with_service_key` اضافه کن.

## ۳. `base_url` برای Gemini، Tavily و Firecrawl

### Gemini
- `seed.py`: برای provider با slug `gemini` مقدار `base_url="https://generativelanguage.googleapis.com"` بگذار (provider‌ها هیچ‌وقت بازنویسی نمی‌شوند؛ دیتابیس موجود خودش خالی می‌ماند و خالی یعنی پیش‌فرض SDK).
- `adapters/gemini.py`: متد `client` امضای `client(self, provider, api_key, timeout)` بگیرد و `chat` آن را با `provider` صدا بزند.

  (در `keytest` فاز ۲/۳ هم `router.ADAPTERS[...].chat` صدا می‌خورد و تغییری لازم نیست.)
- `_provider_card.html`: شرط `{% if g.provider.kind == "openai_compat" %}` دور فرم ویرایش `base_url` را بردار تا برای Gemini هم نمایش داده شود. `missing_base_url` و چک `setup.py` برای Gemini **بی‌تغییر** (خالی برای Gemini خطا نیست).

### Tavily و Firecrawl
**ابهام (اول تایید کن):** نام پارامتر آدرس در نسخه‌ی نصب‌شده را فقط با این دو دستور بسنج و همان را به کار ببر:
`uv run python -c "import inspect,tavily;print(inspect.signature(tavily.TavilyClient.__init__))"` و
`uv run python -c "import inspect,firecrawl;print(inspect.signature(firecrawl.Firecrawl.__init__))"`
(انتظار: `api_base_url` برای Tavily و `api_url` برای Firecrawl.)

مدل جدید در `apps/services/models.py` (+ `makemigrations services`).

`apps/services/seed.py` (جدید).

`apps/services/config.py` (جدید).

استفاده (در `clients.py` و `keytest.py`، هر جا کلاینت ساخته می‌شود).

`seed_models` (idempotent): بعد از providerها برای هر مورد `SERVICES` یک `ServiceConfig.objects.get_or_create(slug=..., defaults=...)` (هرگز بازنویسی نکند). admin: `ServiceConfig` را در `apps/services/admin.py` ثبت کن.

پنل: ویوی جدید در `views.py` و مسیر `keys/service/<slug:slug>/base-url/` (قبل از مسیر `keys/<str:kind>/create/` در `urls.py`، نام `panel-service-url`).

`_service_groups()` هر گروه را با `config` (از `ServiceConfig`) برگرداند و در `keys.html` کنار عنوان هر سرویس یک فرم کوچک `hx-post` با `hx-swap="none"` و ورودی `base_url` (کلاس `ltr`) بگذار؛ متن راهنما: «برای Firecrawl ترجیحاً آدرس ریشه‌ی ساب‌دامین بگذار (مثلاً `https://fc.gw.example`)، چون مسیر پیشوندی ممکن است توسط SDK حذف شود».

**نکته‌ی ثابت:** دانلود نهایی تصویرها (`assets.py`) و CDNهای فرانت پنل از مسیر این gateway‌ها نمی‌گذرند؛ فقط درخواست‌های SDK.

## ۴. CDN و حالت شبکه‌ی رندر از دیتابیس

مدل‌ها در `apps/workflows/models.py` (+ `makemigrations workflows`).

`apps/workflows/render_config.py` (جدید).

جایگزینی خواندن مستقیم `settings.RENDER_NETWORK` / `settings.RENDER_ALLOWED_HOSTS` با `get_policy()` در: `prompts.builder_prompt`، `tools_slides._lint_path`، `render.render_html` (بخش ۱) و `skill_author.verify_draft`. مقدارهای `.env` از این پس فقط پیش‌فرض اولین seed هستند. `seed_models` (idempotent): `RenderSettings.get_or_create(pk=1, defaults={"mode": settings.RENDER_NETWORK})` و برای هر میزبان `settings.RENDER_ALLOWED_HOSTS` یک `RenderCDN.get_or_create`.

صفحه‌ی پنل `/panel/network/` (نام `panel-network`، `page="network"`، آیتم منو «شبکه و CDN» با آیکون `globe` زیر «تنظیمات» در `_nav.html`). یک قالب کامل `network.html` + تکه‌ی `_network.html` (`id="network-card"`)؛ همه‌ی کنش‌ها یک endpoint.

مسیرها: `network/` و `network/<str:action>/`. محتوای صفحه: انتخاب حالت شبکه (با هشدار قرمز کوتاه برای `open`: «هر میزبان عمومی از رندر قابل‌دسترس می‌شود؛ تصویر همچنان فقط محلی است»)، جدول CDNها (دامنه `ltr mono`، یادداشت، سوییچ فعال، حذف با `hx-confirm`)، فرم افزودن، و دکمه‌ی «پاک‌کردن کش CDN». آدرس خصوصی/loopback همچنان در `render_policy.decide` همیشه بسته است؛ این صفحه آن را دور نمی‌زند.

## تست‌ها (فقط این چهار)

1. **`tests/test_render_worker.py`** — `BrowserWorker(launch=lambda: (None, FakeBrowser()))` (با `is_connected() -> True`): سه کار پشت‌سرهم همگی روی ترد با نام `render-worker` اجرا می‌شوند (نه ترد فراخواننده)؛ استثنای داخل کار به فراخواننده می‌رسد؛ و کار بعدی بعد از آن استثنا هنوز اجرا می‌شود.
2. **`tests/test_image_finder.py` (افزودن)** — کاندیداهای جعلی: ۳ تا از `lookaside.instagram.com`/`alamy.com` و ۶ تای سالم؛ `rank` هیچ‌کدام از مسدودها را برنمی‌گرداند؛ در `find_one` با `register_image` جعلی که برای یکی `AssetError` می‌دهد، تعداد دانلود **۴** است (نه کمتر)؛ و `fetch_image_bytes("http://127.0.0.1:1/x.png", allow_private=True)` به‌جای `httpx.ConnectError` یک `AssetError` می‌دهد.
3. **`tests/test_base_urls.py`** — یک سرور `http.server` محلی که مسیر درخواست‌ها را ثبت می‌کند (پاسخ ۵۰۰ ساده کافی است). `ServiceConfig(tavily).base_url`، `ServiceConfig(firecrawl)` و `Provider(gemini).base_url` را روی `http://127.0.0.1:<port>/gw/<name>` بگذار و `test_service_key` / `GeminiAdapter().chat` را صدا بزن؛ اولین مسیر ثبت‌شده باید با `/gw/<name>` شروع شود. اگر یکی از SDKها پیشوند را می‌اندازد، همان یک مورد را `xfail(reason=...)` کن و متن راهنمای بخش ۳ را درباره‌ی آن نگه دار (hack نزن).
4. **`tests/test_network_settings.py`** — `clean_host` ورودی‌های `https://CDN.Example.com/x` ← `cdn.example.com` را می‌پذیرد و `127.0.0.1`، `localhost`، `a b` و `*.x.com` را رد می‌کند؛ `get_policy()` بدون ردیف از settings می‌خواند و با ردیف از دیتابیس؛ پست `add`/`toggle`/`delete` و `mode` از ویوی `network_action` اثر می‌گذارد.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز.
- [ ] **روی ماشین خودت:** یک اجرای کامل با ≥۴ اسلاید؛ هیچ `SynchronousOnlyOperation` یا `greenlet.error` نیست، و قطع کردن عمدی فیلترشکن وسط `image_finder` فقط یک `problems` در گزارش می‌گذارد و اجرا ادامه می‌یابد.
- [ ] **روی ماشین خودت:** بعد از `migrate` و `seed_models`، صفحه‌ی کلیدها `base_url` سه سرویس را نشان می‌دهد و `/panel/network/` چهار CDN پیش‌فرض را.
- [ ] `CLAUDE.md` قانون ۱۰: «CDN و حالت شبکه فقط از `render_config.get_policy()`» و قانون ۱: «Chromium فقط روی ترد `render-worker` و بدون ORM».
