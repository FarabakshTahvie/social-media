# Slidegen — نقشه‌ی راه

> وضعیت لحظه‌ای پروژه در `STATUS.md` (ریشه‌ی پروژه) است.

> ریشه‌ی پروژه را با `CLAUDE.md` شروع کن، و این پوشه (`docs/`) را کنار آن بگذار.

## هدف
ورودی: یک موضوع (یا ترنسکریپت/صوت). خروجی: کاروسل/اسلاید PNG آماده. مسیر: جستجو و پژوهش → سناریو → **تایید شما** → پیدا کردن تصویر (Firecrawl) → ساخت اسلاید HTML → رندر → بررسی خودکار → خروجی. همه‌ی مراحل در پنل قابل مشاهده‌اند: هر تماس مدل، کلید استفاده‌شده، توکن (ورودی/خروجی/reasoning/cache)، هر فایل و diff آن، هر تصویر و هر رندر.

## فازها
| فاز | عنوان | خروجی اصلی | سند |
| --- | --- | --- | --- |
| ۰ | محیط پروژه | uv، وابستگی‌ها، Postgres، doctor، تست و lint | [phase-0](phases/phase-0-setup.md) |
| ۱ | هسته‌ی داده | مدل‌ها، رمزنگاری کلید، ادمین، سید مدل‌ها | [phase-1](phases/phase-1-data-core.md) |
| ۲ | Gateway مدل‌ها | آداپترها، چرخش کلید، fallback، ثبت توکن | [phase-2](phases/phase-2-llm-gateway.md) |
| ۳ | API و پنل (htmx) | مدیریت کلید/مدل/پروفایل، چت، مصرف | [phase-3](phases/phase-3-api-panel.md) |
| ۴ | اجرای LangGraph | Run/Event، checkpointer، تایم‌لاین زنده، تایید انسانی | [phase-4](phases/phase-4-langgraph-runtime.md) |
| ۵ | ابزارهای وب و **workflow پیدا کردن عکس** | Tavily، Firecrawl، assetها، `image_finder`، look/view | [phase-5](phases/phase-5-web-tools.md) |
| ۶ | ماژول ترنسکریپت | زیرگراف مستقل (صوت یا متن) | [phase-6](phases/phase-6-transcript-module.md) |
| ۷ | پژوهش، سناریو، تایید | قراردادها، ایجنت‌ها، گراف اصلی | [phase-7](phases/phase-7-research-scenario.md) |
| ۸ | ساخت اسلاید | slide-kit، lint، سیاست شبکه‌ی رندر با CDN، contact sheet، manifest | [phase-8](phases/phase-8-slide-builder.md) |
| ۹ | QA و سخت‌سازی | بودجه‌ی توکن، لغو، پاکسازی، تست e2e | [phase-9](phases/phase-9-hardening.md) |
| ۱۰ | **Orchestrator مکالمه‌ای** | می‌بیند، ویرایش را می‌سپارد، با کاربر گفتگو می‌کند | [phase-10](phases/phase-10-conversational-orchestrator.md) |
| ۱۱ | **اسکیل و قالب** | ساخت از اسلاید خوب، بازتولید تاییدشده، نسخه‌دار، ارتقا | [phase-11](phases/phase-11-skills-templates.md) |
| ۱۲ | رفع باگ‌های فوری | Gemini، `httpx2`، رنگ متن، لینک 404، کد 409، نشت کلید در خطا، کلید چسبنده در DB | [phase-12](phases/phase-12-hotfixes.md) |
| ۱۳ | سیستم طراحی و پوسته | تم روشن/تیره، Lucide، سایدبار، toast، پاک‌سازی ایموجی | [phase-13](phases/phase-13-design-system.md) |
| ۱۴ | استودیو و صفحه‌ی پروژه | شروع روشن، آپلود صوت و تصویر، گالری، دانلود، تایید سناریوی ساختاریافته | [phase-14](phases/phase-14-studio-project.md) |
| ۱۵ | آزمایشگاه مدل‌ها | تاریخچه‌ی چت، پیوست، مودال هشدار انقضای کش (برای چت پروژه هم) | [phase-15](phases/phase-15-lab-chat.md) |
| ۱۶ | اسکیل‌های دستی | اسکیل‌های دستی (مثل `unslop`) و اتصال جداگانه به هر ایجنت | [phase-16](phases/phase-16-skills-agents.md) |
| ۱۷ | کلیدها و مدل‌ها | چک‌لیست راه‌اندازی، تست کلید سرویس‌ها، صفحه‌ی مصرف | [phase-17](phases/phase-17-settings-onboarding.md) |
| ۱۸ | بازیابی و اسناد | ادامه از چک‌پوینت، پاک‌سازی، e2e، به‌روزرسانی اسناد و `CLAUDE.md` | [phase-18](phases/phase-18-hardening-docs.md) |
| ۱۹ | رفع باگ‌های اجرا، gateway و CDN | ترد اختصاصی `render-worker`، پایداری `image_finder`/`assets`، `base_url` سرویس‌ها و Gemini، صفحه‌ی `/panel/network/` | [phase-19](phases/phase-19-infra-hotfixes.md) |
| ۲۰ | Orchestrator اول و ورودی آزاد | نود `plan`، ابزارهای `read_document`/`transcribe_audio`/`web_research`، آپلود سند، بوم `auto` و `snap_canvas`، رویداد `step` | [phase-20](phases/phase-20-orchestrator-first.md) |
| ۲۱ | بازبینی بصری کور و اصلاح با Orchestrator | نود `visual_qa` (مدل vision کور فقط با DesignSpec و عکس)، نود `review`، گزارش غیرفنی فارسی | [phase-21](phases/phase-21-visual-qa.md) |
| ۲۲ | فضای کار پروژه و جریان کار زنده | رابط سه‌ستونه (منو، روند کار، درخت فایل)، پولر واحد flow، ورودی یکپارچه با ضبط صوت و REST Firecrawl | [phase-22](phases/phase-22.md) |
| ۲۳ | رونویسی با API اختصاصی (Whisper) | `LLMModel.api`، متد `transcribe` آداپتر، گام رونویسی در پروفایل `transcript` کنار مدل چندرسانه‌ای | [phase-23](phases/phase-23-whisper-transcription.md) |
| ۲۵ | بریف اصلاحی: مرز Orchestrator و اسکرول پایدار | حذف `read_slide` از Orchestrator و شفاف‌کردن پرامپت‌ها؛ `settle()` با ResizeObserver و دکمه‌ی رفتن به آخرین رویداد | [phase-25](phases/phase-25-corrections.md) |
| ۲۶ | بریف اصلاحی: خطای `look`، حافظه‌ی دیدن و چرخه‌ی Orchestrator | رفع `generate=None` در `tools_media`، `view_slide`/`look_slide` چنداسلایدی با یادداشت متنی vision، قطع‌کننده‌ی خرابی سیستم و `finalize` در چت | [phase-26](phases/phase-26-vision-loop.md) |
| ۲۷ | حالت تک‌نفره (ایجنت Chat) | انتخاب چند نفره/تک‌نفره، نود `solo`، ابزار `set_plan`، ویرایش مستقیم در چت | [phase-27](phases/phase-27-solo-mode.md) |
| ۲۸ | زیرساخت: `AgentThread`، پنجره‌ی تصویر، هزینه‌ی cache‌دار | `AgentThread` و `threads.py`، پنجره‌ی لغزان تصویر و یادداشت خودکار، `price_cached_per_m` | [phase-28](phases/phase-28.md) |
| ۲۹ | Orchestrator با رشته‌ی پایدار | یک گفتگوی واحد `orchestrate`، سازنده‌ی پایدار هر اسلاید، ایجنت تصویر، تایید به‌عنوان وضعیت | [phase-29](phases/phase-29.md) |
| ۳۰ | رفع `UnicodeEncodeError` و نمایش گزارش‌ها | `encoding="utf-8"` همه‌جا + تست AST، `guards.failure_text` (محل خطا + لاگ بدون کلید)، `safe_snapshot`، گزارش ایجنت‌ها باز و بدون تکرار | [phase-30](phases/phase-30.md) |
| ۳۱ | حالت سازنده‌ی واحد | `agent_mode="one_builder"`: یک سازنده‌ی پایدار (`builder:deck`) همه‌ی اسلایدها را پشت‌سرهم می‌سازد؛ پیش‌فرض فرم؛ `team` و `solo` بدون تغییر | [phase-31](phases/phase-31.md) |
| ۳۲ | بینایی چندتصویری | `look`/`look_slide` تا ۸ تصویر با یک سوال؛ شناسه روی پیکسل و در متن؛ جواب JSON اعتبارسنجی‌شده برای هر شناسه؛ حالت مقایسه | [phase-32](phases/phase-32-vision-multi.md) |
| ۳۳ | مقاله‌نویس و اندپوینت رونویسی | ایجنت پایدار مقاله‌نویس با پژوهشگر و ایجنت تصویر خودش، ویدیو به‌عنوان اتچمنت، پیش‌نمای مقاله در درخت فایل، `POST /api/transcribe/` با توکن | [phase-33](phases/phase-33-article-writer.md) |
| ۳۴ | شبکه اجتماعی (تلگرام) و انتشار اسلاید | صفحه‌ی `/panel/social/` (توکن بات، کانال، پروکسی)، ابزار `publish_telegram` که فقط پیش‌نمایش می‌سازد، کارت تایید در روند کار، ارسال با `sendRichMessage` پس از تایید | [phase-34](phases/phase-34-social-telegram.md) |
| ۳۵ | مشتری‌یاب | کمپین، pipeline (plan/collect/process/enrich/finalize)، Celery تکی با heartbeat، dedupe بدون توکن، صفحه‌ی `/panel/leads/` و CSV | [phase-35](phases/phase-35-leads.md) |
| ۳۶ | انتشار چندشبکه‌ای و اینستاگرام | ایجنت با `publish_social` برای چند شبکه کارت جدا می‌سازد؛ تایید و ارسال خطی؛ اینستاگرام با آدرس عمومی امضاشده‌ی اسلاید | [phase-36](phases/phase-36.md) |
| ۳۷ | رزومه‌ی شرکت | صفحه‌ی `/panel/resume/` با ۵ قالب MD2PDF، قالب پیش‌فرض، نسخه‌های فقط‌افزودنی با پیش‌نویس و تایید، رزومه‌ساز پایدار با بینایی و اسکیل و رونویسی و ایجنت تصویر، کتابخانه‌ی تصویر، ویرایش دستی | [phase-37](phases/phase-37-resume.md) |
| ۳۸ | بریف اصلاحی رزومه | حذف گفتگو، نسخه و تصویر بی‌استفاده؛ پیش‌نمایش رزومه با عکس صفحه‌ها (`pypdfium2`) به‌جای iframe؛ کارت‌های قالب با جلد واقعی؛ شروع از `starter` وقتی نسخه‌ای نیست | [phase-38](phases/phase-38-resume-fixes.md) |
| ۳۹ | اتصال به فرابخش (site sync) | همگام‌سازی رزومه، لندینگ‌ساز، انتشار مقاله، رونویسی صوت webm، تنظیمات production و `deploy/` | [phase-39](phases/phase-39-site-sync.md) |
| — | معماری ایجنت‌ها | فایل، ویرایش، رندر، جابه‌جایی تصویر | [architecture-agents](architecture-agents.md) |

