# فاز ۱۸ — بازیابی اجرا، پاک‌سازی، e2e و به‌روزرسانی اسناد

**هدف:** فازهای ۱۲ تا ۱۷ را قفل کن: اجرای قطع‌شده بعد از ری‌استارت قابل‌ادامه باشد، چت برای همیشه «مشغول» نماند، آپلودهای بی‌صاحب پاک شوند، یک e2e کل مسیر جدید را بسنجد، و اسناد و قوانین `CLAUDE.md` با واقعیت یکی شوند.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۷.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- اجراها در thread داخل پروسه‌ی سرور می‌روند. `make run` با `--reload` است؛ با هر ذخیره‌ی فایل thread می‌میرد و `Run.status` برای همیشه `running` می‌ماند. چک‌پوینت Postgres هست ولی هیچ راهی برای ادامه از آن نیست.
- `Run.busy` هم همین‌طور: اگر thread چت وسط کار بمیرد، `busy=True` می‌ماند و `run_chat` برای همیشه 409 می‌دهد و poller صفحه تا ابد می‌چرخد.
- آپلودها هیچ‌وقت پاک نمی‌شوند (`cleanup_runs` فقط workspace اجراها را پاک می‌کند).
- `doctor` از Chromium و آماده‌بودن کلیدها خبر نمی‌دهد.

## ۱. thread و بازیابی در `runner.py`

**وضعیت threadها:** دو دیکشنری ماژول‌سطح `_threads` (اجراها) و `_chat_threads` (چت پروژه)، با کلید `str(run_id)`. هر thread با `daemon=True` و نام `run-<id>` / `chat-<id>` ساخته می‌شود. چون این‌ها فقط در حافظه‌ی همین پروسه‌اند، «زنده‌بودن» فقط برای پروسه‌ی جاری معنا دارد.

**سه تابع تشخیص وضعیت:**
- `alive(run_id)` و `chat_alive(run_id)`: آیا threadی با آن کلید در دیکشنری هست و `is_alive()` است.
- `is_orphan(run)`: وضعیت در DB `running` یا `queued` است ولی هیچ thread زنده‌ای ندارد — یعنی سرور ری‌استارت شده. نتیجه‌اش **فقط برای ابزار تک‌پروسه‌ای** معتبر است؛ با چند worker نادرست می‌شود.
- `heal_busy(run)`: اگر `run.busy` روشن است ولی thread چت مرده، `busy` را با یک `update` مستقیم روی DB خاموش می‌کند و `True` برمی‌گرداند (یعنی چیزی اصلاح شد).

**`execute(run_id, resume=None, *, continue_=False)`** — هسته‌ی اجرا:
- گراف را از `registry.build(run.workflow, get_checkpointer())` می‌سازد و کانفیگ را با `thread_id=run.thread_id` و `run_id=str(run.id)` می‌دهد.
- در حالت `continue_`، اول `graph.get_state(cfg).next` را می‌پرسد؛ اگر خالی بود (چک‌پوینتی نیست) اجرا را `failed` می‌کند با پیام «چک‌پوینتی برای ادامه نیست (با حافظه‌ی موقت شروع شده یا پاک شده)»، رویداد `error` با متن «no checkpoint to continue from» می‌فرستد و برمی‌گردد.
- بعد وضعیت را `running` می‌کند و رویداد `run` را با پرچم‌های `resumed` و `continued` می‌فرستد.
- ورودی stream سه حالت دارد: در `continue_` مقدار `None` (یعنی «از آخرین چک‌پوینت ادامه بده»)، در حالت resume مقدار `Command(resume=resume)`، وگرنه `run.input`. سپس با `stream_mode=["updates", "custom"]` مثل قبل پیش می‌رود.
- رویداد `cancelled` مثل قبل با `return` تمام می‌شود.

