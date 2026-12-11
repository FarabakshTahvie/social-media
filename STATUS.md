# STATUS — هماهنگی بین سشن‌ها

> قانون: هر سشن Claude Code اول `CLAUDE.md` و این فایل را بخواند، و **آخر کار** این فایل را به‌روز و commit کند. چیزی که اینجا نیست، سشن بعدی نمی‌داند.

**آخرین به‌روزرسانی:** 2026-12-12 · **فاز جاری:** ۲۸ (زیرساخت: رشته‌ی پایدار، پنجره‌ی تصویر، هزینه‌ی cache‌دار) تمام، منتظر تست روی ماشین خودت · **آخرین `make test`:** `305 passed` (۱۵ تست جدید فاز ۲۸ و همه‌ی تست‌های قدیمی سبز؛ `ruff` OK، در `doctor` فقط Chromium محلی نصب نیست)

## پیشرفت فازها
| فاز | وضعیت | یادداشت |
| --- | --- | --- |
| ۰ محیط پروژه | ☑ تمام | Postgres 18.6 محلی + `PostgresSaver.setup()` + `doctor` همگی OK |
| ۱ هسته‌ی داده | ☑ تمام | مدل‌ها، رمزنگاری Fernet، ادمین، `seed_models` و ۵ تست سبز |
| ۲ Gateway مدل‌ها | ☑ تمام | آداپترهای OpenAI-compat و Gemini، روتر، کلید چسبنده، effort، ۲۵ تست جدید سبز |
| ۳ API و پنل (htmx) | ☑ تمام | DRF، پنل فارسی RTL با htmx + CDN، کلید/پروفایل/چت/مصرف، ۱۳ تست جدید سبز |
| ۴ اجرای LangGraph | ☑ تمام | Run/Event/FileRevision/Asset/Skill، `runner.py`، گراف `demo`، تایم‌لاین زنده، ازسرگیری در Postgres بین دو پروسه‌ی جدا تایید شد |
| ۵ ابزارهای وب و image_finder | ☑ تمام | `services/keys.py` و `clients.py`، `llm/structured.py`، `agent_loop.py`، `tools_fs.py`، `assets.py`، `tools_web.py`، `tools_media.py`، `image_finder.py`، ۱۷ تست جدید سبز |
| ۶ ترنسکریپت | ☑ تمام | `apps/workflows/transcript.py`، ثبت `workflow=transcript`، تست صوت و متن و `redact` سبز |
| ۷ پژوهش، سناریو، تایید، DesignSpec | ☑ تمام | `contracts.py` (`ResearchBrief`، `ScenarioPackage`، `DesignSpec`)، `prompts.py`، ۲ تست قرارداد سبز (گراف `slides.py` در فاز ۸ کامل می‌شود) |
| ۸ ساخت اسلاید | ☑ تمام | Chromium نصب شد؛ `slide-kit` (وزیرمتن محلی + `base.css`)، `render_policy.py`، `slide_lint.py`، `render.py`، `tools_slides.py`، گراف کامل `slides`، ۱۴ تست جدید سبز + smoke رندر Chromium `1080x1350` OK |
| ۹ QA و سخت‌سازی | ☑ تمام | `cleanup_runs`، بودجه‌ی توکن (`BudgetExceeded` ← `failed`)، لغو cooperative در runner، ممیزی نشت کلید در `LLMCall`/`RunEvent`، `test_hardening.py` (۶ تست سبز؛ ممیزی امنیتی بدون تماس مستقیم SDK، بدون `|safe` و CDN pin‌شده تایید شد) |
| ۱۰ Orchestrator مکالمه‌ای | ☑ تمام | `orchestrator_chat.py` (چشم‌های متنی/تصویری و `delegate_edit`/`find_image`)، بخش چت در `run_detail.html` و polling، `test_orchestrator_chat.py` (۶ تست جدید سبز) |
| ۱۱ اسکیل و قالب | ☑ تمام | `skill_filters.py`، `skills.py` (پاک‌سازی SVG، نسخه‌بندی، ارتقا، instantiate، فاصله‌ی پیکسلی)، `skill_author.py`، ابزارهای اسکیل در چت، صفحه‌ی «اسکیل‌ها» در پنل، ۱۶ تست جدید سبز |
| ۱۲ رفع باگ‌های فوری | ☑ تمام | بستن کلاینت در `gemini.py` و `openai_compat.py`، خطاهای `httpx2`/`httpcore2`، جایگزینی `github-markdown-css` و پشتیبانی `409` + toast در `base.html`، رفع لینک `runs.html`، `scrub` کلید در `router.py`/`keytest.py`، کلید چسبنده‌ی DB-backed (`_sticky_key_id`)، حذف مسیر `test` از `ServiceKeyViewSet`، ۷ تست جدید سبز (`test_phase12_hotfixes.py`) |
| ۱۳ سیستم طراحی و پوسته | ☑ تمام | `panel.css`/`panel.js` (توکن‌های graphite، تم روشن/تیره، Lucide 1.88.0، toast، markdown)، `base.html` + `_nav`/`_page_header`/`_empty`/`_status`، تگ `icon` و فیلترهای `status_fa`/`slide_status_fa`، `panel/htmx.py:toast()`، حذف همه‌ی ایموجی/پیکان‌ها، برچسب‌های آمار فارسی + `num`، `STATIC_URL` مطلق، ۹ تست جدید (`test_panel_shell.py`) |
| ۱۴ استودیو و صفحه‌ی پروژه | ☑ تمام | مدل `Upload` (+ migration `0002_upload`)، `uploads.py`، `register_upload`، مسیر `from_source` و `user_assets` در `slides.py` و `prompts.py`، استودیو `/panel/` + `run_new` + آپلود/سرو فایل، بازطراحی `run_detail` با stepper/تله‌متری/گالری/lightbox/ZIP/تایید ساختاریافته‌ی سناریو با نمونه‌ی زنده پالت + `feedback`، فهرست و فیلتر `runs.html`، ۱۰ تست جدید (`test_studio.py`) |
| ۱۵ آزمایشگاه مدل‌ها | ☑ تمام | مدل‌های `ChatThread`/`ChatMessage` (`panel/0001_initial`)، `Provider.cache_ttl_seconds` (`llm/0002`)، `RunMessage.attachments` (`workflows/0003`)، `apps/panel/chat.py` (`build_messages`, `cache_state`, `capability_problem`)، `/panel/lab/` (سایدبار تاریخچه، قفل پروفایل، نمایش همه‌ی پروفایل‌ها، پیوست تصویر/صوت با سقف ۶، کلید چسبنده‌ی `thread.id`، نوار کانتکست)، مودال `_stale_modal.html` در آزمایشگاه و چت پروژه، پیوست تصویر/لوگو در چت پروژه + `VIEW_TOOL`، ریدایرکت `/panel/playground/` ← `/panel/lab/`، ۱۳ تست جدید (`test_lab.py`) |
| ۱۶ اسکیل‌های دستی | ☑ تمام | اسکیل‌های دستی playbook (آپلود ZIP/MD)، اعتبارسنجی front-matter، فیلتر scripts، مدل SkillBinding و Run.skills، ماژول `skill_runtime.py` و ابزارهای `skill_*`، اتصال به research/scenario/builder/editor/orchestrator_chat/skill_author، ۳ تب کتابخانه/ماتریس/آپلود در پنل اسکیل‌ها، چک‌لیست اسکیل‌ها در استودیو، ۱۹ تست جدید سبز (`test_playbook_skills.py`) |
| ۱۷ | کلیدها و مدل‌ها | ☑ تمام | `apps/panel/setup.py` + `labels.py` + `router.usable_keys`، چک‌لیست در استودیو، گروه‌بندی کلیدها بر اساس provider با ویرایش `base_url` و تست فارسی، `services/keytest.py` (Tavily/Firecrawl) + `/panel/api/service-keys/<id>/test/`، آکاردئون پروفایل‌ها با ترتیب فارسی و زنجیره و تنظیمات پیشرفته، `summarize` با `by_agent`/`by_run`/`cache_rate` و جزئیات مصرف هر پروژه، ۱۰ تست جدید سبز (`test_settings_pages.py`) |
| ۱۸ | بازیابی و نهایی‌سازی | ☑ تمام | بازیابی اجرا بعد از ری‌استارت (`alive`/`chat_alive`/`is_orphan`/`heal_busy`/`continue_` + بنر `_orphan_banner.html` و `/continue/` و `/fail-orphan/` و `make run-stable`)، `cleanup_uploads` (با `--dry-run` و `--include-finished`)، ادغام `setup_status` در `doctor`، حذف قالب‌های بلااستفاده (`_key_section.html`، `_chat_turn.html`، `playground.html`)، به‌روزرسانی اسناد و `CLAUDE.md`، ۹ تست جدید سبز (`test_recovery.py` و `test_e2e_studio.py`) |
| ۱۹ | رفع باگ‌های اجرا، gateway و CDN | ☑ تمام | ترد اختصاصی `BrowserWorker` در `render.py`، بسته‌بندی خطای شبکه در `fetch_image_bytes` و فیلتر دامنه‌ها + `POOL=16` و محافظ `except Exception` در `image_finder.py`، throttle در `clients.py` و کاهش cooldown به ۱۵ ثانیه، `ServiceConfig` + `base_url` برای Gemini/Tavily/Firecrawl، `RenderCDN`/`RenderSettings` و صفحه‌ی `/panel/network/`، ۸ تست جدید سبز (و ۱ `xfail` برای حذف پیشوند مسیر در Firecrawl SDK) |
| ۲۰ | Orchestrator اول و ورودی آزاد | ☑ تمام | آپلود و استخراج سند (`txt/md/pdf/docx`) در `uploads.py`/`documents.py`، ابزارهای `tools_inputs.py` (`read_document`، `transcribe_audio`، `web_research` با سقف ۳)، نود `plan` و بوم `auto` و `snap_canvas` و هم‌گام‌سازی `canvas` در `prep_assets`، رویداد `step`، قرارداد جدید `POST /panel/new/` و انتخاب بوم در کارت تایید، تست‌های `test_documents.py`/`test_plan_inputs.py` و بازنویسی `test_studio.py`/`test_e2e_slides.py`/`test_e2e_studio.py`/`test_playbook_skills.py` همگی سبز |
| ۲۱ | بازبینی بصری کور و اصلاح | ☑ تمام | تنظیمات `QA_ENABLED`/`QA_MAX_ROUNDS`/`QA_IMAGE_SIDE`، منطق خالص `apps/workflows/qa.py`، نودهای `visual_qa` و `review` و `final_report` در `slides.py`، پرامپت `REVIEW`، برچسب‌های `qa` و رویداد `_event.html`، تست‌های `test_qa.py` و `test_qa_loop.py` + بازنویسی تست‌های e2e قدیمی (`209 passed, 1 xfailed`) |
| ۲۲ | فضای کار پروژه و جریان زنده | ☑ تمام | رابط سه‌ستونه، تزریق فیلد `why` متمرکز، پولر واحد `/flow/` با ۲۰۴، درخت فایل `apps/panel/tree.py` + مودال پیش‌نمایش اسلایدها، ضبط صوت مرورگر، پذیرش انواع پیوست در چت پروژه، کلاینت REST مستقیم Firecrawl (`239 passed`) |
| ۲۳ | رونویسی با API اختصاصی (Whisper) | ☑ تمام | فیلد `LLMModel.api` (migration `llm/0003_llmmodel_api`)، `adapters/transcription.py`، `OpenAICompatAdapter.transcribe`، `ChatResult.json_text`، skip شدن گام رونویسی در روتر (`needs_audio`/`unsupported_audio_format`/`unsupported_api`)، تست کلید با WAV ساکت، provider/model سیدشده‌ی `whisper`/`whisper-1`، ۱۴ تست جدید (`253 passed`) |
| ۲۴ | بریف اصلاحی: StructuredOutput، میکروفون آزمایشگاه، پرسش `plan` | ⚠ تمام ولی مورد باز دارد | `structured.py` با `max_tokens` پیش‌فرض ۸۰۰۰ (سقف ۱۶۰۰۰) و تشخیص قطع‌شدن (`finish_reason` + heuristic) جدا از خرابی JSON؛ پیام فارسی `RuntimeError` در `scenario()`؛ دکمه‌ی میکروفون در `lab.html`؛ `ToolSpec.pauses` + `AgentResult.question` + `ASK_USER_TOOL` و `interrupt({"kind": "ask_user"})` در نود `plan` (فقط یک‌بار، پاسخ فقط سند/صوت)؛ `flow.py` حباب پرسش/پاسخ و حذف کارت تایید برای این kind؛ `run_chat` مسیر resume پاسخ و `run_resume` نگهبان متقارن؛ قانون ۲۶ در `CLAUDE.md`؛ ۹ تست جدید (`261 passed, 1 failed` — آن یک مورد از قبل روی HEAD قرمز است) |
| ۲۵ | بریف اصلاحی: مرز نقش Orchestrator و اسکرول پایدار | ⚠ تمام ولی مورد باز دارد | حذف `read_slide` از `CHAT_TOOLS` و `REVIEW_TOOLS` (تابعش در `orchestrator_chat.py` برای تست‌ها ماند)؛ بازنویسی پرامپت‌های `ORCHESTRATOR_CHAT`، `EDITOR` و `REVIEW` به زبان چیزهای دیدنی؛ جایگزینی `stick` با `settle()` + `ResizeObserver` روی `.ws-col`/`#flow-scroll` و `overflow-anchor: none`؛ افزودن `.ws-scrollwrap` و دکمه‌ی `#jump-bottom` در `run_detail.html` و استایلش در `panel.css`؛ قوانین ۱۱ و ۲۷ در `CLAUDE.md` و به‌روزرسانی `docs/README.md` و `docs/architecture-agents.md`؛ ۶ تست جدید (`test_orchestrator_boundary.py`، `test_flow_scroll.py`) سبز (`267 passed, 1 failed` — تنها قرمز از قبل روی HEAD) |
| ۲۶ | بریف اصلاحی: خطای `look`، حافظه‌ی دیدن و چرخه‌ی Orchestrator | ⚠ تمام ولی مورد باز دارد | `tools_media.ask_vision` و `generate_for` (`ctx.extra.get("generate") or router.generate` با `LOOK_SIDE=1280`)؛ `view_slide` (تا ۴ اسلاید) و `look_slide` (تا ۸ اسلاید) با سازگاری شکل قدیمی `{"scene": ...}` و یادداشت متنی خودکار vision در `view_slide`؛ `FAULT_LIMIT=2` و `IMAGE_TURN_RULE` با برچسب `image: <name>` در `agent_loop.py`؛ `FINALIZE_CHAT` و `finalize` در `run_turn`؛ قانون‌های ۲۸ و ۲۹ و دام جدید در `CLAUDE.md`؛ برچسب‌های `look`/`notes` در `labels.py`؛ ۳ فایل تست جدید (`test_vision_tools.py`، `test_agent_loop_guards.py`، `test_chat_turn_guards.py`، ۱۵ تست سبز) و به‌روزرسانی `test_orchestrator_chat.py` (`283 passed`) |
| ۲۷ | حالت تک‌نفره (ایجنت Chat) | ⚠ تمام ولی مورد باز دارد | `solo.py`، پروفایل `chat_agent`، ابزار `set_plan`، یال شرطی بعد از `init`، هدایت `run_turn`، انتخاب حالت در استودیو، `tests/test_solo_mode.py` (`290 passed`) |
| ۲۸ | زیرساخت: `AgentThread`، پنجره‌ی تصویر، هزینه‌ی cache‌دار | ⚠ تمام ولی مورد باز دارد | `price_cached_per_m` و `_cost` و `unpriced`، `AgentThread` و `threads.py`، پنجره‌ی لغزان تصویر و `_auto_notes` و بودجه و `VIEW_SIDE=768` در `agent_loop.py`، `describe_images`/`list_assets` در `tools_media.py`، سیم‌کشی `IMAGES_SOLO`/`IMAGES_ORCHESTRATOR` و ۳ فایل تست جدید (`305 passed`) |

