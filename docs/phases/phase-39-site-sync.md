چند تصمیم را خودم گرفتم و در سند آمده. اگر مخالفی، قبل از دادن سند به کلاد کد بگو:

1. **رزومه:** بسته‌ی از پیش رندرشده (PDF و عکس صفحه‌ها به WebP، برای هر ۵ قالب) به فرابخش فرستاده می‌شود. فرابخش موتور رندر ندارد و فقط سرو و کش می‌کند.
2. **لندینگ:** Markdown به‌علاوه‌ی front matter برای سئو و بلوک‌های تعریف‌شده. رندر نهایی فقط در فرابخش است و پیش‌نمایش با لینک موقت روی خود سایت انجام می‌شود.
3. **کاتالوگ:** صفحه‌های خدمات و محصولات برای بازدیدکننده‌ی بدون ورود باز می‌شوند، چون اسلایدر لندینگ به آن‌ها لینک می‌دهد. اگر نمی‌خواهی، فقط decorator را برگردان.
4. **صوت webm:** Chrome صدا را به‌صورت webm ضبط می‌کند و API رونویسی فعلی webm را رد می‌کند. بنابراین Whisper باید در پروفایل رونویسی اول بیاید.
5. **فرابخش:** چون push به `main` خودکار روی سرور زنده دیپلوی می‌کند، کار فرابخش فقط روی branch جدا انجام می‌شود.
6. **پروژه‌ی تولید محتوا روی سرور:** باید با gunicorn و فقط یک worker اجرا شود. رجیستری threadها داخل حافظه‌ی پروسه است.

---

# فاز ۳۹ — اتصال دو پروژه: رونویسی صوت، رزومه‌ی سریع، لندینگ پیج، مقالات و استقرار

> محل فایل: `docs/phases/phase-39-site-sync.md` در ریپوی **تولید محتوا**. این سند مرجع اصلی و دفتر پیشرفت است.
> هر سشن را با خواندن `CLAUDE.md`، `STATUS.md`، این سند و جدول پیشرفتِ پایین شروع کن. سشن را با به‌روزکردن جدول و لاگ سشن و commit تمام کن.

## ۰. قوانین کار

**مسیرها**
- `AI` = تولید محتوا: `C:\Users\Ultimax\Documents\projects\Langgraph\AgenticContentCreator` (ریپو: `FarabakshTahvie/social-media`، دامنه‌ی نهایی `https://ai.farabakhshtahvieh.com`)
- `FB` = فرابخش: `C:\Users\Ultimax\Documents\projects\Django\FaraBakhsh` (زنده روی `https://farabakhshtahvieh.com`)

**قوانین سخت**
1. در FB فقط روی branch `feature/content-sync` کار و commit کن. **هرگز به `main` push یا merge نکن**، چون `.github/workflows/ci-cd.yml` با هر push به main روی سرور زنده دیپلوی می‌کند. merge فقط با دستور صریح کاربر.
2. FB سرور زنده دارد. هر migration باید سازگار با کد قبلی باشد (فقط افزودن). هیچ ستون یا جدول موجودی حذف یا عوض نشود. `makemigrations --check` سبز بماند.
3. هر دو پروژه قوانین خودشان را دارند:
   - AI: `CLAUDE.md` (به‌خصوص قانون ۵۳ ضد اضافه‌کاری و قانون ۳۴ یعنی `encoding="utf-8"` در هر خواندن و نوشتن فایل).
   - FB: `docs/DESIGN_SYSTEM.md` و بخش «قوانین طلایی» در `README.md`.
4. هر قابلیت با تست رفتاری تمام می‌شود. تست‌های دو پروژه قبل از شروع سبز است و باید سبز بماند: AI با `make test` و FB با `python manage.py test`.
5. کد داخل این سند «مرجع» است. می‌توانی عیناً بگیری یا بهتر کنی، ولی رفتارش و تست‌هایش نباید عوض شود.
6. ابهام = بپرس. ایده‌ی خارج از سند فقط در `STATUS.md` ثبت می‌شود.
7. فایل‌های متنی فارسی همیشه UTF-8 با LF. در AI فایل `.gitattributes` با `*.sh text eol=lf` و `deploy/* text eol=lf` بساز، چون ویندوز اسکریپت‌های سرور را CRLF می‌کند. اسکریپت‌ها را با `git update-index --chmod=+x` اجرایی کن.

**ترتیب پیشنهادی سشن‌ها:** ۱) P0، P1، AI-1، FB-6 ← ۲) FB-1، FB-2، AI-2، AI-3 ← ۳) FB-3، AI-4 ← ۴) FB-4، AI-5 ← ۵ و ۶) FB-5، AI-6 ← ۷) FB-7، AI-7 ← ۸) INT و مستندات.

### جدول پیشرفت

وضعیت‌ها: `[ ]` شروع‌نشده، `[~]` در حال انجام (یادداشت بنویس)، `[x]` تمام و تست سبز (نام تست‌ها را در یادداشت بنویس). کسی که تمام می‌کند جدول را به‌روز می‌کند.

| شناسه | کار | وضعیت | یادداشت |
|---|---|---|---|
| P0 | خواندن کد، baseline تست دو پروژه، ساخت branch FB | [x] | FB روی `feature/content-sync` (baseline: 447 tests, 2 errors از قبل روی `warehouse_id` در `inventory`/`core`؛ AI: `DATABASE_URL=sqlite:///:memory:` 478 passed, 1 failed از قبل روی `test_run_continues_from_checkpoint_or_restarts` چون postgres خاموش بود) |
| P1 | نوشتن `docs/CONTENT_SYNC_API.md` در هر دو ریپو (بخش ۲ همین سند) | [x] | در هر دو ریپو نوشته شد؛ `.gitattributes` در AI اضافه شد |
| FB-1 | اپ `website`، تنظیمات، nh3، URL و navigation، هدر عمومی `base.html` | [x] | commit `4280848` در FB (`feature/content-sync`) |
| FB-2 | ذخیره‌ی رسانه + API همگام‌سازی (ping، media، overview، احراز هویت) | [x] | commit `4280848` در FB (`website/views_api.py`, `prune_public_media`) |
| FB-3 | رزومه: مدل، commit، `/resume` و `/resume.pdf`، کش | [x] | commit `4280848` در FB (`ResumeRelease`, ETag, `X-Accel-Redirect`) |
| FB-4 | مقاله: مدل، API، صفحه‌های عمومی، CSS | [x] | commit `4280848` در FB (`Article`, `sanitize.py`, `.fb-article`) |
| FB-5 | لندینگ: مدل، اعتبارسنجی، رندر بلوک‌ها، اسلات‌ها، سئو، preview، `home_view`، کاتالوگ عمومی | [x] | commit `4280848` در FB (`LandingRelease`, `website/landing.py`, blocks) |
| FB-6 | رونویسی صوت: فیلدها، signal، تسک، صف `ai`، sweep، UI، backfill | [x] | `projects/tests_voice_transcript.py` (7 تست سبز) + `utils.tests_navigation` سبز؛ migration `0038_stageevent_transcript_done_at_and_more`؛ آیکون `sparkles` در sprite و `docs/ICONS.md` |
| FB-7 | استقرار FB: nginx، سرویس celery-ai، update.sh، README، DESIGN_SYSTEM | [x] | commit `4280848` در FB (`deploy/nginx.conf`, `farabakhsh-celery-ai.service`, `update.sh`, قوانین ۶۰–۶۴) |
| FB-8 | تست‌های FB | [x] | commit `4280848` در FB (`website/tests.py`) |
| AI-1 | رونویسی: `.webm` + Whisper اول پروفایل + تست | [x] | `transcript.FORMATS[".webm"]`، `PROFILES["transcript"]` با `whisper-1` اول، هشدار `setup.py`، `test_transcribe_api.py` (5 تست) و `test_phase1_core.py` (4 تست) سبز |
| AI-2 | تنظیمات production، `.env.example`، `active_work`، Makefile | [x] | `settings.py`, `pyproject.toml` (`nh3`, `gunicorn`), `.env.example`, `Makefile` (`worker-site`), `active_work`, `setup.py` |
| AI-3 | هسته‌ی sync: client، SyncRecord، تسک‌ها، تصویر variant، صفحه‌ی «سایت»، doctor | [x] | `apps/sync/` (migration `0001_initial`), `views_site.py`, `site.html`, تست‌های `TestSyncClientAndTasks` سبز |
| AI-4 | رزومه: کاهش حجم PDF، public bundle، امن‌سازی همزمانی، sync و UI | [x] | `print_copy`, `compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)`, `RENDER_REV=2`, `public_bundle`, `resume_push.py`, `_resume_sync.html`؛ PDF نمونه `3.92 MB` (علت: ۱۲ عکس رنگی تعبیه‌شده ≈ `3.70 MB`؛ صفحه‌ی ۱ WebP برای وب `137.9 KB`) |
| AI-5 | مقاله: تبدیل به HTML امن، انتشار و برداشتن، UI | [x] | `apps/sync/articles.py`, `article_push.py`, وضعیت در `tree.py`/`_tree.html`, دکمه و مودال `_article_publish_modal.html`, تست `TestArticleSync` سبز |
| AI-6 | لندینگ: اپ، kit، service، agent، پنل، preview، sync | [x] | `apps/landing/` (migration `0001_initial`), `landing_push.py`, `views_landing.py`, قالب‌های `landing*`, کتابخانه‌ی تصویر مشترک در `resume/service.py`, تست‌های `TestLandingApp` سبز |
| AI-7 | پوشه‌ی `deploy/` پروژه‌ی AI | [x] | `slidegen.service` (`--workers 1`), `slidegen-celery.service`, `slidegen-celery-site.service`, `nginx.conf`, `update.sh`, `backup.sh`, `slidegen-backup.*`, `SETUP.md` (اسکریپت‌ها LF و اجرایی) |
| AI-8 | تست‌ها، `CLAUDE.md`، `STATUS.md`، `docs/README.md` | [x] | `tests/test_phase39_sync.py` (10 تست سبز)، قوانین ۵۹–۶۴ و دام‌ها در `CLAUDE.md`، `docs/README.md`، `STATUS.md`؛ `test_settings_pages.py` و `test_transcription_router.py` به‌روز شدند |
| INT-1 | تست سرتاسری لوکال با دو سرور | [ ] | منتظر اجرای دستی با دو سرور زنده و Redis |
| INT-2 | چک‌لیست rollout (مراحل دستی کاربر) | [ ] | چک‌لیست در بخش ۵ سند آماده است |

### لاگ سشن‌ها

| تاریخ | شناسه‌های کارشده | کارهای مانده یا مسدود | commit |
|---|---|---|---|
| 2026-12-19 | P0, P1, AI-1, FB-6 | سشن بعد از FB-1 شروع کند. توجه: در baseline تست‌های FB، ۲ تست قدیمی (`test_create_purchase_deduplication`, `test_create_purchase_from_form_success_updates_stock`) روی `warehouse_id` خطا می‌دهند (خارج از دامنه‌ی این فاز). در AI هم سرویس postgres محلی را قبل از تست کامل روشن کن. | در حال commit |
| 2026-12-20 | AI-2..AI-8 (تکمیل کد و تست بخش AI؛ FB-1..FB-8 از قبل روی `4280848` انجام شده بود) | تنها INT-1 (تست سرتاسری دو سرور لوکال با Redis) و INT-2 (rollout دستی روی سرور) باز است. | commit بعدی |