**`start` و `start_chat`:** هر دو thread را با یک wrapper به نام `_wrap` بالا می‌آورند که در بلوک `finally` کلید را از دیکشنری حذف می‌کند — پس دیکشنری فقط threadهای زنده را نگه می‌دارد و نشتی ندارد. `start_chat` تابع `orchestrator_chat.run_turn` را با `user_message_id` صدا می‌زند (import آن lazy است).

**نمایش‌ها:**
- `run_detail`، `_events_ctx` و `run_chat_poll`: در ابتدا `runner.heal_busy(run)`.
- `run_chat`: بعد از `heal_busy`، فقط اگر هنوز `busy` است 409.
- `_events_ctx`: `orphan = runner.is_orphan(run)`؛ اگر `orphan` است `polling=False` (poller متوقف می‌شود، نه چرخش بی‌پایان).
- صفحه‌ی پروژه: اگر `orphan`، یک بنر بالای صفحه: «اجرا با ری‌استارت سرور قطع شد» با دو دکمه: «ادامه از آخرین مرحله» (`POST /panel/runs/<id>/continue/` ← `runner.start(run.id, continue_=True)`) و «پایان با خطا» (وضعیت `failed` با پیام).
- فهرست پروژه‌ها: `chip` «قطع شد» برای orphan (`status_fa` از قبل «interrupted» را دارد؛ فقط نمایش است، در DB تغییر نمی‌کند).

**`Makefile`:** یک target تازه `run-stable` که همان uvicorn را **بدون** `--reload` روی پورت ۸۰۰۰ اجرا می‌کند — برای اجرای طولانی. و در `CLAUDE.md`: «برای اجرای واقعی `make run-stable`؛ `make run` با reload thread اجراها را می‌کُشد.»

## ۲. پاک‌سازی آپلودها

**`apps/workflows/management/commands/cleanup_uploads.py`** — دستور `cleanup_uploads`:
- آرگومان‌ها: `--days` (پیش‌فرض ۱۴) و `--dry-run`.
- اول مجموعه‌ی «آپلودهای در استفاده» را می‌سازد: هر UUIDی که در JSON ستون `Run.input` پیدا شود (با یک regex استاندارد UUID روی dump هر ردیف)، به‌علاوه‌ی همه‌ی شناسه‌های `RunMessage.attachments` و `ChatMessage.attachments`.
- بعد فقط `Upload`هایی را می‌گیرد که `created_at` قدیمی‌تر از cutoff دارند و شناسه‌شان در آن مجموعه نیست؛ حجم `size_bytes` را جمع می‌زند، مسیر را چاپ می‌کند و در حالت واقعی فایل را با `abspath().unlink(missing_ok=True)` و سپس ردیف را حذف می‌کند (در `--dry-run` فقط «would delete»).
- در پایان مگابایت آزادشده/قابل‌آزادسازی را گزارش می‌کند.

اجراهایی که `cleanup_runs` workspaceشان را پاک کرده هنوز `Run.input` دارند؛ آپلودشان نگه داشته می‌شود تا ادامه‌ی احتمالی از چک‌پوینت نشکند. اگر می‌خواهی آن‌ها هم پاک شوند، `--include-finished` اضافه کن.

## ۳. `doctor`

در `core/management/commands/doctor.py` بعد از چک‌های فعلی (import لایه‌ای داخل `handle` تا `core` به `panel` وابسته نشود):

- `setup_status()` از `apps.panel.setup` با **import لایه‌ای داخل `handle`** خوانده می‌شود تا `core` به `panel` وابستگی سخت پیدا نکند.
- برای هر آیتم: اگر `ok` بود خط `OK`، اگر `blocks_run` بود خط `FAIL` با `hint` و ثبت `False` در `results` (پس خروج با کد خطا)، وگرنه خط `WARN` با `hint` که اجرا را نمی‌شکند.

اگر دیتابیس هنوز migrate نشده یا خالی است، `setup_status` اول «seed» را می‌گوید؛ این برای `doctor` روی پروژه‌ی تازه عمداً FAIL است.