نحوه‌ی استفاده از اندپوینت رونویسی از پروژه‌ی دیگر روی همین سرور (`TRANSCRIBE_API_TOKEN` در `.env`، تماس هم‌زمان با `timeout` بلند):

```bash
curl -X POST http://127.0.0.1:8000/api/transcribe/ \
  -H "Authorization: Bearer $TRANSCRIBE_API_TOKEN" -F file=@a.mp3 -F language=fa
```

## وضعیت کد مرجع
کد داخل فازهای ۰ تا ۸ از یک پیاده‌سازی مرجع آمده که **124 تست رفتاری (از جمله یک تست e2e روی کل گراف اسلاید)** دارد (روی SQLite). تست نشده‌اند چون محیط آزمایش نداشت: اتصال واقعی Postgres و PostgresSaver، تماس واقعی با APIها (Gemini/DeepSeek/Claude/Tavily/Firecrawl)، و رندر Chromium. این‌ها در معیار پذیرش هر فاز با برچسب «روی ماشین خودت» آمده‌اند.

## تصمیم‌های گرفته‌شده
- پنل تک‌کاربره (لاگین Django، فقط staff).
- همه‌چیز sync؛ اجرای گراف در thread پس‌زمینه؛ وضعیت در Postgres (`PostgresSaver`) پس بعد از قطع شدن قابل ادامه است.
- پنل: صفحه‌های Django + **htmx** (HTML تکه‌تکه از سرور). DRF برای API جیسون (اتوماسیون، آینده). مارک‌داون و کد در مرورگر با marked + DOMPurify + highlight.js رندر می‌شوند.
- مدل‌ها: `Provider → LLMModel → Profile → ProfileStep(+کلیدها، قانون خطا)`. سید فقط مدل‌ها و پروفایل‌ها را می‌سازد، کلید هرگز.
- کلید سرویس‌ها (`ServiceKey`) فقط چرخش دارد، بدون سوئیچ مدل.
- ترنسکریپت: زیرگراف مستقل؛ ورودی صوت (inline تا ~۱۸MB) یا متن.