---

## ۱. تصمیم‌های معماری (نباید عوض شوند)

| موضوع | تصمیم | دلیل |
|---|---|---|
| جهت ارتباط | FB→AI فقط رونویسی صوت (API موجود). همه‌ی محتوای سایت را AI به FB **push** می‌کند. | سایت زنده هرگز به AI وابسته نیست. اگر AI خاموش باشد، سایت همان آخرین محتوا را سرو می‌کند. |
| احراز هویت | دو توکن جدا. `TRANSCRIBE_API_TOKEN` (موجود) برای رونویسی و `CONTENT_SYNC_TOKEN` برای push محتوا. توکن خالی یعنی endpoint وجود ندارد (۴۰۴). | کم‌کردن سطح حمله |
| رسانه | فروشگاه content-addressed در FB: نام فایل = sha256. اول `missing` می‌پرسیم، فقط ناموجودها را `PUT` می‌کنیم و بعد محتوا را با JSON کوچک commit می‌کنیم. | idempotent، قابل ازسرگیری، commit اتمیک، بدون آپلود تکراری |
| رزومه | AI رندر می‌کند و FB فقط سرو می‌کند. برای هر ۵ قالب یک بسته می‌فرستیم: PDF، عکس صفحه‌ها (WebP) و thumb. صفحه‌ی `/resume` عکس‌ها را lazy لود می‌کند و PDF با کلیک می‌آید. | بدون موتور رندر دوم در FB، بدون همگام‌سازی جدا متن و عکس، و صفحه‌ی اول زیر ۵۰۰ کیلوبایت لود می‌شود |
| لندینگ | Markdown با front matter (سئو) و بلوک‌های `::: type` از یک مجموعه‌ی بسته. AI آن را به JSON ساختاریافته می‌کند و **رندر نهایی فقط در FB** با قالب‌های خود FB انجام می‌شود. HTML خام از ایجنت هرگز نمی‌رسد. | یک فایل برای ایجنت، lint‌پذیر، سئوی خودکار (title، meta، OG، JSON-LD)، ظاهر یکدست با سایت |
| اسلات‌ها | `services`، `products`، `articles`، `contact` را کد در FB پر می‌کند. ایجنت فقط جایشان را در متن می‌گذارد. هر چهار اسلات دقیقاً یک بار الزامی است. | خواسته‌ی کاربر |
| مقاله | تایید = کلیک کاربر روی «انتشار در سایت» در پنل AI. ایجنت هیچ ابزار انتشاری ندارد. | همان فلسفه‌ی قانون ۴۳ |
| پیش‌نمایش لندینگ | push نسخه‌ی پیش‌نمایش به FB و گرفتن لینک امضاشده و موقت (۲۴ ساعت، `noindex`). | کاربر دقیقاً همان چیزی را می‌بیند که منتشر می‌شود، روی موبایل هم |
| کتابخانه‌ی تصویر | مشترک بین رزومه و لندینگ (همان مدل `ResumeImage`، بدون rename). | یک جا برای عکس‌های شرکت |
| کاتالوگ | `/services/` و `/products/` و جزئیاتشان برای بازدیدکننده‌ی بدون ورود باز می‌شوند (فقط `show_to_clients=True`). | اسلایدر لندینگ به آن‌ها لینک می‌دهد |
| رونویسی | صف جدا `ai` با worker جدا در FB. | رونویسی چند ثانیه تا یک دقیقه طول می‌کشد و نباید پیامک OTP را عقب بیندازد |
| اجرای AI روی سرور | gunicorn با **`--workers 1 --threads 8`**. | `runner._threads` و `is_orphan` در حافظه‌ی پروسه‌اند. چند worker یعنی خرابی. uvicorn هم sync viewها را پشت یک ترد سریال می‌کند. |
| صف‌های AI | `leads` (موجود) و صف جدید `site` برای sync با worker جدا. | run بلند leads نباید sync را گرسنه کند |

---

## ۲. قرارداد API (`docs/CONTENT_SYNC_API.md`، در هر دو ریپو یکسان)

پایه: `https://farabakhshtahvieh.com/api/content/`. هدر `Authorization: Bearer <CONTENT_SYNC_TOKEN>`. `schema_version = 1`. مقایسه‌ی توکن با `hmac.compare_digest`. پاسخ‌ها JSON هستند: `{"ok": true, ...}` یا `{"ok": false, "code": "...", "error": "..."}`.

| متد و مسیر | کار |
|---|---|
| `GET ping/` | `{ok, schema_version, server_time, features:["resume","landing","articles","overview"]}` |
| `POST media/missing/` | بدنه `{"items":[{"sha256","ext"}]}` (حداکثر ۲۰۰) ← `{"missing":[sha...]}` |
| `PUT media/<sha256>.<ext>` | بدنه‌ی خام. sha و نوع واقعی فایل بررسی می‌شود. idempotent. ← `{ok,url,size}` |
| `POST resume/` | manifest رزومه (پایین). همه‌ی shaها باید موجود باشند وگرنه ۴۰۹. release جدید اتمیک جاری می‌شود. |
| `POST landing/` | `{version_number, doc_sha, doc}` ← release زنده‌ی جدید |
| `POST landing/preview/` | همان بدنه ← `{url, expires_at}` |
| `POST articles/` | upsert مقاله (پایین) ← `{id, slug, url}` |
| `POST articles/<external_id>/unpublish/` | برداشتن از سایت |
| `GET overview/` | واقعیت‌های سایت برای ایجنت لندینگ: نام خدمات، دسته‌های محصول، عنوان مقاله‌ها، اطلاعات تماس |

**انواع مجاز رسانه:** `jpg/jpeg/png/webp` (حداکثر ۱۵MB)، `pdf` (۴۰MB)، `mp4/webm` (۳۰۰MB). SVG ممنوع است.
**کدهای خطا:** ۴۰۱ توکن اشتباه، ۴۰۴ API خاموش، ۴۰۰ اعتبارسنجی (`errors:[...]`)، ۴۰۹ `{"code":"missing_media","missing":[...]}`، ۴۱۳ بزرگ، ۴۱۵ نوع نامعتبر.

**manifest رزومه (`POST resume/`):**
```json
{
  "version_sha": "<ResumeVersion.sha256>", "version_number": 4,
  "title": "…", "subtitle": "…", "default_theme": "architectural-navy",
  "published_at": "2026-12-20T10:00:00+03:30",
  "themes": {
    "architectural-navy": {
      "name": "معماری سرمه‌ای",
      "pdf":   {"sha256": "…", "size": 1400000},
      "thumb": {"sha256": "…", "w": 420, "h": 594},
      "pages": [{"sha256": "…", "w": 1190, "h": 1684}]
    }
  }
}
```
هر ۵ قالب لازم است. صفحه‌ها و thumb با پسوند `webp` و pdf با پسوند `pdf` ذخیره می‌شوند.

**سند لندینگ (`doc`):**
```json
{
  "schema_version": 1,
  "seo": {"title": "…", "description": "…", "keywords": ["…"], "og_image": <image|null>},
  "blocks": [
    {"type": "hero", "title": "…", "subtitle_html": "…", "image": <image|null>, "ctas": [{"label": "…", "action": "resume"}]},
    {"type": "section", "heading": "…", "body_html": "…", "image": <image|null>, "side": "start|end"},
    {"type": "features", "heading": "…", "items": [{"icon": "ruler", "title": "…", "text": "…"}]},
    {"type": "stats", "items": [{"value": "۱۷+", "label": "…"}]},
    {"type": "steps", "heading": "…", "items": [{"title": "…", "text": "…"}]},
    {"type": "gallery", "heading": "…", "images": [<image>]},
    {"type": "faq", "heading": "…", "items": [{"q": "…", "a_html": "…"}]},
    {"type": "cta", "heading": "…", "text": "…", "ctas": [{"label": "…", "action": "phone"}]},
    {"type": "slot", "name": "services|products|articles|contact", "heading": "…"}
  ]
}
```
`<image>` = `{"alt": "…", "w": 1600, "h": 900, "variants": [{"w": 640, "sha256": "…", "ext": "webp"}, …]}` که بزرگ‌ترین variant همان `src` است.
`action` فقط از `resume, phone, login, products, services, articles` است. نام آیکون فقط از فهرست مجاز است (FB-5).
فیلدهای `*_html` را AI با nh3 پاک می‌کند و FB دوباره پاک می‌کند. `heading`های اسلات اختیاری‌اند.

**مقاله (`POST articles/`):**
```json
{
  "external_id": "a1b2c3d4e5f60718", "content_sha": "…", "title": "…", "excerpt": "…",
  "body_html": "<p>…</p><figure><img src=\"media/<sha>.webp\" alt=\"…\"></figure>",
  "word_count": 1200, "cover": <image|null>, "media": [{"sha256": "…", "ext": "webp"}]
}
```
قرارداد placeholder: هر رسانه‌ی داخل HTML به شکل `media/<sha256>.<ext>` نوشته می‌شود و FB پس از پاک‌سازی آن را به `/pub/<sha[:2]>/<sha>.<ext>` تبدیل می‌کند.

---

## ۳. بخش FB (فرابخش، فقط روی branch)

### P0 / P1
- فایل‌های زیر را کامل بخوان، چون در پرامپت نبودند: `utils/views.py` (`home_view`)، `utils/navigation.py` و تستش، `utils/context_processors.py`، `utils/markdown_lite.py`، `catalog/views_public.py`، `templates/catalog/**` (به‌خصوص `partials/slider.html`)، `templates/projects/staff_project_overview.html`، `static/js/voice_note.js`، `docs/ICONS.md`، `static/icons/sprite.svg`، `deploy/*`.
- `python manage.py test` را اجرا کن و نتیجه را در لاگ ثبت کن. `git checkout -b feature/content-sync`.
- `docs/CONTENT_SYNC_API.md` را از بخش ۲ بنویس.

### FB-1 — زیرساخت
- `python manage.py startapp website` و ثبت در `INSTALLED_APPS` بعد از `filemanager`. در `README` به زنجیره‌ی وابستگی اضافه کن.
- `requirements.txt`: `nh3` (نسخه‌ی pin‌شده).
- `config/settings.py`:
```python
CONTENT_SYNC_TOKEN = env("CONTENT_SYNC_TOKEN", default="").strip()  # خالی = API وجود ندارد
AI_API_BASE_URL = env("AI_API_BASE_URL", default="").strip().rstrip("/")
AI_TRANSCRIBE_TOKEN = env("AI_TRANSCRIBE_TOKEN", default="").strip()  # خالی = رونویسی خاموش
PUBLIC_MEDIA_ROOT = BASE_DIR / "media" / "public"  # فقط دیسک محلی، نه Storage پیش‌فرض (آروان)
PUBLIC_MEDIA_URL = "/pub/"
USE_X_ACCEL = env.bool("USE_X_ACCEL", default=not DEBUG)
CELERY_TASK_ROUTES = {"projects.transcribe_stage_voice": {"queue": "ai"}}
```
  در بلوک `if 'test' in sys.argv` توکن‌ها را خالی کن و تست‌ها با `override_settings` روشنشان کنند. `.env.example` را کامل کن.