وضعیت‌ها: ☐ شروع‌نشده · ◐ در حال انجام · ☑ تمام (معیار پذیرش سبز) · ⚠ تمام ولی مورد باز دارد.

## «روی ماشین خودت» که هنوز باز است
(هر مورد را وقتی واقعاً تست کردی تیک بزن؛ این‌ها را کد مرجع نتوانست تست کند)
- [x] Postgres واقعی و `PostgresSaver.setup()` / ازسرگیری بعد از ری‌استارت (فاز ۰، ۴) — هر دو روی Postgres 18.6 محلی تایید شدند (pause در پروسه ۱ و resume در پروسه ۲ با خروجی demo کامل)
- [ ] تماس واقعی Gemini / DeepSeek / Claude + مقدار `model_id` دیپ‌سیک (فاز ۲)
- [ ] `cached_tokens` در حلقه‌ی چندنوبتی غیرصفر می‌شود؛ کلید چسبنده کار می‌کند (فاز ۲)
- [ ] مقدار `effort` هر مدل را با کلید واقعی بسنج؛ قالب Claude (`effort_template`) را با gateway خودت تنظیم کن (فاز ۲)
- [ ] Firecrawl images / Tavily / scrape با کلید واقعی (فاز ۵)
- [ ] صوت واقعی در ترنسکریپت (فاز ۶)
- [x] Chromium: رندر، CDN pin‌شده، کش، بلاک تصویر ریموت و آدرس خصوصی (فاز ۸) — Chromium 159 نصب و رندر واقعی `1080x1350` با وزیرمتن محلی تایید شد (تست CDN/بلاک واقعی روی نیاز به شبکه/کلید باقی است)
- [ ] کیفیت query فارسی و انتخاب تصویر با vision روی موضوع واقعی (فاز ۵)
- [ ] بازتولید واقعی یک اسلاید با `skill_author` (فاز ۱۱) و کیفیت Builder موازی با DesignSpec مشترک (فاز ۸)
- [x] پوسته‌ی پنل (فاز ۱۳): تم روشن/تیره بدون چشمک و ماندگار بعد از رفرش، سایدبار در RTL سمت راست و drawer موبایل، همه‌ی آیکون‌ها بعد از swap‌های htmx رندر می‌شوند (Chromium + Playwright روی ماشین خودم تایید شد؛ کنتراست توکن‌ها ≥ ۴٫۵:۱ محاسبه شد)
- [ ] بررسی چشمی صفحه‌های ۱۴ تا ۱۷ بعد از بازطراحی هرکدام
- [ ] **روی ماشین خودت (فاز ۱۷):** دیتابیس تازه (بدون seed) ← استودیو پیام `seed_models` بدهد؛ پس از seed و ثبت کلیدها چک‌لیست سبز شود؛ تست کلید Gemini/DeepSeek/Claude/Tavily/Firecrawl پیام فارسی درست بدهد؛ `base_url` خالی برای `openai_compat` هشدار بدهد؛ صفحه‌ی مدل‌ها با آکاردئون و صفحه‌ی مصرف با نرخ کش بررسی چشمی شود
- [ ] **روی ماشین خودت (فاز ۱۸):** وسط یک اجرا سرور را بکش و بالا بیاور؛ بنر «اجرا با ری‌استارت سرور قطع شد» می‌آید و «ادامه از آخرین مرحله» اجرا را کامل می‌کند؛ چت پروژه را وسط جواب‌دادن قطع کن و بعد از ری‌استارت دوباره پیام بفرست؛ چک‌لیست QA رابط (عرض ۳۶۰px، تمرکز صفحه‌کلید، `Esc` مودال/lightbox، تم روشن/تیره) را در مرورگر واقعی وارسی کن
- [ ] **روی ماشین خودت (فاز ۱۹):** اجرای واقعی با ≥۴ اسلاید (بدون `SynchronousOnlyOperation`/`greenlet.error` و ادامه‌ی کار در صورت خطای شبکه/فیلترشکن وسط `image_finder`)؛ بررسی چشمی `base_url` هر سه سرویس در `/panel/keys/` و ۴ CDN پیش‌فرض در `/panel/network/`
- [ ] **روی ماشین خودت (فاز ۲۰):** PDF فارسی واقعی را آپلود کن و خروجی `research/inputs/<id>.txt` را بخوان (بررسی کیفیت ترتیب/اتصال حروف در `pypdf`)؛ یک PDF/docx فارسی آپلود کن و موضوع نده تا بدون `web_search` و با بوم `auto` (مثلاً `1080x1920` برای محتوای استوری‌مانند) ساخته شود؛ همچنین یک اجرای فقط با موضوع تست کن تا `web_research` صدا زده شود.
- [ ] **روی ماشین خودت (فاز ۲۱):** یک دک ۶ اسلایدی با عمداً یک اسلاید ناهماهنگ بساز یا `s3.html` را دستکاری کن تا `qa` آن را `blocker` گزارش دهد، `review` اصلاحش کند، پیام کوتاه فارسی در چت بیاید و توکن تماس `qa` در صفحه‌ی مصرف زیر «بازبین بصری» دیده شود؛ در صورت نیاز `QA_IMAGE_SIDE` یا گام اول پروفایل `vision` را تنظیم کن.
- [ ] **روی ماشین خودت (فاز ۲۲):** از `/panel/` یک سند و یک صوت ضبط‌شده با دکمه‌ی میکروفون پیوست کن و بوم را خودکار بگذار؛ در صفحه‌ی پروژه ستون راست منو، وسط روند کار و چپ درخت فایل را بررسی کن؛ دکمه‌ی ضبط صوت و آپلود در چت پروژه، مودال پیش‌نمایش اسلایدها و تست REST فایرکراول را در مرورگر واقعی چک کن.
- [ ] **روی ماشین خودت (فاز ۲۴):** (۱) همان پروژه‌ی سند+صوتی که `StructuredOutputError` داد را دوباره بساز؛ سناریو باید کامل شود. اگر باز قطع شد، ببین با چند retry و رسیدن به سقف ۱۶۰۰۰ درست می‌شود و نتیجه را اینجا بنویس. (۲) آیا `finish_reason` واقعی Claude از این gateway هنگام قطع‌شدن `"length"` است؟ یک `LLMCall.response` واقعی را ببین. (۳) در `/panel/lab/` دکمه‌ی میکروفون کنار گیره است؛ یک جمله ضبط کن، WAV ساخته شود و با پروفایل `transcript`/گام Whisper درست رونویسی شود. (۴) پروژه‌ای بساز و در موضوع بنویس «طبق سندی که فرستادم…» بدون پیوست؛ باید یک حباب پرسش فارسی بیاید، کادر پیام باز باشد و بعد از پاسخ اجرا ادامه پیدا کند. (۵) همان لحظه یک سند پیوست کن تا `read_document` بخواندش؛ پیوست عکس/لوگو باید با پیام فارسی رد شود. (۶) چند سناریوی مختلف بزن تا ببینی مدل واقعاً فقط یک‌بار و فقط وقتی گیر کرده می‌پرسد.
- [ ] **روی ماشین خودت (فاز ۲۵):** (۱) بعد از یک ساخت واقعی بنویس «عنوان اسلاید ۲ بزرگه» و بررسی کن `read_slide` نیامده و دستور `delegate_edit` بدون سلکتور و شماره‌ی خط است (و اولین ابزار ویرایشگر `fs_read` است)؛ در نود `review` هم وقتی QA یک blocker می‌دهد، Orchestrator فقط با `slide_card` و `view_slide` نگاه کند و بدون خواندن کد `delegate_edit` بدهد. (۲) در اجرای زنده وسط صفحه بایست و ۳۰ ثانیه صبر کن، چند سطر قدیمی را باز کن و ببین هیچ پرشی نیست و دکمه‌ی پایین دیده می‌شود؛ با کلیک دکمه ته صفحه می‌پرد و اسکرول به بالا دنبال‌کردن را قطع و دکمه را برمی‌گرداند؛ رفرش صفحه‌ی تمام‌شده، عرض ۳۶۰px و تم روشن/تیره را هم چک کن. (ابهام‌های مرورگری `htmx:beforeSwap` روی `hx-swap="none"` با OOB، پایداری `anchor`/`scrollTop` و کفایت اطلاعات دیدنی برای ویرایشگر نیاز به تایید با کنسول مرورگر زنده دارند.)
- [ ] **روی ماشین خودت (فاز ۲۶):** (۱) یک دک با ≥۵ اسلاید بساز و بنویس «روی اسلاید الف و ب و ج خط طلایی هست». در روند کار باید یک `look_slide` با فهرست `scenes` و جواب متنی یک‌خطی برای هر اسلاید ببینی، بدون هیچ `TypeError`. بعد یک `delegate_edit` برای هر یافته و جمع‌بندی فارسی. (۲) با `view_slide` دو اسلاید را بخواه؛ در «جزئیات» نتیجه‌ی ابزار بخش `VISION NOTES` باشد و متن assistant در نوبت بعد با یک خط برای هر اسلاید شروع شود (در جزئیات تماس نگاه کن). (۳) کلیدهای پروفایل `vision` را موقتاً غیرفعال کن؛ `look_slide` دوبار شکست بخورد و بار سوم «switched off» بگیرد؛ نوبت باید در چند قدم با پیام روشن به کاربر تمام شود، نه ۱۶ قدم. (۴) چیزی را بخواه که وجود ندارد («ستاره‌ی بنفش در اسلاید ۲»)؛ بعد از حداکثر ۳ تماس بازرسی باید یک پرسش کوتاه از تو بپرسد. (۵) در `/panel/usage/` ایجنت‌های «ارکستراتور · پرسش بصری» و «ارکستراتور · یادداشت بصری» دیده شوند و هزینه‌شان در برابر تماس‌های اصلی ناچیز باشد. (ابهام‌های اجرای واقعی: نوشتن خط خلاصه توسط Sonnet/DeepSeek در نوبت تصویر، رفتار Gemini با ۸ تصویر در `look_slide` و الگوی `pattern` داخل `items` آرایه، و کفایت `LOOK_SIDE=1280` برای خط نازک.)
- [ ] **روی ماشین خودت (فاز ۲۳):** Whisper واقعی با gateway خودت را تست کن و نتیجه‌ی «ابهام‌ها» را اینجا بنویس: (۱) آیا `response_format=verbose_json` + `timestamp_granularities` پذیرفته می‌شود (اگر ۴۰۰ داد، `default_params` مدل را در ادمین به `{"response_format": "json"}` عوض کن، منطق را نه)؛ (۲) سقف حجم فایل gateway (OpenAI: ۲۵MB؛ سقف آپلود پروژه ۱۸MB است)؛ (۳) آیا `language="fa"` پذیرفته می‌شود؛ (۴) کیفیت فارسی Whisper در برابر Gemini روی یک صوت واقعی. مسیر: `/panel/keys/` کلید provider «Whisper» ← «تست» باید `OK` بدهد؛ در `/panel/models/` گام Whisper را به پروفایل «تبدیل صوت به متن» اضافه/اول کن؛ در `/panel/lab/` یک mp3 یا wav پیوست کن (بدون صوت باید پیام «این مدل فقط صوت را رونویسی می‌کند» بیاید و در جزئیات تماس `duration` دیده شود)؛ یک `.aac` بده تا گام Whisper رد شود و Gemini جواب بدهد؛ از `/panel/` یک صدای ضبط‌شده بده تا `transcribe_audio` از مسیر Whisper اجرا شود.
- [ ] **روی ماشین خودت (فاز ۲۷):** بعد از `seed_models` پروفایل «ایجنت Chat (تک‌نفره)» در `/panel/models/` دیده شود و کلید آماده داشته باشد.
- [ ] **روی ماشین خودت (فاز ۲۷):** یک پروژه‌ی تک‌نفره فقط با موضوع بساز. در روند کار فقط ایجنت Chat (و یابنده‌ی تصویر) دیده شود، کارت تایید نیاید، اول `set_plan` و بعد نوشتن و رندر باشد، اسلایدها در درخت بیایند و در پایان کادر پیام باز شود.
- [ ] **روی ماشین خودت (فاز ۲۷):** بنویس «عنوان اسلاید ۲ را کوتاه‌تر کن». باید `fs_edit` و `render_slide` ببینی و `delegate_edit` نبینی.
- [ ] **روی ماشین خودت (فاز ۲۷):** یک PDF فارسی با بوم خودکار بده و ببین بدون جستجوی وب از متن سند می‌سازد.
- [ ] **روی ماشین خودت (فاز ۲۷):** وسط ساخت «لغو» بزن؛ باید حداکثر بعد از ابزار در حال اجرا متوقف شود.
- [ ] **روی ماشین خودت (فاز ۲۷):** وسط ساخت سرور را ببند و دوباره بالا بیاور؛ «ادامه» باید بقیه‌ی اسلایدها را بسازد.
- [ ] **روی ماشین خودت (فاز ۲۷):** یک پروژه‌ی چند نفره بساز؛ رفتارش باید دقیقاً مثل قبل باشد.
- [ ] **روی ماشین خودت (فاز ۲۷):** یک موضوع یکسان را در هر دو حالت بساز و توکن ورودی، `cached_tokens`، هزینه و زمان را در `STATUS.md` مقایسه کن (و ابهام‌های `max_tokens=16000`، schema `set_plan` در Gemini، ادامه‌ی پیوسته تا پایان و `cached_tokens` از قدم دوم به بعد را بررسی و اینجا ثبت کن).
- [ ] **روی ماشین خودت (فاز ۲۸):** (۱) `price_cached_per_m` مدل‌ها را از قیمت gateway خودت در ادمین بگذار و هزینه‌ی یک اجرا را با قبل مقایسه کن (و تماس‌های بی‌قیمت در یادداشت «بدون قیمت» در صفحه‌ی مصرف دیده شوند)؛ (۲) در یک اجرای تک‌نفره ستون `cached_tokens` را ببین: بعد از هر حذف دسته‌ای باید یک افت و بعد برگشت باشد؛ (۳) در آزمایشگاه یک عکس به پروفایل DeepSeek بده و ببین واقعاً می‌بیند.