## ۴. تست‌ها

**`tests/test_recovery.py`**

هفت تست، همه با کلاینت Django و fixtureهای saver موقت:

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_orphan_is_detected_and_polling_stops` | Run با وضعیت `running` و بدون thread، orphan تشخیص داده می‌شود و poller خاموش می‌شود. |
| `test_continue_resumes_from_checkpoint_and_finishes` | ادامه از چک‌پوینت واقعی (Postgres یا SQLite saver) اجرا را تا پایان می‌برد. |
| `test_continue_without_checkpoint_fails_cleanly` | نبود چک‌پوینت باعث خطای تمیز (`failed` + پیام) می‌شود، نه استثنای خام. |
| `test_stuck_busy_is_healed_and_chat_works_again` | `busy=True` بدون thread با `heal_busy` پاک می‌شود و چت دوباره پیام می‌گیرد. |
| `test_live_chat_thread_still_returns_409` | اگر thread چت واقعاً زنده است (`chat_alive=True` با monkeypatch)، همچنان 409 برمی‌گردد — heal نباید قفل واقعی را باز کند. |
| `test_cleanup_uploads_keeps_referenced_and_recent_files` | دستور پاک‌سازی، فایل‌های ارجاع‌شده و تازه را نگه می‌دارد و بقیه را پاک می‌کند. |
| `test_doctor_reports_setup_checks` | `doctor` چک‌های setup را در خروجی گزارش می‌کند. |

برای `continue` با `InMemorySaver` یک گراف دو مرحله‌ای کوچک بساز، مرحله‌ی دوم را اول با استثنا بشکن، بعد درست کن و `continue_=True` بزن.

**`tests/test_e2e_studio.py`** — تست `test_text_source_with_logo_and_playbook_skill_end_to_end` (با ابزارهای `test_e2e_slides.py`) یک مسیر کامل را در هفت گام می‌سنجد:
1. آپلود لوگوی SVG و یک playbook zip (ingest + approve + اتصال به scenario با `delivery=inline`).
2. `POST /panel/new/` با `mode=text`، `ref=<logo>`، `skill=<slug>`.
3. تا interrupt: سیستم‌پرامپت سناریو متن اسکیل را دارد؛ `research` هرگز صدا نخورده؛ USER ASSETS شامل لوگو است.
4. تایید با ویرایش فرم (حذف یک صحنه، تغییر پالت) ← اجرا `done`؛ گالری و zip فقط PNGهای `main`.
5. در HTML اسلایدها `src` لوگو از `assets/` است و lint پاک است.
6. چت پروژه: پیوست عکس ← `Asset(found_by="user")`، history فقط متن، مودال کش بعد از قدیمی‌کردن آخرین `LLMCall`.
7. کلید `secret` در هیچ `LLMCall.request/response`، `RunEvent`، `ChatMessage` و پاسخ HTTP نیست.

## ۵. چک‌لیست QA رابط (دستی)

- [ ] هر دکمه‌ی فقط‌آیکونی `aria-label` دارد؛ فوکوس صفحه‌کلید دیده می‌شود (حلقه‌ی accent)؛ `Esc` مودال و lightbox را می‌بندد.
- [ ] Enter ارسال و Shift+Enter خط تازه در همه‌ی جعبه‌های چت.
- [ ] عرض ۳۶۰px: سایدبار drawer، جدول‌ها اسکرول افقی داخل کارت، هیچ متنی زیر ۱۱px.
- [ ] RTL: عددها `num` و LTR، کد LTR، پیکان «ادامه» رو به چپ، سایدبار راست.
- [ ] `prefers-reduced-motion`: تپش وضعیت خاموش است.
- [ ] تم روشن و تیره: کنتراست متن دوم و سوم، حباب چت، کد highlight‌شده، toast.
- [ ] هیچ ایموجی در UI (تست guard فاز ۱۳ سبز).
- [ ] صفحه‌ی هر پروژه‌ی `waiting_input` فقط کارت تایید را نشان می‌دهد و poller متوقف است.

## ۶. به‌روزرسانی اسناد

### `docs/README.md`
ردیف‌های جدول فازها:

| فاز | عنوان | خروجی اصلی | سند |
| --- | --- | --- | --- |
| ۱۲ | رفع باگ‌های فوری | Gemini، httpx2، رنگ متن، لینک، 409، scrub، کلید چسبنده در DB | [phase-12](phases/phase-12-hotfixes.md) |
| ۱۳ | سیستم طراحی و پوسته | تم روشن/تیره، Lucide، سایدبار، toast | [phase-13](phases/phase-13-design-system.md) |
| ۱۴ | استودیو و صفحه‌ی پروژه | شروع روشن، آپلود صوت/عکس، گالری، دانلود، تایید ساختاریافته | [phase-14](phases/phase-14-studio-project.md) |
| ۱۵ | آزمایشگاه مدل‌ها | تاریخچه، پیوست، هشدار انقضای کش | [phase-15](phases/phase-15-lab-chat.md) |
| ۱۶ | اسکیل‌های دستی | آپلود `SKILL.md`، اتصال به هر ایجنت، snapshot | [phase-16](phases/phase-16-skills-agents.md) |
| ۱۷ | کلیدها، مدل‌ها و مصرف | چک‌لیست راه‌اندازی، تست کلید سرویس‌ها | [phase-17](phases/phase-17-settings-onboarding.md) |
| ۱۸ | بازیابی و اسناد | ادامه از چک‌پوینت، پاک‌سازی، e2e | [phase-18](phases/phase-18-hardening-docs.md) |

بخش «تصمیم‌های گرفته‌شده» اضافه شود: *«گفتگوی آزمایشگاه و پروژه، تاریخچه‌ی append-only دارند و هنگام ادامه‌ی گفتگوی قدیمی مودال هشدار هزینه می‌آید. اسکیل راهنما (`playbook`) جدا از قالب است، به هر ایجنت جداگانه وصل می‌شود و در لحظه‌ی ساخت اجرا snapshot می‌شود. آپلود کاربر فقط از `store_upload` وارد می‌شود.»*

### `STATUS.md`
در جدول فازها هفت ردیف تازه با وضعیت ☐ اضافه کن؛ **«سشن بعدی از اینجا شروع کند»** را عوض کن: «فازهای ۰ تا ۱۱ تمام‌اند. فاز ۱۲ را شروع کن و به ترتیب پیش برو؛ بعد از فاز ۱۲ باید تست رگرسیون Gemini قرمز-سپس-سبز شده باشد.» موارد «روی ماشین خودت» هر فاز را به فهرست باز اضافه کن.

### `CLAUDE.md`
در «ساختار»: `apps/panel/` شامل مدل‌های گفتگو، `static/panel/` و `setup.py`؛ `apps/workflows/` شامل `uploads.py` و `skill_runtime.py`. در «قوانین سخت»:

16. **اسکیل راهنما** فقط با ابزارهای `skill_*` خوانده می‌شود: فقط‌خواندنی، فقط از snapshot همان `Run.skills` و همان ایجنت؛ هیچ فایلی از `scripts/` اجرا یا خوانده نمی‌شود.
17. **آپلود کاربر** فقط از `store_upload` وارد می‌شود (اعتبارسنجی و بازکدگذاری). بایت آپلود در state گراف، `RunEvent`، `RunMessage` و تاریخچه نمی‌ماند؛ فقط `upload_id` و `asset_id`.
18. **UI:** بدون ایموجی؛ آیکون فقط با `{% icon %}`؛ رنگ فقط از توکن‌های `panel.css`؛ هر CDN pin‌شده. تست guard فاز ۱۳ سبز بماند.
19. **هر پیام خطایی** که ذخیره یا نمایش داده می‌شود از `scrub` می‌گذرد.
20. **ادامه‌ی گفتگوی قدیمی** (آخرین تماس موفق قدیمی‌تر از `Provider.cache_ttl_seconds` و حجم ≥ `CACHE_WARN_MIN_TOKENS`) فقط با تایید کاربر در مودال؛ تاریخچه‌ی گفتگو append-only است و وسطش چیزی عوض نمی‌شود.

در «دام‌های شناخته‌شده»: *`make run` با reload thread اجراها را می‌کُشد؛ برای اجرای واقعی `make run-stable`. ستون `LLMCall.run_id` برای شناسه‌ی گفتگوی آزمایشگاه هم به کار می‌رود. `cache_ttl_seconds` عدد تقریبی است؛ با `cached_tokens` واقعی تنظیمش کن. مقدار `lucide` و متغیرهای daisyUI را بعد از هر ارتقا در مرورگر وارسی کن.*

### `docs/architecture-agents.md`
سه بخش تازه (خلاصه‌ی دو سه خطی هر کدام، با ارجاع به فاز):
- **§۱۱ ورودی کاربر:** `Upload` ← `register_upload` ← `Asset(found_by="user")`؛ ورودی `source` و مسیر `from_source`؛ `user_assets` به سناریو.
- **§۱۲ اسکیل راهنما:** `Skill.kind`، `SkillBinding`، `Run.skills`، `skill_runtime.for_run` و ابزارهای `skill_*`؛ دو حالت تحویل (`index` و `inline`) و دلیل (نقش‌های بدون ابزار).
- **§۱۳ گفتگوی آزمایشگاه و کش:** `ChatThread` با `run_id=thread.id` برای کلید چسبنده؛ تاریخچه‌ی append-only؛ منطق `cache_state` و مودال.

## ترتیب اجرا برای Claude Code

۱) فاز ۱۲ و commit `phase-12: hotfixes` (با تست رگرسیون قرمز-سپس-سبز). ۲) فاز ۱۳. ۳) فاز ۱۴ (مدل `Upload` و migration). ۴) فاز ۱۵ (دو migration: `llm` و `panel`). ۵) فاز ۱۶ (migration `workflows`، `uv add pyyaml`). ۶) فاز ۱۷. ۷) فاز ۱۸. بعد از هر فاز `make lint && make test && uv run python manage.py doctor` و به‌روزرسانی `STATUS.md`. جایی که سند «روی ماشین خودت» دارد، منتظر تایید من بمان؛ حدس نزن.

## معیار پذیرش
- [ ] `test_recovery.py` و `test_e2e_studio.py` و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** وسط یک اجرا سرور را بکش و بالا بیاور؛ بنر می‌آید و «ادامه از آخرین مرحله» اجرا را کامل می‌کند.
- [ ] **روی ماشین خودت:** چت پروژه را وسط جواب‌دادن قطع کن؛ بعد از ری‌استارت دوباره می‌شود پیام داد.
- [ ] `cleanup_uploads --dry-run` فقط آپلودهای بی‌ارجاع و قدیمی را فهرست می‌کند.
- [ ] `doctor` روی پروژه‌ی تازه می‌گوید چه چیزی کم است.
- [ ] `README.md`، `STATUS.md`، `CLAUDE.md` و `architecture-agents.md` با واقعیت یکی‌اند.

## دام‌ها
- `graph.stream(None, cfg)` فقط از **آخرین چک‌پوینت ذخیره‌شده** ادامه می‌دهد؛ کاری که وسط یک نود (مثلاً وسط تماس مدل) قطع شده از ابتدای همان نود تکرار می‌شود، پس هزینه‌ی آن نود دوباره حساب می‌شود.
- با `LANGGRAPH_CHECKPOINTER=memory` ادامه ممکن نیست؛ پیام روشن همین است.
- `_threads` فقط در حافظه است؛ اگر روزی با چند worker اجرا کردی، `is_orphan` را باید از ستون قفل/heartbeat در DB بخوانی.