- `config/urls.py`: `path('', include('website.urls', namespace='website'))` **قبل از** `home_view`. در DEBUG مسیر `/pub/` را با `django.conf.urls.static.static(PUBLIC_MEDIA_URL, document_root=PUBLIC_MEDIA_ROOT)` سرو کن.
- `utils/navigation.py`: همه‌ی URLهای جدید را طبق قاعده‌ی README ثبت کن. صفحه‌های عمومی و API در `NON_PAGE` هستند.
- `templates/base.html`: بلوک `header` دور هدر فعلی بگذار. رفتار کاربر واردشده بدون تغییر می‌ماند:
```django
{% block header %}{% if request.user.is_authenticated %}<header ...>…</header>{% endif %}{% endblock %}
```
- `templates/website/partials/public_header.html`: هدر **ثابت** صفحه‌های عمومی با لوگو (`icons/logo.svg`)، نام «فرابخش تهویه» و دکمه‌ی «ورود به سامانه» (`btn btn-primary btn-sm`). مقصد دکمه برای ناشناس `accounts:login` و برای واردشده `home` است. ریسپانسیو، `sticky top-0`، با توکن‌های موجود.
- `website/cache.py`: الگوی `catalog/cache.py` با کلید نسخه‌ی `website:ver`.

✔ تمام وقتی: تست‌های قبلی سبز، `/` برای کاربر واردشده بدون تغییر.

### FB-2 — رسانه و API
مدل `PublicMedia(sha256 unique, ext, kind image|pdf|video, size BigInt, width/height null, created_at)` با property‌های `rel_path = f"{sha[:2]}/{sha}.{ext}"` و `url`.

دکوراتور احراز هویت (خودش `csrf_exempt` است):
```python
def content_api(view):
    @wraps(view)
    def wrapper(request, *a, **kw):
        token = settings.CONTENT_SYNC_TOKEN
        if not token:
            raise Http404
        sent = request.headers.get("Authorization", "")
        if not sent.startswith("Bearer ") or not hmac.compare_digest(
            sent[7:].strip().encode(), token.encode()
        ):
            return JsonResponse({"ok": False, "code": "unauthorized"}, status=401)
        return view(request, *a, **kw)

    return csrf_exempt(wrapper)
```
`PUT` رسانه، **استریم** با hash حین خواندن (ویدیو تا ۳۰۰MB هرگز کامل در حافظه نمی‌آید):
```python
@content_api
@require_http_methods(["PUT"])
def media_put(request, sha256, ext):
    cap = MAX_BYTES.get(ext)
    if cap is None:
        return err("bad_ext", 415)
    if m := PublicMedia.objects.filter(sha256=sha256).first():
        return ok(url=m.url, size=m.size)
    tmpdir = settings.PUBLIC_MEDIA_ROOT / ".tmp"
    tmpdir.mkdir(parents=True, exist_ok=True)
    tmp = tmpdir / f"{uuid.uuid4().hex}.part"
    h, size = hashlib.sha256(), 0
    try:
        with open(tmp, "wb") as out:
            for chunk in iter(lambda: request.read(1 << 20), b""):
                size += len(chunk)
                if size > cap:
                    return err("too_large", 413)
                h.update(chunk)
                out.write(chunk)
        if h.hexdigest() != sha256:
            return err("hash_mismatch", 400)
        kind, w, hgt = sniff(tmp, ext)  # ValueError ← ۴۱۵
        final = settings.PUBLIC_MEDIA_ROOT / sha256[:2] / f"{sha256}.{ext}"
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, final)
        m = PublicMedia.objects.create(
            sha256=sha256, ext=ext, kind=kind, size=size, width=w, height=hgt
        )
        return ok(url=m.url, size=size)
    except ValueError as e:
        return err(str(e), 415)
    finally:
        tmp.unlink(missing_ok=True)
```
`sniff`: تصویر با Pillow (`verify()` و تطبیق `format` با پسوند)، PDF با `%PDF-`، ویدیو با امضای `ftyp` (mp4) یا EBML `1A45DFA3` (webm).
URL با `re_path(r"^api/content/media/(?P<sha256>[0-9a-f]{64})\.(?P<ext>[a-z0-9]{3,4})$", …)`.

علاوه بر `media_put`: `ping`، `media_missing`، `overview` (نام خدمات فعال و ویترینی، دسته‌های کالا با تعداد، ۱۰ عنوان آخر مقاله، `COMPANY_CONTACT`). تمام ورودی‌های JSON حداکثر ۵۰۰KB و با `parse_json()` که ۴۰۰ می‌دهد.

دستور `prune_public_media --days 14 [--dry-run]`: رسانه‌ای را پاک می‌کند که sha آن در هیچ‌کدام از اینها نیست: ۳ release آخر رزومه، release زنده و previewهای منقضی‌نشده‌ی لندینگ، متن مقاله‌ها. با regex روی متن JSONها و HTMLها (`[0-9a-f]{64}`) ارجاع‌ها را جمع کن.

### FB-3 — رزومه
مدل `ResumeRelease(version_sha unique, version_number, title, subtitle, default_theme, themes JSON, published_at, is_current, created_at)` با `UniqueConstraint(fields=["is_current"], condition=Q(is_current=True))`.

`resume_commit`:
- ساختار را اعتبارسنجی کن: ۵ قالب با کلید مجاز، `default_theme ∈ themes`، حداکثر ۴۰ صفحه، shaها ۶۴ هگز.
- shaها را با `PublicMedia` تطبیق بده. کمبود ← ۴۰۹ با `missing`.
- داخل `transaction.atomic`: بقیه‌ی `is_current` را False کن و `update_or_create` با `is_current=True` بزن.
- فقط ۳ release آخر نگه داشته شود. `bump()` کش را عوض می‌کند.

View‌ها (`re_path(r"^resume/?$")` و `re_path(r"^resume\.pdf$")`، هر دو بدون login):
```python
def _etag(request, *a, **kw):
    rel = current_release()
    return f'W/"r-{rel.version_sha[:16]}-{request.GET.get("theme", "")}"' if rel else None

@condition(etag_func=_etag)
def resume_page(request):
    rel = current_release()
    if rel is None:
        return render(request, "website/resume_empty.html", status=404)
    theme = request.GET.get("theme") if request.GET.get("theme") in rel.themes else rel.default_theme
    resp = render(request, "website/resume.html", {"rel": rel, "t": rel.themes[theme], "theme": theme, ...})
    patch_cache_control(resp, no_cache=True)      # هر بار فقط revalidate (۳۰۴)، به‌روزرسانی فوری
    return resp

def resume_pdf(request):
    ...  # media = PublicMedia همان sha
    if settings.USE_X_ACCEL:
        resp = HttpResponse(content_type="application/pdf")
        resp["X-Accel-Redirect"] = f"/_pubfile/{media.rel_path}"
    else:
        resp = FileResponse(open(settings.PUBLIC_MEDIA_ROOT / media.rel_path, "rb"), content_type="application/pdf")
    resp["Content-Disposition"] = ('attachment' if request.GET.get("download") else 'inline') + '; filename="farabakhsh-resume.pdf"'
    patch_cache_control(resp, no_cache=True)
    return resp
```
قالب `resume.html`:
- عنوان و زیرعنوان، دکمه‌ی «دانلود PDF» (با حجم فایل).
- ستونی از `<img>`ها با `width`/`height` واقعی. صفحه‌ی ۱ `fetchpriority="high" loading="eager"` و بقیه `loading="lazy" decoding="async"`. مسیر هر عکس `/pub/<sha[:2]>/<sha>.webp` است.
- در صفحه‌ی `/resume` **هیچ `<iframe>` یا `<embed>` برای PDF نگذار**، چون افزونه‌های دانلودمنیجر کادر را خالی می‌کنند (در AI همین تجربه ثبت شده است).
- اگر چند قالب هست، یک سوئیچ ساده با `?theme=` بگذار. `?theme=` در هر دو URL معتبر است.

✔ تمام وقتی: تست commit، ۴۰۹ برای ناقص، سوئیچ اتمیک release، ۳۰۴ با ETag، هدر X-Accel در حالت production، ۴۰۴ زیبا بدون release.

### FB-4 — مقاله
مدل `Article(TimeStampedModel)`:
- فیلدها: `external_id unique`، `slug unique`، `title`، `excerpt`، `body_html`، `cover FK PublicMedia null`، `cover_alt`، `word_count`، `reading_minutes`، `content_sha`، `is_published`، `published_at`.
- slug یک بار ساخته می‌شود و با تغییر عنوان عوض نمی‌شود: `slugify(title, allow_unicode=True)[:60] + "-" + external_id[:6]`.

`website/sanitize.py` با nh3:
```python
TAGS = {
    "h2",
    "h3",
    "h4",
    "p",
    "br",
    "hr",
    "ul",
    "ol",
    "li",
    "strong",
    "em",
    "b",
    "i",
    "s",
    "blockquote",
    "code",
    "pre",
    "a",
    "img",
    "figure",
    "figcaption",
    "video",
    "source",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
}
ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "title", "width", "height"},
    "video": {"controls", "preload", "poster", "src", "playsinline"},
    "source": {"src", "type"},
    "th": {"scope"},
    "td": {"colspan", "rowspan"},
}


def clean_article_html(html):
    return nh3.clean(html, tags=TAGS, attributes=ATTRS, url_schemes={"http", "https", "mailto"})
```
- روی `link_rel` دقت کن: وقتی `rel` در attributes هست nh3 panic می‌کند و نباید آن را مجاز کنی.
- بعد از پاک‌سازی، placeholderهای `media/<sha>.<ext>` را فقط برای shaهای موجود در `PublicMedia` به URL واقعی بازنویسی کن. به `<img>` هم `loading="lazy" decoding="async"` اضافه کن.

`articles_upsert`:
- بررسی رسانه‌ها (۴۰۹ در صورت کمبود)، `update_or_create` روی `external_id`.
- `published_at` فقط بار اول ست می‌شود. `unpublish` فقط `is_published=False` می‌کند.
- پاسخ شامل `url` مطلق (`SITE_BASE_URL`) است. `bump()` کش را عوض می‌کند.