## تصمیم‌های گرفته‌شده
- Playwright برای رندر؛ شبکه‌ی رندر = allow-list CDN با نسخه‌ی pin‌شده + کش دیسکی؛ تصویر فقط محلی (Firecrawl).
- یک Builder جدا برای هر اسلاید + **DesignSpec مشترک** (قرارداد طراحی تاییدشده همراه سناریو). اگر نتیجه یکدست نبود، گزینه‌ی «اسلاید اول مرجع» یا «یک Builder برای کل دک» را امتحان کن.
- Orchestrator بعد از ساخت هم زنده است و اسلایدها را می‌بیند (`slide_card`، `view_slide`)، ویرایش را با `delegate_edit` می‌سپارد.
- `effort` فیلد متنی آزاد روی هر گام؛ نگاشت به پارامتر هر provider در `LLMModel.effort_template`.
- اسکیل = نسخه‌دار، تاییدشده‌ها تغییرناپذیر، هر تغییر پیش‌نویس جدید که کاربر تایید می‌کند؛ ساخت فقط بعد از مصاحبه.

## مشکلات باز / ایده‌ها
- (خالی)

## سشن بعدی از اینجا شروع کند
همه‌ی فازهای ۰ تا ۲۳ تکمیل و تست شده‌اند و بریف‌های اصلاحی فاز ۲۴، ۲۵، ۲۶، فاز ۲۷ (حالت تک‌نفره: ایجنت Chat) و فاز ۲۸ (زیرساخت: رشته‌ی پایدار، پنجره‌ی تصویر، هزینه‌ی cache‌دار) پیاده شده‌اند (`305 passed`؛ `ruff` OK؛ در `doctor` تنها Chromium محلی نیاز به `uv run playwright install chromium` دارد). موارد «روی ماشین خودت» فازهای ۲۴ تا ۲۸ هنوز باز است.

