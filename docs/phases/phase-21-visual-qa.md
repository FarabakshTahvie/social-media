# فاز ۲۱ — بازبینی بصری کور و حلقه‌ی اصلاح با Orchestrator

**هدف:** بعد از ساخت همه‌ی اسلایدها یک نود **کور** (بدون خبر از موضوع و متن) فقط با «قرارداد طراحی» و عکس رندر همه‌ی اسلایدها بررسی می‌کند که همه بر یک مبنا ساخته شده‌اند یا نه. گزارش را به Orchestrator می‌دهد؛ Orchestrator با ایجنت سازنده/ویرایشگر فنی حرف می‌زند، اصلاح می‌کند و در پایان **یک گزارش کوتاه و غیرفنی فارسی** به کاربر می‌دهد.
**پیش‌نیاز:** فاز ۲۰.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. بخش‌های «ابهام» را با تست قطعی کن و نتیجه را در `STATUS.md` بنویس.

## قواعد کار (برای Claude Code)

1. فقط این فایل‌ها را بخوان: `apps/workflows/graphs/slides.py`، `orchestrator_chat.py`، `tools_slides.py` (فقط `slide_status`)، `contracts.py`، `prompts.py`، `events.py`، `assets.py` (فقط `image_data_url`)، `apps/llm/structured.py`، `apps/panel/labels.py`، `apps/panel/templates/panel/_event.html`، `config/settings.py` و تست `tests/test_e2e_slides.py` (برای الگوی FakeLLM).
2. دستورهای مجاز: `make lint`، `make test`، `doctor`. مهاجرت دیتابیس ندارد.
3. تست قدیمی که با ساختار جدید گراف (`build_slide → visual_qa → …`) می‌شکند **بازنویسی شود، حذف نشود**: به‌ویژه FakeLLM در `test_e2e_slides.py` باید به پرامپت ساخت‌یافته‌ی `QAReport` پاسخ بدهد.
4. فقط تست‌های بخش «تست‌ها».
5. پایان: `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قانون ۲۲)، `docs/README.md`، `docs/architecture-agents.md` و commit `phase-21: ...`.

## تصمیم‌ها

1. **کور بودن یعنی:** ورودی نود فقط (۱) `DesignSpec` تاییدشده، (۲) ابعاد بوم، (۳) برای هر اسلاید `scene_id` + نام کلاس layout + تصویر رندر. متن اسلاید، عنوان، موضوع و یادداشت‌های پژوهش **نمی‌روند**.
2. **تصویرها جدا و برچسب‌دار:** به‌جای یک contact sheet (فونت/فاصله ریز می‌شود و ممکن است شماره با `scene_id` قاطی شود)، در **یک پیام چندرسانه‌ای** به‌ترتیب «متن `scene_id` ← تصویر» می‌رود. پروفایل `vision` (بدون پروفایل جدید). پیکسل فقط در همین یک تماس است (قاعده‌ی ۴).
3. **دو منبع یافته:** گزارش مدل vision + یافته‌های خودکار بدون هزینه از `scene_state` (اسلاید `failed` یا `needs_attention`). فقط یافته‌های `blocker` اصلاح را راه می‌اندازند.
4. **Orchestrator مرحله‌ی review یک ایجنت با ابزارهای موجود چت است** (`slide_card`، `read_slide`، `view_slide`، `list_slides`، `delegate_edit`). یعنی قانون ۱۱ رعایت می‌شود: قبل از هر تصمیم اسلاید را می‌بیند و خودش ویرایش نمی‌کند؛ دستور فنی دقیق به ویرایشگر می‌دهد.
5. **حلقه‌ی محدود:** `QA_MAX_ROUNDS=2`: `qa₁ → review₁ → qa₂ → review₂ → assemble`. اگر در هر دور بازبینی مشکلی نبود، بلافاصله `assemble`. بعد از review دوم بازبینی سوم نداریم؛ باقی‌مانده در گزارش می‌آید.
6. **خرابی QA اجرا را نمی‌اندازد:** اگر `vision` در دسترس نبود، `consistent=True` با `summary="بازبینی در دسترس نبود"` و ادامه.
7. **گزارش نهایی به کاربر** را کد می‌سازد (`final_report`، قطعی و کوتاه، حداکثر ۴ جمله) و یک `RunMessage` با نقش `assistant` ثبت می‌شود (بدون تکرار در ازسرگیری).

## ۱. تنظیمات (`config/settings.py`)

## ۲. منطق خالص (`apps/workflows/qa.py`، جدید)

## ۳. نودها در `graphs/slides.py`

`State` کلیدهای تازه: `qa_round: int`، `qa: dict`، `last_edited: list`، `review_notes: Annotated[list[str], operator.add]`، `first_clean: bool`.

`assemble` را این‌طور گسترش بده (بقیه‌ی `result` بدون تغییر).

**تصمیم نهایی:** برای انباشت اسلایدهای اصلاح‌شده یک کلید `edited_all: Annotated[list[str], operator.add]` در `State` بگذار و در `review` `{"edited_all": edited, ...}` برگردان. در `assemble`.

**ابهام:** تعریف دقیق `unresolved` را با تست قطعی کن: بعد از `review` آخر، اگر دور بعدی QA اجرا نشد، اسلایدهای `qa.need` آخرین QA که در `edited_all` نیستند «حل‌نشده» حساب می‌شوند؛ اگر QA بعد از اصلاح اجرا شد، فقط `need` همان QA. عبارت‌های بالا را با این قاعده‌ی ساده جایگزین کن.

در پایان `assemble`، پیام برای کاربر (ازسرگیری‌پذیر).

(`RunMessage` از `apps.workflows.models`.)

### سیم‌کشی در `build()`

(یال قبلی `build_slide → assemble` فقط در شاخه‌ی else می‌ماند.)

## ۴. پرامپت و برچسب‌ها

`prompts.py`.

`labels.py`: `AGENT_LABELS["qa"] = "بازبین بصری"`؛ توضیح `PROFILE_LABELS["vision"]` را به «انتخاب تصویر و بازبینی یکدستی اسلایدها» تغییر بده. `_event.html`: شاخه‌ی `qa`.

(نام آیکون `scan-eye` را اگر در lucide نسخه‌ی pin‌شده نبود با `eye` عوض کن؛ تست guard فاز ۱۳ سبز بماند.)

## تست‌ها (فقط این دو)

1. **`tests/test_qa.py`** (بدون دیتابیس) — `build_messages`: برای ۳ اسلاید دقیقاً ۳ part `image_url` هست، هر تصویر درست بعد از متن `scene_id: <id>` خودش می‌آید، و هیچ فیلد متن/عنوان اسلاید در پیام نیست (فقط design و layout)؛ `final_report` برای حالت‌های «تمیز»، «اصلاح‌شده»، «حل‌نشده + بی‌تصویر» جمله‌های درست و حداکثر ۴ جمله می‌دهد؛ `blockers` فقط `blocker`ها را به‌علاوه‌ی auto برمی‌گرداند.
2. **`tests/test_qa_loop.py`** (الگوی `test_e2e_slides.py`، `django_db(transaction=True)`) — دو سناریو روی کل گراف با FakeLLM و رندرر جعلی: (الف) پاسخ vision `consistent=true`: هیچ تماس با پروفایل `orchestrator` برای review نیست، `RunMessage` پایانی شامل «بازبینی یکدستی بدون مشکل بود» است و تعداد تصویرهای ارسالی در تماس `qa` برابر تعداد اسلایدهاست و فقط در همان یک تماس؛ (ب) دور اول یک `blocker` برای `s2`، ایجنت review یک `delegate_edit` می‌زند (ویرایشگر جعلی یک `fs_edit` + `render_slide`)، دور دوم `consistent=true`: اجرا `done`، `qa_round==2`، `edited_all==["s2"]`، `FileRevision` با `agent="editor:s2"` ثبت شده و پیام پایانی «اسلاید s2 اصلاح شد» دارد؛ در ازسرگیری/تکرار `assemble` پیام تکراری ساخته نمی‌شود.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز؛ با `QA_ENABLED=0` گراف دقیقاً مثل فاز ۲۰ رفتار می‌کند (یک تست قدیمی e2e همین را می‌پوشاند).
- [ ] **روی ماشین خودت:** یک دک ۶ اسلایدی با عمداً یک اسلاید ناهماهنگ (مثلاً با ویرایش دستی `s3.html` پیش از QA یا اجرای واقعی): `qa` آن را `blocker` گزارش کند، review آن را اصلاح و پیام کوتاه فارسی بدهد. حجم توکن تماس vision در صفحه‌ی مصرف (ایجنت «بازبین بصری») دیده شود.
- [ ] **روی ماشین خودت:** اگر مدل vision پیش‌فرض (`gemini-3-5-flash-lite`) ریزه‌کاری‌ها را نمی‌بیند، `QA_IMAGE_SIDE` را بالا ببر یا گام اول پروفایل `vision` را عوض کن؛ منطق را دست نزن.
- [ ] `CLAUDE.md` قانون ۲۲: «نود QA فقط DesignSpec + عکس رندر را می‌بیند؛ تصمیم اصلاح با Orchestrator و فقط از راه `delegate_edit`؛ حداکثر `QA_MAX_ROUNDS` دور».
