# Slidegen — راهنمای Claude Code

این فایل را هر بار قبل از کار بخوان، بعد **`STATUS.md`** را (کجای کار هستیم). جزئیات هر فاز در `docs/phases/` است. **آخر هر سشن STATUS.md را به‌روز و commit کن.**

## پروژه چیست
یک سیستم چندایجنتی برای **جستجو، پژوهش، سناریو‌نویسی و ساخت اسلاید/کاروسل (خروجی PNG)** با پنل شخصی. کاربر فقط یک نفر است (مالک). ایجنت‌ها با LangGraph اجرا می‌شوند و همه‌ی مدل‌ها و کلیدها از دیتابیس و پنل مدیریت می‌شوند.

**خارج از دامنه (نساز):** ساخت/ادیت ویدیو، تولید صوت و موزیک. تصویر فقط از Firecrawl می‌آید.

## استک
Python 3.13 · uv · Django 6.1 · DRF · **htmx + django-htmx** (پنل) · LangGraph · PostgreSQL 17 · OpenAI SDK (Claude و DeepSeek، `base_url` را کاربر می‌گذارد) · google-genai (Gemini، AI Studio) · Tavily · Firecrawl · Pillow · Playwright.
رابط کاربری: Tailwind + daisyUI + فونت وزیرمتن + htmx + marked + DOMPurify + highlight.js + lucide، **همه به‌صورت self-hosted** زیر `apps/panel/static/panel/vendor/` (نسخه‌های pin‌شده، بدون CDN خارجی در پنل).

## دستورها
```bash
make up          # Postgres
make migrate
make run         # http://127.0.0.1:8000/panel/  و /admin/  (با --reload: برای توسعه)
make run-stable  # بدون --reload: برای اجرای واقعی طولانی (reload thread اجراها را می‌کُشد)
make worker      # worker تکی leads با beat (-P threads -c 2 -B)
make worker-solo # همان با pool نوع solo (اگر -P threads روی ویندوز جواب نداد)
make test        # pytest
make lint        # ruff
uv run python manage.py doctor        # سلامت محیط و چک‌لیست راه‌اندازی
uv run python manage.py seed_models   # مدل‌ها و پروفایل‌های پیش‌فرض (کلید نمی‌سازد)
uv run python manage.py cleanup_uploads --dry-run
```
تست‌ها باید روی Postgres هم سبز باشند. برای اجرای سریع می‌شود `DATABASE_URL=sqlite:///:memory:` گذاشت (تنظیمات برای SQLite از فایل WAL با busy-timeout استفاده می‌کند چون گره‌های موازی هم‌زمان می‌نویسند).

## ساختار
```
config/            تنظیمات، urls
apps/core/         رمزنگاری، دستور doctor
apps/llm/          Provider, ApiKey, LLMModel, Profile, router, adapters, structured output
apps/services/     ServiceKey (Tavily/Firecrawl) و کلاینت‌ها و keytest
apps/social/       SocialAccount (توکن رمزنگاری‌شده)، SocialPost، telegram.py/bale.py/rubika.py/eitaa.py/instagram.py (کلاینت هر شبکه)، media.py + views.py (مسیر عمومی اسلاید)، publish.py (propose/claim/send/take_report)
apps/leads/        کمپین، Lead/Project/Evidence، fetcher، resolve، pipeline، tasks (Celery)
apps/resume/       رزومه‌ی شرکت: models.py (ResumeVersion/ResumeImage/ResumeSettings)، service.py (تنها نویسنده)، kit.py (Markdown ← HTML/PDF و lint)، agent.py (رزومه‌ساز و GUIDE)، md2pdf/ (کپی دست‌نخورده‌ی MD2PDF)؛ apps/panel/views_resume.py صفحه
apps/workflows/    Run/Event، workspace فایل، assetها، uploads.py، image_finder، حلقه‌ی ایجنت، ابزارها، رندر، skill_runtime.py، گراف‌ها، runner
                   orchestrate.py (Orchestrator تیم)، builders.py (سازنده به‌ازای هر اسلاید)، image_agent.py (ایجنت تصویر)، writer.py (مقاله‌نویس)، articles.py (lint و متادیتای مقاله)، views.py (اندپوینت رونویسی)، threads.py (رشته‌ی پایدار)، guards.py (لغو و scrub)، vision_multi.py (بینایی چندتصویری: برچسب روی پیکسل، schema بسته، متن خروجی)
apps/panel/        پنل (مدل‌های گفتگو، view + قالب htmx، static/panel/، setup.py، labels.py) و API (DRF)
tests/
```

