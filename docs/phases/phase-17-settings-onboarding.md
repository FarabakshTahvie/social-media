# فاز ۱۷ — کلیدها، مدل‌ها، مصرف و چک‌لیست راه‌اندازی

**هدف:** صفحه‌های تنظیمات از «جدول و فرم خام» به صفحه‌هایی تبدیل شوند که می‌گویند چه چیزی کم است و چه کاری بکنی؛ و صفحه‌ی اصلی بداند آماده‌ی ساخت اسلاید هست یا نه.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۴ (فاز ۱۶ برای ستون «اسکیل» در مصرف اختیاری است).
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- کاربر نمی‌داند «آماده‌ام یا نه»: اگر `seed_models` نخورده، کلید Tavily یا Firecrawl نیست، یا Chromium نصب نیست، ساخت اسلاید وسط راه و با خطایی در تایم‌لاین می‌شکند.
- صفحه‌ی `/panel/models/` ۹ فرم طولانی پشت‌سرهم است؛ نام پروفایل‌ها (`web_cleaner`, `image_query` ...) برای کاربر معنی ندارد.
- پیام تست کلید خام و انگلیسی است (`unknown RuntimeError: ...`).
- تست کلید سرویس‌ها (Tavily و Firecrawl) پیاده نشده: دکمه «تست فقط برای کلید مدل‌ها» می‌گوید، و مسیر API هم 501 بود.
- پروایدر `openai_compat` با `base_url` خالی هیچ هشداری نمی‌دهد.
- صفحه‌ی مصرف فقط تجمیع بر اساس مدل، کلید و پروفایل دارد؛ نه بر اساس ایجنت، و نه نرخ کش.

## ۱. چک‌لیست راه‌اندازی

`apps/panel/setup.py` — `REQUIRED`، dataclass `Check` و `setup_status()`.

- `REQUIRED` شش پروفایل حیاتی ساخت اسلاید با برچسب فارسی: `search_agent`، `orchestrator`، `builder`، `web_cleaner`، `image_query`، `vision`.
- `Check`: `key`، `label`، `ok`، `hint`، `link`، `blocks_run` (پیش‌فرض `True`). `_chromium_ok` با `lru_cache(maxsize=1)` و `int(time.time() // 60)` حداکثر یک بار در دقیقه با `sync_playwright` وجود `Path(p.chromium.executable_path)` را می‌سنجد (هر استثنا ← `False`)؛ `chromium_installed()` همین را صدا می‌زند.
- `usable_keys(profile)`: برای هر گام فعال، `slug` مدل ← `len(router.usable_keys(step, profile))`.
- `setup_status()`: بی هیچ `Profile` فقط یک `Check` («مدل‌ها و پروفایل‌ها ساخته نشده‌اند» + `uv run python manage.py seed_models`). وگرنه برای هر `REQUIRED`: `ok` = پروفایل فعال **و** دست‌کم یک کلید قابل‌استفاده، `link` = `/panel/keys/` (یا `/panel/models/` اگر پروفایل نیست). سپس `tavily` و `firecrawl` با `blocks_run=False` (فقط هشدار: بی‌Tavily پژوهش وب و بی‌Firecrawl تصویر نداریم و ورودی «متن یا صوت» بدون پژوهش وب می‌شود)، Chromium (مانع، `uv run playwright install chromium`) و هر `openai_compat` با کلید و `base_url` خالی (مانع، `/admin/llm/provider/`).
- در `router.py` نام عمومی `usable_keys(step, profile)` که فقط `_candidate_keys` را صدا می‌زند؛ نام خصوصی دست‌نخورده.

**نمایش:** بالای فرم `/panel/` (فاز ۱۴) کارت «آماده‌ی ساخت؟» با رنگ قرمز/زرد بسته به `blocks_run`؛ وقتی همه سبز است فقط خط «همه‌چیز آماده است». دکمه‌ی «شروع ساخت» فقط با ناقص‌بودن یک مورد `blocks_run=True` غیرفعال می‌شود و دلیلش کنارش می‌آید؛ `doctor` (فاز ۱۸) همین را چاپ می‌کند.

