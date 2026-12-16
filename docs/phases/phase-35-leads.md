# فاز ۳۵ — مشتری‌یاب (Leads): جستجوی زمان‌بندی‌شده‌ی مشتری هدف

**هدف:** برای یک کمپین (مثلاً «شرکت تهویه‌ی مطبوع») سیستم خودش و به‌صورت دوره‌ای (هر ۱۲ ساعت تا هفتگی) وب را بگردد و leadهای تازه (مهندس، پیمانکار، شرکت) و پروژه‌های ساختمانی تازه را پیدا کند. برای هر lead پروفایلی بسازد که شکلش به نوعش بستگی دارد و هر مقدارش منبع دارد. تکراری‌ها را بدون توکن تشخیص بدهد و خروجی را در پنل و CSV بدهد.
**پیش‌نیاز:** فاز ۳۴.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده. هر چیز «روی ماشین خودت» آخر سند آمده است.

## ۰. قوانین اجرا (برای Claude Code؛ نقض هرکدام باگ است)

این بخش اول خوانده شود و بعد از هر مرحله دوباره چک شود.

1. **فقط چیزی بساز که در این سند نوشته شده.** هر ایده یا بهبود دیگر را فقط در «مشکلات باز / ایده‌ها»ی `STATUS.md` بنویس، نه در کد.
2. **هیچ فایل، مدل، فیلد، endpoint، صفحه، تنظیم، ابزار، دستور مدیریتی، کتابخانه یا migrationی اضافه نکن.** کتابخانه‌های مجاز همین‌هاست: `celery[redis]`، `redis`، `trafilatura`، `rapidfuzz`، `phonenumbers`. هر اپ حداکثر یک migration اولیه دارد (`leads/0001_initial`) و `workflows/0010_run_heartbeat_at` است.
3. **فقط تغییرهای فهرست‌شده در §۳ را در کد موجود بده.** refactor، rename، فرمت‌دهی و اصلاح کد بی‌ربط ممنوع است. تست قرمزِ از قبل (`test_fetch_image_bytes_wraps_httpx_errors`) را دست نزن.
4. **abstraction برای آینده نساز** (کلاس پایه، registry، plugin، flag پیکربندی). `fetch`، `search` و `resolve` تابع ساده‌اند و فقط یک پیاده‌سازی دارند. تنها نقطه‌ی تزریق برای تست `pipeline.DEPS` است.
5. **همه‌چیز sync.** `async def` و `asyncio` ممنوع است (قاعده‌ی ۷).
6. **ثابت‌ها فقط همان جدول §۲.** عدد جادویی تازه نساز و مقدارها را از جدول بخوان.
7. **catch کلی (`except Exception`) فقط در جاهایی که سند نوشته** (کارگر صفحه، heartbeat). جای دیگر خطا را قورت نده.
8. **لاگ، docstring و کامنت بلند ننویس.** فقط کامنتِ «چرا» برای نکته‌های غیربدیهی.
9. **هر رفتارِ سند تست دارد و تست بیرون از جدول §۹ ننویس.** هدف تست رفتار است، نه پوشش خط.
10. **اندازه:** ستون «حدود خط» در §۱ سقف راهنماست. فایلی که از ۱٫۵ برابرش گذشت یعنی چیزی اضافه ساخته‌ای؛ بایست و بازبینی کن.
11. **ترتیب مرحله‌ها (§۴ تا §۸) را رعایت کن.** هر مرحله‌ی جدا commit می‌شود (`phase-35: <مرحله>`) و تا `make lint && make test` سبز نشده مرحله‌ی بعد شروع نشود.
12. **ابهام داشتی بپرس.** حدس نزن و «بهتر» نکن (روش کار ۵).

## ۱. دامنه و فهرست فایل‌ها

**هست:** اپ `apps/leads`، گراف `leads`، worker تکی Celery با Redis، تخمین ارزان تکراری‌ها، fetcher دوپله (httpx سپس Firecrawl)، صفحه‌ی `/panel/leads/` و خروجی CSV.
**نیست (عمداً):** مهاجرت اسلایدها و چت به Celery، PDF (نوع غیر HTML رد می‌شود)، embedding و pgvector، ایجنت آزاد، UI برای ProfileType (از ادمین)، ارسال گزارش به تلگرام، ادغام دستی leadها در UI.

| فایل | کار | حدود خط |
| --- | --- | --- |
| `config/celery.py` | app سلری | 12 |
| `apps/leads/{__init__,apps}.py` | اپ (`label="leads"`) | 10 |
| `apps/leads/models.py` | ۱۱ مدل §۵ | 230 |
| `apps/leads/admin.py` | ثبت مدل‌ها (توکن/متن کامل ندارند) | 40 |
| `apps/leads/seed.py` | استان‌ها و ProfileTypeهای پیش‌فرض | 90 |
| `apps/leads/schemas.py` | مدل‌های pydantic خروجی LLM | 90 |
| `apps/leads/prompts.py` | سه پرامپت + ساخت پیام | 120 |
| `apps/leads/urltools.py` | نرمال‌سازی URL، دامنه | 60 |
| `apps/leads/names.py` | نرمال‌سازی نام فارسی و fuzzy | 60 |
| `apps/leads/contacts.py` | استخراج و نرمال‌سازی تلفن/ایمیل/شبکه | 110 |
| `apps/leads/hashing.py` | sha256 و simhash | 50 |
| `apps/leads/scoring.py` | امتیاز lead | 40 |
| `apps/leads/fetcher.py` | `fetch()`، robots، throttle، دروازه‌ی دامنه | 260 |
| `apps/leads/search.py` | `run_query()` | 35 |
| `apps/leads/coverage.py` | ماتریس پوشش | 60 |
| `apps/leads/resolve.py` | merge و dedupe | 300 |
| `apps/leads/pipeline.py` | مراحل گراف | 380 |
| `apps/leads/service.py` | شروع اجرا، tick، `run` | 110 |
| `apps/leads/tasks.py` | دو تسک | 25 |
| `apps/workflows/graphs/leads.py` | گراف و نودها | 70 |
| `apps/panel/views_leads.py` | صفحه‌ها و CSV | 260 |
| `apps/panel/templates/panel/{leads,lead_campaign,_lead_form,_lead_table,_lead_detail}.html` | UI | — |
| `tests/test_leads_*.py` (۷ فایل) | §۹ | — |

## ۲. ثابت‌ها (تنها مرجع عددها)

| ثابت | مقدار | کجا |
| --- | --- | --- |
| `HEARTBEAT_EVERY_S` / `HEARTBEAT_STALE_S` | 15 / 90 | `runner.py` |
| `REENQUEUE_QUEUED_S` | 900 | `service.py` |
| `MAX_RUN_SECONDS` | 10800 (سه ساعت)؛ `visibility_timeout` = 14400 | `pipeline.py`، settings |
| `QUERY_COOLDOWN_DAYS` | 14 | `pipeline.py` |
| `PAGE_TTL_DAYS` / `DEAD_RECHECK_DAYS` / `BLOCKED_RETRY_DAYS` / `LOGIN_RETRY_DAYS` / `SEED_MIN_GAP_H` | 7 / 30 / 7 / 30 / 6 | `pipeline.py` |
| `RESULTS_PER_QUERY` | 8 | `search.py` |
| `FETCH_WORKERS` / `FETCH_BATCH` | 4 / 8 | `pipeline.py` |
| `PAGE_CHARS` / `MAX_ANCHORS` / `MAX_FOLLOW` | 20000 / 40 / 6 | `prompts.py` |
| `MAX_JUDGE_CALLS` / `MAX_ENRICH` / `ENRICH_PAGES` / `ENRICH_RESULTS` | 20 / 10 / 20 / 5 | `pipeline.py` / `resolve.py` |
| `FUZZY_SAME` / `FUZZY_MAYBE` / `FOCUS_FUZZY` | 92 / 80 / 85 | `names.py` |
| `NEAR_DUP_DISTANCE` | 3 | `hashing.py` |
| `MIN_TEXT` / `BLOCK_TEXT_MAX` / `MAX_HTML_BYTES` / `HTTP_TIMEOUT` | 300 / 1500 / 3 MB / 20 s | `fetcher.py` |
| `RETRY_SLEEPS` / `RETRY_AFTER_MAX` / `MIN_GAP_S` / `ROBOTS_TTL_H` | (2, 6) ثانیه / 30 / 2.0 / 24 | `fetcher.py` |
| `FIRECRAWL_MAX_AGE_MS` | 21600000 (۶ ساعت) | `fetcher.py` |
| دروازه‌ی دامنه | blocked ×2 ← ۷ روز؛ transient ×3 ← ۶ ساعت | `fetcher.py` |
| صفحه | transient: `next_retry = min(2^fail_count ساعت, 48)`؛ `fail_count ≥ 5` ← dead؛ خطای LLM: +۶ ساعت | `pipeline.py` |

## ۳. تغییر در کد موجود (فهرست کامل)

1. **`.gitignore`:** خط `uv.lock` حذف شود و `celerybeat-schedule*` اضافه شود. `uv.lock` بعد از `uv lock` commit شود.
2. **`pyproject.toml`:** پنج وابستگی §۰.۲ با `>=` (`celery[redis]>=5.5`، `redis>=5`، `trafilatura>=2.0`، `rapidfuzz>=3.9`، `phonenumbers>=8.13`).
3. **`config/__init__.py`:** `from .celery import app as celery_app` و `__all__ = ("celery_app",)`. **`config/celery.py`:**
   ```python
   import os
   from celery import Celery

   os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
   app = Celery("config")
   app.config_from_object("django.conf:settings", namespace="CELERY")
   app.autodiscover_tasks()
   ```