یافته‌های فاز ۲۸ (زیرساخت: `AgentThread`، پنجره‌ی تصویر، هزینه‌ی cache‌دار):
- هزینه‌ی cache‌دار: فیلد اختیاری `LLMModel.price_cached_per_m` (migration `llm/0004_llmmodel_price_cached_per_m`) و محاسبه‌ی `_cost` با کسر `cached = min(usage.cached_tokens, usage.input_tokens)` و شمارش `unpriced` در `panel/usage.py` و نمایش هشدار در `_usage.html` اضافه شد.
- رشته‌ی پایدار: مدل `AgentThread(run, key)` (migration `workflows/0008_agentthread`) و ماژول `apps/workflows/threads.py` (`strip_images`، `repair` برای `tool_call`های بی‌جواب، `load`، `save`، `exists`) و پارامتر `thread` در `run_agent` پیاده شدند (ذخیره در مرز هر قدم و پس از `finalize`؛ `AgentThread` تا فاز ۲۹ فقط در تست استفاده می‌شود).
- پنجره‌ی لغزان تصویر و یادداشت خودکار: در `agent_loop.py` تصاویر خروجی ابزارها با `VIEW_SIDE=768` در `messages` می‌مانند و هنگام عبور از سقف پنجره (`IMAGES_ORCHESTRATOR=(10, 40)`، `IMAGES_BUILDER=(5, 20)`، `IMAGES_SOLO=(10, 40)`) به‌صورت دسته‌ای تا نصف پنجره با `IMAGE_PLACEHOLDER` جایگزین می‌شوند تا کش پیشوندی کمتر بشکند؛ بودجه‌ی دیدن با `IMAGE_LIMIT_TEXT` اعمال می‌شود بدون حذف ابزار از `tools`؛ و هر ابزار تصویرساز در صورت نبود `VISION NOTES` از `_auto_notes` (`tools_media.describe_images`) یادداشت متنی می‌گیرد (`LIST_ASSETS_TOOL` نیز در `tools_media.py` تعریف شد).
- تست‌های قدیمی که پیش‌فرض تک‌نوبتی بودن تصویر یا متن `shown for this turn only` یا ارجاع مستقیم به لیست پیام‌ها داشتند (`test_agent_loop_guards.py`، `test_orchestrator_chat.py`، `test_vision_tools.py`، `test_lab.py`، `test_e2e_studio.py`) با رفتار پنجره‌ای جدید هم‌تراز و بازنویسی شدند و ۳ فایل تست جدید (`tests/test_cost_cached.py`، `tests/test_agent_threads.py`، `tests/test_image_window.py` + `tests/agent_fakes.py`) اضافه شدند.
- نکته برای ابهام‌های اجرای واقعی: چون `doctor` در محیط فعلی `FAIL setup: Chromium برای رندر اسلاید` نشان داد (نیاز به `uv run playwright install chromium`) و تماس شبکه‌ای/کلید واقعی در دسترس نبود، موارد «روی ماشین خودت» فاز ۲۸ (هزینه‌ی واقعی با `price_cached_per_m`، رفتار `cached_tokens` حین حذف دسته‌ای، و قابلیت دیدن عکس در پروفایل DeepSeek) باز مانده‌اند.