## ۲. صفحه‌ی کلیدها

- کارت هر provider (نام، نوع، `base_url` قابل‌ویرایش درجا — خالی برای `openai_compat` هشدار) با جدول کلیدها و افزودن کلید درجا + «همین حالا تست کن»؛ ستون‌ها: برچسب، `AIza…23` (`mono`)، `chip` وضعیت (آماده/در انتظار/غیرفعال) با پایان cooldown، آخرین استفاده (نسبی)، آخرین خطا (کوتاه، tooltip).
- **پیام تست فارسی:** `KEY_ERRORS` هر `kind` را به یک خط تبدیل می‌کند — `auth` «کلید نامعتبر یا بدون دسترسی»، `rate_limit` «محدودیت سرعت؛ چند ثانیه بعد دوباره تلاش کن»، `quota` «سهمیه یا اعتبار تمام شده»، `network` «اتصال به سرویس برقرار نشد (شبکه یا آدرس را بررسی کن)»، `timeout` «پاسخ نیامد (timeout)»، `bad_request` «درخواست رد شد؛ model_id یا base_url را بررسی کن»، `content_filter` «فیلتر محتوا پاسخ را مسدود کرد»، `overloaded` «سرویس شلوغ است؛ بعداً دوباره». هر نتیجه: خط فارسی + `<details>` با پیام خام پس از `scrub` فاز ۱۲.

### تست کلید سرویس‌ها

`apps/services/keytest.py` — `test_service_key(key)` یک تماس واقعی و ارزان (۱ اعتبار): `tavily` با `TavilyClient(...).search("ping", max_results=1)`، بقیه با `Firecrawl(...).search("ping", limit=1)`.

- `ServiceError` ← `{"ok": False, "kind": e.kind, "error": e.message[:300]}`؛ استثنای دیگر با `_tavily_error`/`_firecrawl_error` نگاشت می‌شود و رشته‌ی کلید با `***` جایگزین و به ۳۰۰ کاراکتر بریده می‌شود؛ موفق ← `{"ok": True, "model": key.service, "tokens": 1}`.
- در `key_action` برای `kind == "service"` همین تابع صدا زده می‌شود (دکمه `hx-confirm="این تست یک اعتبار مصرف می‌کند"`). در `api.py` متد `test` روی `ServiceKeyViewSet` واقعی می‌شود و `{ok, kind, error}` می‌دهد.

## ۳. صفحه‌ی مدل‌ها و پروفایل‌ها

`apps/panel/labels.py` دو نگاشت دارد: `PROFILE_LABELS` (هر slug ← زوج «نام فارسی، توضیح یک‌خطی») و `PROFILE_ORDER`.

| slug | نام | توضیح |
| --- | --- | --- |
| `chat` | گفتگوی آزمایشگاه | برای آزمودن مدل و کلید |
| `transcript` | تبدیل صوت به متن | فقط مدل‌هایی که صوت را می‌فهمند (Gemini) |
| `web_cleaner` | فیلتر صفحه‌های وب | ارزان و سریع؛ خلاصه‌ی مرتبط از صفحه |
| `search_agent` | پژوهشگر | جستجو، خواندن صفحه‌ها و ساخت خلاصه‌ی پژوهش |
| `orchestrator` | Orchestrator | نوشتن سناریو و گفتگوی پس از ساخت؛ مدل قوی‌تر |
| `builder` | سازنده و ویرایشگر اسلاید | کد HTML و رفع خطای رندر؛ بیشترین مصرف توکن |
| `skill_author` | سازنده‌ی اسکیل | تبدیل اسلاید خوب به قالب |
| `image_query` | گسترش جستجوی تصویر | یک تماس کوچک برای هر تصویر |
| `vision` | انتخاب و بررسی تصویر | باید vision داشته باشد |

`PROFILE_ORDER`: `orchestrator`، `builder`، `search_agent`، `vision`، `image_query`، `web_cleaner`، `transcript`، `skill_author`، `chat`.