4. **`config/settings.py`:** `"apps.leads"` به `INSTALLED_APPS` (قبل از `apps.workflows`) و این بلوک:
   ```python
   REDIS_URL = env("REDIS_URL", default="redis://127.0.0.1:6379/0")
   CELERY_BROKER_URL = REDIS_URL
   CELERY_TASK_DEFAULT_QUEUE = "leads"
   CELERY_TASK_ACKS_LATE = True
   CELERY_TASK_REJECT_ON_WORKER_LOST = True
   CELERY_TASK_IGNORE_RESULT = True
   CELERY_WORKER_PREFETCH_MULTIPLIER = 1
   CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 4 * 3600}
   CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
   CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_EAGER", default=False)
   CELERY_TASK_EAGER_PROPAGATES = True
   CELERY_TIMEZONE = TIME_ZONE
   CELERY_BEAT_SCHEDULE = {"leads-tick": {"task": "leads.tick", "schedule": 60.0}}
   LEADS_USER_AGENT = env("LEADS_USER_AGENT", default="Mozilla/5.0 (compatible; SlidegenBot/1.0)")
   ```
5. **`.env.example`:** `REDIS_URL=redis://127.0.0.1:6379/0` و `LEADS_USER_AGENT=`.
6. **`compose.yaml`:** سرویس `redis` (`redis:7`، پورت 6379، `command: ["redis-server","--maxmemory","128mb","--maxmemory-policy","noeviction","--save",""]`). `make up` فقط `db` را بالا می‌آورد، پس اگر Redis خودت را داری چیزی تغییر نمی‌کند.
7. **`Makefile`:**
   ```make
   worker:      ; uv run celery -A config worker -Q leads -P threads -c 2 -B -l info
   worker-solo: ; uv run celery -A config worker -Q leads -P solo -B -l info
   ```
   (هر دو به `.PHONY` اضافه شوند.)
8. **`apps/workflows/models.py`:** فیلد `Run.heartbeat_at = DateTimeField(null=True, blank=True)` و migration `0010_run_heartbeat_at`.
9. **`apps/workflows/runner.py`:** (الف) ثابت‌های `HEARTBEAT_EVERY_S=15`، `HEARTBEAT_STALE_S=90`. (ب) `claim_for_worker(run_id)` و `heartbeat(run_id)` (§۴). (ج) `is_orphan` (§۴). (د) در `execute` درست قبل از `_set(run, DONE...)`: اگر `Run` در وضعیت `CANCELLED` است، رویداد `run` با `status="cancelled"` ثبت و `return` شود (این باگ همه‌ی ورک‌فلوها را رفع می‌کند: لغو در آخرین نود دیگر با `done` بازنویسی نمی‌شود).
10. **`apps/workflows/graphs/__init__.py`:** `leads` به import افزوده شود.
11. **`apps/llm/seed.py` (`PROFILES`):**
    ```python
    "lead_planner": ("Lead planner", "ordered", ["gemini-3-6-flash", "claude-haiku-5-5"]),
    "lead_extractor": ("Lead extractor", "smart", ["gemini-3-5-flash-lite", "deepseek-flash"]),
    "lead_judge": ("Lead judge", "smart", ["gemini-3-5-flash-lite", "deepseek-flash"]),
    ```
    (اگر تستی تعداد پروفایل‌ها را ثابت فرض کرده، فقط همان عدد به‌روز شود.) **`seed_models.py`:** در پایان `leads_seed.ensure()` صدا زده شود. این پروفایل‌ها به `setup.REQUIRED` اضافه **نمی‌شوند**، چون استودیوی اسلاید را مسدود می‌کند.
12. **`apps/services/clients.py`:** (الف) `tavily_search(..., start_date=None)`: فقط اگر داده شده به `search()` پاس داده شود. (ب) `Scrape` dataclass و `firecrawl_scrape(url, *, want_links=True, max_age_ms=None)`:
    - بدنه: `{"url", "formats": ["markdown", "links"] یا ["markdown"], "onlyMainContent": True}` و `maxAge` فقط اگر داده شده.
    - با `firecrawl_post(secret, "/v2/scrape", ...)` و `with_service_key("firecrawl", ...)`.
    - از `data["metadata"]` فیلدهای `statusCode` و `error` و `title` و از `data["links"]` لینک‌ها را برمی‌گرداند.
    (ج) `firecrawl_scrape_markdown` به wrapper تبدیل شود: `return firecrawl_scrape(url, want_links=False).markdown`. رفتار بیرونی‌اش عوض نشود.
13. **پنل:**
    - `flow.py`: شاخه‌ی `elif t == "log": lane(e.agent, at).items.append(Note(e.id, p.get("text", "")))` قبل از `CHILD_TYPES`.
    - `labels.py`: `AGENT_LABELS["leads"]="مشتری‌یاب"`، `SUFFIX_FA["extract"]="استخراج"` و `["judge"]="تشخیص تکراری"`، برچسب سه پروفایل (`lead_planner`: «برنامه‌ریز مشتری‌یاب»، `lead_extractor`: «استخراج‌گر مشتری‌یاب»، `lead_judge`: «داور تکراری‌ها») و `PROFILE_ORDER`.
    - `views.py` `run_continue`: قبل از شاخه‌ی slides، `if run.workflow == "leads":` اگر `runner.is_orphan(run)` نبود ← ۴۰۹ با toast؛ وگرنه `leads_service.enqueue(run.id)` و `return _flow_response(request, run, force=True)`.
    - `urls.py`، `forms.py` (`CampaignForm`)، `_nav.html` (آیتم `target` / «مشتری‌یاب» → `/panel/leads/` در گروه «ابزار»، `page == 'leads'`).
14. **`doctor.py`:** پنج بسته به `PACKAGES` اضافه شود (`celery`، `redis`، `trafilatura`، `rapidfuzz`، `phonenumbers`) و یک چک Redis: `redis.Redis.from_url(settings.REDIS_URL).ping()`. شکست آن فقط `WARN` است (اسلایدها Redis نمی‌خواهند) و `exit 1` نمی‌دهد.

## ۴. مرحله ۱ — زیرساخت Celery، claim و heartbeat

**نیت:** اجرای leads در worker جداست و با ری‌استارت وب نمی‌میرد. دو چیز لازم است: شروع idempotent و تشخیص «زنده بودن» بدون dict thread.

**`runner.claim_for_worker(run_id) -> "start" | "continue" | "skip"`:**
```python
now = timezone.now()
if Run.objects.filter(pk=run_id, status=Run.Status.QUEUED).update(
    status=Run.Status.RUNNING, heartbeat_at=now
):
    return "start"
stale = now - timedelta(seconds=HEARTBEAT_STALE_S)
if Run.objects.filter(
    Q(heartbeat_at__isnull=True) | Q(heartbeat_at__lt=stale), pk=run_id, status=Run.Status.RUNNING
).update(heartbeat_at=now):
    return "continue"
return "skip"
```

**`runner.heartbeat(run_id)`:** context manager. یک thread دیمن هر `HEARTBEAT_EVERY_S` ثانیه `Run.objects.filter(pk=run_id).update(heartbeat_at=now)` می‌زند. خطای DB را می‌خورد (beat بعدی دوباره تلاش می‌کند؛ این یکی از دو جای مجاز `except Exception` است)، و در پایان `connection.close()` می‌زند. هنگام خروج `stop.set()` و `join(5)`.

**`runner.is_orphan(run)`:**
```python
if run.status not in (Run.Status.RUNNING, Run.Status.QUEUED):
    return False
if run.workflow == "leads":
    if run.status == Run.Status.QUEUED:
        return False  # tick it re-enqueues
    stale = timezone.now() - timedelta(seconds=HEARTBEAT_STALE_S)
    return run.heartbeat_at is None or run.heartbeat_at < stale
return not alive(run.id)  # slides etc.: unchanged
```

**`service.run(run_id)` (بدنه‌ی تسک `leads.execute`):**
1. `mode = runner.claim_for_worker(run_id)`؛ اگر `skip` ← برگرد.
2. داخل `with runner.heartbeat(run_id)`: اگر `mode == "continue"` و گراف `leads` چک‌پوینت با `state.next` دارد ← `runner.execute(run_id, continue_=True)`؛ وگرنه `runner.execute(run_id)` (شروع تازه؛ بقیه‌ی pipeline idempotent است، §۷).

## ۵. مرحله ۲ — ابزارهای خالص (بدون DB، بدون شبکه)

**`urltools.py`**
- `url_key(url)`: scheme حذف (http/https یکی)، host کوچک و بدون `www.` و پورت پیش‌فرض، path بدون slash آخر (ریشه می‌ماند) و بدون `//` تکراری، query بدون پارامترهای ردیابی (`utm_*`، `fbclid`، `gclid`، `yclid`، `mc_cid`، `mc_eid`، `igshid`، `_ga`، `spm`) و مرتب‌شده، fragment حذف. خروجی بیشتر از ۵۰۰ نویسه ← ۴۸۰ نویسه + `#` + ۱۰ نویسه sha1.
- `registrable_domain(host)`: دو برچسب آخر، به‌جز `co.ir`، `ac.ir`، `gov.ir`، `org.ir`، `sch.ir`، `net.ir`، `id.ir` که سه برچسب آخر. `same_site(a, b)` با آن.