صفحه‌ها (عمومی):
- `/articles/`: لیست ۱۲تایی با pagination، کارت با cover، عنوان، خلاصه و تاریخ شمسی.
- `/articles/<slug>/`: عنوان h1، بدنه، زمان مطالعه و ۳ مقاله‌ی دیگر. متای کامل: `<title>`، description (= excerpt)، canonical، OG (`og:type=article`، `og:image`)، و JSON-LD از نوع `BlogPosting` با `datePublished/dateModified` و publisher سازمان.
- CSS کلاس `.fb-article` را در `static/src/input.css` (داخل `@layer components`) بنویس: تیترها، figure، تصویر و ویدیوی ریسپانسیو، جدول با اسکرول افقی، blockquote. رنگ‌ها فقط از توکن‌های daisyUI. تایپوگرافی را از `.article` در `apps/panel/static/panel/panel.css` پروژه‌ی AI الگو بگیر. روی کلاس‌های `fb-*` هیچ `rounded-*` یا `shadow-*` اضافه نکن.
- ادمین Unfold: ثبت `Article` با همه‌ی فیلدها readonly جز `is_published`.

### FB-5 — لندینگ
**مدل** `LandingRelease(kind live|preview, version_number, doc_sha, doc JSON, token null unique, expires_at null, is_current, created_at)` با constraint «یک live جاری».

**اعتبارسنجی** (`website/landing.py::validate_and_clean(doc) -> (clean_doc, errors)`، بدون pydantic):
- نوع بلوک و فیلدها از مجموعه‌ی بسته، `action` از شش مقدار مجاز، `slot.name` از چهار مقدار.
- هر چهار اسلات دقیقاً یک بار، `hero` اول و یکی، سقف ۱۶ بلوک.
- آیکون فقط از `ICONS`. این ثابت را از `static/icons/sprite.svg` و `docs/ICONS.md` بخوان و حداکثر ۱۵ نام موجود بگذار (مثلاً `ruler, wrench, factory, truck, shield-check, clock, phone, fan, thermometer, building, users, package, map-pin, star, check-circle`). نام‌های ناموجود را در sprite با روند همان `docs/ICONS.md` اضافه نکن، فقط از موجودها بردار.
- هر `*_html` با nh3 و مجموعه‌ی خطی `{p, br, strong, em, a, ul, ol, li, blockquote, h3}`. فقط `https/http/mailto/tel` و لینک نسبی `/...`.
- هر image باید `alt` ≥ ۳ نویسه، `variants` غیرخالی و shaهای موجود در `PublicMedia` داشته باشد.

**رندر:**
- context: `build_context(doc, request)` با خروجی `{seo, blocks, json_ld}`.
- برای هر بلوک یک partial در `templates/website/blocks/<type>.html` و dispatch در قالب اصلی `{% include b.template with block=b %}`.
- CTA با `resolve_cta(action)`:
```python
CTA = {
    "resume": lambda: reverse("website:resume"),
    "phone": lambda: "tel:" + settings.COMPANY_CONTACT["office_phone"]["tel"],
    "login": lambda: reverse("accounts:login"),
    "products": lambda: reverse("catalog:item_list"),
    "services": lambda: reverse("catalog:service_list"),
    "articles": lambda: reverse("website:articles"),
}
```
- اسلات‌ها (همه با کش موجود):
```python
def slot_data(name):
    if name == "services":
        return {"cards": showcase.slider("service"), "all_url": reverse("catalog:service_list")}
    if name == "products":
        return {
            "cards": showcase.slider("item")[:8],
            "all_url": reverse("catalog:item_list"),
        }  # + دکمه‌ی «نمایش همه محصولات»
    if name == "articles":
        return {
            "articles": latest_articles(3),
            "all_url": reverse("website:articles"),
        }  # کش با website.cache
    if name == "contact":
        return {"contact": settings.COMPANY_CONTACT}
```
- اسلایدر: partial موجود `catalog/partials/slider.html` را بخوان و اگر به کاربر واردشده تکیه دارد اصلاحش کن. برای دکمه‌های قبلی/بعدی `static/js/site_slider.js` (scroll-snap، بدون کتابخانه) بنویس و در `input.css` با `@source` ثبتش کن.
- هر عکس: `srcset` از variantها، `sizes`، `width/height`، `alt`. تصویر hero با `fetchpriority="high"` و بقیه lazy.

**سئو:**
- در `extra_head`: `<title>`، description، `canonical` (`SITE_BASE_URL + "/"`)، OG (`og:title/description/image/type=website/locale=fa_IR`)، `twitter:card`.
- JSON-LD شامل `Organization` (نام، url، لوگوی `icons/icon-512.png`، تلفن از `COMPANY_CONTACT` به فرم `+98…`) و `WebSite`، و اگر بلوک faq هست `FAQPage`. خروجی امن:
```python
payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
```
- ساختار HTML معنایی: یک h1 فقط در hero، `<section aria-labelledby>`، `<details>` برای faq.
- `robots.txt` و sitemap در این فاز نیست.

**preview:** `landing_preview` با token در `/landing-preview/<token>/`. هدر `X-Robots-Tag: noindex`، `meta robots noindex`، `Cache-Control: no-store`، نوار بالای صفحه با «پیش‌نمایش منتشرنشده». انقضا ۲۴ ساعت. خروجی `landing/preview/` همان URL مطلق است.

**پیش‌فرض:** اگر release زنده‌ای نیست، `DEFAULT_DOC` (hero ساده + چهار اسلات) رندر شود تا سایت قبل از اولین push خالی نماند.

**`home_view`:** ابتدا بخوانش. تغییر کوچک:
```python
def home_view(request):
    if not request.user.is_authenticated or request.GET.get("landing") == "1":
        from website.views_public import landing

        return landing(request)
    ...  # رفتار فعلی برای کاربر واردشده بدون تغییر
```
**کاتالوگ عمومی:** `@login_required` را از شش view لیست و جزئیات در `catalog/views_public.py` بردار. `manage` و بقیه محافظت‌شده می‌مانند. چون `scope_for(AnonymousUser)` مقدار `"pub"` می‌دهد، فقط `show_to_clients=True` دیده می‌شود. قالب‌های `catalog/*` را برای کاربر ناشناس بررسی کن (`nav_url`، `caps` و …) و هدر `header` عمومی را به آن‌ها بده. با تست render ناشناس ثابتش کن.

✔ تمام وقتی: برای هر نوع بلوک تست render، تست XSS (`<script>` و `onerror` در `*_html`)، تست SEO (title، canonical، JSON-LD)، preview و انقضا، `/` ناشناس ← لندینگ و واردشده ← داشبورد، کاتالوگ برای ناشناس فقط موارد منتشرشده.

### FB-6 — رونویسی صوت
**مدل:** فیلدهای جدید `StageEvent` (migration فقط افزودنی):
```python
transcript_status = models.CharField(
    max_length=10, blank=True, default=""
)  # "" | pending | done | failed
transcript_text = models.TextField(blank=True)
transcript_error = models.CharField(max_length=200, blank=True)
transcript_requested_at = models.DateTimeField(null=True, blank=True)
transcript_done_at = models.DateTimeField(null=True, blank=True)
```
**کلاینت** `utils/ai_client.py` با `requests` (نصب‌شده است، httpx ندارید):
```python
class AITransient(Exception): ...


class AIPermanent(Exception): ...


def transcribe(fileobj, filename, language="fa") -> dict:
    base, token = settings.AI_API_BASE_URL, settings.AI_TRANSCRIBE_TOKEN
    if not (base and token):
        raise AIPermanent("رونویسی تنظیم نشده")
    try:
        r = requests.post(
            f"{base}/api/transcribe/",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (filename, fileobj, "application/octet-stream")},
            data={"language": language},
            timeout=(5, 200),
        )
    except requests.RequestException as exc:
        raise AITransient(type(exc).__name__)
    if r.status_code == 200:
        return r.json()
    if r.status_code in (429, 500, 502, 503, 504):
        raise AITransient(f"HTTP {r.status_code}")
    raise AIPermanent(f"HTTP {r.status_code}: {r.text[:120]}")  # توکن و جزئیات بلند هرگز
```
**signal** (در `projects/signals.py`، و import در `ProjectsConfig.ready`). شکست `.delay` نباید تکمیل مرحله را بشکند:
```python
@receiver(post_save, sender=StageEvent)
def queue_voice_transcript(sender, instance, created, raw=False, **kw):
    if raw or not created or not instance.voice or not settings.AI_TRANSCRIBE_TOKEN:
        return
    StageEvent.objects.filter(pk=instance.pk).update(
        transcript_status="pending", transcript_requested_at=timezone.now()
    )

    def go():
        try:
            transcribe_stage_voice.delay(instance.pk)
        except Exception:
            logger.exception("transcribe enqueue failed; sweep will retry")

    transaction.on_commit(go)
```
**تسک** (`projects/celery_tasks.py`، فایل با همین نام autodiscover می‌شود):
```python
@shared_task(
    bind=True,
    name="projects.transcribe_stage_voice",
    ignore_result=True,
    max_retries=3,
    soft_time_limit=240,
    time_limit=270,
)
def transcribe_stage_voice(self, event_id):
    ev = StageEvent.objects.filter(pk=event_id).exclude(voice="").first()
    if ev is None or ev.transcript_status == "done":
        return
    try:
        with ev.voice.open("rb") as fh:
            data = ai_client.transcribe(fh, os.path.basename(ev.voice.name))
    except ai_client.AITransient as exc:
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=30 * 2**self.request.retries)
        return _mark(ev.pk, "failed", error=str(exc))
    except (ai_client.AIPermanent, OSError) as exc:
        return _mark(ev.pk, "failed", error=str(exc))
    _mark(ev.pk, "done", text=(data.get("text") or "").strip())
```
`_mark` فقط با `.update()` می‌نویسد، تا signal دوباره راه نیفتد (`post_save` با `created=False` اصلاً کاری نمی‌کند، ولی این هم ساده‌تر است).

**sweep:** تسک بدون ریتری `projects.sweep_pending_transcripts` هر ۱۰ دقیقه در beat. رویدادهای `pending` با `transcript_requested_at` قدیمی‌تر از ۱۵ دقیقه (حداکثر ۲۰ تا) را دوباره می‌فرستد. دلیلش: `CELERY_TASK_ACKS_LATE=False` و ریستارت worker هنگام دیپلوی.

**دستور backfill:** `transcribe_pending_voices [--limit 50]` برای رویدادهای قدیمی با صدا و status خالی (تازه‌ترین‌ها اول، با countdown پله‌ای).

**مجوز و endpoint:** در `projects/ops.py` تابع `can_view_project_internals(user, project)` را بنویس: مدیر/حسابدار (`final_review.view`)، superuser، ثبت‌کننده، تکنسین‌های اختصاصی و participants و مسئول یا کاندیدای یکی از مراحل. همان را در `_render_staff_project_view` به‌جای شرط inline بگذار (رفتار یکسان، تست‌های فعلی سبز). دو view جدید در `projects/views_ops.py`:
- `GET staff/stage-events/<id>/transcript/` ← partial (برای polling).
- `POST .../retry/` فقط با `accounting.access`: وضعیت را `pending` می‌کند و تسک را می‌فرستد.
- هر دو را در navigation ثبت کن. مشتری و پرتال ۴۰۴ می‌گیرند.

