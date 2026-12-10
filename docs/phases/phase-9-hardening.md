# فاز ۹ — QA و سخت‌سازی

**هدف:** اجراها قابل‌کنترل (بودجه، لغو)، قابل‌پاک‌سازی و قابل‌اتکا باشند؛ هیچ کلیدی نشت نکند؛ و یک مسیر QA بصری به گراف اضافه شود.
**پیش‌نیاز:** فاز ۸.

## وظایف
### ۹.۱ سقف توکن هر اجرا (پیاده‌شده و تست‌شده)
`Run.token_budget` را از پنل می‌گذاری. `generate()` **قبل از هر تماس** مجموع توکن ورودی+خروجی+reasoning همان Run را می‌سنجد و `BudgetExceeded` می‌دهد. این خطا عمداً `LLMError` نیست تا هیچ fallbackی آن را مخفی نکند؛ runner آن را به‌صورت اجرای `failed` با پیام «token budget exhausted: X of Y» ثبت می‌کند. (چون بودجه قبل از تماس چک می‌شود، آخرین تماس ممکن است کمی از سقف بگذرد.)

### ۹.۲ لغو اجرا
runner بین chunkها وضعیت `cancelled` را چک می‌کند و می‌ایستد (لغو cooperative است؛ تماس مدلِ در حال انجام تمام می‌شود). دکمه‌ی «لغو» در صفحه‌ی اجرا هست.

### ۹.۳ پاکسازی فایل‌ها (پیاده‌شده و تست‌شده)
`uv run python manage.py cleanup_runs --days 30 [--dry-run]` فقط پوشه‌ی workspace اجراهای تمام‌شده‌ی قدیمی را پاک می‌کند؛ ردیف‌های Run و رویدادها می‌مانند.

### ۹.۴ ممیزی نشت کلید
تست `test_secret_never_lands_in_logs` ثابت می‌کند متن کلید در `LLMCall` و `RunEvent` نیست. هر قابلیت جدیدی که چیزی ذخیره می‌کند باید همین ممیزی را داشته باشد. قاعده‌ی دستی: پیام خطای SDKها را قبل از ذخیره بریده و بازبینی کن؛ بعضی SDKها URL یا header را در پیام می‌آورند.

### ۹.۵ QA بصری (اختیاری، پیشنهادی)
بعد از `assemble`، نود `qa`:
1. `contact_sheet('main')` را بساز؛
2. با پروفایل `vision` (یا `orchestrator` اگر vision دارد) بپرس: «کدام اسلایدها مشکل خوانایی/هم‌پوشانی/ناهماهنگی دارند؟ JSON `{"redo": ["s2"], "why": {...}}`»؛
3. فقط برای آن صحنه‌ها دوباره `Send('build_slide', …)` بزن؛ حداکثر ۱ دور.
تصویر sheet فقط برای همان یک تماس vision به مدل می‌رود و در state فقط فهرست `redo` می‌ماند.

### ۹.۶ پایش
- صفحه‌ی «مصرف» را روزانه ببین؛ کلیدهایی که زیاد `cooldown/disabled` می‌شوند یا مدل‌هایی که زیاد `fail` دارند را در پروفایل پایین بیاور.
- برای هر ورک‌فلو، میانگین توکن/اجرا و نرخ `failed` را در `Run` + `LLMCall` بشمار.

### ۹.۷ پشتیبان
`pg_dump` دوره‌ای + نسخه‌ی امن `FIELD_ENCRYPTION_KEY`. بدون کلید، کلیدهای API ذخیره‌شده خوانا نیستند.