## تصمیم‌هایی که بعد از بازبینی قطعی شدند
- **رندر:** Playwright/Chromium.
- **شبکه‌ی رندر:** آفلاین نیست؛ Builder می‌تواند فونت و کتابخانه را از **CDNهای allow-list** (`cdn.jsdelivr.net`، `cdnjs.cloudflare.com`، `fonts.googleapis.com`، `fonts.gstatic.com`) بگیرد، با **نسخه‌ی pin‌شده**، و پاسخ‌ها روی دیسک کش می‌شوند تا رندر قطعی بماند. حالت‌ها: `offline` / `allowlist` (پیش‌فرض) / `open` (هر میزبان عمومی). آدرس‌های خصوصی و loopback همیشه بسته‌اند و **تصویر هرگز از اینترنت مستقیم لود نمی‌شود** (فقط `assets/` از Firecrawl).
- **پیدا کردن عکس:** یک workflow مستقل و قابل‌استفاده‌ی مجدد (`image_finder`)؛ فقط Firecrawl.
- **DesignSpec مشترک + Builder جدا برای هر اسلاید:** یک قرارداد طراحی (پالت، فونت، مقیاس، چیدمان هر نقش، لوگوها، یادداشت هنری) همراه سناریو تایید می‌شود و به `slide-kit/design.css` تبدیل می‌شود. تست واقعی یکدستی روی مدل واقعی باقی است.
- **Orchestrator مکالمه‌ای:** کسی که با کاربر حرف می‌زند همان است که اسلایدها را می‌بیند؛ ویرایش را `delegate_edit` به ویرایشگر می‌دهد.
- **اسکیل/قالب:** از اسلایدهای خوب، با مصاحبه‌ی اجباری، بازتولید پیکسلی تاییدشده، نسخه‌دار و قابل‌ارتقا.
- **اسکیل راهنما (`playbook`) و آپلود کاربر:** گفتگوی آزمایشگاه و پروژه تاریخچه‌ی append-only دارند و هنگام ادامه‌ی گفتگوی قدیمی مودال هشدار هزینه می‌آید. اسکیل راهنما (`playbook`) جدا از قالب است، به هر ایجنت جداگانه وصل می‌شود و در لحظه‌ی ساخت اجرا snapshot می‌شود. آپلود کاربر فقط از `store_upload` وارد می‌شود.
- **effort:** متن آزاد روی هر گام (xhigh/max و هر مقدار آینده)، نگاشت قابل‌ویرایش برای هر مدل.
- **کلید چسبنده برای کش پرامپت:** در حلقه‌ی ایجنت، کلید `smart` برای هر (run، agent) ثابت می‌ماند (فاز ۲).

## واژه‌نامه
- **Profile**: یک نقش (`transcript`، `web_cleaner`، `orchestrator`…) با فهرست مرتب مدل‌ها.
- **Step**: یک مدل در پروفایل + کلیدهای مجاز + قانون خطا.
- **key_strategy**: `ordered` (ترتیب دستی) یا `smart` (سالم و کم‌مصرف‌ترین اخیر).
- **Run/RunEvent**: یک اجرا و خط زمانی append-only آن.
- **Workspace**: پوشه‌ی ایزوله‌ی فایل‌های یک اجرا (`media/jobs/<run_id>/`).
- **asset_id**: شناسه‌ی متنی یک تصویر (`img_ab12cd34`)؛ تنها چیزی که بین ایجنت‌ها جابه‌جا می‌شود.
