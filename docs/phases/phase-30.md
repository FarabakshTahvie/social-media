# فاز ۳۰ — رفع `UnicodeEncodeError`، ردیابی خطا و نمایش باز گزارش ایجنت‌ها

**هدف:**
- هیچ فایل متنی بدون `encoding="utf-8"` نوشته یا خوانده نشود و تستی این را برای همیشه نگه دارد.
- خطای حسابداری بعد از نوبت هرگز پاسخ تمام‌شده را از بین نبرد.
- هر خطای ذخیره‌شده یا نمایش‌داده‌شده محل خودش را (`فایل:خط`) داشته باشد و traceback بدون کلید در کنسول چاپ شود.
- گزارش ایجنت‌ها همیشه باز و کامل دیده شود، بدون تکرار گزارش نهایی Orchestrator.

**پیش‌نیاز:** فازهای ۰ تا ۲۹ سبز.
**وضعیت سند:** مرجع، اجرا نشده. بدون migration و بدون وابستگی تازه.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{guards,solo,orchestrate,builders,orchestrator_chat,tools_slides,render_policy,skill_author,runner}.py`
   - `apps/panel/flow.py`
   - `apps/panel/templates/panel/{_flow_item,_flow_lanes}.html`
   - `apps/panel/static/panel/panel.css`
   - `Makefile`، `CLAUDE.md`، `STATUS.md`، `docs/README.md`
   - `tests/agent_fakes.py`
   - از تست‌های قدیمی فقط آن‌هایی که شکست خوردند.
2. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`، و یک بار `uv run python manage.py shell -c "..."` فقط برای وارسی در بخش معیار پذیرش. **هیچ migration**، `uv add` یا تماس شبکه‌ای.
3. **دست نزن به:** مدل‌ها، `settings.py`، `router.py`، `agent_loop.py`، `prompts.py`، گراف، `views.py`، `panel.js`، قالب‌های دیگر، و منطق ابزارها. در `flow.py` فقط `build_flow` و در `runner.py` فقط `_scrub_error` عوض می‌شود.
4. **ممنوع:**
   - پنهان‌کردن خطا به‌جای رفع ریشه، مثلاً `errors="replace"` یا `errors="ignore"` یا `try/except` دور `write_text`.
   - هر `try/except` تازه جز `safe_snapshot`.
   - فیلد یا کلاس تازه روی `Note`.
   - JS یا کتابخانه‌ی تازه.
   - `<details>` یا کوتاه‌کردن متن برای گزارش‌ها.
   - ایموجی و رنگ بیرون از توکن‌های `panel.css`.
   - `|safe`.