## فایل‌های پیاده‌سازی
**`apps/llm/router.py`** — تابع `enforce_budget(run_id)`:
- import مدل `Run` را **lazy** انجام می‌دهد (`apps.llm` نباید به `apps.workflows` وابستگی سخت داشته باشد).
- اگر `token_budget` خالی باشد، هیچ کاری نمی‌کند: بودجه‌ی تنظیم‌نشده = بی‌نهایت.
- `used` را با `Sum` روی `input_tokens + output_tokens + reasoning_tokens` همه‌ی `LLMCall`s همان run حساب می‌کند و در صورت `used >= budget` خطای `BudgetExceeded` با پیام «token budget exhausted: {used} of {budget}» می‌دهد. این فراخوانی جایی است که `generate()` **قبل از** تماس آداپتر صدا می‌زند.

**`apps/workflows/management/commands/cleanup_runs.py`** — دستور `cleanup_runs`:
- آرگومان‌ها: `--days` (پیش‌فرض ۳۰) و `--dry-run`.
- فقط runهایی را می‌گیرد که `created_at` قدیمی‌تر از cutoff دارند **و** وضعیتشان `done`/`failed`/`cancelled` است؛ runهای `running` هرگز دست نمی‌خورند.
- برای هر run، ریشه‌ی workspace را با `workspace_root(run.id)` می‌سازد، حجم فایل‌ها را جمع می‌زند، مسیر را چاپ می‌کند و در حالت واقعی با `shutil.rmtree` حذف می‌کند (در `--dry-run` فقط می‌گوید «would delete»).
- در پایان مجموع مگابایت را با برچسب «reclaimable» یا «freed» گزارش می‌کند. ردیف‌های دیتابیس و رویدادها دست‌نخورده می‌مانند — این دستور فقط فایل پاک می‌کند.

## تست‌ها
**`tests/test_hardening.py`** — همه با `pytest.mark.django_db`، `seed_models` در fixture، و آداپتر `gemini` با یک کلاس `Fake` که همیشه `Usage(60, 40)` برمی‌گرداند (جایگزین `router.ADAPTERS["gemini"]` با `monkeypatch`).

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_token_budget_stops_the_run_before_the_next_call` | با `token_budget=150`، دو تماس ۱۰۰ توکنی انجام می‌شود و تماس سوم قبل از رسیدن به provider با `BudgetExceeded` («200 of 150») می‌ایستد؛ `LLMCall.objects.count()` روی ۲ می‌ماند. |
| `test_no_budget_means_unlimited` | Run بدون بودجه سه تماس پشت‌سرهم را بدون خطا رد می‌کند. |
| `test_secret_never_lands_in_logs` | رشته‌ی کلید (`AIza…`) در هیچ ردیفی از `LLMCall` و `RunEvent` پیدا نمی‌شود (جست‌وجو روی dump کامل هر دو جدول). |
| `test_cleanup_deletes_only_old_finished_workspaces` | با `MEDIA_ROOT` موقت و سه run (قدیمی‌تمام‌شده، تازه‌تمام‌شده، در حال اجرا): `--dry-run` چیزی را حذف نمی‌کند؛ اجرای واقعی فقط workspace قدیمی را پاک می‌کند و `Run.objects.count()` روی ۳ می‌ماند. |

## معیار پذیرش
- [ ] `test_hardening.py` و کل مجموعه‌ی تست سبز روی Postgres.
- [ ] **روی ماشین خودت:** یک اجرای کامل با سقف توکن کوچک، وسط کار با پیام مشخص `failed` شود؛ سپس با سقف مناسب کامل شود.
- [ ] `cleanup_runs --dry-run` فقط فایل‌های اجرای قدیمیِ تمام‌شده را فهرست کند.
- [ ] بازبینی دستی: `grep -ri "AIza\|sk-" media/` و دامپ دیتابیس هیچ کلید خامی ندارند.

## چک‌لیست نهایی پروژه
- [ ] هیچ تماس مستقیم به SDK مدل‌ها خارج از آداپترها و `keytest`.
- [ ] هیچ `|safe` روی داده‌ی مدل در قالب‌ها.
- [ ] همه‌ی CDNها pin‌شده و بدون `@latest`.
- [ ] `make lint && make test && manage.py doctor` سبز.