**`names.py`**
- `norm_fa(text)`: `ي→ی`، `ك→ک`، `ة→ه`، حذف اعراب (U+064B–U+065F، U+0670) و کشیده، نیم‌فاصله ← فاصله، ارقام فارسی و عربی ← لاتین، حروف لاتین کوچک، حذف علائم، یکی‌کردن فاصله‌ها.
- `name_key(text)`: `norm_fa` و حذف کلمه‌های عنوان: `مهندس دکتر آقای خانم جناب سرکار شرکت موسسه مؤسسه گروه eng dr co ltd inc company`. «ساختمانی» و «عمران» و مانند آن‌ها حذف **نمی‌شوند**.
- `ratio(a, b)`: `rapidfuzz.fuzz.token_set_ratio`. fuzzy فقط وقتی هر دو نام حداقل دو token دارند؛ وگرنه فقط برابری دقیق.

**`contacts.py`** (`found = extract(text, links) -> Found(phones, emails, websites, socials)`)
- `to_ascii_digits`، `normalize_phone(raw)`: با `phonenumbers.PhoneNumberMatcher(text, "IR", leniency=Leniency.VALID)`؛ خروجی E.164 (`09123456789`، `+98 912 345 6789` و `۰۹۱۲...` همه ← `+989123456789`). شماره‌ی نامعتبر یا بدون پیش‌شماره حذف می‌شود.
- ایمیل: regex، کوچک، بدون دامنه‌ی تصویر (`.png/.jpg/...`) و بدون `example@`/`noreply@`.
- `normalize_identifier(kind, raw) -> str | None`: `website` ← host بدون `www` (شبکه‌های اجتماعی و آگریگیتورها website حساب نمی‌شوند)؛ `instagram`/`telegram`/`linkedin` ← handle کوچک از URL (مسیرهای رزرو مثل `p`، `reel`، `explore`، `share`، `joinchat`، `in` بدون slug رد می‌شوند).
- kindها: `phone email website instagram telegram linkedin`.

**`hashing.py`**
- `content_hash(text)`: sha256 روی متن با فاصله‌های یکی‌شده و کوچک‌شده.
- `simhash(text)`: ۶۴ بیتی روی tokenهای `norm_fa` (حداکثر ۵۰۰۰ token)، هر token با `blake2b(digest_size=8)`، به‌شکل signed برای `BigIntegerField`. `hamming(a, b)` و `near_duplicate(sh, others, exclude_id)` با `NEAR_DUP_DISTANCE`.

**`scoring.py` — `score(relevance, identifier_kinds, projects, now)`**
`score = clamp(round(0.6·relevance + contact + project), 0, 100)` که
- `contact = min(20, 10·phone + 6·email + 4·(website یا social))`
- `project` = بیشینه‌ی وزن مرحله‌ی پروژه‌های وصل‌شده: `planning`/`design` 20، `structure` 15، `unknown` 8، `finishing` 5، `done` 0؛ برای پروژه‌ای که تاریخش (`announced_on` یا `first_seen_at`) بیش از ۱۸۰ روز قدیمی است نصف می‌شود.

## ۶. مرحله ۳ — مدل‌ها، seed، fetcher، resolve

### مدل‌ها (`apps/leads/models.py`)

- **`ProfileType`**: `slug` (یکتا)، `name`، `description`، `fields` (JSON: `[{"key","label","kind"}]` با `kind` ∈ `str|list|int`)، `is_active`.
- **`Campaign`**: `name`، `brief` (متن آزاد: شرکت چه می‌فروشد و به چه کسی)، `topics` (JSON لیست)، `seed_urls` (JSON لیست)، `profile_types` (M2M)، `dims` (JSON: `{"geo":[], "kind":[], "source":[]}`)، `interval_hours` (12/24/48/72/168)، `enabled`، `next_run_at`، `last_run_at`، `max_queries` (8)، `cells_per_run` (4)، `max_pages` (30)، `max_depth` (1)، `enrich_min_score` (55)، `token_budget` (null)، `created_at`.
- **`Lead`**: `campaign`، `type`، `name`، `name_key` (index)، `city`، `summary`، `attributes` (JSON)، `relevance` (smallint)، `score` (smallint، index)، `status` (`new|reviewed|contacted|ignored`)، `note`، `first_seen_at`، `last_seen_at`، `enriched_at`، `created_run` (UUID null)، `updated_at`.
- **`LeadIdentifier`**: `lead`، `campaign`، `kind`، `value`؛ یکتا روی `(campaign, kind, value)`.
- **`Evidence`**: `lead`، `field`، `value` (500)، `source_url`، `snippet` (300)، `seen_at`.
- **`Project`**: `campaign`، `name`، `name_key`، `city`، `kind`، `stage`، `size`، `summary`، `announced_on` (date null)، `source_url`، `first_seen_at`، `last_seen_at`، `created_run`؛ یکتا روی `(campaign, name_key, city)`. **`ProjectRole`**: `project`، `lead`، `role`؛ یکتا روی سه‌تایی.
- **`SourcePage`** (به‌ازای هر کمپین): `campaign`، `url_key` (500)، `url`، `domain` (index)، `title`، `status` (`pending|ok|unchanged|duplicate|blocked|login|dead|error|skipped`)، `http_status`، `fetched_by` (`httpx|firecrawl`)، `content_hash`، `simhash`، `depth`، `is_seed`، `fail_count`، `next_retry_at`، `last_fetched_at`، `last_extracted_at`، `leads_found`، `note` (200)، `queued_run` (UUID null، index)، `query_log` (FK null)، `focus_lead` (FK null، `related_name="+"`)؛ یکتا روی `(campaign, url_key)`.
- **`DomainState`** (سراسری): `domain` (یکتا)، `fail_streak`، `blocked_until`، `last_error`، `robots_text`، `robots_at`.
- **`QueryLog`**: `campaign`، `run_id` (index)، `query`، `query_key` (index)، `cell` (FK null)، `purpose` (`plan|enrich`)، `results`، `new_pages`، `new_leads`، `created_at`.
- **`CoverageCell`**: `campaign`، `geo`، `kind`، `source` (هرکدام ۱۰۰ نویسه، خالی مجاز)، `last_searched_at`، `searches`، `new_leads`، `yield_ema` (float)؛ یکتا روی چهارتایی.

متن کامل صفحه **ذخیره نمی‌شود**؛ فقط hash، snippet حداکثر ۳۰۰ نویسه در `Evidence` و فیلدهای استخراج‌شده.

### seed (`seed.py`)

`IRAN_PROVINCES` (۳۱ استان به فارسی: آذربایجان شرقی، آذربایجان غربی، اردبیل، اصفهان، البرز، ایلام، بوشهر، تهران، چهارمحال و بختیاری، خراسان جنوبی، خراسان رضوی، خراسان شمالی، خوزستان، زنجان، سمنان، سیستان و بلوچستان، فارس، قزوین، قم، کردستان، کرمان، کرمانشاه، کهگیلویه و بویراحمد، گلستان، گیلان، لرستان، مازندران، مرکزی، هرمزگان، همدان، یزد) و `ensure()` که با `get_or_create` (بدون بازنویسی ویرایش کاربر) این سه نوع را می‌سازد:

| slug | فیلدها (`key`: نوع) |
| --- | --- |
| `engineer` (فرد فنی: مهندس، معمار، طراح) | `specialty` str، `license_grade` str، `employer` str، `experience_years` int، `notable_projects` list |
| `contractor` (پیمانکار) | `contractor_grade` str، `specialties` list، `cities` list، `notable_projects` list |
| `company` (شرکت، سازنده، مشاور) | `field` str، `size` str، `cities` list، `notable_projects` list، `role_in_projects` str |

### fetcher (`fetcher.py`) — تنها راه دانلود صفحه

`fetch(url, *, client=None) -> FetchResult(status, http_status, text, title, links, by, error)` با `status` ∈ `ok | blocked | login | not_found | transient | skipped`.

**ترتیب:**
1. `assets.check_public_url` (SSRF)؛ ناامن ← `skipped` با note `unsafe`.
2. دروازه‌ی دامنه: `DomainState.blocked_until` در آینده ← `blocked` بدون شبکه.
3. robots.txt (با `urllib.robotparser`؛ متن در `DomainState.robots_text` برای `ROBOTS_TTL_H`؛ نبودن یا خطا = مجاز). ممنوع ← `skipped` با note `robots`.
4. throttle: حداقل `MIN_GAP_S` بین دو درخواست به یک دامنه (قفل و dict داخل پروسه؛ worker تکی است).
5. `httpx.Client` با `follow_redirects=False`، حداکثر ۴ hop که هرکدام از SSRF می‌گذرد، UA = `settings.LEADS_USER_AGENT`، هدر `Accept-Language: fa,en;q=0.8`، timeout 20 ثانیه، حجم تا `MAX_HTML_BYTES`. نوع محتوا فقط `text/html`، `application/xhtml+xml`، `text/plain` ؛ بقیه (از جمله PDF) ← `skipped` با note `unsupported`.
6. رمزگشایی: `str(charset_normalizer.from_bytes(raw).best())`؛ اگر `None` بود `raw.decode("utf-8", errors="replace")` (اینجا مجاز است، چون بایت بیرونی است و `.decode` در تست AST قاعده‌ی ۳۴ نیست). متن اصلی: `trafilatura.extract(html, output_format="markdown", include_tables=True, favor_recall=True)`؛ عنوان از `trafilatura.extract_metadata`؛ لینک‌ها با parser استاندارد `HTMLParser` و `urljoin`.
7. **طبقه‌بندی:**