**UI:** partial `templates/projects/partials/voice_ai.html`:
```django
{% load custom_tags %}
<div id="vt-{{ ev.pk }}" class="mt-1"
     {% if ev.transcript_status == 'pending' %}hx-get="{% url 'projects:voice_transcript' ev.pk %}" hx-trigger="every 5s" hx-swap="outerHTML"{% endif %}>
  {% if ev.transcript_status == 'done' %}
  <details>
    <summary class="btn btn-soft btn-xs">{% icon "sparkles" "w-4 h-4" %} AI</summary>
    <div class="fb-inset mt-1 text-xs leading-relaxed whitespace-pre-line" dir="auto">{{ ev.transcript_text }}</div>
    <p class="fb-hint mt-1">این متن را هوش مصنوعی از روی صدا نوشته و ممکن است اشتباه داشته باشد.</p>
  </details>
  {% elif ev.transcript_status == 'pending' %}
  <span class="fb-badge fb-badge-info"><span class="loading loading-spinner loading-xs"></span> در حال تبدیل به متن</span>
  {% elif ev.transcript_status == 'failed' %}
  <span class="fb-badge fb-badge-error">تبدیل به متن ناموفق بود</span>
  {% if caps.accounting_access %}<button class="btn btn-ghost btn-xs" hx-post="{% url 'projects:voice_transcript_retry' ev.pk %}" hx-target="#vt-{{ ev.pk }}" hx-swap="outerHTML">تلاش دوباره</button>{% endif %}
  {% endif %}
</div>
```
- بلافاصله بعد از هر `data-voice-player` این را بگذار: `{% include "projects/partials/voice_ai.html" with ev=ev %}`.
- جاها: `final_review.html` (جایی که `{% if ev.voice %}<div data-voice-player …></div>{% endif %}` هست) و همه‌ی رخدادهای `ev.voice` در `staff_project_overview.html` و partialهای `projects/partials/*`. با `grep -rn "data-voice-player\|\.voice" templates/projects` پیدایشان کن.
- آیکون `sparkles` اگر در sprite نیست، با روش `docs/ICONS.md` اضافه کن.
- متن رونویسی هرگز به‌جز برای کارکنان مجاز نمایش داده نشود و جایی در پرتال مشتری نیاید.

✔ تمام وقتی: تست signal (روشن و خاموش بودن توکن)، تسک (موفق، retry، شکست دائمی)، sweep، مجوز endpoint (مدیر، حسابدار، تکنسین بی‌ربط، مشتری)، رندر partial در هر چهار وضعیت، backfill.

### FB-7 — استقرار FB
- `deploy/nginx.conf`: سه location اضافه کن (دستی روی سرور اعمال می‌شود).
```nginx
location /pub/ {
    alias /var/www/farabakhsh/app/media/public/;
    expires 1y;
    add_header Cache-Control "public, max-age=31536000, immutable";
    add_header X-Content-Type-Options nosniff;
}
location /_pubfile/ { internal; alias /var/www/farabakhsh/app/media/public/; }
location /api/content/ {
    client_max_body_size 320m;
    proxy_read_timeout 300s;
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
}
```
- `deploy/farabakhsh-celery-ai.service`: کپی سرویس celery فعلی با `ExecStart=... celery -A config worker -Q ai -n ai@%h --concurrency=1 --max-tasks-per-child=50`. (بدون `-n` نام نودها تداخل می‌کند.)
- `deploy/update.sh`: نصب و enable و restart همین سرویس را کنار بقیه اضافه کن و در حلقه‌ی سلامت `systemctl is-active farabakhsh-celery-ai` را چک کن.
- `README.md`: جدول اپ‌ها، بخش «همگام‌سازی با تولید محتوا»، `.env`ها، دستورهای `transcribe_pending_voices` و `prune_public_media`، و مراحل دستی nginx.
- `docs/DESIGN_SYSTEM.md` قوانین ۶۰ تا ۶۴:
  - ۶۰: محتوای عمومی فقط با API همگام‌سازی نوشته می‌شود.
  - ۶۱: رسانه‌ی عمومی فقط در `PUBLIC_MEDIA_ROOT` با نام sha و استثنای صریح قانون ۵۲.
  - ۶۲: HTML بیرونی همیشه با nh3 پاک می‌شود و `|safe` فقط روی خروجی پاک‌شده است.
  - ۶۳: صفحه‌های عمومی از بلوک `header` عمومی استفاده می‌کنند و preview همیشه `noindex` است.
  - ۶۴: رونویسی AI همیشه برچسب AI و هشدار دارد و هرگز در پرتال مشتری نیست.

### FB-8 — تست‌ها
به همان نام‌هایی که در «✔ تمام وقتی»ها آمد. علاوه بر آن: تست احراز هویت API (۴۰۴ با توکن خالی، ۴۰۱ اشتباه)، `PUT` با sha اشتباه و نوع جعلی (فایل PNG با پسوند pdf و برعکس)، سقف حجم، idempotent بودن، `prune_public_media --dry-run`. این تست‌ها `python manage.py test` را پشت CI سبز نگه می‌دارند. `makemigrations --check` هم سبز بماند.

---

## ۴. بخش AI (تولید محتوا)

### AI-1 — رونویسی با webm
- Chrome صدا را webm، Firefox ogg و Safari m4a ضبط می‌کند. `_voice_ext` در FB هر سه را نگه می‌دارد، ولی `transcript.FORMATS` در AI `.webm` ندارد و `/api/transcribe/` رد می‌کند.
- `apps/workflows/transcript.py`: `".webm": "webm"` را به `FORMATS` اضافه کن. (پنل آپلود دست‌نخورده می‌ماند، چون `.webm` اول در شاخه‌ی ویدیو می‌افتد.)
- `apps/llm/seed.py`: پروفایل `transcript` را `["whisper-1", "gemini-3-5-flash-lite"]` کن. Whisper فایل webm را می‌پذیرد (`UPLOAD_EXT`) و router اگر Whisper نتواند، به Gemini می‌رود.
- تست: `/api/transcribe/` با فایل `.webm` ← ۲۰۰ و روتر مرحله‌ی Whisper را برای webm انتخاب می‌کند (با stub `generate`).
- در `STATUS.md` ثبت کن که Gemini رسمی webm را پشتیبانی نمی‌کند و رونویسی webm به Whisper وابسته است. `doctor` اگر پروفایل `transcript` کلید Whisper نداشت WARN بدهد.

### AI-2 — تنظیمات production
- `config/settings.py`:
```python
STATIC_ROOT = BASE_DIR / "staticfiles"
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)
FARABAKHSH_BASE_URL = env("FARABAKHSH_BASE_URL", default="").strip().rstrip("/")
FARABAKHSH_SYNC_TOKEN = env("FARABAKHSH_SYNC_TOKEN", default="").strip()
CELERY_TASK_ROUTES = {"sync.*": {"queue": "site"}}
CELERY_BEAT_SCHEDULE["sync-tick"] = {"task": "sync.tick", "schedule": 120.0}
```
- `pyproject.toml`: وابستگی‌های `nh3` و `"gunicorn>=23; sys_platform != 'win32'"`. `uv.lock` را commit کن.
- `.env.example`: `CSRF_TRUSTED_ORIGINS`، `FARABAKHSH_BASE_URL`، `FARABAKHSH_SYNC_TOKEN`، `PLAYWRIGHT_BROWSERS_PATH`، و توضیح اینکه `REDIS_URL` روی سرور مشترک باید `…/2` باشد (db صفر و یک را فرابخش می‌گیرد).
- `Makefile`: هدف `worker-site` (`celery -A config worker -Q site -P threads -c 2 -l info`، روی ویندوز `-P solo`).
- دستور `apps/core/management/commands/active_work.py`: فقط یک عدد چاپ می‌کند. تعداد `Run`هایی با `busy=True` یا وضعیت `queued/running` که workflow آن‌ها `leads` نیست.
- `apps/panel/setup.py` و `doctor`: WARN اگر `FARABAKHSH_*` تنظیم نیست یا `PUBLIC_BASE_URL` خالی است.

### AI-3 — هسته‌ی sync
اپ `apps/sync` (ثبت در `INSTALLED_APPS`، `label="sync"`).

**client** (`client.py`):
```python
class SyncError(Exception):
    # kind: config | auth | disabled | validation | missing_media | server | network | timeout | gone
    def __init__(self, kind, message="", *, status=None, payload=None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message, self.status, self.payload = kind, message, status, payload


class FarabakhshClient:
    def __init__(self, base, token):
        if not (base and token):
            raise SyncError("config", "FARABAKHSH_BASE_URL / FARABAKHSH_SYNC_TOKEN تنظیم نشده")
        self.http = httpx.Client(
            base_url=f"{base}/api/content/",
            headers={"Authorization": f"Bearer {token}"},
            timeout=httpx.Timeout(60, read=300),
        )

    def put_media(self, item):  # item: path, sha256, ext, mime, size
        def body():
            with open(item.path, "rb") as fh:
                yield from iter(lambda: fh.read(1 << 20), b"")

        r = self.http.put(
            f"media/{item.sha256}.{item.ext}",
            content=body(),
            headers={"Content-Type": item.mime, "Content-Length": str(item.size)},
        )  # بدون chunked
        self._check(r)
```
- نگاشت خطا: ۴۰۱ و ۴۰۳ ← `auth`، ۴۰۴ ← `disabled` («API فرابخش خاموش است یا فرابخش هنوز به‌روز نشده»)، ۴۰۹ ← `missing_media` با payload، ۴۰۰/۴۱۳/۴۱۵ ← `validation`، ۵xx ← `server`، خطای شبکه و timeout. متن خطا از `router.scrub` و `guards.safe_error` عبور کند و توکن هرگز در پیام نباشد.
- `ping()` باید `schema_version == 1` را تایید کند.

**مدل** `SyncRecord(kind resume|landing|article, key, wanted_sha, content_sha, status idle|pending|running|done|failed|disabled, attempts, fatal bool, next_attempt_at, started_at, pushed_at, last_error, remote_url, meta JSON)` با `unique(kind, key)`.

**تسک‌ها** (`tasks.py`، صف `site`):
- `sync.run(record_id)`: claim اتمیک با `filter(pk, status__in=[pending, failed]).update(status=running)`. dispatch بر اساس kind. موفق ← `done` و `content_sha=wanted_sha`. خطای قابل تکرار (شبکه، ۵xx، timeout) ← `failed` با backoff `min(30·2^attempts, 3600)` ثانیه. خطای دائمی (`auth`، `validation`، `disabled`، `gone`) ← `fatal=True` و بدون تلاش خودکار.
- `sync.tick` (هر ۲ دقیقه): رکوردهای `pending/failed` غیرfatal با `next_attempt_at ≤ now` و `attempts < 12` را می‌فرستد و رکوردهای `running` قدیمی‌تر از ۳۰ دقیقه را به `pending` برمی‌گرداند.
- `enqueue(kind, key, wanted_sha, meta)`: upsert، وضعیت `pending` (یا `disabled` اگر توکن تنظیم نیست) و `transaction.on_commit(lambda: run.delay(pk))`. در تست‌ها از `captureOnCommitCallbacks` استفاده کن.
- دستور `site_sync_all`: رزومه‌ی منتشرشده، لندینگ منتشرشده و همه‌ی مقاله‌های منتشرشده را enqueue می‌کند. (اولین همگام‌سازی روی production با آن یا دکمه‌ی پنل انجام می‌شود.)