5. **تست:** فقط سه فایل بخش تست‌ها. تست قدیمی که با رفتار تازه تداخل دارد **بازنویسی شود، حذف نشود**.
6. **ابهام:** حدس نزن. اگر تست راهبر (AST) جای دیگری هم پیدا کرد، همان‌جا با `encoding="utf-8"` درستش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد و commit با پیام `phase-30: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| ریشه‌ی رمزنگاری | رفع در منبع (`encoding="utf-8"`). تست AST روی `apps/` و `config/` جلوی تکرارش را می‌گیرد. |
| `PYTHONUTF8=1` در Makefile | فقط تور ایمنی. حفاظت واقعی همان تست است، چون این متغیر فقط دستورهای اجراشده با `make` را می‌پوشاند. |
| حسابداری بعد از نوبت | `solo.safe_snapshot` هرگز استثنا نمی‌دهد و در شکست `Run.output` فعلی را برمی‌گرداند. اگر `{}` برمی‌گرداند، `scenario` و `approval` پاک می‌شدند، چون runner خروجی گره را جایگزین `Run.output` می‌کند. |
| ردیابی خطا | `guards.failure_text(exc, label)` سه کار می‌کند: متن کوتاه + `@ فایل:خط in تابع` برمی‌گرداند، traceback را با `scrub` در کنسول (`logging`) چاپ می‌کند، و کلید هرگز در متن یا لاگ نمی‌آید (قاعده‌ی ۲ و ۱۹). |
| گزارش ایجنت (`Note`) | همیشه باز، markdown کامل، بدون خلاصه. در حالت چندلانه خارج از `<details>` و زیر عنوان lane. |
| تکرار | گزارش نهایی Orchestrator که با پیام دستیار یکی است یک‌بار نشان داده می‌شود (همان پیام). |

## بخش ۱ — `encoding="utf-8"` در همه‌جا

فقط همین خطوط عوض می‌شوند.

**`apps/workflows/tools_slides.py`:** در `init_workspace` نوشتن `canvas.json`، در `_canvas` خواندن `canvas.json`، و در انتهای `build_manifest` نوشتن `manifest.json` (**همین‌جاست که خطا رخ داد**) هر سه `encoding="utf-8"` صریح می‌گیرند.

**`apps/workflows/solo.py`** (در `set_plan`) و **`apps/workflows/orchestrate.py`** (در `apply_plan`): نوشتن `canvas.json` با `encoding="utf-8"`.

**`apps/workflows/render_policy.py`** (`RequestCache`): خواندن و نوشتن فایل متادیتا با `encoding="utf-8"`.

**`apps/workflows/skill_author.py`:** در `_canvas` خواندن `design.json` و در `save` خواندن `design_p` برای آرگومان `design=`، هر دو با `encoding="utf-8"`.

(این یکی خطای دیگری بود که منتظر ماندنش روی ویندوز نبود. `design.json` فارسی دارد و با `cp1252` خوانده می‌شد.)

**`Makefile`** (بعد از خط `.PHONY`): `export PYTHONUTF8 := 1`.

برای اجرای مستقیم بدون make در PowerShell می‌توانی یک‌بار `setx PYTHONUTF8 1` بزنی (اختیاری).

## بخش ۲ — `apps/workflows/guards.py` (جایگزین کامل)

فایل شامل: `RunCancelled` (لغو کاربر)، `guarded(generate, max_tokens=None)` که قبل از هر تماس مدل وضعیت `CANCELLED` را می‌سنجد و در صورت لزوم `max_tokens` را پیش‌فرض می‌گذارد، `_secrets()` که همه‌ی کلیدهای `ApiKey` و `ServiceKey` را برمی‌گرداند و هرگز استثنا نمی‌دهد (چون داخل error handler اجرا می‌شود)، `safe_error(exc, limit=300)` که «Type: message» پاک‌شده برمی‌گرداند، `_where(exc)` که درونی‌ترین قاب کد خودمان را (نه `.venv` و `site-packages`) به شکل `apps/...:خط in تابع` می‌دهد، و `failure_text(exc, label="", limit=300)` که traceback پاک‌شده را با `logging` در کنسول چاپ می‌کند و متن کوتاه به‌علاوه‌ی خط `@ فایل:خط` برمی‌گرداند؛ هیچ کلید ذخیره‌شده‌ای در متن یا لاگ نمی‌آید.

### جاهایی که از آن استفاده می‌کنند

**`orchestrate.py`:** در importها `safe_error` با `failure_text` عوض شود، و در `build` متن خطای نوبت `خطا در این نوبت: {failure_text(exc, 'orchestrate.build')}` به‌علاوه‌ی «بنویس «ادامه بده» تا از همین‌جا ادامه دهد.» شود.

**`builders.py`:** در importها `safe_error` ← `failure_text`، و در `_safe` خروجی خطا `{"scene": scene, "error": failure_text(exc, f"builder {scene}"), "retry": True}`.

**`orchestrator_chat.py`** (`run_turn`): در import لازی `from apps.workflows.guards import RunCancelled, failure_text` و متن خطای نوبت `خطا در این نوبت: {failure_text(exc, 'chat turn')}`.

**`runner.py`:** تابع `_scrub_error` کامل با `failure_text(exc, "run", limit=2000)` جایگزین شود (import لازی داخل تابع، چون `guards` مدل‌ها را import می‌کند). `make lint` import بلااستفاده‌ی `scrub` را پاک می‌کند.

## بخش ۳ — خطای حسابداری پاسخ را نمی‌کُشد

**`apps/workflows/solo.py`:** در import، `failure_text` اضافه شود (`from apps.workflows.guards import RunCancelled, failure_text, guarded`).

تابع `sync_output` با دو تابع جایگزین شود (`_snapshot` دست‌نخورده می‌ماند): `safe_snapshot(run_id)` که `Run.output` فعلی را می‌خواند و خروجی `_snapshot` را رویش merge می‌کند و در هر استثنا `failure_text` را صدا می‌زند ولی همان `out` قبلی را برمی‌گرداند (هرگز استثنا نمی‌دهد و طرح و تایید را پاک نمی‌کند)، و `sync_output(run_id)` که `Run.output` را با `safe_snapshot` به‌روز می‌کند.

در `build` (گره‌ی `solo`) خط آخر `return {"result": safe_snapshot(run_id)}` شود.

**`apps/workflows/orchestrate.py`:** تابع `snapshot` به `solo.safe_snapshot(run_id)` تبدیل شود (لیست اسلایدهای زنده در `Run.output` merge می‌شود و طرح و تایید می‌مانند).

## بخش ۴ — `apps/panel/flow.py` (فقط `build_flow`)

۱) کنار `last_action: Action | None = None` یک `last_note: tuple[Phase, str, Note] | None = None` اضافه کن.

۲) شاخه‌ی `kind == 1` (RunMessage) کامل جایگزین شود: اگر پیام `assistant` بود و `last_note` داشت و متن پیام با متن همان `Note` شروع می‌شد، آن `Note` از lane حذف شود (و lane خالی هم پاک شود) تا همان متن دوباره به‌عنوان گزارش نشان داده نشود؛ بعد `last_note`، `phase` و `last_action` صفر شوند، `open_` خالی شود، و `Bubble` پیام با چیپ پیوست‌ها به `flow.items` برود.

۳) شاخه‌ی `llm` کامل جایگزین شود: اگر متن پاسخ بود و `tool_calls` نداشت، یک `Note` در lane همان ایجنت ساخته و `last_note` روی آن ست شود (پاسخ بدون ابزار = گزارش یا جواب نهایی ایجنت).

## بخش ۵ — قالب‌ها و CSS

### `_flow_item.html`

بلوک `{% elif it.kind == "note" %} ... {% endif %}` (از ابتدای `elif` تا قبل از `{% elif it.kind == "qa" %}`) با یک `div.note` که شناسه‌ی `n-<id>` دارد و متن کامل را در `div.markdown-body` با `data-md` می‌گذارد جایگزین شود (بدون `<details>` و بدون بریدن متن).

### `_flow_lanes.html` (جایگزین کامل)

برای فاز تک‌لانه، همه‌ی آیتم‌های lane در یک `div.lane` رندر می‌شوند. برای فاز چندلانه، هر lane یک `<details class="lane">` با `data-keep` و `open` وقتی در حال اجراست دارد که در `summary` آیکون `bot`، برچسب lane، تعداد اقدام‌ها و اسپینر (در حال اجرا) را نشان می‌دهد و آیتم‌های غیرـ`note` را درون خودش رندر می‌کند؛ آیتم‌های `note` **بیرون** از همان `<details>` و بلافاصله بعد از آن می‌آیند تا گزارش‌ها همیشه باز و خوانا باشند. اگر lane خالی بود پیام «هنوز اقدامی ثبت نشده» یا «این مرحله اقدامی نداشت» بسته به `active`.

### `panel.css`

قاعده‌ی موجود `.note { padding: 4px 8px; font-size: .8125rem; color: var(--text-2); }` با سه قاعده جایگزین شود: `.note` با حاشیه‌ی عمودی، پدینگ، `border-inline-start` دو پیکسلی از `--color-base-300`، فونت `.875rem`، `line-height: 1.8` و رنگ `--color-base-content`؛ و دو قاعده که فاصله‌ی بالا/پایین اولین و آخرین فرزند `.markdown-body` را صفر می‌کنند.

## بخش ۶ — تست‌ها (فقط این سه فایل)

### `tests/test_utf8_io.py`

تست AST که هر `write_text`، `read_text` و `open` متنی در `apps/` و `config/` (بدون `migrations`) را می‌گردد و اگر `encoding` نداشت با مسیر و شماره‌ی خط گزارش می‌دهد؛ و یک تست دیتابیسی که `build_manifest` را روی `Asset` با کاراکتر `\u1405` در `caption` صدا می‌زند و مطمئن می‌شود `manifest.json` همان کاراکتر و متن فارسی را با UTF-8 نگه داشته است.

### `tests/test_failure_reports.py`

تست `failure_text` روی یک خطای واقعی در یک تابع محلی: خط اول با `RuntimeError:` شروع می‌شود، مسیر فایل تست و نام تابع در متن هست، کلید ذخیره‌شده در متن و در `caplog` نیست، و `Traceback` در لاگ کنسول هست؛ و تستی که با `monkeypatch` روی `solo._snapshot` که `UnicodeEncodeError` می‌دهد ثابت می‌کند نوبت با متن پاسخ تمام می‌شود، `Run.output` (طرح و تایید) پاک نمی‌شود، خطا در لاگ می‌آید و `safe_snapshot` بعد از آن هم استثنا نمی‌دهد.

### `tests/test_flow_notes.py`

با `build_flow` و رندر `_flow_lanes.html`: گزارش نهایی Orchestrator که با `RunMessage` دستیار یکی است فقط یک‌بار (به‌عنوان پیام) نشان داده می‌شود و `Note` تکراری نمی‌ماند؛ گزارشی که پاسخ نهایی نیست می‌ماند و lane خالی حذف می‌شود؛ گزارش بلند (بیشتر از سقف قبلی) کامل و بیرون از هر `<details>` رندر می‌شود؛ و در فاز چندلانه گزارش سازنده‌ها و ایجنت تصویر بیرون از laneهای بسته دیده می‌شوند.

### تست‌های قدیمی

- هر تستی که `<details class="lane"` یا `class="note"` همراه `data-keep` یا بریدن ۱۴۰ کاراکتری را می‌سنجد (`test_flow.py`، `test_workspace_page.py`) برای رفتار تازه بازنویسی شود.
- هر تستی که خروجی دقیق `Run.error` یا `runner._scrub_error` را می‌سنجد فقط خط اول (`Type: message`) را بسنجد، چون خط دوم `@ فایل:خط` است.
- هر تستی که `guards.safe_error` یا `solo.sync_output` را با رفتار قدیمی می‌سنجد با `failure_text` و `safe_snapshot` بازنویسی شود.

## بخش ۷ — اسناد

**`CLAUDE.md`:** سه قاعده‌ی تازه:

- **۳۴. فایل متنی:** هر `read_text`، `write_text` و `open` متنی در `apps/` و `config/` `encoding="utf-8"` صریح دارد، چون ویندوز پیش‌فرض `cp1252` است. تست `test_utf8_io.py` با AST این را برای همه‌ی فایل‌ها می‌سنجد؛ `errors="replace"` برای پنهان‌کردن خطا ممنوع است.
- **۳۵. خطا:** حسابداری بعد از نوبت (`solo.safe_snapshot`) هرگز استثنا نمی‌دهد و `Run.output` را پاک نمی‌کند. هر خطای ذخیره‌شده یا نمایش‌داده‌شده از `guards.failure_text` می‌گذرد: `scrub`، محل خطا (`@ فایل:خط`) و traceback بدون کلید در کنسول.
- **۳۶. گزارش ایجنت‌ها:** `Note` (گزارش ایجنت‌ها) همیشه باز، کامل و با markdown نمایش داده می‌شود. در `<details>` یا کوتاه‌شده نیست. در حالت چندلانه زیر عنوان lane و بیرون از بخش جمع‌شونده می‌آید. گزارش نهایی که با `RunMessage` دستیار یکی است تکرار نمی‌شود.

در دام‌های شناخته‌شده: *پایتون ۳.۱۳ روی ویندوز متن را بدون `encoding` با `cp1252` می‌خواند و می‌نویسد؛ `json.dumps(ensure_ascii=False)` به فایل بدون `encoding` اولین کاراکتر خارج از `cp1252` را می‌شکند (عنوان عکس‌های وب این را دارند).*

**`STATUS.md`:** ردیف فاز ۳۰ با وضعیت ⚠. موارد «روی ماشین خودت»:
- (۱) پروژه‌ی قبلی را باز کن و بنویس «گزارش نهایی را دوباره بنویس»؛ نباید خطا بیاید.
- (۲) یک ساخت کامل جدید با جستجوی تصویر و ادامه‌ی چند نوبت؛ `manifest.json` را در `media/jobs/<run>/` با ویرایشگر UTF-8 باز کن.
- (۳) در روند کار گزارش سازنده‌ها و ایجنت تصویر بدون باز کردن هیچ بخشی دیده شود.

**`docs/README.md`:** ردیف تازه: «۳۰ · رفع `UnicodeEncodeError` و نمایش گزارش‌ها · `encoding="utf-8"` همه‌جا + تست AST، `guards.failure_text` (محل خطا + لاگ بدون کلید)، `safe_snapshot`، گزارش ایجنت‌ها باز و بدون تکرار · `phases/phase-30-utf8-and-reports.md`».

## ترتیب اجرا

1. بخش ۱ (رمزنگاری) و `tests/test_utf8_io.py`. اگر تست جای دیگری هم پیدا کرد، همان را با `encoding="utf-8"` درست کن.
2. بخش‌های ۲ و ۳ (`guards.py` و جاهای استفاده، `solo.py`، `orchestrate.py`) و `tests/test_failure_reports.py`.
3. بخش‌های ۴ و ۵ (`flow.py`، دو قالب، CSS) و `tests/test_flow_notes.py`، سپس بازنویسی تست‌های قدیمی.
4. اسناد و commit: سه فایل تست تازه با هم اجرا شوند، بعد `make lint && make test && doctor` و commit با پیام `phase-30: utf-8 file io, failure location, never lose a finished turn, open agent reports`.

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت (ریشه‌ی باگ):** عنوان‌های عکس‌هایی که کاراکتر خارج از `cp1252` دارند را وارسی کن (یک `shell -c` یک‌خطی روی `Asset` که `asset_id`های دارای کاراکتر خارج از محدوده‌ی لاتین و عربی را چاپ می‌کند). نتیجه باید حداقل یک `asset_id` باشد.

- [ ] **روی ماشین خودت (رفع):** همان پروژه را ادامه بده؛ نوبت به‌جای خطا با گزارش نهایی تمام شود. در کنسول هیچ traceback نیست.
- [ ] **روی ماشین خودت (ردیابی):** اگر خطای دیگری پیش آمد، پیام خط دوم `@ apps/...:خط in تابع` را دارد و کنسول traceback کامل را نشان می‌دهد.
- [ ] **روی ماشین خودت (گزارش‌ها):**
  - گزارش نهایی Orchestrator یک‌بار و باز دیده شود، نه به‌صورت `<details>` و نه تکراری.
  - گزارش هر سازنده و ایجنت تصویر زیر عنوان همان lane و بدون باز کردن چیزی خوانده شود.
  - با اسکرول بالا در حین اجرای زنده صفحه نپرد.
- [ ] `CLAUDE.md`، `STATUS.md` و `docs/README.md` به‌روزند.

## دام‌ها

- `PYTHONUTF8=1` در Makefile خطای نبودن `encoding` را روی ماشین خودت پنهان می‌کند. برای همین تست AST ملاک است و بدون آن کافی نیست.
- `failure_text` ممکن است یک قاب پروژه‌ای پیدا نکند (مثلاً خطای کامل داخل کتابخانه). در این صورت خط `@` نمی‌آید ولی traceback کامل در کنسول است.
- اگر متن نهایی Orchestrator با `RunMessage` کاملاً یکی نباشد (مثلاً بیش از ۲۰ هزار کاراکتر بریده شود)، هر دو دیده می‌شوند. این عمدی است، چون حذف نادرست گزارش بدتر از تکرار است.
- `safe_snapshot` در شکست `Run.output` قبلی را نگه می‌دارد. لیست `slides` ممکن است تا نوبت بعد کهنه بماند. درخت فایل از خود فایل‌ها خوانده می‌شود و تحت تأثیر نیست.
- ردیف‌های `error` قبلی در `RunEvent` همان‌طور می‌مانند. فقط خطاهای تازه خط `@` دارند.

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. کاراکتر `\u1405` واقعاً در `Asset.caption` یا `alt` یک عکس است (دستور وارسی بالا). اگر در هیچ asset‌ای نبود، خطای دیگری هم‌زمان در کار است. در این صورت خط `@` در پیام تازه نشانش می‌دهد، چون سیستم حالا محل را می‌گوید.
2. آیا تست AST جای دیگری در `apps/` هم پیدا می‌کند؟ همان را درست کن.