| نتیجه‌ی httpx | رفتار |
| --- | --- |
| 2xx و متن ≥ `MIN_TEXT` و `looks_blocked` نه | `ok` |
| 2xx ولی متن < `MIN_TEXT` (پوسته‌ی JS)، یا `looks_blocked`، یا 403، یا 451 | fallback به Firecrawl (فقط اگر کلید دارد) |
| 404، 410 | `not_found`؛ بدون fallback |
| 401، یا `looks_login` | `login`؛ بدون fallback |
| 429، 5xx، timeout، خطای شبکه | `transient`؛ حداکثر ۲ retry با `RETRY_SLEEPS` + jitter؛ `Retry-After` ≤ `RETRY_AFTER_MAX` رعایت می‌شود و بزرگ‌تر یعنی retry نکن. بدون fallback |

8. **Firecrawl:** `clients.firecrawl_scrape(url, max_age_ms=FIRECRAWL_MAX_AGE_MS)`. وضعیت از `metadata.statusCode` خوانده می‌شود (نبودنش یعنی 200) و `metadata.error` در `error` می‌آید. 404/410 ← `not_found`؛ 401 ← `login`؛ 403 یا `looks_blocked` یا متن کوتاه ← `blocked`؛ 429/5xx ← `transient`؛ `NoKeyAvailable`/`ServiceError` ← `transient` با error (مشکل سمت ماست، نه سایت). هیچ retry دستی روی Firecrawl نیست (`proxy` پیش‌فرض خودش stealth را امتحان می‌کند).
9. **وضعیت دامنه:** `ok` ← `fail_streak=0`. `blocked` (بعد از هر دو مسیر) ← `+1`، و در ۲ ← `blocked_until = now+7d`. `transient` ← `+1`، و در ۳ ← `blocked_until = now+6h`. با `update()` اتمی، چون fetch در threadها اجرا می‌شود.

**`looks_blocked(text)`**: `len(text) < BLOCK_TEXT_MAX` و یکی از نشانه‌ها (حساس‌نبودن به حروف): `just a moment`، `checking your browser`، `enable javascript`، `access denied`، `attention required`، `cf-chl`، `captcha`، `are you a robot`، `403 forbidden`، `request blocked`، `دسترسی غیرمجاز`، `دسترسی شما محدود`، `کپچا`، `تایید هویت ربات`. **`looks_login(text)`**: متن کوتاه با `sign in to continue`، `log in to continue`، `لطفا وارد شوید`، `لطفاً وارد شوید`، `ورود به حساب`.

### search (`search.py`)

`run_query(query, *, start_date, kind) -> list[{title,url,snippet}]`: اول `clients.tavily_search(query, max_results=RESULTS_PER_QUERY, topic="news" if kind == "news" else "general", start_date=start_date)`؛ اگر `NoKeyAvailable`/`ServiceError` بود `clients.firecrawl_web_search(query, limit=RESULTS_PER_QUERY)` (بدون فیلتر زمان)؛ اگر آن هم شکست خورد `SearchError`.

### coverage (`coverage.py`)

- `ensure_cells(campaign)`: ضرب دکارتی `dims.geo × dims.kind × dims.source` (خالی = `[""]`) و `bulk_create(ignore_conflicts=True)` برای سلول‌های ناموجود.
- `pick(campaign, n, now)`: اولویت = `روزهای از آخرین جستجو × (1 + yield_ema)` (هرگز-جستجوشده = ۳۶۵ روز)، نزولی، تساوی با `id`. **انتخاب سلول با کد است، نه LLM.**
- `record(...)` در finalize.

### resolve (`resolve.py`) — تشخیص تکراری و merge

`LeadIndex(campaign)` فهرست `(id, type, name_key, city_key)` را یک‌بار در حافظه می‌گیرد و با هر ساخت یا ادغام به‌روز می‌شود. ترتیب برای هر `ExtractedLead` (همه در thread اصلی؛ هیچ نوشتن موازی نیست):

1. **نوع:** `type` باید در انواع کمپین باشد، وگرنه رد (`stats.dropped += 1`). `name_key` کمتر از دو نویسه ← رد.
2. **شناسه‌ها:** شناسه‌ای معتبر است که بعد از `normalize_identifier` در مجموعه‌ی `found` (regex صفحه) باشد؛ `website` و شبکه‌ها هم می‌توانند در لینک‌ها یا متن صفحه باشند. شناسه‌ی بقیه **دور ریخته می‌شود** (جلوی شماره‌ی ساختگی LLM). شناسه‌ای که ≥ ۲ lead همین صفحه ادعا کنند (تلفن مرکزی یک فهرست) از همه حذف می‌شود.
3. **تطبیق با شناسه:** فقط بین leadهای هم‌نوع. اگر شناسه‌ای مال lead نوع دیگر بود، به این lead وصل نمی‌شود و merge هم نمی‌کند. یک lead ← همان؛ چند lead ← ادغام در کوچک‌ترین `id` (`merge_leads`: شناسه‌ها، evidence، roleها منتقل؛ فیلد خالی پر؛ attributes union؛ `relevance=max`؛ حذف lead دوم).
4. **focus:** اگر صفحه `focus_lead` دارد، فقط leadی پذیرفته می‌شود که `ratio(name_key, focus.name_key) ≥ FOCUS_FUZZY`؛ آن به همان focus merge می‌شود و بقیه رد.
5. **تطبیق با نام** (اگر شناسه‌ای نیامد): هم‌نوع و شهر برابر (یا یکی خالی). `name_key` برابر ← همان. وگرنه بهترین `ratio`: `≥ FUZZY_SAME` ← همان؛ `FUZZY_MAYBE ≤ ratio < FUZZY_SAME` و `judge_calls < MAX_JUDGE_CALLS` ← یک تماس `lead_judge` (دو رکورد کوتاه، `generate_model(..., SameVerdict, retries=1)`)؛ `same` ← همان؛ غیر آن یا شکست یا نبودن سقف ← lead تازه.
6. **اعمال:** lead تازه با `Evidence` برای نام و هر شناسه و هر attribute. برای lead موجود فقط fill-if-empty: فیلد اسکالر خالی پر می‌شود، مقدار لیستی union (حداکثر ۲۰، بدون حساسیت به حروف)، شناسه‌ی تازه اضافه می‌شود، و برای هر مقدار تازه یک `Evidence` ثبت می‌شود. **مقدارِ پرشده بازنویسی نمی‌شود.** `last_seen_at=now`، `relevance=max`، `score` بازمحاسبه.
7. `ExtractedAttribute` طبق `ProfileType.fields` به نوع درست تبدیل می‌شود (`str`: اولین مقدار، `list`: همه، `int`: اولین عدد)؛ کلید ناشناخته رد می‌شود.

**پروژه:** `name_key` و شهر برابر ← همان؛ شهر برابر و `ratio ≥ FUZZY_SAME` ← همان؛ وگرنه تازه. (برای پروژه هرگز LLM نیست.) fill-if-empty؛ `stage` فقط به مرحله‌ی جلوتر ارتقا می‌یابد (`planning < design < structure < finishing < done`؛ `unknown` همیشه جایگزین‌شدنی). `RoleLink.lead_name` با `name_key` دقیق به leadهای همین صفحه وصل می‌شود و `ProjectRole` با `get_or_create` ساخته می‌شود.

## ۷. مرحله ۴ — pipeline و گراف

### گراف (`apps/workflows/graphs/leads.py`)

`@register("leads")`، حالت `State(total=False)`: `campaign_id`، `cells`، `window_start`، `stats`، `result`. یال‌ها: `START → init → plan → collect → process → enrich → finalize → END`. هر نود با `node` (close_old_connections) و `events.step(...)` شروع می‌شود و منطق در `pipeline.py` است. تنها نقطه‌ی تزریق تست:

```python
@dataclass
class Deps:
    generate: Callable | None = None  # None = router.generate
    fetch: Callable = fetcher.fetch
    search: Callable = search.run_query


DEPS = Deps()
```

نودها `RunCancelled` را می‌گیرند و عادی برمی‌گردند. `BudgetExceeded` را هم می‌گیرند، `stats["stopped"]="budget"` می‌گذارند و به `finalize` می‌روند. فراتر از `MAX_RUN_SECONDS` هم `stopped="time"`. هر نود در شروع `ensure_active(run_id)` را چک می‌کند.

### مراحل

**init:** کمپین را می‌خواند؛ `window_start = today − ceil(interval_hours × 1.5 / 24)` روز (حداقل ۲)، به‌صورت `YYYY-MM-DD`؛ `stats` را با صفر می‌سازد.