**تصویر variant** (`media.py`): `MediaItem(path, sha256, ext, mime, size)`، تابع `webp_variants(image_path, widths=(640, 1280, 1920)) -> list[...]` با Pillow (`quality=80، method=6`، فقط کوچک‌کردن و نه بزرگ‌کردن) و cache در `media/sync/variants/<sha>-<w>.webp`. برای PNG با شفافیت هم WebP با alpha بساز. خروجی شامل `w`، `h` و `sha256` هر variant است.

**صفحه‌ی «سایت فرابخش»** (`apps/panel/views_site.py` و `templates/panel/site.html`، مسیر `/panel/site/`، آیتم منو در گروه «ابزار»):
- دکمه‌ی «تست اتصال» (`ping` و نمایش `features` و `schema_version`).
- جدول وضعیت همه‌ی `SyncRecord`ها با وضعیت، آخرین خطا و دکمه‌ی «تلاش دوباره».
- دکمه‌ی «ارسال همه‌ی منتشرشده‌ها».
- `apps/panel/labels.py`: متن‌های فارسی خطاهای sync.

✔ تمام وقتی: تست client با `httpx.MockTransport` (همه‌ی نگاشت خطاها، `Content-Length` درست، استریم)، تست backoff و fatal، تست tick، تست claim همزمان.

### AI-4 — رزومه
**۱) کاهش حجم PDF** (`apps/resume/kit.py`):
```python
PRINT_MAX_SIDE, PRINT_QUALITY = 1600, 82


def print_copy(path: Path) -> Path:
    """نسخه‌ی کوچک‌تر فقط برای PDF (کتابخانه همان اصل را نگه می‌دارد). نام فایل کتابخانه content-addressed است."""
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
```
- در `render_pdf`: `images = {k: print_copy(p) for k, p in images.items()}` قبل از `build_html`. (`work_dir()` در ریشه‌های مجاز `chromium_pdf` هست.)
- قبل از نوشتن PDF نهایی `writer.compress_identical_objects(remove_identicals=True, remove_orphans=True)` را بزن (فونت‌های تکراری جلد و بدنه یکی می‌شوند).
- `RENDER_REV = 2` (قانون ۵۷: چون خروجی عوض می‌شود). `md2pdf/` را **دست نزن**. `GUIDE` عوض نمی‌شود، چون رفتار قابل‌مشاهده برای ایجنت همان است.
- حجم PDF رزومه‌ی نمونه را قبل و بعد اندازه بگیر و در `STATUS.md` ثبت کن. هدف نزدیک به ۱.۵MB یا کمتر است. اگر نشد، دلیل و بهترین عدد را بنویس.

**۲) امن‌سازی همزمانی** (`service.py`): وب (پیش‌نمایش) و worker (sync) ممکن است یک `key` را هم‌زمان بسازند. در `_pdf` از نام tmp یکتا (`uuid`) استفاده کن و در `_rasterize` به‌جای `rmtree(out)` از «اگر out هست، tmp را دور بریز» استفاده کن:
```python
tmp = out.with_name(f"{out.name}.{uuid.uuid4().hex[:8]}.tmp")
...  # ساخت داخل tmp
try:
    tmp.replace(out)  # اگر out همان لحظه ساخته شده باشد OSError می‌دهد
except OSError:
    shutil.rmtree(tmp, ignore_errors=True)
```
**۳) public bundle** (`service.py`):
```python
PUBLIC_SCALE, PUBLIC_Q, PUBLIC_THUMB_W = 2.0, 80, 420


def public_bundle(version, theme) -> dict:
    """{pdf:{path,sha256,size}, thumb:{…,w,h}, pages:[{path,sha256,size,w,h}]}؛ ساخت یک‌بار برای هر کلید، روی دیسک کش."""
    key = cache_key(version, theme)
    out = kit.public_dir() / key  # media/resume/public/<key>/
    with _lock(key):
        if not (out / "bundle.json").is_file():
            _rasterize_public(
                _pdf(version, theme, key), out
            )  # صفحه‌ها WebP، thumb، bundle.json آخر نوشته می‌شود
        return _read_bundle(out, pdf=_pdf(version, theme, key))
```
- `_rasterize_public`: مثل `_rasterize` با pypdfium2 و `im.save(path, "WEBP", quality=PUBLIC_Q, method=6)`. shaها را همان‌جا حساب کن و `prune_cache` پوشه‌ی public را هم پاک کند. اگر `PUBLIC_SCALE` و `PUBLIC_Q` عوض شد، پوشه‌ی public باید پاک شود (در `CLAUDE.md` بنویس).

**۴) push** (`apps/sync/resume_push.py`):
```python
def push_resume(rec):
    v = service.published()
    if v is None:
        raise Skip("نسخه‌ی منتشرشده‌ای نیست")
    client = FarabakhshClient.from_settings()
    themes, items = {}, []
    for tid, meta in kit.THEMES.items():
        b = service.public_bundle(v, tid)
        themes[tid] = {"name": meta["name"], "pdf": {...}, "thumb": {...}, "pages": [...]}
        items += media_items(b)
    missing = client.missing(items)
    for it in items:
        if it.sha256 in missing:
            client.put_media(it)
    return client.post_json("resume/", {"version_sha": v.sha256, "version_number": v.number, "title": …,
                                        "subtitle": …, "default_theme": service.default_theme(), "themes": themes, …})
```
اگر پاسخ ۴۰۹ `missing_media` آمد، یک‌بار فقط همان‌ها را دوباره بفرست.

**۵) تریگرها و UI** (`views_resume.py`):
- بعد از `service.publish` موفق و بعد از `resume_theme` موفق ← `sync.enqueue("resume", "resume", wanted_sha)`.
- view تازه‌ی `resume_sync_now` (POST).
- partial تازه‌ی `_resume_sync.html` بالای `_resume_main.html` با نوار وضعیت (✓ نسخه‌ی N در سایت، در صف، ناموفق با دلیل و دکمه‌ی تلاش دوباره، یا «همگام‌سازی تنظیم نشده»). این partial را در پاسخ OOB هم رفرش کن.

✔ تمام وقتی: تست public bundle (ابعاد، WebP، sha)، تست push با client جعلی (فقط ناموجودها آپلود می‌شوند، ۴۰۹ دوباره‌کاری، commit)، تست تریگر بعد از publish و تغییر قالب، تست همزمانی دو ساخت، تست `print_copy`.

### AI-5 — مقاله
- `apps/sync/articles.py`:
  - `external_id = sha1(f"{run_id}:{rel}")[:16]`.
  - `state(run, rel)` متن md و رسانه‌های محلی را می‌خواند (`articles.refs` و `articles.local`) و `content_sha` می‌دهد.
  - `to_site_html` متن را با `MarkdownIt("commonmark", {"html": True, "linkify": True}).enable("table")` به HTML برمی‌گرداند، h1 ابتدایی را حذف می‌کند و باقی h1ها را h2 می‌کند، و با nh3 پاک می‌کند.
- بازنویسی رسانه با `attribute_filter` (همین قرارداد placeholder):
```python
def _rewrite(tag, attr, value):
    if attr in ("src", "poster"):
        item = media_for(
            value
        )  # مسیر محلی workspace ← MediaItem (تصویر ← variant 1280 WebP، ویدیو ← خود فایل)
        return f"media/{item.sha256}.{item.ext}" if item else None  # URL بیرونی ممنوع است
    return value


html = nh3.clean(
    raw,
    tags=TAGS,
    attributes=ATTRS,
    url_schemes={"http", "https", "mailto"},
    attribute_filter=_rewrite,
)
```
  (`TAGS` و `ATTRS` همان مجموعه‌ی FB-4 است. نسخه‌ی nh3 را بررسی کن که `attribute_filter` دارد.)
- `problems(...)` (مانع انتشار): تصویر بدون `alt`، رسانه‌ی ناموجود، تیتر نداشتن (`# `)، ویدیوی بیش از ۳۰۰MB.
- `cover`: همان قاعده‌ی `articles.meta` (اولین تصویر محلی). تصویر شاخص هم variant می‌شود.
- push (`article_push.py`): `missing` ← `put_media` ← `POST articles/`. `remote_url` در `SyncRecord` ثبت شود. اگر workspace پروژه دیگر نیست، `SyncError("gone")` (fatal).
- `unpublish`: `POST articles/<external_id>/unpublish/` و وضعیت رکورد `idle` با meta `unpublished`.

**UI:** (`views_site.py`)
- `apps/panel/tree.py`: برای آیتم‌های مقاله وضعیت سایت را اضافه کن («در سایت»، «منتظر ارسال»، «نیاز به به‌روزرسانی» با مقایسه‌ی `content_sha`) و در `_tree.html` یک chip نشان بده.
- `_preview.html` برای مقاله‌ی `article` دکمه‌ی «انتشار در سایت» (مودال تایید با فهرست `problems`) و در صورت انتشار قبلی «به‌روزرسانی در سایت» و «برداشتن از سایت».
- سه view با `@staff` و `@require_POST` (به‌جز مودال): `article_publish_modal`، `article_publish`، `article_unpublish`. **هیچ ابزاری برای ایجنت اضافه نشود.**

✔ تمام وقتی: تست sanitization (script، iframe، onerror، `javascript:`)، بازنویسی رسانه، سخت‌گیری alt، تغییر وضعیت درخت بعد از ویرایش مقاله، idempotent بودن push، برداشتن از سایت.

### AI-6 — لندینگ
**ساختار:** اپ `apps/landing` را با کپی ساختاری از `apps/resume` بساز، **بدون** abstraction مشترک تازه (قانون ۵۳):
- `LandingVersion` (همان فیلدها و قیدهای یک draft و یک published) و `LandingSettings(last_number)`.
- `service.py`: `create_draft`، `publish`، `reject`، `restore`، `delete_version`، `save_manual`، `starter`، `prepare`، `finish`، `new_chat`، `delete_chat`.
- `agent.py`: `GUIDE`، ابزارها، `turn()`.
- بدون قالب و PDF.
- فایل کاری ایجنت `landing/landing.md` و `Run(workflow="landing")`.

**کتابخانه‌ی تصویر مشترک:**
- `resume.service.image_usage()` باید نسخه‌های لندینگ را هم بشمارد (import تنبل برای دوری از چرخه) و برچسب بدهد: «رزومه ۳»، «لندینگ ۲».
- `_resume_images.html`: «در نسخه‌ی …» ← «استفاده‌شده در: …».
- `_drop_image` و `sync_run` برای `workflow in ("resume", "landing")` کار کنند.
- `chat_busy()` و `ensure_idle()` هر دو workflow را ببینند.
- لندینگ از `resume.service.sync_run/import_used/known_for_run/add_image/delete_image` استفاده کند و کد تکراری ننویسد.