## قوانین سخت (نقض هرکدام باگ است)
1. **هر تماس LLM فقط از `apps.llm.router.generate`** (یا `generate_model` / `run_agent` که از آن استفاده می‌کنند). مستقیم `openai` یا `genai` را در کد برنامه صدا نزن (به‌جز آداپترها و `keytest`). Chromium فقط روی ترد `render-worker` و بدون ORM.
2. **کلید API هرگز** در لاگ، `RunEvent`، `LLMCall.request`، پاسخ API، پیام خطا، prompt یا قالب نیاید. روی فیلد `secret` فیلتر SQL نزن (Fernet غیرقطعی است). در UI فقط `masked`.
3. **فایل فقط از `Workspace`** و ابزارهای `fs_*`. مسیر مطلق و `..` ممنوع. نوشتن فقط داخل scope هر ایجنت.
4. **تصویر فقط با `asset_id` جابه‌جا می‌شود.** پیکسل فقط در حافظه‌ی یک `run_agent` زنده است (پنجره‌ی لغزان `IMAGES_*`، حذف دسته‌ای) و هرگز در DB، `AgentThread`، state گراف، `RunEvent` یا `RunMessage` نمی‌ماند.
5. **تصویر فقط از Firecrawl** و فقط از مسیر `image_finder` (`gather`، `rank`، `register_image`): ابزارهای `search_images` ایجنت تصویر (حالت چند نفره) و `find_image` (تک‌نفره). سازنده هیچ ابزار جستجوی تصویر ندارد. دانلود فقط با `register_image` (SSRF guard، سقف حجم، Pillow).
6. نام و `model_id` مدل‌ها **داده‌اند** (جدول `LLMModel`) نه ثابت در کد. فقط `seed.py` مقدار پیش‌فرض دارد.
7. همه‌چیز **sync** است (نودهای LangGraph هم). async اضافه نکن مگر فاز بگوید.
8. خروجی ساختاریافته‌ی LLM فقط با `generate_model` (JSON + validate + repair) تا روی همه‌ی providerها کار کند.
9. قالب‌های پنل: متن مدل را فقط به‌صورت متن (auto-escape) در `[data-md]` بگذار؛ `|safe` روی داده‌ی مدل/کاربر ممنوع.
10. **رندر:** CDN و حالت شبکه فقط از `render_config.get_policy()` (نسخه‌ی pin‌شده، هرگز `latest`)؛ تصویر در اسلاید **فقط محلی** (`assets/img_*.jpg`)؛ هر درخواست رندر از `render_policy.decide()` می‌گذرد. آدرس خصوصی/loopback همیشه بسته است.
11. **Orchestrator فایل نمی‌نویسد و کد نمی‌خواند.** چشم‌هایش: `list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet`، `list_assets`، `view_image`، `look`، `read_article` (خواندن Markdown مقاله، نه کد اسلاید). دست‌هایش: `build_slides`، `instruct_builder`، `ask_builder`، `ask_image_agent`، `ask_writer`، `blind_qa`، `set_plan`، `request_approval`. با سازنده‌ی همان اسلاید حرف می‌زند و دستورش به زبان چیزهای دیدنی است (المان به زبان ساده، مشکل، مقدار هدف، چه چیزی دست‌نخورده بماند). `delegate_edit` و ایجنت `editor` وجود ندارند. تصمیم درباره‌ی یک اسلاید بدون دیدنش ممنوع است.
- ۱۲. **Builderها یک `DesignSpec` مشترک دارند** (`slide-kit/design.css`)؛ رنگ/فونت جدید نسازند. اسلایدی که رندر شده ولی مشکل دارد `needs_attention` است، نه ok. در `team` هر سازنده رشته‌ی پایدار خودش را دارد و فقط اسلاید خودش را به خاطر می‌آورد؛ در `one_builder` سازنده‌ی واحد همه‌ی اسلایدها را به خاطر می‌آورد.
13. **اسکیل:** نسخه‌ی تاییدشده تغییرناپذیر است؛ هر تغییر یک نسخه‌ی draft جدید و تایید کاربر. ساخت اسکیل فقط با `SkillInterview` معتبر (مصاحبه‌ی قبلی). SVG لوگو همیشه `sanitize_svg`.
14. **`effort` متن آزاد است** و فقط از `LLMModel.effort_template` به پارامتر تبدیل می‌شود؛ نام پارامتر هر provider را در کد ثابت نکن.
15. هر قابلیت جدید با تست رفتاری. بدون تست، کار تمام نشده است.
16. **اسکیل راهنما** فقط با ابزارهای `skill_*` خوانده می‌شود: فقط‌خواندنی، فقط از snapshot همان `Run.skills` و همان ایجنت؛ هیچ فایلی از `scripts/` اجرا یا خوانده نمی‌شود.
17. **آپلود کاربر** فقط از `store_upload` وارد می‌شود (اعتبارسنجی و بازکدگذاری). بایت آپلود در state گراف، `RunEvent`، `RunMessage` و تاریخچه نمی‌ماند؛ فقط `upload_id` و `asset_id`.
18. **UI:** بدون ایموجی؛ آیکون فقط با `{% icon %}`؛ رنگ فقط از توکن‌های `panel.css`؛ همه کتابخانه‌های فرانت‌اند self-hosted زیر `static/panel/vendor/`. تست guard فاز ۱۳ سبز بماند.
19. **هر پیام خطایی** که ذخیره یا نمایش داده می‌شود از `scrub` می‌گذرد.
20. **ادامه‌ی گفتگوی قدیمی** (آخرین تماس موفق قدیمی‌تر از `Provider.cache_ttl_seconds` و حجم ≥ `CACHE_WARN_MIN_TOKENS`) فقط با تایید کاربر در مودال؛ تاریخچه‌ی گفتگو append-only است و وسطش چیزی عوض نمی‌شود.
21. **ورودی‌های کاربر (سند/صوت)** فقط از `store_upload` وارد می‌شوند و متنشان فقط با ابزار `read_document` خوانده می‌شود؛ پژوهش وب فقط با تصمیم Orchestrator و حداکثر ۳ بار در هر نوبت.
22. **بازبینی بصری کور (QA):** `blind_qa` ابزار Orchestrator است و فقط `DesignSpec` + عکس رندر را می‌بیند؛ اصلاح فقط از راه `instruct_builder`.
23. **روند کار:** هر ابزار ایجنت فیلد `why` دارد که فقط `ToolSpec.schema()` تزریق و `run_agent` جدا می‌کند؛ مدل‌های آرگومان ابزارها `why` نمی‌گیرند. هر نود گراف و هر نوبت چت با `events.step` شروع می‌شود. پنل روند کار را فقط از `apps/panel/flow.py` و یک پولر (`runs/<id>/flow/`، ۲۰۴ وقتی چیزی عوض نشده) می‌خواند.
24. **فضای کار پروژه:** فرم ورودی و کارت تایید هرگز در پولینگ جایگزین نمی‌شوند. پیش‌نمایش فایل فقط از `tree.preview_ctx` و با همان قواعد مسیر `Workspace` انجام می‌شود. Firecrawl فقط از `clients.firecrawl_post` (REST، نه SDK).
25. **رونویسی با API اختصاصی (Whisper و مشابه):** فقط با `LLMModel.api="transcriptions"` و از همان `router.generate` (گامش در پروفایل `transcript` کنار مدل‌های چندرسانه‌ای می‌نشیند)؛ آداپتر از `adapters/transcription.py` استفاده می‌کند. گام رونویسی که نمی‌تواند سرویس بدهد (بدون صوت، قالب `aac`، آداپتر بدون `transcribe`) **رد (skip)** می‌شود، نه خطا. زبان از `input_audio.language` می‌آید و `clean_messages` آن را از API چت حذف می‌کند. `ChatResult.json_text` را فقط آداپتر رونویسی پر می‌کند.
26. **پرسش از کاربر = پایان نوبت با یک جمله‌ی پرسشی؛ `ask_user` و `interrupt` در slides وجود ندارند.** تایید سناریو وضعیت است (`Run.output["approval"]` با `none/pending/approved/rejected`)؛ فقط view پنل `approved` می‌گذارد و ابزارهای هزینه‌دار (`build_slides`، `ask_image_agent`، `instruct_builder`، `use_template`) بدون آن خطا می‌دهند. `request_approval` ابزار `pauses` است. خروجی ساختاریافته (`generate_model`) همیشه یک `max_tokens` پیش‌فرض (۸۰۰۰، تا سقف ۱۶۰۰۰) می‌فرستد و قطع‌شدن را از خرابی JSON جدا تشخیص می‌دهد.
- **۲۷. اسکرول روند کار:** جریان زنده هیچ‌وقت اسکرول کاربر را نمی‌پراند. فقط `settle()` در `panel.js` موقعیت `#flow-scroll` را می‌نویسد (دنبال‌کردن ته صفحه، یا نگه‌داشتن لنگر)؛ هیچ `scrollTop` یا `scrollIntoView` دیگری برای رویدادهای جریان نیست. حالت فقط با اسکرول خود کاربر عوض می‌شود و `#flow-scroll` باید `overflow-anchor: none` داشته باشد.
- **۲۸. دیدن و حافظه:** حافظه‌ی دیدن متن است: هر ابزار تصویرساز یادداشت vision می‌گیرد (`agent_loop._auto_notes`)؛ تصویر در پنجره می‌ماند و دسته‌ای حذف می‌شود؛ بعد از بودجه‌ی دیدن ابزار در لیست می‌ماند و فقط متن محدودیت می‌دهد. سوال درباره‌ی چند تصویر با `look`/`look_slide` پرسیده می‌شود، نه با چند تماس جدا.
- **۲۹. خرابی سیستمی ابزار:** هر استثنای غیرمنتظره‌ی ابزار (جز `ValidationError` و `WorkspaceError`) «system fault» است؛ بعد از `FAULT_LIMIT` بار پیاپی همان ابزار تا پایان همان `run_agent` خاموش می‌شود. hookهای اختیاری `ctx.extra` فقط با `ctx.extra.get(k) or default` خوانده می‌شوند. هر نوبت چت Orchestrator `finalize` دارد.
- **۳۰. حالت پروژه:** `Run.input["agent_mode"]` سه مقدار دارد: `one_builder` (پیش‌فرض فرم)، `team` و `solo`. نبودن کلید یا مقدار ناشناخته یعنی `team` (`Run.agent_mode`). `one_builder` و `team` هر دو از گراف `init → orchestrate → END` می‌روند و فقط در سازنده‌ها فرق دارند. `solo` بدون تغییر است.
- **۳۱. ایجنت = رشته‌ی پایدار:** `orchestrator`، `builder:<scene>` و `builder:deck` در حالت `one_builder`، `image` و `chat` فقط با `run_agent(thread=...)` کار می‌کنند (`AgentThread`). ایجنت یک‌بارمصرف جدید ساخته نمی‌شود؛ تاریخچه‌ی `RunMessage` فقط رکورد UI است و به مدل نمی‌رود.
- **۳۲. سازنده هیچ تصویری نمی‌شناسد** مگر Orchestrator `asset_id` بدهد (لوگوهای `DesignSpec` خودکارند). `build_slides` اسلایدهای بدون تصویر را گزارش می‌کند و سازنده نیاز را با `NEEDS IMAGE:` می‌نویسد. در `team` هر سازنده اسلاید خودش؛ در `one_builder` سازنده‌ی واحد همه‌ی اسلایدها را به خاطر می‌آورد.
- **۳۳. خطا نتیجه است:** خطای یک سازنده گزارش `NOT BUILT` به Orchestrator می‌دهد؛ خطای نوبت پیام دستیار می‌شود؛ «ادامه» برای failed، cancelled و orphan یک نوبت چت است.
- **۳۴. فایل متنی:** هر `read_text`، `write_text` و `open` متنی در `apps/` و `config/` `encoding="utf-8"` صریح دارد، چون ویندوز پیش‌فرض `cp1252` است. تست `test_utf8_io.py` با AST این را برای همه‌ی فایل‌ها می‌سنجد؛ `errors="replace"` برای پنهان‌کردن خطا ممنوع است.
- **۳۵. خطا:** حسابداری بعد از نوبت (`solo.safe_snapshot`) هرگز استثنا نمی‌دهد و `Run.output` را پاک نمی‌کند. هر خطای ذخیره‌شده یا نمایش‌داده‌شده از `guards.failure_text` می‌گذرد: `scrub`، محل خطا (`@ فایل:خط`) و traceback بدون کلید در کنسول.
- **۳۶. گزارش ایجنت‌ها:** `Note` (گزارش ایجنت‌ها) همیشه باز، کامل و با markdown نمایش داده می‌شود. در `<details>` یا کوتاه‌شده نیست. در حالت چندلانه زیر عنوان lane و بیرون از بخش جمع‌شونده می‌آید. گزارش نهایی که با `RunMessage` دستیار یکی است تکرار نمی‌شود.
- **۳۷. سازنده‌ی واحد:** در `one_builder` فقط `builders.build_many` ترتیبی کار می‌کند و هرگز دو `run_agent` هم‌زمان روی رشته‌ی `builder:deck` اجرا نمی‌شوند. `reference` نادیده گرفته می‌شود. `has_thread(run_id, scene)` برای این حالت یعنی «مسیر این اسلاید در رشته‌ی دک آمده»؛ اسلاید بدون آن (مثلاً از قالب) باید توسط سازنده اول خوانده شود. تغییر سراسری را Orchestrator اسلاید به اسلاید با `instruct_builder` اعمال می‌کند.
- **۳۸. پرسش بصری چندتصویری:** `look` و `look_slide` تا ۸ تصویر با یک سوال می‌گیرند و هر دو فقط از `vision_multi.ask_images` می‌گذرند (`mode="each"` جواب برای هر شناسه؛ `mode="compare"` تفاوت‌ها). شناسه‌ی هر تصویر هم به‌صورت متن پیش از تصویر و هم **روی خود پیکسل‌ها** (نوار تیره‌ی بالای تصویر) می‌آید؛ جواب مدل JSON روی مجموعه‌ی بسته‌ی شناسه‌هاست و در کد اعتبارسنجی می‌شود (شناسه‌ی ناشناخته رد، جاافتاده یک بار دوباره پرسیده)؛ متن خروجی را کد می‌سازد، نه مدل. SVG و فایل ناموجود به مدل نمی‌رود (`SKIPPED`). `StructuredOutputError` متن `ERROR` است، خرابی سیستم نیست. `ask_vision` فقط برای یادداشت‌های متنی (`describe_images`، `view_slide`) می‌ماند.
- **۳۹. مقاله‌نویس:** `apps/workflows/writer.py`. ایجنت پایدار با رشته‌های `writer`، `writer-search`، `writer-image` و پروفایل `writer`. فقط با `ask_writer` از Orchestrator بیدار می‌شود (بدون گیت تایید سناریو). همه‌ی اتچمنت‌های پروژه را با کد می‌شناسد. خروجی فقط Markdown زیر `article/`. نوشتن فقط با `fs_write`/`fs_edit` و `with_article_lint`. رسانه‌ی مقاله فقط محلی است (`assets/` ثبت‌شده یا `renders/`)، هرگز URL. گزارشش همیشه با کد مقاله (`articles.report_block`) به Orchestrator می‌رسد. Orchestrator برای مقاله دستور یا پیشنهاد نمی‌دهد و فقط اصلاح کاربر را عیناً منتقل می‌کند.
- **۴۰. ویدیو:** فقط از `store_upload` (stream، سقف ۳۰۰MB). به‌صورت `Asset` با `vid_<sha8>` ثبت می‌شود. هیچ مدل یا ابزار دیدنی آن را نمی‌بیند (`resolve_image` رد می‌کند) و فقط در مقاله `<video controls>` می‌شود. هرگز به سازنده‌ی اسلاید داده نمی‌شود.
- **۴۱. رونویسی HTTP:** `POST /api/transcribe/` فقط با `Authorization: Bearer <TRANSCRIBE_API_TOKEN>` (مقایسه با `hmac.compare_digest`). توکن خالی = اندپوینت وجود ندارد. از همان `transcribe_audio` می‌گذرد. فایل موقت همیشه پاک می‌شود. خطای provider با `safe_error` برمی‌گردد.
42. **شبکه اجتماعی:** توکن هر شبکه فقط در `SocialAccount.token` (رمزنگاری‌شده؛ در UI فقط `masked`؛ روی آن فیلتر SQL نزن) و در `guards._secrets` هست. هر درخواست به تلگرام فقط از `telegram.call`؛ URL آن توکن دارد: لاگر `httpx` روی WARNING بماند و پیام خطا فقط از `scrub` و نام کلاس استثنا ساخته شود. توکن اینستاگرام فقط در هدر `Authorization` می‌رود، هرگز در URL.
43. **انتشار = تایید کاربر:** ایجنت (Orchestrator یا تک‌نفره) فقط `publish_social` را دارد که برای هر شبکه‌ی انتخاب‌شده‌ی خودش یک `SocialPost(pending)` با کپشن همان شبکه می‌سازد و نوبت را تمام می‌کند (`pauses`)؛ `list_social_accounts` شبکه‌های آماده و قوانین‌شان را می‌گوید. ارسال واقعی تنها در view تایید (`panel-publish-approve`) با `publish.claim` + `publish.send` است، برای یک پست در هر کلیک (پس چند شبکه خطی می‌روند) و فقط اگر `sha256` اسلایدها با پیش‌نمایش یکی باشد. هیچ مسیر دیگری `send` را صدا نمی‌زند.
- **۴۴. پیام Rich:** اسلایدها فقط از `renders/main/<scene>.png` (با `Workspace.resolve`) خوانده و آپلود می‌شوند؛ کپشن بدون HTML، `![` و `tg://`؛ `$` و `#` ابتدای خط در `_escape` می‌گریزند.
- **۴۵. اجرای بی‌ناظر فقط با Celery:** `workflow="leads"` فقط از `apps/leads/tasks.py` (worker تکی `-P threads -c 2 -B`) اجرا می‌شود، هرگز با `runner.start` یا thread در پروسه‌ی وب. اسلایدها و چت همچنان thread‌اند. شروع فقط با `runner.claim_for_worker` و worker هر ۱۵ ثانیه `Run.heartbeat_at` می‌نویسد؛ orphan بودن leads فقط از heartbeat است. به `time_limit`/`revoke(terminate)` تکیه نکن؛ سقف زمان در pipeline است.
- **۴۶. دانلود صفحه فقط از `apps/leads/fetcher.fetch`:** httpx فقط آنجا import می‌شود؛ SSRF guard، robots، throttle، دروازه‌ی دامنه و fallback به Firecrawl (فقط از `clients.firecrawl_scrape`) همان‌جاست. وضعیت سایت هدف از `metadata.statusCode` خوانده می‌شود و کد HTTP خود Firecrawl با آن اشتباه گرفته نمی‌شود.
- **۴۷. ترتیب هزینه:** `url_key` + TTL ← hash محتوا ← simhash ← فقط آن‌گاه LLM. هیچ تماس LLM برای صفحه‌ی دیده‌شده در TTL، بدون تغییر hash، یا تقریباً تکراری نیست.
- **۴۸. شناسه‌های تماس را کد می‌سازد:** تلفن/ایمیل/سایت/شبکه فقط با regex و `contacts.py` استخراج و نرمال می‌شود. مقدار ساخته‌ی LLM که در صفحه نیست دور ریخته می‌شود. یکتایی `(campaign, kind, value)` با DB است. شناسه‌ی مشترک چند lead در یک صفحه هویتی نیست.
- **۴۹. بدون شاهد نیست:** هر مقدار lead یک `Evidence` (URL منبع + snippet ≤ ۳۰۰) دارد. merge فقط fill-if-empty است و مقدار پرشده بی‌صدا بازنویسی نمی‌شود. متن کامل صفحه ذخیره نمی‌شود.
- **۵۰. سقف‌ها در کد:** `max_queries`، `max_pages`، `cells_per_run`، `MAX_JUDGE_CALLS`، `MAX_ENRICH`، `ENRICH_PAGES`، `Run.token_budget`، `MAX_RUN_SECONDS` در کد اعمال می‌شوند، نه در پرامپت. انتخاب سلول‌های پوشش با کد است و LLM فقط متن query را می‌نویسد.
- **۵۱. خطای صفحه نتیجه است:** هر شکست صفحه به `SourcePage.status` و retry طبق جدول تبدیل می‌شود و اجرا را نمی‌اندازد. خطای ذخیره‌شده از `safe_error` می‌گذرد (قاعده‌ی ۱۹).
- **۵۲. داده‌ی شخصی:** فقط تماس کاری عمومی؛ صفحه‌ی ورود (login) خوانده نمی‌شود؛ `robots.txt` رعایت می‌شود؛ هیچ کدی برای دورزدن بلاک یا captcha نوشته نمی‌شود (تنها escalation همان `proxy=auto` فایرکراول است).
- **۵۳. ضد اضافه‌کاری (دائمی برای همه‌ی فازها):** فقط چیزی بساز که سند فاز گفته. فایل، مدل، فیلد، endpoint، صفحه، تنظیم، ابزار، کتابخانه، migration و تست خارج از سند ممنوع است؛ abstraction و flag برای آینده ممنوع؛ refactor و فرمت‌دهی کد بی‌ربط ممنوع؛ ایده‌ی جدید فقط در `STATUS.md` ثبت می‌شود؛ ابهام یعنی بپرس.
- **۵۴. مسیر عمومی اسلاید:** تنها مسیر بدون ورود پروژه `/public/slide/<token>.jpg` است: توکن امضاشده (`django.core.signing`، salt `social-slide`، ۱ ساعت) وابسته به sha256 رندر؛ فقط `renders/main/<scene>.png` را به‌صورت JPEG می‌دهد. مسیر عمومی دیگری اضافه نکن. `PUBLIC_BASE_URL` خالی یعنی اینستاگرام پیش‌نمایش نمی‌گیرد.
- **۵۵. چندشبکه:** `propose` فقط پست‌های pending **همان شبکه** را superseded می‌کند. هر کارت جدا تایید می‌شود و هر کلیک فقط یک پست می‌فرستد. ایجنت فقط وقتی خبر می‌شود که هیچ پستی منتظر نیست (`publish.take_report`)، یا بی‌صدا پیش از پیام بعدی کاربر (`threads.note`). کانتینر نیمه‌کاره‌ی اینستاگرام در `SocialPost.remote_id` می‌ماند تا تلاش دوباره پست دوم نسازد.
- **۵۶. رزومه:** منبع حقیقت `ResumeVersion` است و فقط `apps/resume/service.py` آن را می‌نویسد. بدنه‌ی هیچ نسخه‌ای عوض نمی‌شود؛ هر تغییر یک نسخه‌ی تازه است. حداکثر یک `draft` و یک `published` (قید دیتابیس). ایجنت `resume` ابزار انتشار، رد، حذف و بازگردانی ندارد: آخر نوبتی که عادی تمام شد (نه خطا و لغو)، اگر `resume/resume.md` عوض شده و lint سالم است، `service.finish` یک draft می‌سازد. تایید، رد، بازگردانی و ذخیره‌ی دستی فقط در view پنل و فقط وقتی هیچ گفتگوی رزومه `busy` نیست. حذف فقط view پنل است و فقط وقتی هیچ گفتگوی رزومه `busy` نیست. نسخه‌ی `published` حذف نمی‌شود. شماره‌ی نسخه هرگز دوباره استفاده نمی‌شود (`ResumeSettings.last_number`). نمونه‌ی اولیه فقط یک‌بار seed می‌شود (`ResumeSettings.seeded`). تصویر فقط وقتی حذف می‌شود که شناسه‌اش در متن هیچ نسخه‌ای (با هر وضعیت) نباشد. بدون نسخه، شروع کار `service.starter()` است.
- **۵۷. تصویر و Markdown رزومه:** تصویر فقط `![کپشن](img_xxxxxxxx)` با `asset_id` از `ResumeImage` (حذف ندارد). Markdown با `html=False` رندر می‌شود و `| safe` در `document.html` نیست. `apps/resume/md2pdf/` عیناً از MD2PDF کپی شده و عوض نمی‌شود. `agent.GUIDE` باید با رفتار `kit.py` و قالب‌ها یکی بماند: هر تغییر آن‌ها یعنی بازبینی `GUIDE` و بالابردن `kit.RENDER_REV`.
- **۵۸. پیش‌نمایش رزومه:** پیش‌نمایش رزومه عکس صفحه‌ها (JPEG) است: PDF با `kit.render_pdf` روی `render-worker` ساخته، با `pypdfium2` به صفحه‌ها تبدیل و در `media/resume/pages/<key>/` کش می‌شود (`service.build`؛ یک ساخت برای هر کلید با قفل). PDF هرگز در `<iframe>` یا `<embed>` نمی‌آید و `/panel/resume/pdf/` همیشه `attachment` است. «آدرس رزومه» `/panel/resume/` است و مسیر عمومی تازه ممنوع است (قاعده‌ی ۵۴). هر گفتگوی رزومه یک `Run(workflow="resume")` است و فقط از `run_chat` می‌رود.
- **۵۹. ارتباط با فرابخش:** هر درخواست HTTP به فرابخش فقط از `apps/sync/client.py` (`FarabakhshClient`) می‌رود. توکن فقط در هدر `Authorization: Bearer` است و هرگز در لاگ، پیام خطا یا `SyncRecord` نمی‌آید.
- **۶۰. تایید پیش از ارسال:** هیچ محتوایی بدون تایید کاربر push نمی‌شود: رزومه و لندینگ فقط نسخه‌ی `published`، مقاله فقط با کلیک کاربر روی «انتشار در سایت». ایجنت ابزار انتشار ندارد؛ فقط لینک پیش‌نمایش موقت (`noindex`) مجاز است.
- **۶۱. لندینگ:** لندینگ مثل رزومه نسخه‌های تغییرناپذیر دارد (`LandingVersion` با قید یک `draft` و یک `published`). `apps/landing/kit.py` و `apps/landing/agent.py:GUIDE` همیشه هم‌خوان‌اند (تست سازگاری). HTML خروجی فقط از `nh3` می‌گذرد.
- **۶۲. قرارداد sync:** هر تغییر قرارداد API یعنی بالابردن `schema_version` و به‌روزرسانی `docs/CONTENT_SYNC_API.md` در هر دو ریپو.
- **۶۳. استقرار production:** gunicorn روی سرور فقط با `--workers 1 --threads 6` اجرا می‌شود (چون `runner._threads` و `is_orphan` در حافظه‌ی پروسه‌اند). صف‌های Celery جدا هستند: `leads` (`-P threads -c 2 -B` با beat) و `site` (`-P threads -c 1`).
- **۶۴. کتابخانه‌ی تصویر مشترک:** رزومه و لندینگ هر دو از `ResumeImage` استفاده می‌کنند و `resume.service.image_usage()` استفاده‌ی هر دو را می‌شمارد.