**plan** (`lead_planner`، یک تماس؛ اگر `topics` و `dims` هر دو خالی‌اند کلاً رد می‌شود):
1. `ensure_cells` و `pick(cells_per_run)`.
2. پیام شامل brief، انواع، سلول‌ها (با اندیس) و ۴۰ ردیف آخر `QueryLog` (query | results | new_pages | new_leads) است. `generate_model("lead_planner", ..., QueryPlan, run_id, agent="leads:plan")`.
3. **اعتبارسنجی در کد:** `query_key` (کوچک، فاصله‌ها یکی)، حذف تکراری و آن‌هایی که در `QUERY_COOLDOWN_DAYS` زده شده‌اند، طول ≤ ۲۰۰، تعداد ≤ `max_queries`، `cell` نامعتبر ← `None`.
4. **fallback قطعی** (شکست LLM یا هیچ query معتبر): برای هر سلول `topics[i % len] + kind + geo` (قسمت‌های خالی حذف) با همان فیلترها. اگر باز صفر شد، فقط seedها.

**collect** (بدون LLM):
1. seedها: `SourcePage(is_seed=True, depth=0)` با `get_or_create`؛ سررسید وقتی `last_fetched_at` خالی یا قدیمی‌تر از `SEED_MIN_GAP_H` است.
2. صفحه‌های `pending` بدون `queued_run` (سرریز اجرای قبل) اول صف می‌شوند.
3. هر query: `deps.search`؛ `QueryLog` با `results`. برای هر نتیجه: `url_key`؛ http/https؛ دروازه‌ی دامنه؛ `get_or_create`؛ `should_skip`؛ در غیر این صورت صف (`status="pending"`، `queued_run`، `depth=0`، `query_log`) و `new_pages` (اگر تازه ساخته شد). `SearchError` ← log و ادامه. وقتی تعداد صف‌شده به `max_pages` رسید نتیجه‌ها دیگر صف نمی‌شوند.
4. **`should_skip(page, now)`:** `dead` تا `DEAD_RECHECK_DAYS`؛ `blocked`/`login`/`error` تا `next_retry_at`؛ `ok`/`unchanged`/`duplicate`/`skipped` تا `PAGE_TTL_DAYS` (seed مستثناست)؛ `pending` هرگز skip نمی‌شود.

**process** — `process_pages(budget=max_pages)`؛ در `enrich` با `ENRICH_PAGES` دوباره صدا زده می‌شود:
```
حلقه تا وقتی صفحه‌ی pending این اجرا هست و fetched < budget:
    batch = pending (queued_run=run) ترتیب (depth, id)، حداکثر FETCH_BATCH
    ThreadPoolExecutor(FETCH_WORKERS): work(page) برای هر صفحه
    به‌ترتیب اتمام (as_completed): apply(...) فقط در thread اصلی
```
**`work(page)`** (در thread؛ `close_old_connections` اول و آخر):
1. `ensure_active`؛ `res = deps.fetch(page.url)`؛ اگر `status != ok` ← برگردان.
2. `content_hash`؛ برابر با `page.content_hash` ← `unchanged` (بدون LLM).
3. `simhash` و `near_duplicate` با snapshot صفحه‌های دیگر کمپین (`focus_lead` نداشته باشد) ← `duplicate` (بدون LLM).
4. `found = contacts.extract(text, links)`. لنگرها فقط وقتی `page.depth < campaign.max_depth`: لینک‌های هم‌سایت (`same_site`)، بدون پسوند فایل/تصویر و scheme غیر http، که `should_skip` نباشند؛ حداکثر `MAX_ANCHORS`.
5. `generate_model("lead_extractor", msgs, PageExtraction, retries=1, generate=deps.generate, run_id, agent="leads:extract")`.
6. `BudgetExceeded`/`RunCancelled` بالا می‌روند. `AllAttemptsFailed`، `LLMError`، `StructuredOutputError` و **هر استثنای دیگر** (دومین جای مجاز `except Exception`) به نتیجه‌ی `failed` با `safe_error(exc)` تبدیل می‌شوند (قاعده‌ی ۲ و ۱۹).

**`apply(work)`** (thread اصلی):

| نتیجه | `SourcePage` | کار |
| --- | --- | --- |
| `unchanged` | `unchanged`، `last_fetched_at` | — |
| `duplicate` | `duplicate`، hashها | — |
| استخراج و `page_status ∈ ok/irrelevant` | `ok`، hashها، `last_extracted_at`، `leads_found` | resolve leads، پروژه‌ها، `follow` |
| `page_status = blocked` | `blocked` +`next_retry_at` (۷ روز) | leads نادیده |
| `page_status = login_wall` | `login` +`next_retry_at` (۳۰ روز) | — |
| `page_status = not_found`، یا fetch `not_found` | `dead` | — |
| fetch `blocked`/`login` | `blocked`/`login` + retry | — |
| fetch `transient` | `error`، `fail_count++`، `next_retry_at = min(2^fail_count ساعت, 48)`؛ `fail_count ≥ 5` ← `dead` | — |
| fetch `skipped` | `skipped` با `note` | — |
| `failed` | `error`، `fail_count++`، `next_retry_at = +6h`، hash **ذخیره نمی‌شود** | — |

`follow`: اندیس‌های معتبر (≤ `MAX_FOLLOW`) با `url_key` به `SourcePage` صف می‌شوند (`depth+1`، همان `query_log`) فقط اگر `depth+1 ≤ max_depth` و جا در سقف هست. پس از هر صفحه‌ی استخراج‌شده، `QueryLog.new_leads += تعداد leadهای تازه`. صفحه‌ی ساخته‌نشده در پایان (سقف) `queued_run=None` می‌شود و `pending` می‌ماند.

**enrich:**
- کاندیدها: leadهای کمپین با `score ≥ enrich_min_score`، `enriched_at is None`، بدون phone و email، مرتب `score` نزولی، حداکثر `MAX_ENRICH`.
- برای هر کدام یک query (`"{name} {city} شماره تماس"`، `ENRICH_RESULTS` نتیجه، `QueryLog(purpose="enrich")`). نتیجه‌ها با `focus_lead=lead` و `depth=campaign.max_depth` (بدون follow) صف می‌شوند. اگر صفحه از قبل آشنا و تازه بود skip می‌شود.
- سپس `process_pages(budget=ENRICH_PAGES)`. در پایان `lead.enriched_at=now` برای همه‌ی کاندیدها، چه نتیجه داشته باشد چه نه.

**finalize:** (اگر لغو شده، بی‌اثر) صفحه‌های pending این اجرا ← `queued_run=None`؛ `CoverageCell`: `last_searched_at=now`، `searches += queryهای سلول`، `new_leads += مجموع QueryLog.new_leads`، `yield_ema = 0.5·yield_ema + 0.5·new_leads این اجرا`؛ `campaign.last_run_at`؛ `result = {"stats": ..., "summary": "..."}` با متن فارسی ساخته‌شده توسط کد (مثلاً «۷ lead تازه، ۱۲ به‌روزشده، ۳ پروژه‌ی تازه، ۲ صفحه بلاک») و یک رویداد `log`. `stats` شامل: `queries results new_pages fetched unchanged duplicates blocked errors extracted leads_new leads_updated leads_merged projects_new judge_calls enriched dropped stopped`.

**idempotent بودن:** اگر اجرا وسط کار قطع شود و از اول شروع شود، `collect` همان صفحه‌های pending را دوباره صف می‌کند و صفحه‌های تمام‌شده با `should_skip` رد می‌شوند. `QueryLog`ها به‌خاطر cooldown دوباره زده نمی‌شوند. leadها با شناسه و نام یکی می‌مانند.

### schemas و پرامپت‌ها

**`schemas.py`:**
- `PlannedQuery(query: str, cell: int | None, kind: Literal["web","news"] = "web")`؛ `QueryPlan(queries: list[PlannedQuery], min 1, max 20)`.
- `ExtractedAttribute(key: str, values: list[str])`؛ `ExtractedContact(kind: Literal["phone","email","website","instagram","telegram","linkedin"], value: str)`.
- `ExtractedLead(type, name, city: str = "", summary: str = "", relevance: int 0..100, contacts: list[...], attributes: list[ExtractedAttribute], evidence: str ≤ 300)`.
- `RoleLink(lead_name: str, role: Literal["client","contractor","consultant","designer","other"])`؛ `ExtractedProject(name, city="", kind="", stage: Literal["planning","design","structure","finishing","done","unknown"]="unknown", size="", summary="", announced: str = "", roles: list[RoleLink])`.
- `PageExtraction(page_status: Literal["ok","blocked","login_wall","not_found","irrelevant"], leads: list ≤ 25, projects: list ≤ 15, follow: list[int] ≤ 6)`.
- `SameVerdict(same: bool, reason: str = "")`.
- ساختار بسته است (بدون `dict` آزاد) تا با همه‌ی providerها کار کند.

**`prompts.py`:**