چیدمان: آکاردئون (`collapse`) برای هر پروفایل به ترتیب بالا؛ سرتیتر با نام فارسی، `slug` (mono)، زنجیره‌ی مدل‌ها (`Gemini 3.5 Flash-Lite ← DeepSeek V4.1 Flash`) و `chip` آمادگی (چند گام کلید دارند). داخل: کارت هر گام، با `on_error`/`timeout`/`max_retries_same` پشت «تنظیمات پیشرفته» و راهنمای «خالی = پیش‌فرض مدل» کنار `effort`. بالای صفحه فیلتر «فقط ناآماده‌ها»؛ پایین، جدول جمع‌شده‌ی «همه‌ی مدل‌ها».

## ۴. صفحه‌ی مصرف

`summarize` دو کلید می‌گیرد: `by_agent` = `rows("agent")` و `cache_rate = round(total["cached"] / total["input"], 3)` (یا ۰ اگر `input` صفر باشد).

نمایش: چهار کارت عدد (`num`) — فراخوانی، توکن ورودی/خروجی، **نرخ کش**، هزینه؛ سه جدول قبلی + «هر ایجنت»؛ فیلتر بازه (۱/۷/۳۰ روز). نام اجرا لینک پروژه است (`LLMCall.run_id` ← `Run.title`، و برای آزمایشگاه `ChatThread.title`)؛ ستون `agent` مقدار `builder:s2` را «سازنده · s2» نشان می‌دهد. روی صفحه‌ی هر پروژه (فاز ۱۴) همین کارت‌ها با `run_id` فیلتر می‌شوند.

## تست‌ها

**`tests/test_settings_pages.py`** — تست‌ها:

- `test_setup_status_flags_missing_seed_keys_and_base_url` — seed نبوده/کلید نیست/`base_url` خالی.
- `test_setup_ready_when_all_required_profiles_have_a_usable_key` — همه سبز.
- `test_service_keys_do_not_block_but_warn` — `blocks_run=False`.
- `test_run_button_is_disabled_only_for_blocking_checks` — فقط مانع‌ها دکمه را می‌بندند.
- `test_key_test_result_is_persian_and_scrubbed` — `KEY_ERRORS` و بدون رشته‌ی کلید.
- `test_service_key_test_maps_errors_and_never_leaks_the_secret` — نگاشت خطا + `***`.
- `test_models_page_orders_profiles_and_shows_chain` — `PROFILE_ORDER` و زنجیره.
- `test_usage_by_agent_and_cache_rate` — جدول ایجنت و نرخ کش.
- `test_api_service_key_test_route_exists` — دیگر ۴۰۴/۵۰۱ نیست.

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** دیتابیس تازه (بدون seed) ← صفحه‌ی اصلی دقیقاً می‌گوید چه کنی؛ بعد از `seed_models` و ثبت کلیدها همه سبز می‌شود و دکمه‌ی ساخت فعال.
- [ ] **روی ماشین خودت:** تست کلید Gemini، DeepSeek، Claude، Tavily و Firecrawl هر کدام پیام فارسی و درست می‌دهند؛ کلید غلط عمداً «کلید نامعتبر».
- [ ] **روی ماشین خودت:** `base_url` خالی برای Claude/DeepSeek هشدار می‌دهد.
- [ ] صفحه‌ی مدل‌ها با ترتیب فارسی و آکاردئون خوانا است؛ صفحه‌ی مصرف نرخ کش را نشان می‌دهد.

## دام‌ها
- `chromium_installed` با راه‌اندازی درایور Playwright کار می‌کند و ~۱ ثانیه طول می‌کشد؛ نتیجه یک دقیقه کش می‌شود. اگر صفحه‌ی اصلی را کند کرد، فقط هنگام `hx-trigger="load"` یک تکه‌ی جدا بساز.
- تست کلید Firecrawl اعتبار مصرف می‌کند؛ حتماً تاییدیه بخواه و خودکار صدا نزن.
- `usable_keys` ممکن است برای پروفایل‌هایی که `StepKey` صریح دارند کلیدهای cooldown را کنار بگذارد؛ این همان رفتار `generate` است و باید در چک‌لیست هم همان را ببینی.