## روش کار
1. `docs/README.md` را بخوان، بعد فایل فاز جاری را.
2. فاز را به ترتیب انجام بده؛ تا معیار پذیرشِ فاز قبل سبز نشده فاز بعد را شروع نکن.
3. کد داخل اسناد **مرجع تست‌شده** است؛ می‌توانی عیناً بگیری و در صورت نیاز بهتر کنی، ولی تست‌های همان فاز باید سبز بمانند.
4. هر فاز را با commit جدا ببند (`phase-N: ...`). migrationها را commit کن.
5. جایی که سند «تصمیم باز» دارد، بپرس؛ حدس نزن.
6. بعد از هر فاز: `make lint && make test && uv run python manage.py doctor`.

## دام‌های شناخته‌شده
- کش پرامپت وابسته به کلید/حساب است. در حلقه‌ی ایجنت کلید `smart` برای هر (run, agent, step) چسبنده است؛ این را با چرخش دستی کلیدها خراب نکن.
- حذف تصویر وسط تاریخچه کش را از همان پیام به بعد می‌شکند؛ پس فقط دسته‌ای و تا نصف پنجره حذف می‌شود.
- نوشتن/خواندن بزرگ‌تر از `WORKSPACE_MAX_TEXT_BYTES` (پیش‌فرض ۲۰۰KB) رد می‌شود؛ فقط حفاظت است.
- Gemini 3.5+: پارامترهای `temperature/top_p/top_k` رد می‌شوند → `LLMModel.blocked_params`.
- Gemini 3 در function calling به `thought_signature` نیاز دارد → در `provider_data` ذخیره و برگردانده می‌شود.
- DeepSeek با thinking + tools باید `reasoning_content` را برگرداند (فلگ `Provider.echo_reasoning_content`).
- `model_id` دیپ‌سیک بین نسخه‌های مستندات فرق دارد (`deepseek-flash` / `deepseek-v4-flash`) → قبل از تکیه، با کلید واقعی امتحان کن.
- `PostgresSaver` نیاز دارد کانکشن‌ها `autocommit=True` و `row_factory=dict_row` باشند.
- Chromium در بعضی محیط‌ها نصب نمی‌شود؛ منطق سیاست شبکه‌ی رندر تست شده ولی اتصال Playwright باید روی ماشین خودت تست شود (فاز ۸).
- `make run` با reload thread اجراها را می‌کُشد؛ برای اجرای واقعی `make run-stable`.
- ستون `LLMCall.run_id` برای شناسه‌ی گفتگوی آزمایشگاه (`ChatThread.id`) هم به کار می‌رود.
- `Provider.cache_ttl_seconds` عدد تقریبی است؛ با `cached_tokens` واقعی تنظیمش کن.
- مقدار `lucide` و متغیرهای daisyUI را بعد از هر ارتقا در مرورگر وارسی کن.
- Whisper با ثانیه حساب می‌شود؛ توکن و هزینه‌اش صفر ثبت می‌شود. `gpt-4o-transcribe` فقط `response_format=json` می‌پذیرد.
- `dict.get(key, default)` وقتی کلید با مقدار `None` موجود است `None` برمی‌گرداند (باگ فاز ۲۶: `look` در چت پروژه). برای `ctx.extra["generate"]` همیشه `or`.
- `store_upload` برای ویدیو `f.chunks()` را می‌خواند، نه `f.read()`.
- ایجنت `chat` (حالت تک‌نفره، پروفایل `chat_agent`) با پروفایل `chat` آزمایشگاه یکی نیست.
- پایتون ۳.۱۳ روی ویندوز متن را بدون `encoding` با `cp1252` می‌خواند و می‌نویسد؛ `json.dumps(ensure_ascii=False)` به فایل بدون `encoding` اولین کاراکتر خارج از `cp1252` را می‌شکند (عنوان عکس‌های وب این را دارند).
- پیام Rich در کلاینت‌های قدیمی تلگرام ممکن است درست نمایش داده نشود؛ روی کانال واقعی با نسخه‌ی تازه‌ی کلاینت بررسی کن. فرم دقیق فیلدهای رسانه‌ی `sendRichMessage` از مستندات رسمی گرفته شده (STATUS.md، فاز ۳۴).
- با pool نوع `threads` و `solo` دستور `time_limit` و `revoke(terminate=True)` کار نمی‌کند. لغو از طریق وضعیت DB و سقف زمان داخل pipeline است.
- `visibility_timeout` پیش‌فرض Redis یک ساعت است. بلندتر از `MAX_RUN_SECONDS` است (۴ ساعت) تا تسک وسط کار دوباره تحویل نشود. اگر باز هم تحویل شد، claim آن را `skip` می‌کند.
- روی ویندوز اگر worker با Ctrl+C سخت بسته شد و `celerybeat-schedule` خراب شد، فایل را پاک کن.
- Tavily فیلتر تاریخ را بر اساس تاریخ انتشار صفحه می‌زند، نه آخرین به‌روزرسانی، و `filter_by_published_date` نتایج بی‌تاریخ را هم حذف می‌کند. این پارامتر را روشن نکن و نتایج بی‌تاریخ را با TTL و hash صفحه مدیریت کن.
- در Firecrawl حالت `proxy=auto` اگر proxy ساده شکست بخورد خودش با stealth دوباره تلاش می‌کند و تا ۵ کردیت می‌گیرد. پس برای 403 دستی retry نزن و کردیت را از `fetched_by="firecrawl"` بشمار.
- `_FC_LOCK` و throttle دامنه داخل پروسه‌اند. با یک worker درست‌اند و با دو worker موازی نیستند.
- `select_for_update(skip_locked=True)` روی SQLite نادیده گرفته می‌شود. تست tick روی SQLite فقط منطق را می‌سنجد، نه قفل را؛ قفل واقعی روی Postgres است.
- تلفن مرکزی یک فهرست یا شرکت، شناسه‌ی هویتی نیست. قاعده‌ی «ادعای دو lead در یک صفحه» و «هم‌نوع» برای همین است. این‌ها را شل نکن.
- Persian: همیشه `names.name_key` را برای مقایسه به کار ببر و هرگز نام خام را مقایسه نکن (`ي/ی`، `ك/ک`، نیم‌فاصله).
- اینستاگرام عکس را از `PUBLIC_BASE_URL` دانلود می‌کند، پس میزبان باید در `DJANGO_ALLOWED_HOSTS` و از بیرون قابل دسترس باشد (از بیرون `curl -I <PUBLIC_BASE_URL>/health/` را بزن).
- توکن Instagram Login هر ۶۰ روز منقضی می‌شود و تمدید خودکار نداریم؛ خطای `auth` یعنی توکن تازه در پنل بگذار.
- سقف انتشار API اینستاگرام در ۲۴ ساعت با «تست اتصال» (`quota_total`) دیده می‌شود.
- PDF رزومه با دو صفحه‌ی Chromium ساخته می‌شود (جلد بدون header/footer، بدنه با header/footer) و با `pypdf` یکی می‌شود. اگر شماره‌ی صفحه‌ها یا شمارنده‌ی «از N» عجیب بود، همین دو مرحله را بررسی کن.
- افزونه‌هایی مثل IDM هر پاسخ `application/pdf` را حتی داخل `<iframe>` و با `Content-Disposition: inline` می‌گیرند و کادر را خالی می‌گذارند؛ برای همین پیش‌نمایش رزومه عکس صفحه‌هاست و PDF فقط با کلیک «دانلود» می‌آید. اگر `PAGE_SCALE` یا `THUMB_W` در `service.py` عوض شد، پوشه‌ی `media/resume/pages` را پاک کن (کلید کش آن‌ها را نمی‌شمارد).
- علامت‌های تراز ستون جدول (`:---`) یک style درون‌خطی می‌گذارند و تراز قالب را بی‌اثر می‌کنند؛ `GUIDE` به ایجنت می‌گوید در جدول تازه از `| --- |` استفاده کند.
- `push` به `main` فرابخش = دیپلوی خودکار روی سرور زنده؛ کار فرابخش فقط روی branch `feature/content-sync`.
- صوت `webm` فقط با Whisper رونویسی می‌شود؛ Gemini رسمی پشتیبانی نمی‌کند.
- `gunicorn` روی سرور باید `--workers 1` باشد (`uvicorn` فقط برای dev است).
- `PLAYWRIGHT_BROWSERS_PATH` باید در همه‌ی unitهای systemd (وب، celery `leads`، celery `site`) تنظیم باشد.
- بعد از تغییر `PUBLIC_SCALE`، `PUBLIC_Q`، `PAGE_SCALE` یا `THUMB_W` پوشه‌های `media/resume/pages` و `media/resume/public` پاک شوند.
- اگر `FIELD_ENCRYPTION_KEY` گم شود، کلیدهای API ذخیره‌شده قابل بازیابی نیستند.
- در `nh3` نباید هم‌زمان `rel` در `attributes` و `link_rel` ست شود (panic).
- در `pypdf` جدید `compress_identical_objects` از `remove_duplicates=True, remove_unreferenced=True` استفاده می‌کند (`remove_identicals`/`remove_orphans` حذف شده‌اند).