یافته‌های فاز ۲۷ (حالت تک‌نفره):
- `Run.is_solo` بدون فیلد جدید روی `Run.input["agent_mode"] == "solo"` قرار گرفت و scope فایل‌سیستم `"solo"` به `SCOPES` اضافه شد.
- پروفایل `chat_agent` (با `claude-sonnet-5-5` و `gemini-3-6-flash`)، نقش اسکیل `solo` و برچسب‌های فارسی (`chat_agent`، `chat`، `set_plan`) اضافه شدند.
- ماژول `apps/workflows/solo.py` شامل ابزار `set_plan`، محافظ `_plan_first` روی `fs_write`، سقف `_capped` (`MAX_WEB_CALLS=8`)، گارد لغو و `MAX_TOKENS=16000`، نود گراف `solo_build` در `slides.py` با یال شرطی بعد از `init`، و هدایت `orchestrator_chat.run_turn` برای `run.is_solo` پیاده‌سازی شدند.
- در پنل: انتخابگر `agent_mode` در `_composer.html`، بررسی `_solo_ready()` در `run_new`، `composer_state` برای باز ماندن چت، `cache_state` با `chat` و نشان «تک‌نفره» در `_run_head.html` و `runs.html` اضافه شدند.
- **موارد باز برای بررسی روی ماشین خودت:** اجرای واقعی حالت تک‌نفره با کلیدهای واقعی برای بررسی پذیرش `max_tokens=16000` در gateway، پذیرش schema ابزار `set_plan` توسط Gemini، ادامه‌ی پیوسته تا پایان بدون توقف زودرس، `cached_tokens` از قدم دوم به بعد و مقایسه‌ی هزینه/زمان با حالت چند نفره.