```python
PLANNER = """You write web search queries for a B2B lead-finding job.
You get the company BRIEF (what it sells and to whom), the PROFILE TYPES it wants to find, the CELLS to cover now
(index: geography | project kind | source kind) and the stats of recent queries.
Write at most N queries. Rules:
- Persian by default; English only when the cell's source kind asks for it. At most 12 words per query.
- Concrete: use the geography and the role/project words that real pages use (for example 'پیمانکار تاسیسات مکانیکی شیراز').
- Cover each cell at least once when possible; set `cell` to its index. Vary the wording between queries.
- Never repeat a query listed under ALREADY USED. Prefer the wording style of queries with new_leads > 0; drop styles with results > 0 and new_leads = 0 several times.
- kind='news' only for announcement/news-style cells; otherwise 'web'.
Reply with the JSON only."""

EXTRACTOR = """You read ONE web page for a B2B lead-finding job. You know nothing else; never invent.
Every name, number, address and fact must be on the page.
Return JSON:
- page_status: blocked (captcha/denied/challenge text), login_wall, not_found (404 text), irrelevant (a real page with nothing for this brief), ok otherwise.
- leads: people or companies that match one of the PROFILE TYPES and could buy from the company in the BRIEF. type = one of the listed slugs. relevance 0-100 = how well the lead fits the BRIEF.
  contacts: copy ONLY values listed in CONTACTS FOUND ON PAGE or visible on the page (kinds: phone, email, website, instagram, telegram, linkedin).
  attributes: only the keys listed for that type; values are short strings (a list when several).
  evidence: a short quote (max 200 chars) copied from the page that shows why this lead exists.
- projects: real construction/development projects only (not generic news). stage: planning|design|structure|finishing|done|unknown. announced = a date on the page as YYYY-MM-DD or ''. roles: which of YOUR leads from this page plays which role, by exact lead name.
- follow: indexes of ANCHORS that likely hold more leads or project details (max 6; empty when none).
Return empty lists when nothing is there. If a FOCUS line is present, report only that company/person and ignore all others."""

JUDGE = """Two records may describe the same company or person. Decide only from the facts given.
same=true only when name, city and field/role agree and nothing contradicts. Different branches, different people with similar names, or any doubt = false."""
```

پیام کاربر extractor به این ترتیب است: `BRIEF`، `PROFILE TYPES` (هر slug با توضیح و کلیدهای مجاز و نوعشان)، `PAGE URL`، `CONTACTS FOUND ON PAGE` (از کد)، `FOCUS: <name> (<city>)` (اختیاری)، `ANCHORS` (`index | text(≤60) | path`)، و `PAGE TEXT` (حداکثر `PAGE_CHARS`).

## ۸. مرحله ۵ — زمان‌بندی (`service.py`، `tasks.py`)

**`tasks.py`:** `@shared_task(name="leads.tick", ignore_result=True)` ← `service.tick()`؛ `@shared_task(name="leads.execute", ignore_result=True, acks_late=True, reject_on_worker_lost=True)` ← `service.run(run_id)`.

**`service.start_campaign_run(campaign)`:** اگر کمپین run فعال دارد (`status` ∈ `queued/running` و `workflow="leads"` و `input.campaign_id`) ← `None`. وگرنه `Run(workflow="leads", title=campaign.name, input={"campaign_id": id}, token_budget=campaign.token_budget, status=QUEUED, heartbeat_at=now)` و `transaction.on_commit(lambda: enqueue(run.id))`. **`enqueue(run_id)`** = `tasks.execute.delay(str(run_id))` (import داخل تابع).

**`service.tick()`** (هر دقیقه، سریع):
1. **جاروی یتیم‌ها:** اجراهای leads با `status=RUNNING` و heartbeat کهنه ← `enqueue` (claim خودش `continue` می‌دهد). اجراهای `QUEUED` که `heartbeat_at` (آخرین زمان صف‌شدن) از `REENQUEUE_QUEUED_S` قدیمی‌تر است ← `heartbeat_at=now` و `enqueue` (تکرارشان بی‌ضرر است چون claim اتمی است).
2. **سررسید:** داخل `transaction.atomic`: `Campaign.objects.select_for_update(skip_locked=True).filter(enabled=True, next_run_at__lte=now)` (روی SQLite نادیده گرفته می‌شود). برای هر کدام `next_run_at = now + interval_hours` (**نه** `+= interval`، پس اجرای جا‌مانده فقط یک بار جبران می‌شود)؛ اگر `start_campaign_run` چیزی ساخت، صف می‌شود. کمپینِ تازه‌ساخته‌شده `next_run_at=now` می‌گیرد.

«اجرا الان» در پنل همان `start_campaign_run` است و `next_run_at` را دست نمی‌زند.

## ۹. مرحله ۶ — پنل

همه‌ی view‌ها `@staff`؛ قالب‌ها طبق قواعد ۹ و ۱۸ (متن وب فقط auto-escape؛ بدون ایموجی؛ آیکون با `{% icon %}`؛ رنگ از توکن؛ لینک بیرونی فقط اگر با `http` شروع شود، با `rel="noopener noreferrer"`).

| مسیر | کار |
| --- | --- |
| `GET /panel/leads/` | فهرست کمپین‌ها (وضعیت، فاصله، اجرای بعدی، تعداد lead) و فرم ساخت (`CampaignForm`) |
| `POST /panel/leads/new/` | ساخت؛ خطا با `HX-Retarget` مثل `run_new` |
| `GET /panel/leads/<id>/` | صفحه‌ی کمپین: فرم ویرایش، کارت‌های آمار، ۱۰ اجرای اخیر (وضعیت + `Run.output.summary` + لینک اجرا)، جدول leads، ۳۰ پروژه‌ی اخیر |
| `POST .../<id>/save/`، `/toggle/`، `/delete/` (با `hx-confirm`) | ویرایش، فعال/غیرفعال، حذف |
| `POST .../<id>/run/` | «اجرا الان». اگر اجرای فعال دارد یا پروفایل‌های `lead_*` آماده نیستند ← ۴۰۹ با toast |
| `GET .../<id>/table/?type=&status=&q=&min_score=&new=1&page=` | جدول (htmx)، ۵۰ ردیف، مرتب‌سازی `score` نزولی؛ `new=1` یعنی `first_seen_at` از آخرین اجرا |
| `GET /panel/leads/lead/<id>/` و `POST` | مودال جزئیات: فیلدها، شناسه‌ها، attributes، **Evidence** (فیلد/مقدار/لینک منبع/snippet/تاریخ)، پروژه‌های وصل‌شده، یادداشت، و `status` (`new/reviewed/contacted/ignored`) |
| `GET .../<id>/export/` | CSV با `utf-8-sig` (BOM برای اکسل فارسی): نوع، نام، شهر، امتیاز، وضعیت، تلفن‌ها، ایمیل‌ها، سایت‌ها، شبکه‌ها، خلاصه، attributes، اولین/آخرین مشاهده، حداکثر ۳ منبع. سلولی که با `= + - @` شروع شود با `'` شروع می‌شود (جلوی تزریق فرمول) |

**`CampaignForm`:**
- `topics` و `seed_urls` خط‌به‌خط (حداقل یکی از این دو یا یک بعد؛ URL فقط `http(s)`، ≤ ۵۰۰ نویسه، ≤ ۳۰ تا).
- تیک «همه‌ی استان‌های ایران» (`geo_iran`) ← `dims.geo = IRAN_PROVINCES + خطوط دستی`.
- `dims.kind` و `dims.source` خط‌به‌خط.
- حاصل‌ضرب ابعاد ≤ ۲۰۰۰ وگرنه خطا.
- `profile_types` (حداقل یکی)، `interval_hours`، `max_queries`، `cells_per_run`، `max_pages`، `max_depth` (0/1/2)، `enrich_min_score`، `token_budget` (مثل `BUDGETS` استودیو).

**آمادگی:** بالای صفحه‌ی کمپین، `profile_ready` برای سه پروفایل `lead_*` (مسدودکننده) و هشدار برای نبودن کلید Tavily یا Firecrawl (بدون مسدودسازی؛ مرحله‌ی جستجو log می‌شود و seedها ادامه می‌دهند).

**ادمین:** همه‌ی مدل‌ها ثبت می‌شوند. `SourcePage` متن کامل ندارد. `ProfileType` از همین‌جا ویرایش می‌شود.

## ۱۰. تست‌ها

`pytest.mark.django_db` مگر جایی که «بدون DB» نوشته شده. fakeها: `DEPS.generate` یک تابع `(profile, messages, **kw)` است که بر اساس `profile` یک `ChatResult(text=json)` برمی‌گرداند؛ `DEPS.fetch` و `DEPS.search` جدول URL به نتیجه‌اند؛ برای fetcher از `httpx.MockTransport` از طریق `client=`؛ `fetcher.sleep` را monkeypatch کن؛ `monkeypatch.setattr(assets, "check_public_url", ...)`. کارهای `on_commit` با `django_capture_on_commit_callbacks(execute=True)`. تست‌های موازی `transaction=True`.

**`test_leads_text.py` (بدون DB)**

| تست | اثبات |
| --- | --- |
| `test_url_key` | `utm`، `www`، slash آخر، fragment، ترتیب query، http/https، پورت پیش‌فرض ← یک کلید؛ URL بلند ← ≤ ۵۰۰ |
| `test_registrable_domain` | `a.b.example.com` و `x.co.ir`، `same_site` |
| `test_name_key_fa` | `مهندس عليرضا كریمی` برابر `علیرضا کریمی`؛ حذف عنوان؛ ارقام فارسی؛ «ساختمانی» می‌ماند |
| `test_phone_normalization` | چهار شکل یک شماره ← `+989123456789`؛ ثابت تهران؛ نامعتبر حذف |
| `test_email_and_social_extraction` | ایمیل واقعی بله، `x@y.png` نه؛ handle اینستاگرام و تلگرام؛ `instagram.com/p/xxx` رد |
| `test_hashing` | تغییر فاصله hash را عوض نمی‌کند؛ دو متن تقریباً یکی ← فاصله ≤ ۳؛ دو متن متفاوت ← > ۱۰ |
| `test_looks_blocked_and_login` | «Just a moment» کوتاه بله؛ متن بلند عادی با «ربات» نه؛ نشانه‌ی فارسی |
| `test_scoring` | فرمول، سقف ۲۰ برای تماس، وزن مرحله‌ی پروژه، نصف‌شدن پروژه‌ی ۱۸۰+ روزه |

