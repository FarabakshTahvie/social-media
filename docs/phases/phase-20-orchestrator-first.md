# فاز ۲۰ — Orchestrator اول: ورودی‌های آزاد (سند، صوت، عکس)، بوم خودکار و پژوهش مشروط

**هدف:** گراف دیگر «اول پژوهش وب، بعد Orchestrator» نیست. Orchestrator اول ورودی‌های کاربر را می‌بیند (متن، سند، صوت، عکس/لوگو) و **خودش تصمیم می‌گیرد** سند کافی است، صوت باید ترنسکریپت شود، یا پژوهش وب لازم است. بوم می‌تواند `auto` باشد. قرارداد `POST /panel/new/` عوض می‌شود (یک فیلد پیوست برای همه‌ی انواع).
**پیش‌نیاز:** فاز ۱۹.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. بخش‌های «ابهام» را خودت با تست قطعی کن و نتیجه را در `STATUS.md` بنویس.

## قواعد کار (برای Claude Code)

1. فقط این فایل‌ها را بخوان: `apps/workflows/{uploads,assets,transcript,contracts,events,prompts,skill_runtime,agent_loop,tools_fs,tools_media,tools_web,runner,models}.py`، `apps/workflows/graphs/slides.py`، `apps/panel/{views,urls,labels}.py`، `apps/panel/templates/panel/{studio,_upload_chip,_approval}.html`، `apps/panel/static/panel/panel.js` و `config/settings.py`. چیز دیگری نخوان.
2. دستورهای مجاز: `uv add pypdf python-docx`، `makemigrations workflows`، `migrate`، `make lint`، `make test`، `doctor`. دستور دیگری اجرا نکن.
3. تست قدیمی که با منطق جدید (حذف `route_input/research/from_source`، قرارداد `run_new`، `canvas`) تداخل دارد **بازنویسی شود، حذف نشود**؛ به‌ویژه `test_e2e_slides.py`، `test_studio.py`، `test_e2e_studio.py`، `test_playbook_skills.py`.
4. فقط تست‌های بخش «تست‌ها» را بنویس.
5. پایان: `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قانون ۲۱ پایین)، `docs/README.md` و `docs/architecture-agents.md` (یک بند کوتاه) و commit `phase-20: ...`.

## تصمیم‌ها

1. **گراف جدید:** `START → init → plan → scenario → approval → prep_assets → image_finder → dispatch → build_slide → assemble → END`. نودهای `research`، `from_source` و یال شرطی `route_input` حذف می‌شوند. `plan` یک `run_agent` با پروفایل `orchestrator` است؛ `scenario` همان تولید ساخت‌یافته‌ی قبلی است (رد کاربر هنوز به `scenario` برمی‌گردد، نه `plan`).
2. **پژوهش وب ابزار است، نه مرحله:** ابزار `web_research(goal)` همان ایجنت `research` قبلی را (پروفایل `search_agent`) به‌صورت تو در تو اجرا می‌کند و حداکثر ۳ بار در هر اجرا مجاز است.
3. **سند و صوت متن می‌شوند و روی دیسک می‌مانند:** متن استخراج‌شده در `research/inputs/<upload_id>.txt` می‌نشیند (نوشتن مستقیم با `Path`، نه `Workspace.write`، چون سقف ۲۰۰KB دارد) و ایجنت فقط از ابزار `read_document` تکه‌تکه می‌خواند.
4. **بوم:** `canvas_mode` ∈ `auto|fixed`. در `auto` Orchestrator در `ScenarioPackage.canvas` یکی از چهار پیش‌تنظیم را انتخاب می‌کند؛ کد آن را به نزدیک‌ترین پیش‌تنظیم می‌چسباند (`snap_canvas`). بعد از تایید کاربر، `canvas.json` و `state["canvas"]` از روی سناریوی تاییدشده به‌روز می‌شوند (باگ فعلی: `fan_out` بوم قدیمی `init` را می‌فرستد).
5. **ثبت مرحله‌ی فعلی:** هر نود رویداد `step` (`label` فارسی کوتاه) می‌فرستد؛ فاز ۲۲ آن را در کادر ورودی نشان می‌دهد.
6. **نقش عکس‌ها:** پیش‌فرض SVG ← `logo`، بقیه ← `photo`. Orchestrator می‌تواند با `look` عکس را ببیند و در یادداشت‌هایش بنویسد `ASSET ROLES: img_x = logo`؛ `scenario` موظف است رعایت کند (`design.logo_asset_ids`).

## ۱. آپلود سند و صوت

### `apps/workflows/models.py`
در `Upload.Kind` مقدار `DOCUMENT = "document"` را اضافه کن (`makemigrations workflows`؛ فقط تغییر choices).

### `apps/workflows/uploads.py`

در `store_upload` شاخه‌ی تازه **بعد از** شاخه‌ی صوت و SVG و **قبل از** `else`.

پیام خطای پسوند ناشناخته را به «(تصویر، SVG، صوت یا سند txt/md/pdf/docx)» تغییر بده. صوت: `FORMATS` همان قبلی می‌ماند (mp3، wav، m4a، aac، ogg، flac)؛ ضبط مرورگر در فاز ۲۲ به **WAV** تبدیل می‌شود، پس `webm` اضافه نکن (پشتیبانی رسمی Gemini از `audio/webm` را نمی‌توانیم تضمین کنیم).

### `apps/workflows/documents.py` (جدید)

**ابهام:** استخراج متن فارسی از PDF با `pypdf` ممکن است ترتیب/اتصال حروف را خراب کند. نمی‌توانی آن را بدون فایل واقعی بسنجی؛ رفتار را عوض نکن، فقط در `STATUS.md` بخش «روی ماشین خودت» یک مورد بگذار: «PDF فارسی واقعی را آپلود کن و خروجی `research/inputs/<id>.txt` را بخوان».

## ۲. قراردادها (`contracts.py`)

`views.py:CANVAS` حذف و از `CANVAS_PRESETS` استفاده شود. `ResearchBrief` و تستش بماند (استفاده‌ی گراف از آن برداشته می‌شود، قرارداد حذف نمی‌شود).

## ۳. ابزارهای ورودی (`apps/workflows/tools_inputs.py`، جدید)

`ctx.extra["inputs"]` یک dict `{upload_id: kind}` است که نود `plan` می‌سازد (کلید ویژه‌ی `"message"` با kind `document`).

## ۴. گراف (`graphs/slides.py`)

`State`: کلیدهای `source`، `transcript`، `brief` حذف؛ این‌ها اضافه شوند: `canvas_mode: str`، `files: list[dict]`، `inputs: list[dict]`، `notes: str`. (`refs`، `user_assets`، `topic`، `canvas` می‌مانند.)

`apps/workflows/events.py`.

### `init`

### `plan`

`from apps.workflows.tools_inputs import INPUT_TOOLS` و `documents` ایمپورت شوند؛ تابع `research` قدیمی حذف و منطقش در `tools_inputs.run_research` است.

### `scenario`
پیام کاربر به این شکل تغییر کند (بقیه‌ی منطق: فیلتر `asset_ids` و `logo_asset_ids`، `feedback`).

اول تابع: `step(rid, "نوشتن سناریو")`.

### `prep_assets` — همگام‌سازی بوم (رفع باگ `fan_out`)

در `dispatch` اول کار `step(rid, "ساخت اسلایدها")` (نیاز به `config`: امضا را `dispatch(state, config)` کن) و در `assemble` پایان کار نیازی به step نیست.

### سیم‌کشی

(`research`، `from_source`، `route_input`، `add_conditional_edges("init", ...)` حذف.)

### پرامپت‌ها (`prompts.py`)

در `SCENARIO` یک بند اضافه کن: «از NOTES FROM PLANNING به‌عنوان تنها منبع واقعیت‌ها استفاده کن؛ نام/عدد/نقل‌قول را عیناً نگه دار؛ ASSET ROLES را رعایت کن؛ در حالت CANVAS: AUTO فقط یکی از پیش‌تنظیم‌ها را بنویس.» (عبارت `Never reference asset_ids yet` قبلاً به «Only reference asset_ids from the USER ASSETS list» تغییر کرده؛ همان بماند.)

`skill_runtime.ROLES`: نقش `"orchestrator_plan": Role("Orchestrator (برنامه‌ریزی)", True)` اضافه شود (اسکیل‌های موجود دست‌نخورده می‌مانند).

`labels.py:agent_label`: برای پسوندهای ثابت نام فارسی بده تا «ارکستراتور · plan» نیاید.

## ۵. قرارداد `POST /panel/new/` (`views.py:run_new`)

فیلدها: `topic` (اختیاری اگر پیوست هست)، `attach` (چندتایی؛ uuid آپلود از هر نوعی)، `canvas` ∈ `auto|4:5|1:1|9:16|16:9` (پیش‌فرض `auto`)، `budget`، `skill`/`skill_present`. فیلدهای قدیمی `mode`، `text`، `audio`، `ref`، `role-*`، `name-*` حذف.

### حداقل تغییر قالب (فاز ۲۲ کل رابط را بازطراحی می‌کند)
`studio.html`: تب‌ها و بخش‌های «متن»/«صوت»/«تصاویر و لوگو» جای خود را به **یک** `textarea[name=topic]` و **یک** `<input type=file multiple data-chat-upload="{% url 'panel-upload' %}" data-target="#attach-chips" data-field="attach" data-form="new-run-form">` بدهند (همان مکانیزم چیپ `panel.js`)؛ رادیوی بوم یک گزینه‌ی اول `auto` (پیش‌فرض) بگیرد. `_upload_chip.html`: شاخه‌ی `field == "ref"` (نام/نقش) حذف؛ برای `kind == "document"` آیکون `file-text` نشان بدهد. اسکریپت inline مربوط به `setMode` در `studio.html` حذف شود.

`_approval.html` و `scenario_from_form` (انتخاب بوم در کارت تایید): یک `<select name="canvas">` با چهار پیش‌تنظیم (مقدار فعلی `scenario.canvas` انتخاب‌شده) در سرتیتر کارت بگذار و در `scenario_from_form`.

`views.ACTIVE_AFTER`: کلید `"plan": 2` اضافه کن (پیش از حذف stepper در فاز ۲۲).

## تست‌ها (فقط این سه)

1. **`tests/test_documents.py`** — `store_upload` برای `.txt` با بایت‌های `cp1256` فارسی، متن را UTF-8 ذخیره می‌کند؛ `.pdf` بدون `%PDF` و `.docx` بدون `PK` با `UploadError` رد می‌شوند؛ سند ۱۱MB رد می‌شود؛ `extract_text` روی یک `.docx` ساخته‌شده با `python-docx` (پاراگراف + جدول) متن را برمی‌گرداند و روی `.txt` خالی `DocumentError` می‌دهد.
2. **`tests/test_plan_inputs.py`** — با FakeLLM و checkpointer حافظه (الگوی `test_e2e_slides.py`): ورودی شامل یک سند `.txt` و `canvas_mode="auto"`. اثبات: `plan` ابزار `read_document` را صدا می‌زند و `web_search`/`web_research` **هرگز** صدا نمی‌خورد؛ سناریوی FakeLLM با بوم `1000x1300` به `1080x1350` چسبانده می‌شود؛ بعد از تایید `canvas.json` و `state["canvas"]` ارسالی به Builderها همان `1080x1350` است؛ رویدادهای `step` به ترتیب ثبت شده‌اند. در همین فایل: `transcribe_tool` با `transcribe_audio` مونکی‌پچ‌شده فایل `research/inputs/<id>.txt` را می‌نویسد و `read_document` همان را برمی‌گرداند؛ idی که در `inputs` نیست `ERROR` می‌دهد؛ `web_research` بار چهارم `ERROR` می‌دهد.
3. **`tests/test_studio.py` (بازنویسی)** — `run_new` با `attach`های ترکیبی (عکس، SVG، صوت، سند) `Run.input` را درست می‌سازد (`refs` با نقش، `files` با kind، `canvas_mode`)، بدون موضوع و بدون پیوست خطا می‌دهد، و `canvas=auto` هیچ کلید `canvas` نمی‌گذارد.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز.
- [ ] **روی ماشین خودت:** یک PDF/docx فارسی آپلود کن و موضوع نده؛ در تایم‌لاین هیچ `web_search` دیده نشود و سناریو از متن سند ساخته شود. بوم `auto` برای محتوای استوری‌مانند `1080x1920` انتخاب شود و رندر نهایی همان ابعاد را داشته باشد.
- [ ] **روی ماشین خودت:** فقط موضوع بده؛ `web_research` صدا زده شود و رفتار قبلی حفظ شود.
- [ ] `CLAUDE.md` قانون ۲۱: «ورودی‌های کاربر (سند/صوت) فقط از `store_upload` وارد می‌شوند و متنشان فقط با ابزار `read_document` خوانده می‌شود؛ پژوهش وب فقط با تصمیم Orchestrator و حداکثر ۳ بار».