یافته‌های فاز ۲۶ (بریف اصلاحی):
- ریشه‌ی خطای `TypeError` در `look`/`look_slide`: `run_turn` کلید `"generate": None` را در `Ctx.extra` می‌گذاشت و `ctx.extra.get("generate", router.generate)` مقدار `None` برمی‌گرداند. با `generate_for(ctx)` (`ctx.extra.get("generate") or router.generate`) در `tools_media.py` رفع شد و `ask_vision` تماس‌های vision را یکپارچه کرد (`LOOK_SIDE=1280`).
- دیدن چنداسلایدی و حافظه‌ی متنی: `view_slide` (تا ۴ اسلاید) و `look_slide` (تا ۸ اسلاید) با `_SeveralScenes` شکل قدیمی `{"scene": ...}` را هم می‌پذیرند. `view_slide` یک توضیح متنی خودکار با `ask_vision(..., suffix="notes")` در خروجی ابزار می‌گذارد (در خطای vision بی‌صدا حذف می‌شود تا دیدن نشکند) و `agent_loop` در نوبت تصویر `IMAGE_TURN_RULE` و برچسب `image: <stem>` می‌گذارد.
- پایداری چرخه‌ی ابزار: `run_agent` استثناهای غیرمنتظره (جز `ValidationError` و `WorkspaceError`) را به‌عنوان `system fault` می‌شمارد و بعد از `FAULT_LIMIT=2` بار پیاپی، آن ابزار را تا پایان همان نوبت خاموش می‌کند؛ موفقیت شمارنده را صفر می‌کند. همچنین `run_turn` از `finalize=FINALIZE_CHAT` استفاده می‌کند تا با پایان قدم‌ها جمع‌بندی بدون ابزار نوشته شود.
- **موارد باز برای بررسی روی ماشین خودت:** اجرای واقعی با مدل‌های Sonnet/DeepSeek و Gemini (بررسی ابهام‌های ۴گانه در `docs/phases/phase-26-vision-loop.md` شامل نوشتن متن قبل از ابزار در نوبت تصویر، پذیرش `pattern` در آرایه توسط Gemini، سقف ۸ تصویر و وضوح ۱۲۸۰).