**`test_leads_fetcher.py`**

| تست | اثبات |
| --- | --- |
| `test_ok_html_and_links` | ۲۰۰ ← `ok` با متن و لینک‌های resolve‌شده، `by="httpx"` |
| `test_404_and_401_no_fallback` | `not_found` و `login`؛ Firecrawl صدا نخورد |
| `test_403_falls_back_to_firecrawl` | یک بار صدا؛ متن سالم ← `ok` با `by="firecrawl"`؛ پاسخ Firecrawl با `statusCode=403` یا متن بلاک ← `blocked` |
| `test_block_page_and_js_shell_fall_back` | ۲۰۰ با «Just a moment» و ۲۰۰ با متن ۵۰ نویسه‌ای هر دو fallback |
| `test_transient_retries_then_gives_up` | 503 دوبار سپس 200 ← `ok` با دو sleep؛ سه بار 503 ← `transient` بدون Firecrawl |
| `test_retry_after` | `Retry-After: 5` رعایت؛ `Retry-After: 120` ← retry نکن |
| `test_robots` | disallow ← `skipped` بدون درخواست صفحه؛ robots یک بار fetch و کش |
| `test_domain_gate_and_streaks` | دو `blocked` ← `blocked_until≈۷ روز`؛ بعدی بدون شبکه؛ سه `transient` ← ۶ ساعت؛ `ok` صفر می‌کند |
| `test_unsupported_and_oversize` | PDF ← `skipped`؛ بدنه‌ی بزرگ‌تر از سقف قطع می‌شود |
| `test_ssrf_blocked` | آدرس خصوصی ← `skipped` بدون درخواست |
| `test_windows_1256_decodes` | صفحه‌ی `windows-1256` فارسی درست خوانده شود |
| `test_throttle` | دو fetch به یک دامنه ← `sleep` با ≈ `MIN_GAP_S` |
| `test_firecrawl_scrape_reads_metadata` | `statusCode`، `error`، `links` از متادیتا؛ `firecrawl_scrape_markdown` هنوز فقط markdown برمی‌گرداند |

**`test_leads_resolve.py`**

| تست | اثبات |
| --- | --- |
| `test_identifier_match_merges_and_adds_evidence` | همان تلفن ← همان lead؛ ایمیل تازه اضافه و Evidence دارد |
| `test_fill_if_empty_never_overwrites` | مقدار پرشده بازنویسی نمی‌شود؛ لیست union بدون تکرار |
| `test_two_leads_merge_on_bridging_identifiers` | شناسه‌ها بین دو lead پل می‌زنند ← یکی می‌شوند و داده‌ها منتقل |
| `test_shared_phone_on_one_page_is_dropped` | تلفن مرکزی ادعاشده توسط دو lead ← هیچ‌کدام |
| `test_cross_type_identifier_not_attached` | تلفن شرکت به فرد اضافه نشود و ادغام نکند |
| `test_invented_identifiers_dropped` | تلفن/ایمیل که در regex صفحه نیست رد می‌شود |
| `test_fuzzy_bands` | ≥ ۹۲ ← همان بدون judge؛ ۸۰–۹۲ ← judge (same → ادغام؛ different → تازه)؛ بعد از `MAX_JUDGE_CALLS` ← تازه؛ شکست judge ← تازه |
| `test_single_token_names_exact_only` | نام تک‌کلمه‌ای fuzzy نمی‌شود |
| `test_focus_lead` | فقط نام هم‌خوان با focus ادغام شود؛ بقیه رد |
| `test_unknown_type_dropped` | نوع خارج از کمپین رد و شمرده می‌شود |
| `test_project_dedupe_stage_and_roles` | تکرار ادغام؛ مرحله فقط جلو می‌رود؛ `ProjectRole` به lead همان صفحه وصل می‌شود |

**`test_leads_pipeline.py`** (حافظه‌ی چک‌پوینت `LANGGRAPH_CHECKPOINTER=memory`، `runner.execute` مستقیم)

| تست | اثبات |
| --- | --- |
| `test_full_run` | planner ← search ← fetch ← extract؛ Run `done`، leads با Evidence، `QueryLog`، `CoverageCell` به‌روز، رویدادهای `step` و `log`، `Run.output.summary` |
| `test_second_run_costs_no_llm` | همان صفحه‌ها ← صفر تماس extract (TTL)؛ seed با hash یکسان ← `unchanged`؛ seed تغییرکرده ← extract |
| `test_follow_respects_depth` | `follow` صفحه‌ی عمق ۱ را می‌آورد و از `max_depth` رد نمی‌شود؛ لنگر آشنا به LLM داده نمی‌شود |
| `test_near_duplicate_page_skips_llm` | همان خبر در URL دیگر ← `duplicate` بدون تماس |
| `test_planner_filters_and_fallback` | cooldown، تکراری، سقف `max_queries`؛ شکست planner ← query قطعی |
| `test_transient_errors_do_not_kill_run` | صفحه `error` با `next_retry_at`؛ Run `done`؛ پنجمین شکست ← `dead` |
| `test_blocked_domain_skipped_in_collect` | دامنه‌ی دارای `blocked_until` صف نمی‌شود |
| `test_page_budget_and_leftover` | `max_pages` رعایت؛ باقی‌مانده `pending` بدون `queued_run` و اجرای بعد اول صف می‌شود |
| `test_budget_exceeded_stops_gracefully` | `BudgetExceeded` ← `stopped="budget"`، Run `done`، داده‌ی تا آن لحظه می‌ماند |
| `test_cancel_stays_cancelled` | لغو وسط ← وضعیت `cancelled` (حتی در آخرین نود) |
| `test_enrich` | lead بالای آستانه بی‌تماس ← query و صفحه‌ی focus؛ تلفن اضافه؛ `enriched_at` ست؛ سقف `MAX_ENRICH` |
| `test_restart_is_idempotent` | قطع وسط `process` و `execute` دوباره ← بدون lead و صفحه‌ی تکراری |

**`test_leads_schedule.py`**

| تست | اثبات |
| --- | --- |
| `test_tick_creates_and_enqueues_once` | کمپین سررسیده ← یک Run `queued`، `next_run_at=now+interval`، یک enqueue؛ tick دوم هیچ؛ غیرفعال یا فعال-دارای-Run ← هیچ |
| `test_missed_runs_single_catchup` | عقب‌ماندگی ۵ interval ← فقط یک اجرا |
| `test_claim` | `queued→start`؛ heartbeat تازه ← `skip`؛ کهنه ← `continue`؛ `done` ← `skip`؛ دو claim هم‌زمان فقط یکی برنده |
| `test_heartbeat_updates` | با interval کوچک `heartbeat_at` جلو می‌رود و thread بعد از خروج می‌ایستد |
| `test_is_orphan` | leads: `running` با heartbeat کهنه/تازه، `queued` هرگز؛ slides: همچنان بر پایه‌ی thread |
| `test_reap` | `running` کهنه ← enqueue؛ `queued` قدیمی ← یک‌بار enqueue و `heartbeat_at` تازه (بار بعد نه) |
| `test_service_run_skips_when_not_claimed` | `runner.execute` صدا نخورد |
| `test_run_continues_from_checkpoint_or_restarts` | `continue` با چک‌پوینت ← `continue_=True`؛ بدون چک‌پوینت ← شروع تازه |

**`test_leads_panel.py`**

| تست | اثبات |
| --- | --- |
| `test_campaign_form_validation` | بدون topic/seed، URL بد، ضرب بیش از ۲۰۰۰، `geo_iran` ← ۳۱ استان |
| `test_run_now` | Run و enqueue؛ ۴۰۹ وقتی فعال است یا پروفایل آماده نیست |
| `test_table_filters_and_detail_status` | فیلتر نوع/وضعیت/امتیاز/جدید؛ مودال Evidence؛ تغییر `status` |
| `test_export_csv` | BOM، header، پیشوند `'` برای `=`، فقط leadهای همان کمپین |
| `test_run_continue_enqueues_for_leads` | orphan leads ← `enqueue` نه thread |
| `test_flow_shows_log_events` | رویداد `log` در flow به‌شکل `Note` |

**`test_leads_rules.py`** (AST)
- فقط `fetcher.py` در `apps/leads` از `httpx` import می‌کند.
- هیچ فایل `apps/leads` از `openai`/`google.genai` import نمی‌کند.
- `async def` در `apps/leads` نیست.
- `apps/workflows/runner.py` از `apps.leads` import نمی‌کند.

## ۱۱. معیار پذیرش