**قالب Markdown لندینگ (قرارداد، `kit.py` و `GUIDE` باید یکی باشند):**
```markdown
---
title: "فرابخش تهویه | طراحی و اجرای تهویه مطبوع و کانال‌کشی"
description: "توضیح ۷۰ تا ۱۶۰ نویسه‌ای برای نتایج جست‌وجو"
keywords: ["تهویه مطبوع", "کانال‌کشی"]
og_image: img_ab12cd34
---

::: hero image=img_ab12cd34
# تیتر اصلی (فقط یک h1 در کل صفحه)
یک یا دو جمله‌ی زیرعنوان

[مشاهده رزومه شرکت](cta:resume) [تماس با ما](cta:phone)
:::

::: slot services heading="خدمات ما"
:::

::: features
## چرا فرابخش
- ruler | اندازه‌گیری دقیق | یک جمله
- factory | ساخت در کارگاه | یک جمله
- truck | ارسال و نصب | یک جمله
:::

::: slot products heading="محصولات"
:::

::: steps
## مراحل همکاری
- بازدید | یک جمله
- پیش‌فاکتور | یک جمله
- اجرا | یک جمله
:::

::: slot articles
:::

::: faq
## پرسش‌های متداول
### سوال اول؟
پاسخ کوتاه.
:::

::: cta
## پروژه‌ی خود را با ما در میان بگذارید
[تماس با ما](cta:phone) [مشاهده رزومه](cta:resume)
:::

::: slot contact
:::
```
- بلوک‌ها: `hero, section, features, stats, steps, gallery, faq, cta, slot` و تو در تو ممنوع است.
- آیتم `features` به شکل `icon | عنوان | متن` (آیکون اختیاری)، `stats` به شکل `مقدار | برچسب`، `steps` به شکل `عنوان | متن`.
- `faq`: هر `###` یک سوال و متن بعدش پاسخ است.
- `gallery`: خط‌های `![alt](img_xxxxxxxx "کپشن")`.
- پارامتر روی خط باز کردن بلوک با `key=value` و shlex.

**`kit.py`:**
```python
NAMES = ("hero", "section", "features", "stats", "steps", "gallery", "faq", "cta", "slot")


def _md() -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
    for n in NAMES:
        md.use(container_plugin, name=n, marker=":")  # mdit_py_plugins.container (وابستگی موجود)
    return md


def parse(
    text,
) -> LandingDoc:  # pydantic: Seo + list[Block]؛ هر بلوک تابع _parse_<type>(info, inner_tokens)
    meta, body = resume_kit.split_frontmatter(text)  # ValueError فارسی برای front matter خراب
    ...  # گروه‌بندی توکن‌های سطح بالا: container_<name>_open … close
    # tok.info = "hero image=img_x" ← shlex.split ← پارامترها
```
- **lint (`kit.lint(text, known_ids)`، همه با پیام فارسی و حداکثر ۲۰ مورد):**
  - کلیدهای front matter: `title` ≤ ۷۰ نویسه، `description` بین ۷۰ و ۱۶۰، `keywords` حداکثر ۸، `og_image` موجود در کتابخانه.
  - بلوک اول `hero` و فقط یکی. دقیقاً یک `#`، فقط داخل hero.
  - چهار اسلات (`services`، `products`، `articles`، `contact`) هر کدام دقیقاً یک بار و بدون محتوای داخلی.
  - حداقل یک `cta:resume` و یک `cta:phone` در کل صفحه. `cta:` فقط در hero و cta و حداکثر ۳ دکمه در بلوک. هدف `cta:` ناشناخته رد می‌شود.
  - تصویر فقط شناسه‌ی `img_…` موجود از نوع raster. هر تصویر `alt` ≥ ۳ نویسه. gallery بین ۳ و ۸ تصویر.
  - HTML خام، `#` خارج hero، لینک با پروتکل غیر `http/https/mailto/tel` و `/` ممنوع.
  - تعداد آیتم‌ها: features بین ۳ و ۸، stats بین ۲ و ۴، steps بین ۳ و ۷، faq بین ۳ و ۱۰. سقف ۱۶ بلوک.
  - آیکون فقط از `ICONS` (همان فهرست FB-5).
  - طول تیتر hero ≤ ۸۰ و زیرعنوان ≤ ۲۰۰.
  - هشدار برای `ي`/`ك` عربی.
- `to_site_doc(parsed, library) -> (doc_json, media_items)`:
  - متن‌های inline را با `renderInline` و nh3 (`{p, br, strong, em, a, ul, ol, li, blockquote, h3}`) به `*_html` تبدیل می‌کند.
  - هر `img_…` را از `ResumeImage` (`sha256`، مسیر، ابعاد) می‌گیرد و `webp_variants` می‌سازد.
  - `cta:` ها را به `ctas` تبدیل می‌کند.

**`GUIDE` ایجنت:** مثل `resume/agent.GUIDE` ولی برای لندینگ. بخش‌های لازم: نقش و مخاطب (مالک ساختمان، پیمانکار، مدیر پروژه‌ی تأسیسات)، «هرگز واقعیت اختراع نکن»، چرخه‌ی کار با نسخه‌ها و draft (کپی از resume)، گرامر بالا، قوانین سئو (title شامل برند و کلمه‌ی اصلی، description جذاب، یک h1، alt همه‌ی تصاویر، پرسش‌های متداول واقعی و مفید، کلمات کلیدی طبیعی)، پیشنهاد ترتیب (hero ← اعتماد/آمار ← خدمات ← چرا ما ← محصولات ← مراحل ← گالری ← مقالات ← سوالات ← CTA ← تماس)، قوانین تصویر (landscape، hero تقریباً ۱۶:۹، سوژه در مرکز)، فارسی‌نویسی (همان بخش resume). **تست سازگاری:** هر نام بلوک و هر `action` و هر آیکون در `kit` باید در `GUIDE` آمده باشد و بالعکس.

**ابزارهای ایجنت:** `fs_*` فقط روی `landing/landing.md` با lint هنگام نوشتن (مثل `with_resume_lint`)، `landing_versions`، `ask_image_agent` (thread `landing-image` و نقش `landing_image`)، ابزارهای ورودی (`INPUT_TOOLS` بدون `web_research`)، `look`، `view_image`، `list_assets`، و ابزار تازه‌ی فقط‌خواندنی **`site_overview`** که `GET overview/` را صدا می‌زند و نام خدمات، دسته‌های کالا، عنوان مقاله‌ها و تماس را برمی‌گرداند (برای نوشتن متن بر پایه‌ی واقعیت). اگر sync تنظیم نیست پیام روشن بدهد.

**یکپارچگی در پروژه** (همه با grep روی `"resume"` پیدا و تکمیل شوند):
- `apps/llm/seed.py`: پروفایل `landing`. `apps/panel/labels.py`: `PROFILE_LABELS`، `PROFILE_ORDER`، `AGENT_LABELS` (`landing`، `landing-image`).
- `apps/workflows/workspace.py`: `SCOPES["landing"] = {"read": ["assets/", "landing/", "notes/"], "write": ["landing/"]}`.
- `apps/workflows/skill_runtime.py`: نقش‌های `landing` و `landing_image`.
- `apps/workflows/orchestrator_chat.run_turn`: شاخه‌ی لندینگ (مثل `is_resume`) و متن `step`.
- `apps/panel/flow.py::composer_state` و `views.py::_workspace_ctx` (`has_composer`) و `run_chat` (نام agent برای cache): `landing` هم اضافه شود.
- `_composer.html`، `_run_head.html` (لینک «صفحه‌ی لندینگ»)، `_nav.html` (آیتم «لندینگ»).
- URL و viewها در `apps/panel/views_landing.py` و `urls.py`، صفحه‌ی `/panel/landing/` با `landing.html` و partialهای `_landing_main`، `_landing_editor`، `_landing_chats` (کپی ساختاری از resume). کتابخانه‌ی تصویر همان partial موجود است.
- تایید و انتشار فقط وقتی `busy` نیست (مثل resume). بعد از `publish` ← `sync.enqueue("landing", "landing", sha)`.
- دکمه‌ی «پیش‌نمایش در سایت» برای هر نسخه: `landing_push.preview(version)` رسانه‌ها را آپلود می‌کند، `POST landing/preview/` را می‌زند و URL را در toast یا لینک باز می‌کند (تب جدید).
- `delete_chat`، `ensure_seed` ندارد (شروع از `starter()` که همان نمونه‌ی بالا و lint-clean است).

✔ تمام وقتی: تست‌های `kit` (parse هر بلوک، هر قانون lint، `to_site_doc` شامل variantها)، تست سازگاری GUIDE، تست service (immutable، یک draft و یک published، شماره‌ی تکراری ندارد، usage تصویر مشترک)، تست push با client جعلی، تست یکپارچگی پنل (صفحه‌ی `/panel/landing/` و ساخت گفتگو).

### AI-7 — پوشه‌ی `deploy/`
فایل‌ها (همه LF و اجرایی):
- `deploy/slidegen.service`:
```ini
[Unit]
Description=Slidegen web (content creator)
After=network.target postgresql.service redis-server.service
[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/slidegen/app
Environment=PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers PYTHONUTF8=1
ExecStart=/var/www/slidegen/app/.venv/bin/gunicorn config.wsgi:application --workers 1 --threads 8 --timeout 330 --graceful-timeout 30 --bind 127.0.0.1:8001
Restart=always
RestartSec=3
TimeoutStopSec=40
[Install]
WantedBy=multi-user.target
```
  (**`--workers 1` اجباری است**؛ دلیلش را در کامنت بنویس.)
- `deploy/slidegen-celery.service`: worker صف `leads` با beat داخلی: `celery -A config worker -Q leads -P threads -c 2 -B -l INFO --schedule=/var/lib/slidegen-celery/celerybeat-schedule` با `StateDirectory=slidegen-celery` و `Environment` مثل بالا.
- `deploy/slidegen-celery-site.service`: `celery -A config worker -Q site -n site@%h -P threads -c 2 -l INFO` (بدون `-B`).
- `deploy/nginx.conf` برای `ai.farabakhshtahvieh.com`:
```nginx
limit_req_zone $binary_remote_addr zone=ai_login:10m rate=10r/m;
server {
    listen 80;
    server_name ai.farabakhshtahvieh.com;
    client_max_body_size 320m;
    location /static/ { alias /var/www/slidegen/app/staticfiles/; expires 30d; add_header Cache-Control "public, no-transform"; }
    location = /admin/login/ { limit_req zone=ai_login burst=5 nodelay; proxy_pass http://127.0.0.1:8001; include proxy_params; }
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 330s;
        proxy_send_timeout 330s;
    }
}
```
  (در location لاگین از همان چهار `proxy_set_header` استفاده کن. `include proxy_params` را فقط اگر روی سرور هست.)