یافته‌های فاز ۲۵ (بریف اصلاحی):
- ریشه‌ی خواندن کد توسط Orchestrator تعریف نقش و ابزار بود: `ToolSpec("read_slide", ...)` از `CHAT_TOOLS` در `orchestrator_chat.py` و `"read_slide"` از `REVIEW_TOOLS` در `slides.py` حذف شدند (خود تابع `read_slide` برای تست‌های مستقیم نگه داشته شد) و پرامپت‌های `ORCHESTRATOR_CHAT`، `EDITOR` و `REVIEW` صریحاً به زبان چیزهای دیدنی بازنویسی شدند.
- ریشه‌ی پرش صفحه در جریان زنده: جایگزینی OOB کل `#flow` باعث بسته شدن لحظه‌ای `<details>`ها و کوتاه شدن `scrollTop` قبل از `restoreFlow` می‌شد که پرچم قبلی `stick` را خراب می‌کرد. اکنون `#flow-scroll` دارای `overflow-anchor: none` است و تنها `settle()` (روی `ResizeObserver` روی `.ws-col` و `#flow-scroll`) موقعیت اسکرول را می‌نویسد (حالت `follow` به انتها می‌رود؛ در حالت ایستا عنصر لنگر بالای دید را در همان فاصله نگه می‌دارد). رویدادهای اسکرولِ ناشی از swap با `quiet` (۱۵۰ms روی `htmx:beforeSwap`) و `mine` نادیده گرفته می‌شوند. دکمه‌ی `#jump-bottom` داخل `.ws-scrollwrap` فقط هنگام نبودن در انتها نمایش داده می‌شود.
- **مورد باز برای بررسی روی ماشین خودت:** تایید در کنسول مرورگر واقعی که `htmx:beforeSwap` برای پاسخ‌های `hx-swap="none"` با OOB فایر می‌شود (و `detail.shouldSwap` درست است)، نبودن پرش در pollهای زنده و کفایت دستورهای غیرفنی Orchestrator برای ویرایشگر.

یافته‌های فاز ۲۴ (بریف اصلاحی):
- ریشه‌ی `StructuredOutputError` کمبود بودجه‌ی توکن بود، نه خرابی ساختار: `generate_model` حالا همیشه `params={"max_tokens": 8000}` می‌فرستد (سقف ۱۶۰۰۰) و در تلاش بعدی دو برابر می‌کند. تشخیص «قطع‌شدن» از دو سیگنال می‌آید: `finish_reason` (lower-cased، تا `MAX_TOKENS` گوگل هم بیفتد) و heuristic `_looks_truncated` (پاسخ با `}`/`]` تمام نشده). پیام ترمیم هم برای این دو حالت فرق دارد.
- `scenario()` در صورت شکست نهایی `RuntimeError` فارسی می‌دهد تا کاربر «کوتاه‌تر کن» ببیند، نه `StructuredOutputError` خام.
- مکانیزم «توقف ابزار»: `ToolSpec.pauses` + `AgentResult.question`؛ `run_agent` بعد از ابزار pausing بقیه‌ی tool_callهای همان نوبت را پردازش می‌کند و بدون تماس دوباره‌ی مدل با `stopped="ask_user"` برمی‌گردد. `ASK_USER_TOOL` تنها در نود `plan` و فقط در دور اول در فهرست ابزارهاست؛ دور دوم عمداً آن را ندارد.
- `interrupt({"kind": "ask_user"})` در `plan`، و در پنل: `_approval_ctx` برای این kind کارت نمی‌سازد و `_workspace_ctx` حالت را `idle` می‌کند (همان مسیر CSS چت بعد از ساخت) تا کادر پیام باز بماند. `run_chat` هنگام `WAITING` با kind دیگر ۴۰۹ می‌دهد و پیوست عکس/لوگو را با ۴۲۲ رد می‌کند؛ `run_resume` هم متقارن ۴۰۹ می‌دهد.
- `flow.py` پرسش و پاسخ را حباب چت می‌کند (`Bubble` با `ask<id>`/`ans<id>`) و `tool_call`/`tool_result` مربوط به `ask_user` را وارد لِین‌ها نمی‌کند.
- روی resume کل نود `plan` از اول اجرا می‌شود؛ سربرگ فاز «خواندن ورودی‌ها و برنامه‌ریزی» ممکن است دو بار دیده شود — ظاهری و عمدی است.


یافته‌ها و ویژگی‌های فاز ۲۳:
- موتور رونویسی حالا **داده** است نه کد: `LLMModel.api` (`chat` | `transcriptions`) تعیین می‌کند روتر `adapter.chat` را صدا بزند یا `adapter.transcribe`. هیچ تابع/endpoint تازه‌ای در روتر اضافه نشد؛ کلید چرخشی، fallback، `LLMCall`، `scrub` و بودجه دست‌نخورده کار می‌کنند.
- `apps/llm/adapters/transcription.py` تنها جای تصمیم «آیا این درخواست به مدل رونویسی می‌رود؟» است: `find_audio` (جدیدترین part `input_audio`)، `upload_name` (قالب‌های مجاز؛ `aac` عمداً نیست)، `to_transcript_json` (شکل `TranscriptDoc`) و `silent_wav_b64` برای تست کلید.
- گام رونویسی که نمی‌تواند سرویس بدهد **skip** می‌شود (`needs_audio` / `unsupported_audio_format` / `unsupported_api`) نه `bad_request`؛ چون `bad_request` در روتر یعنی «فوراً شکست» و fallback به Gemini را می‌کشت.
- `ChatResult.json_text` را فقط آداپتر رونویسی پر می‌کند و `generate_model` اول آن را می‌خواند؛ پس `transcribe_audio` بدون هیچ شاخه‌ای هم با Gemini و هم با Whisper کار می‌کند.
- زبان فقط راهنماست: از `input_audio.language` می‌آید (فقط کد ۲–۳ حرفی)، `clean_messages` آن را از پیام‌های چت پاک می‌کند و پارامتر صریح گام/مدل بر آن مقدم است.
- Whisper توکن ندارد: `Usage()` صفر، `cost_usd` خالی و مدت صوت در `LLMCall.response.duration`؛ پس سقف `token_budget` آن را نمی‌شمارد.
- `PROFILES` عمداً دست نخورد: مدل `whisper-1` سید می‌شود ولی گام آن را کاربر از `/panel/models/` به پروفایل `transcript` اضافه/جابه‌جا می‌کند (تست فاز ۱ تک‌گام بودن Gemini را گارد می‌کند).
- در آزمایشگاه، مدل رونویسی تک‌نوبتی است: هر پیام باید صوت داشته باشد (`capability_problem`) و فقط جدیدترین صوت رونویسی می‌شود.

یافته‌های فاز ۲۲:
- تزریق متمرکز فیلد `why` برای تمام ابزارها در `agent_loop.py` انجام شد.
- ماژول‌های `flow.py` (روند کار زنده) و `tree.py` (درخت فایل) همراه با پولر واحد `/flow/` اضافه شدند.
- پیاده‌سازی کلاینت مستقیم REST برای Firecrawl در `clients.py` جهت حفظ پیشوند مسیر `base_url`.
- مودال پیش‌نمایش اسلایدها و قابلیت ضبط صوت در مرورگر پیاده‌سازی شد.