- [ ] همه‌ی تست‌های §۱۰ و کل مجموعه سبز؛ `make lint && make test && uv run python manage.py doctor` سبز (چک Redis فقط WARN).
- [ ] `git diff` فقط فایل‌های §۱ و §۳ را لمس کرده است.
- [ ] **روی ماشین خودت:** (۱) `redis-cli ping`؛ `make worker` ← در لاگ تسک‌های `leads.tick` و `leads.execute` ثبت‌اند و tick هر دقیقه اجرا می‌شود. روی ویندوز اگر `-P threads` جواب نداد `make worker-solo`. (۲) کمپین نمونه (مثلاً تهویه‌ی مطبوع، با «همه‌ی استان‌ها») بساز و «اجرا الان» بزن؛ روند را در `/panel/runs/<id>/` ببین و leadها و Evidence را بررسی کن. (۳) اجرای دوم همان کمپین ← تماس `leads:extract` در `/panel/usage/` باید چند برابر کمتر باشد. (۴) وسط یک اجرا worker را با kill سخت بکش ← حداکثر ~۲ دقیقه بعد از بالا آمدن مجدد، اجرا ادامه یابد و lead تکراری نسازد. (۵) پاسخ واقعی Firecrawl برای یک URL با 404 و یکی با 403 را ببین و مطمئن شو `metadata.statusCode` و `metadata.error` می‌آید. (۶) روی ۵ URL واقعی `.ir` رفتار httpx و Firecrawl را مقایسه کن (ژئو-بلاک؟ نسبت `fetched_by`). (۷) `trafilatura.extract(..., output_format="markdown")` روی یک صفحه‌ی فارسی؛ اگر پارامتر در نسخه‌ی نصب‌شده نبود، `include_formatting=True` جایگزین شود. (۸) کیفیت query فارسی و نتایج بی‌تاریخ با `start_date`. (۹) ۲۰ lead را چشمی بررسی کن: ادغام اشتباه، تلفن ساختگی، شمارنده‌ی `dropped`. (۱۰) `ps` رم worker (انتظار ≈ ۲۵۰–۳۵۰ MB). (۱۱) CSV در اکسل با فارسی درست باز شود.

## ۱۲. استقرار روی سرور لینوکس

`uv sync --frozen` (با `uv.lock` commit‌شده). یک unit برای worker:

```ini
[Unit]
Description=Slidegen leads worker
After=network-online.target redis-server.service postgresql.service

[Service]
WorkingDirectory=/srv/slidegen
EnvironmentFile=/srv/slidegen/.env
ExecStart=/srv/slidegen/.venv/bin/celery -A config worker -Q leads -P threads -c 2 -B -l info
Restart=always
RestartSec=5
KillMode=mixed
TimeoutStopSec=120

[Install]
WantedBy=multi-user.target
```

برای Redis سرور: `maxmemory 128mb`، `maxmemory-policy noeviction`، بدون persistence. حقیقت در DB است و اگر Redis پاک شود، جاروی tick اجرای گم‌شده را پیدا می‌کند. فقط یک worker با `-B` اجرا کن (دو beat هم‌زمان نداشته باش؛ `tick` با `skip_locked` خطرناک نیست ولی بی‌دلیل است). `playwright install --with-deps chromium` برای ورک‌فلوی اسلاید است و leads به آن نیاز ندارد.

## ۱۳. دام‌ها

- با pool نوع `threads` و `solo` دستور `time_limit` و `revoke(terminate=True)` کار نمی‌کند. لغو از طریق وضعیت DB و سقف زمان داخل pipeline است.
- `visibility_timeout` پیش‌فرض Redis یک ساعت است. بلندتر از `MAX_RUN_SECONDS` است (۴ ساعت) تا تسک وسط کار دوباره تحویل نشود. اگر باز هم تحویل شد، claim آن را `skip` می‌کند.
- روی ویندوز اگر worker با Ctrl+C سخت بسته شد و `celerybeat-schedule` خراب شد، فایل را پاک کن.
- Tavily فیلتر تاریخ را بر اساس تاریخ انتشار صفحه می‌زند، نه آخرین به‌روزرسانی، و `filter_by_published_date` نتایج بی‌تاریخ را هم حذف می‌کند. این پارامتر را روشن نکن و نتایج بی‌تاریخ را با TTL و hash صفحه مدیریت کن.
- در Firecrawl حالت `proxy=auto` اگر proxy ساده شکست بخورد خودش با stealth دوباره تلاش می‌کند و تا ۵ کردیت می‌گیرد. پس برای 403 دستی retry نزن و کردیت را از `fetched_by="firecrawl"` بشمار.
- `_FC_LOCK` و throttle دامنه داخل پروسه‌اند. با یک worker درست‌اند و با دو worker موازی نیستند.
- `select_for_update(skip_locked=True)` روی SQLite نادیده گرفته می‌شود. تست tick روی SQLite فقط منطق را می‌سنجد، نه قفل را؛ قفل واقعی روی Postgres است.
- تلفن مرکزی یک فهرست یا شرکت، شناسه‌ی هویتی نیست. قاعده‌ی «ادعای دو lead در یک صفحه» و «هم‌نوع» برای همین است. این‌ها را شل نکن.
- Persian: همیشه `names.name_key` را برای مقایسه به کار ببر و هرگز نام خام را مقایسه نکن (`ي/ی`، `ك/ک`، نیم‌فاصله).

## ۱۴. به‌روزرسانی اسناد (در همین فاز)

- **`CLAUDE.md`:** (الف) در «ساختار»: `apps/leads/  کمپین، Lead/Project/Evidence، fetcher، resolve، pipeline، tasks (Celery)`. (ب) در «دستورها»: `make worker` (worker تکی leads با beat) و `make worker-solo`. (ج) این قاعده‌ها اضافه شود:
  - **۴۵. اجرای بی‌ناظر فقط با Celery:** `workflow="leads"` فقط از `apps/leads/tasks.py` (worker تکی `-P threads -c 2 -B`) اجرا می‌شود، هرگز با `runner.start` یا thread در پروسه‌ی وب. اسلایدها و چت همچنان thread‌اند. شروع فقط با `runner.claim_for_worker` و worker هر ۱۵ ثانیه `Run.heartbeat_at` می‌نویسد؛ orphan بودن leads فقط از heartbeat است. به `time_limit`/`revoke(terminate)` تکیه نکن؛ سقف زمان در pipeline است.
  - **۴۶. دانلود صفحه فقط از `apps/leads/fetcher.fetch`:** httpx فقط آنجا import می‌شود؛ SSRF guard، robots، throttle، دروازه‌ی دامنه و fallback به Firecrawl (فقط از `clients.firecrawl_scrape`) همان‌جاست. وضعیت سایت هدف از `metadata.statusCode` خوانده می‌شود و کد HTTP خود Firecrawl با آن اشتباه گرفته نمی‌شود.
  - **۴۷. ترتیب هزینه:** `url_key` + TTL ← hash محتوا ← simhash ← فقط آن‌گاه LLM. هیچ تماس LLM برای صفحه‌ی دیده‌شده در TTL، بدون تغییر hash، یا تقریباً تکراری نیست.
  - **۴۸. شناسه‌های تماس را کد می‌سازد:** تلفن/ایمیل/سایت/شبکه فقط با regex و `contacts.py` استخراج و نرمال می‌شود. مقدار ساخته‌ی LLM که در صفحه نیست دور ریخته می‌شود. یکتایی `(campaign, kind, value)` با DB است. شناسه‌ی مشترک چند lead در یک صفحه هویتی نیست.
  - **۴۹. بدون شاهد نیست:** هر مقدار lead یک `Evidence` (URL منبع + snippet ≤ ۳۰۰) دارد. merge فقط fill-if-empty است و مقدار پرشده بی‌صدا بازنویسی نمی‌شود. متن کامل صفحه ذخیره نمی‌شود.
  - **۵۰. سقف‌ها در کد:** `max_queries`، `max_pages`، `cells_per_run`، `MAX_JUDGE_CALLS`، `MAX_ENRICH`، `ENRICH_PAGES`، `Run.token_budget`، `MAX_RUN_SECONDS` در کد اعمال می‌شوند، نه در پرامپت. انتخاب سلول‌های پوشش با کد است و LLM فقط متن query را می‌نویسد.
  - **۵۱. خطای صفحه نتیجه است:** هر شکست صفحه به `SourcePage.status` و retry طبق جدول تبدیل می‌شود و اجرا را نمی‌اندازد. خطای ذخیره‌شده از `safe_error` می‌گذرد (قاعده‌ی ۱۹).
  - **۵۲. داده‌ی شخصی:** فقط تماس کاری عمومی؛ صفحه‌ی ورود (login) خوانده نمی‌شود؛ `robots.txt` رعایت می‌شود؛ هیچ کدی برای دورزدن بلاک یا captcha نوشته نمی‌شود (تنها escalation همان `proxy=auto` فایرکراول است).
  - **۵۳. ضد اضافه‌کاری (دائمی برای همه‌ی فازها):** فقط چیزی بساز که سند فاز گفته. فایل، مدل، فیلد، endpoint، صفحه، تنظیم، ابزار، کتابخانه، migration و تست خارج از سند ممنوع است؛ abstraction و flag برای آینده ممنوع؛ refactor و فرمت‌دهی کد بی‌ربط ممنوع؛ ایده‌ی جدید فقط در `STATUS.md` ثبت می‌شود؛ ابهام یعنی بپرس.
  - (د) «دام‌های شناخته‌شده»: بندهای §۱۳.
- **`STATUS.md`:** ردیف فاز ۳۵ (`⚠ تمام ولی مورد باز دارد`) و بندهای «روی ماشین خودت» §۱۱ و «سشن بعدی…».
- **`docs/README.md`:** ردیف ۳۵ («مشتری‌یاب: کمپین، pipeline، Celery تکی»).
- **`docs/architecture-agents.md`:** یک بخش کوتاه §۱۱.۱۴ («مشتری‌یاب») که نمودار `plan ← collect ← process ← enrich ← finalize`، لایه‌های dedupe و مرز Celery/thread را توضیح دهد.