- `deploy/update.sh`: الگوی `FaraBakhsh/deploy/update.sh` (`set -euo pipefail`، `git status --porcelain` و رد در صورت تغییر محلی، `fetch` و `reset --hard origin/main`)، به‌علاوه:
  - قبل از هر چیز، اگر `FORCE != 1` باشد `active_work` را اجرا کن. عدد بزرگ‌تر از صفر ← خروج با پیام «ایجنتی در حال کار است؛ بعداً یا با `FORCE=1`».
  - `uv sync --frozen --no-dev`، `uv run playwright install chromium`، `collectstatic --noinput`، `migrate --noinput`، `seed_models` (idempotent و بدون `--force`، کلیدها را دست نمی‌زند).
  - نصب و restart سه سرویس، سپس health check روی `http://127.0.0.1:8001/health/` با هدر `Host: ai.farabakhshtahvieh.com`.
  - همه‌ی دستورهای پایتون با `sudo -u www-data` و `UV_CACHE_DIR=/var/www/slidegen/.cache/uv`.
- `deploy/backup.sh` و `slidegen-backup.service/.timer` (هر شب ۰۳:۱۰): `pg_dump -Fc` در `/var/backups/slidegen` و `tar` از `media/resume/images`، `media/skills` (نگهداری ۷ روز). (کلید `FIELD_ENCRYPTION_KEY` را باید جدا و امن نگه داشت؛ در `SETUP.md` تاکید کن.)
- `deploy/SETUP.md` (راه‌اندازی اولیه‌ی سرور، دستوری و کوتاه):
  - ساخت DB و user در Postgres، پوشه‌ی `/var/www/slidegen` با مالک `www-data`، clone ریپو.
  - نصب `uv` سراسری، `uv python install 3.13`، `uv sync --frozen --no-dev`.
  - `uv run playwright install-deps chromium` (با root) و `playwright install chromium` (با www-data، با `PLAYWRIGHT_BROWSERS_PATH`).
  - ساخت `.env` از روی نمونه (پایین)، `migrate`، `seed_models`، `createsuperuser`، `collectstatic`.
  - نصب unitها، فعال‌سازی nginx و `certbot --nginx -d ai.farabakhshtahvieh.com`.
  - ورود به پنل ← «کلیدها» ← کلیدهای LLM و Tavily و Firecrawl ← «مدل‌ها و پروفایل‌ها».
- نمونه‌ی `.env` سرور:
```
DJANGO_DEBUG=0
DJANGO_SECRET_KEY=<تصادفی>
DJANGO_ALLOWED_HOSTS=ai.farabakhshtahvieh.com
CSRF_TRUSTED_ORIGINS=https://ai.farabakhshtahvieh.com
DATABASE_URL=postgres://slidegen:<رمز>@127.0.0.1:5432/slidegen
FIELD_ENCRYPTION_KEY=<Fernet>
LANGGRAPH_CHECKPOINT_URL=postgres://slidegen:<رمز>@127.0.0.1:5432/slidegen
LANGGRAPH_CHECKPOINTER=postgres
REDIS_URL=redis://127.0.0.1:6379/2
PUBLIC_BASE_URL=https://ai.farabakhshtahvieh.com
TRANSCRIBE_API_TOKEN=<تصادفی>
FARABAKHSH_BASE_URL=https://farabakhshtahvieh.com
FARABAKHSH_SYNC_TOKEN=<تصادفی؛ برابر CONTENT_SYNC_TOKEN فرابخش>
PLAYWRIGHT_BROWSERS_PATH=/var/www/slidegen/browsers
SECURE_HSTS_SECONDS=0
```

### AI-8 — تست‌ها و مستندات
- `CLAUDE.md`: قوانین ۵۹ تا ۶۴:
  - ۵۹: هر درخواست به فرابخش فقط از `apps/sync/client.py`. توکن فقط در هدر است و در لاگ، پیام خطا و `SyncRecord` نمی‌آید.
  - ۶۰: هیچ محتوایی بدون تایید کاربر push نمی‌شود: رزومه و لندینگ فقط نسخه‌ی published، مقاله فقط با کلیک کاربر. ایجنت ابزار انتشار ندارد و فقط preview لندینگ (لینک موقت و noindex) مجاز است.
  - ۶۱: لندینگ مثل رزومه نسخه‌های تغییرناپذیر دارد. `kit.py` و `GUIDE` همیشه یکی‌اند (تست سازگاری). HTML فقط از nh3 خروجی می‌گیرد.
  - ۶۲: تغییر قرارداد = بالابردن `schema_version` و به‌روزرسانی `docs/CONTENT_SYNC_API.md` در هر دو ریپو.
  - ۶۳: gunicorn با `workers=1`، صف‌های `leads` و `site`.
  - ۶۴: کتابخانه‌ی تصویر مشترک است و `image_usage` هر دو را می‌شمارد.
  - بخش «دام‌ها» را با موارد بخش ۷ همین سند به‌روز کن.
- `STATUS.md`، `docs/README.md` (لیست فاز ۳۹)، `docs/CONTENT_SYNC_API.md`.
- `make lint && make test && uv run python manage.py doctor` سبز.

---

## ۵. تست یکپارچه و rollout

### INT-1 — لوکال سرتاسری
- FB روی `127.0.0.1:8000` با `CONTENT_SYNC_TOKEN=t1`، `AI_API_BASE_URL=http://127.0.0.1:8001` و `AI_TRANSCRIBE_TOKEN=t2`. AI روی `127.0.0.1:8001` (`uvicorn config.asgi:application --port 8001`) با `TRANSCRIBE_API_TOKEN=t2`، `FARABAKHSH_BASE_URL=http://127.0.0.1:8000` و `FARABAKHSH_SYNC_TOKEN=t1`.
- ورکرها: `make worker-site` و `make worker` در AI؛ `celery -A config worker -Q ai -n ai@%h --concurrency=1 -P solo` و worker پیش‌فرض در FB.
- سناریوها (نتیجه را در لاگ سشن بنویس):
  1. صوت واقعی webm در یک مرحله ← دکمه‌ی AI ← متن.
  2. تایید رزومه ← صفحه‌ی `/resume` و `/resume.pdf` با آخرین نسخه، با عکس‌ها، سوئیچ `?theme=`، ۳۰۴ در بازدید دوم. حجم صفحه‌ی ۱ را اندازه بگیر.
  3. انتشار یک مقاله ← `/articles/` و صفحه‌ی مقاله، اسلات مقالات در لندینگ.
  4. ساخت لندینگ با ایجنت، پیش‌نمایش در سایت (لینک موقت)، تایید، دیدن در `/`. بررسی روی عرض موبایل (۳۷۵px).
  5. خاموش‌کردن FB وسط sync ← وضعیت `failed` و تلاش دوباره‌ی خودکار با tick.
  6. توکن اشتباه ← خطای `auth` fatal در پنل.

### INT-2 — rollout (کار دستی کاربر؛ کلاد کد فقط چک‌لیست را آماده کند)
**اول AI، بعد FB:**
1. رکورد DNS برای `ai.farabakhshtahvieh.com` ← IP سرور.
2. اجرای `deploy/SETUP.md` برای AI. بررسی: `curl -I https://ai.farabakhshtahvieh.com/health/`.
3. ساخت دو توکن (`python -c "import secrets; print(secrets.token_urlsafe(32))"`) و گذاشتنشان در `.env` سرور AI. کلیدهای LLM را در پنل بگذار. تست رونویسی: `curl -H "Authorization: Bearer $T" -F file=@a.webm https://ai.farabakhshtahvieh.com/api/transcribe/`.
4. در FB: merge شاخه‌ی `feature/content-sync` به `main` (با اجازه‌ی صریح) ← CI ← update.sh. قبل از آن روی سرور FB: `.env` (`CONTENT_SYNC_TOKEN`، `AI_API_BASE_URL`، `AI_TRANSCRIBE_TOKEN`، `USE_X_ACCEL=True`)، اعمال تغییرات `deploy/nginx.conf` و `nginx -t && systemctl reload nginx`.
5. بعد از دیپلوی: `python manage.py transcribe_pending_voices --limit 30` (اختیاری).
6. در پنل AI ← «سایت فرابخش» ← «تست اتصال» ← «ارسال همه‌ی منتشرشده‌ها».
7. بازبینی چشمی `/`، `/resume`، `/resume.pdf`، `/articles/`.
**برگشت:** AI و FB مستقل‌اند. اگر مشکلی بود `CONTENT_SYNC_TOKEN` را در FB خالی کن تا API خاموش شود (سایت آخرین محتوا را نگه می‌دارد).

---

## ۶. معیار پذیرش نهایی
- همه‌ی ردیف‌های جدول پیشرفت `[x]` و تست‌های هر دو پروژه سبز (`make lint && make test`، `python manage.py test`، `makemigrations --check`).
- INT-1 کامل انجام و لاگ شده.
- صفحه‌ی اول `/resume` برای کاربر عادی کمتر از حدود ۵۰۰KB دانلود می‌کند (عدد واقعی ثبت شود).
- هیچ کلید یا توکنی در لاگ، `SyncRecord`، پاسخ‌ها و پیام‌های خطا نیست.
- فرابخش بدون تغییر نامرتبط: داشبوردها و جریان‌های قبلی بدون تغییر رفتار.

## ۷. دام‌ها (در `CLAUDE.md` و `README` ثبت شوند)
- `push` به `main` فرابخش = دیپلوی زنده.
- webm فقط با Whisper رونویسی می‌شود. Gemini رسمی پشتیبانی نمی‌کند.
- gunicorn با `workers=1` برای AI. uvicorn فقط برای dev است.
- تسک‌های Celery با pool نوع `threads` و `solo` از `time_limit` و `revoke(terminate)` پشتیبانی نمی‌کنند. سقف زمان داخل کد است.
- Chromium در worker سایت (`site`) هم اجرا می‌شود. `PLAYWRIGHT_BROWSERS_PATH` باید در همه‌ی unitها باشد.
- `X-Accel-Redirect` فقط پشت nginx کار می‌کند. در dev مقدار `USE_X_ACCEL` باید False باشد.
- `MEDIA_ROOT` در FB وقتی `USE_ARVANCLOUD_MEDIA` روشن است تعریف نمی‌شود. به همین دلیل `PUBLIC_MEDIA_ROOT` مستقل است.
- nh3: همزمان `rel` در attributes و `link_rel` panic می‌دهد.
- کلاس‌های Tailwind داخل `.py`، `.html` و `.js` فقط با `@source` و `pnpm run build` ساخته می‌شوند.
- بعد از تغییر `PUBLIC_SCALE`، `PUBLIC_Q`، `PAGE_SCALE` یا `THUMB_W` در AI پوشه‌های cache رزومه باید پاک شوند.
- `FIELD_ENCRYPTION_KEY` AI گم شود، کلیدهای ذخیره‌شده قابل بازیابی نیستند.

## ۸. خارج از دامنه‌ی این فاز (فقط در `STATUS.md` به‌عنوان ایده)
sitemap و `robots.txt`، CI/CD خودکار برای AI، رونویسی صدای پیام‌رسان، ابزار ایجنت برای اسکرین‌شات خودکار preview لندینگ، CDN، ترجمه‌ی انگلیسی سایت.