یافته‌های فاز ۲۱:
- تعریف `unresolved` قطعی شد: اگر پس از آخرین `review` دور بعدی `visual_qa` اجرا نشده باشد (`qa_checked_after_edit=False`)، فقط صحنه‌هایی از `qa.need` آخرین QA که در `edited_all` نیستند به‌عنوان `unresolved` گزارش می‌شوند؛ در غیر این صورت (`qa_checked_after_edit=True`)، `need` همان آخرین QA ملاک است.
- در `assemble`، وضعیت `attention` به‌صورت زنده از `scene_state` بازمحاسبه می‌شود تا اسلایدهایی که در نود `review` اصلاح شده‌اند در خروجی نهایی باقی نمانند؛ همچنین `_auto_findings` در دور اول QA گزارش‌های `reports` (مثل `stopped != "final"`) را هم در نظر می‌گیرد.

یافته‌های فاز ۲۰:
- مقدار `mime` برای فایل‌های `.docx` (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`, ۷۱ کاراکتر) از سقف قبلی `Upload.mime` (`max_length=60`) بزرگ‌تر بود؛ در `0007_alter_upload_mime` به `max_length=100` افزایش یافت.
- در `decode_text`، کدگذاری `cp1256` حرف عربی `ي` (`U+064A`) دارد نه `ی` فارسی (`U+06CC`)؛ این مورد در `test_documents.py` لحاظ شد و متن ذخیره شده همیشه به UTF-8 تبدیل می‌شود.
- گراف اصلی به `START -> init -> plan -> scenario -> approval -> prep_assets -> image_finder -> dispatch -> build_slide -> assemble -> END` تغییر یافت و باگ هم‌گام‌سازی بوم در `prep_assets` رفع شد.

تصمیم‌ها و یافته‌های فاز ۱۹:
- `TavilyClient.__init__` از پارامتر `api_base_url` و `Firecrawl.__init__` از پارامتر `api_url` استفاده می‌کنند (تاییدشده با `inspect.signature`).
- تست `test_base_urls.py` تایید کرد که `google-genai` و `tavily` پیشوند مسیر روی `base_url` (مثل `/gw/gemini`) را حفظ می‌کنند، اما `firecrawl` پیشوند مسیر را از `api_url` حذف کرده و مستقیماً به `/v2/search` درخواست می‌زند (`xfail` ثبت شد و متن راهنمای ریشه‌ی ساب‌دامین در `keys.html` نگه داشته شد).
- در `GeminiAdapter.client(provider, api_key, timeout)`، حالت `provider=None` (برای تست‌های قدیمی) ایمن نگه داشته شد.
- در `views.service_base_url` اگر `ServiceConfig` هنوز seed نشده باشد، به‌صورت خودکار با نام پیش‌فرض ساخته می‌شود تا ذخیره از پنل روی دیتابیس بدون seed خطای ۴۰۴ ندهد.
- `migrate`، `seed_models`، کل تست‌ها (`197 passed, 1 xfailed`) و `doctor` روی PostgreSQL 18.6 محلی اجرا و همگی سبز شدند.

یادداشت‌های فاز ۱۸:
- `runner.py`: وضعیت‌های `alive`, `chat_alive`, `is_orphan`, `heal_busy`, `execute(..., continue_=True)` و پاک‌سازی پیام خطا با `scrub` اضافه شدند. در `panel/views.py` مسیرهای `run_continue` و `run_fail_orphan` و در `Makefile` هدف `run-stable` (بدون `--reload`) افزوده شدند.
- قالب‌های بلااستفاده‌ی فاز ۳ (`_key_section.html`, `_chat_turn.html`, `playground.html`) حذف شدند.
- دستور `cleanup_uploads` (با `--days`, `--dry-run`, `--include-finished`) و چک‌های `setup_status` داخل `doctor` اضافه شدند.
- اسناد `docs/README.md`، `docs/architecture-agents.md` و `CLAUDE.md` با پیاده‌سازی نهایی هم‌تراز شدند.

یادداشت‌های فاز ۱۵ برای سشن بعد:
- مسیر `/panel/playground/` به `/panel/lab/` ریدایرکت می‌شود و سایدبار هم به `/panel/lab/` اشاره می‌کند.
- فایل قدیمی `apps/panel/templates/panel/playground.html` و `apps/panel/templates/panel/_chat_turn.html` دیگر در views استفاده نمی‌شوند (می‌توان در فاز ۱۸ هنگام پاک‌سازی بررسی‌شان کرد اگر جای دیگری مرجع ندارند).
- بررسی چشمی و تست واقعی با Gemini (`cached_tokens` در نوبت دوم، مودال انقضای کش با `cache_ttl_seconds=10`، آپلود تصویر/صوت واقعی و افزودن لوگو در چت پروژه) هنوز روی ماشین کاربر باز است.

یادداشت‌های فاز ۱۴ برای سشن بعد:
- `Upload` در `apps/workflows/models.py` و `store_upload` در `apps/workflows/uploads.py` و مسیرهای `/panel/uploads/` و `/panel/uploads/<uuid>/` آماده‌اند و چیپ `_upload_chip.html` با `<input type="hidden" name="{{ field }}" value="{{ u.pk }}">` برای فاز ۱۵ و ۱۶ قابل استفاده مجدد است.
- «بررسی چشمی صفحه‌های ۱۴ تا ۱۷» (شروع از `/panel/`، تایید کارت سناریو، آپلود صوت و لوگو، گالری و دانلود ZIP در مرورگر واقعی) هنوز روی ماشین کاربر باز است.

یادداشت‌های پوسته (فاز ۱۳) برای سشن بعد:
- `base.html` دیگر استایل درون‌خطی ندارد؛ هر چیز مشترک در `apps/panel/static/panel/panel.css` است. کلاس‌های `surface`، `raised`، `num`، `mono`، `ltr`، `text-2`، `text-3` و `chip` را به‌جای `card shadow` و بج‌های رنگی استفاده کن.
- وضعیت‌ها فقط با `{% include "panel/_status.html" with s=... %}` (نقطه + متن فارسی)؛ آیکون فقط با `{% icon "name" %}`؛ هیچ ایموجی/پیکان یونیکدی در قالب نگذار (تست `test_panel_shell.py` این را گارد می‌کند).
- «آزمایشگاه مدل‌ها» در سایدبار فعلاً به `/panel/playground/` اشاره می‌کند؛ در فاز ۱۵ با صفحه‌ی `/panel/lab/` جایگزین شود.
- `STATIC_URL` مطلق شد (`/static/`)، پس فایل‌های استاتیک در DEBUG از طریق `ASGIStaticFilesHandler` سرو می‌شوند.
- کش قالب: با `uvicorn` (بدون autoreload) تغییر قالب‌ها/ماژول‌ها تا ری‌استارت دیده نمی‌شود.
