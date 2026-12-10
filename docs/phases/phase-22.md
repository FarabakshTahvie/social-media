# فاز ۲۲ — فضای کار پروژه: جریان کار زنده، درخت فایل، ورودی یکپارچه و رفع کاستی‌های باقی‌مانده

**هدف:** صفحه‌ی پروژه مثل رابط ابزارهای ایجنتیک شود: وسط «روند کار» با هدف هر اقدام، سمت چپ درخت فایل‌ها (رسانه‌ی کاربر، یافته‌های ایجنت‌ها، اسلایدها)، سمت راست منوی پنل (همان `_nav.html`). یک ورودی یکپارچه برای کل عمر پروژه (شروع، مرحله‌ی فعلی، چت پس از ساخت) با پیوست از هر نوع و ضبط صوت. چند باگ و کاستی باقی‌مانده هم در همین فاز بسته شود.
**پیش‌نیاز:** فازهای ۱۹ تا ۲۱ سبز.
**وضعیت سند:** پیش‌نویس مرجع، اجرا نشده. بخش «ابهام‌ها» را خودت با تست یا بررسی چشمی قطعی کن و نتیجه را در `STATUS.md` بنویس.

## ممیزی: چه چیزی باقی است

| مورد | وضعیت | کجا در این فاز |
| --- | --- | --- |
| Orchestrator قبل از جستجو، بوم `auto`، `base_url` سه سرویس، صفحه‌ی CDN، QA کور | انجام شده (۱۹ تا ۲۱) | — |
| فیلد `why` در پرامپت‌ها هست ولی در Schema ابزارها نیست | **باگ** | بخش ۱ |
| `plan` با رسیدن به `max_steps` یادداشت خالی می‌دهد ← سناریوی بی‌منبع | **باگ** | بخش ۱ |
| چت پروژه: صوت رد می‌شود، سند ۵۰۰ می‌دهد، ابزار ترنسکریپت و `read_document` ندارد | **کاستی** | بخش ۶ |
| Firecrawl: SDK پیشوند مسیر `base_url` را حذف می‌کند (xfail فاز ۱۹) | **کاستی** | بخش ۷ |
| چیدمان سه‌ستونه، جریان کار، درخت فایل، پیش‌نمایش، دانلود، مرحله‌ی فعلی در ورودی، ضبط صوت، هدر مصرف | ساخته نشده (موکول‌شده از فاز ۲۰) | بخش‌های ۲ تا ۵ |
| رویداد `step` برای assemble و چت ندارد؛ آزمایشگاه با سند ۵۰۰ می‌دهد | ریزه‌کاری | بخش ۸ |

## قواعد سخت کار (برای Claude Code؛ نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/workflows/{agent_loop,orchestrator_chat,tools_inputs,uploads,assets,documents,events,prompts,runner,models,workspace}.py`، `apps/workflows/graphs/slides.py` (فقط نودهای `plan` و `assemble`)، `apps/panel/{views,urls,labels,chat,htmx}.py`، `apps/panel/templatetags/panel_extras.py`، `apps/panel/templates/panel/{base,studio,run_detail,keys,_approval,_event,_stale_modal,_status,_empty,_usage,_call_detail,_upload_chip,_setup_checklist}.html`، `apps/panel/static/panel/{panel.css,panel.js}`، `apps/services/{clients,keytest,keys,config}.py`، و تست‌هایی که با این فایل‌ها تداخل دارند. فقط برای بخش ۷ اجازه‌ی خواندن **فقط‌خواندنیِ** `firecrawl/v2/types.py` در `.venv` را داری. چیز دیگری نخوان.
2. **دستورهای مجاز:** `make lint`، `make test`، `uv run pytest <فایل> -q`، `uv run python manage.py doctor`. هیچ مهاجرتی لازم نیست؛ اگر لازم شد یعنی از مسیر خارج شده‌ای. `uv add`، `playwright install`، تماس شبکه‌ای و هر دستور دیگری ممنوع است.
3. **دست نزن به:** مدل‌ها و migrationها، `settings.py`، `seed.py`، `pyproject.toml`، `apps/llm/*`، پروفایل‌ها، گراف‌های غیر از `slides.py`، `skills*.py`، `render*.py`. `firecrawl-py` در `pyproject` و `doctor` می‌ماند.
4. **ممنوع:** WebSocket/SSE، کتابخانه‌ی CDN تازه، پولر جدای دیگر، `|safe`، ایموجی یا پیکان یونیکدی در قالب‌ها (تست guard فاز ۱۳)، رنگ بیرون از توکن‌های `panel.css`، `async`.
5. **تست:** فقط پنج فایل بخش «تست‌ها» را بنویس. تست قدیمی که با این فاز تداخل دارد (نام URLها، `run_stage`، گالری، چت‌پول، xfail فایرکراول) **بازنویسی شود، حذف نشود.**
6. **ابهام:** حدس نزن. با تست یا کنسول مرورگر روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && doctor`، به‌روزرسانی `STATUS.md` و `CLAUDE.md` (قاعده‌های ۲۳ و ۲۴ پایین)، یک بند در `docs/README.md` و `docs/architecture-agents.md`، و commit با پیام `phase-22: ...`.

## تصمیم‌ها

1. **`why` یک‌جا تزریق می‌شود:** `ToolSpec.schema()` آن را به همه‌ی ابزارها (حتی ابزارهای اسکیل) اضافه می‌کند و `run_agent` قبل از اعتبارسنجی جدایش می‌کند. مدل‌های آرگومان ابزارها دست نمی‌خورند. اگر مدل ننوشت، عنوان از `labels.action_title` ساخته می‌شود.
2. **سه ستون:** راست = منوی پنل (موجود)، وسط = جریان + ورودی، چپ = درخت فایل (در RTL ستون دوم گرید سمت چپ می‌افتد). روی موبایل درخت با یک دکمه باز می‌شود.
3. **جریان کار سمت سرور ساخته می‌شود** (`apps/panel/flow.py`): فاز (از رویداد `step`) ← خط (یک ایجنت) ← اقدام. هر اقدام یک سطر فشرده است با عنوان (`why`)، وضعیت و بندانگشتی. ورودی، نتیجه و diff فقط وقتی سطر باز شود بارگذاری می‌شود. فازهای قدیمی‌تر یک‌خطی جمع می‌شوند و باز کردنشان بارگذاری تنبل است.
4. **یک پولر:** `GET runs/<id>/flow/` هر ثانیه (فقط وقتی تب دیده می‌شود). اگر نسخه عوض نشده باشد ۲۰۴ می‌دهد؛ وگرنه چند عنصر OOB می‌فرستد. کارت تایید و فرم ورودی **هرگز** وسط ویرایش کاربر جایگزین نمی‌شوند.
5. **ورودی یکپارچه:** یک `_composer.html` در حالت `new` (استودیو) و `chat` (بعد از ساخت). در حالت‌های دیگر (running/waiting/orphan/failed) همان جا «مرحله‌ی فعلی» (`_strip.html`) نشان داده می‌شود. بوم و سقف هزینه و اسکیل‌ها فقط در `new` می‌آیند.
6. **stepper، گالری، lightbox و چت ستون راست حذف می‌شوند.** اسلایدها در درخت‌اند و با مودال پیش‌نمایش باز می‌شوند.
7. **ضبط صوت:** `MediaRecorder` ← تبدیل در مرورگر به WAV تک‌کاناله ۱۶kHz ← همان مسیر آپلود. سقف ۹ دقیقه (زیر سقف ۱۸MB).
8. **چت پروژه** هر نوع پیوست را می‌پذیرد. تصویر و لوگو ← `Asset`. سند ← متن در `research/inputs/<id>.txt`. صوت ← فقط `Upload`. Orchestrator چت `read_document` و `transcribe_audio` را می‌گیرد، **نه** `web_research`. ایجنت‌های research/builder/editor ابزار ترنسکریپت نمی‌گیرند و این عمدی است.
9. **Firecrawl:** یک کلاینت REST کوچک با `httpx` که پیشوند مسیر را نگه می‌دارد، جای SDK.

## ۱. `why` برای همه‌ی ابزارها، یادداشت `plan` و رویدادهای `step`

### `apps/workflows/agent_loop.py`

بالای فایل `import copy` و دو ثابت اضافه کن و `ToolSpec.schema` را عوض کن.

در `run_agent`: امضا پارامتر `finalize: str = ""` بگیرد. پیام system با `WHY_RULE` ساخته شود. حلقه‌ی ابزارها `why` را جدا کند. بعد از حلقه، یک نوبت جمع‌بندی اجرا شود.

و به‌جای `return AgentResult(... stopped="max_steps")` در انتهای تابع.

(بخش ۹-الف پیاده‌سازی `finalize` در بالا را اصلاح می‌کند و بر آن مقدم است.)

### `apps/workflows/graphs/slides.py`

در نود `plan`.

اول نود `assemble` (بعد از `rid = _run_id(config)`): `step(rid, "جمع‌بندی و گزارش")`.

### `apps/workflows/orchestrator_chat.py`

در `run_turn` بعد از `Run.objects.filter(pk=run_id).update(busy=True)`: `step(run_id, "گفتگو با Orchestrator")` (از `apps.workflows.events` import شود).

## ۲. منطق جریان کار: `apps/panel/flow.py` (جدید)

### `apps/panel/labels.py` (اضافه)

### `apps/panel/templatetags/panel_extras.py` (اضافه)

## ۳. درخت فایل و پیش‌نمایش: `apps/panel/tree.py` (جدید)

### `apps/workflows/uploads.py` (اضافه)

## ۴. views، URLها و قالب‌های صفحه‌ی پروژه

### `apps/panel/urls.py`

حذف: `panel-run-events`، `panel-run-gallery`، `panel-run-chat-poll`. اضافه.

### `apps/panel/views.py`

**حذف شود:** `STAGES`، `ACTIVE_AFTER`، `run_stage`، `_stepper_ctx`، `_gallery_ctx`، `run_gallery`، `_events_ctx`، `run_events`، `run_chat_poll`، `_last_event_id`. این importها اضافه شوند: `from pathlib import Path`، `from django.db.models import Count, Max`، `from apps.panel import flow as flow_mod, tree as tree_mod`، `from apps.workflows import documents, tools_inputs`، `from apps.workflows.assets import AssetError`. `make lint` importهای بلااستفاده را پاک می‌کند.

`studio`: به context کلید `"canvas_presets": CANVAS_PRESETS` اضافه شود. `run_new`، `upload_*`، `runs`، `scenario_from_form`، `_recent_runs`، `_studio_playbooks`، `_telemetry_ctx` و `run_usage` دست‌نخورده می‌مانند. جایگزین بخش اجرا.

(بخش ۹-ب و ۹-ج اصلاحیه‌هایی بر `run_resume` و `tree_version` دارند و بر توضیحات بالا مقدم‌اند.)

### `apps/workflows/tools_inputs.py` (اضافه)

### `apps/workflows/orchestrator_chat.py`

- importها: `from apps.workflows.tools_inputs import INPUT_TOOLS, run_inputs` و `from apps.workflows.events import step` و `import re` اگر نبود.
- قبل از `CHAT_TOOLS` یک خط اضافه: `CHAT_INPUT_TOOLS = [t for t in INPUT_TOOLS if t.name != "web_research"]` و داخل لیست `CHAT_TOOLS` قبل از `LOOK_TOOL`: `*CHAT_INPUT_TOOLS,`
- در `run_turn` داخل `Ctx(... {...})`: کلید `"inputs": run_inputs(run_id)` اضافه شود.
- `_format_user_message` عوض شود.

### `apps/workflows/prompts.py`: به `ORCHESTRATOR_CHAT` قبل از خط آخر («Reply in the user's language») اضافه شود.

### `apps/panel/chat.py` (آزمایشگاه): در `capability_problem` بلافاصله بعد از `if not uploads: return None` اضافه شود.

### قالب‌ها

**حذف شوند:** `_events.html`، `_event.html`، `_gallery.html`، `_stepper.html`، `_telemetry.html`، `_run_chat.html`، `_chat_msg.html`، `_chat_poll.html`، `_chat_post.html`، `_orphan_banner.html`.

**`base.html`:** خط `<main>` به این تبدیل شود (بلاک برای صفحه‌ی کار تمام‌ارتفاع).

**`_approval.html`** (تغییرهای کوچک): ریشه `id="slot"` ← `id="approval-card"`. تگ `<form ...>` ← `hx-post="{% url 'panel-run-resume' run.pk %}" hx-swap="none" hx-disabled-elt="find button"`. خط `<input type="hidden" name="after" ...>` حذف شود. بقیه (پالت زنده، کارت صحنه‌ها، JSON خام) همان می‌ماند.

**`keys.html`:** پاراگراف توصیه‌ی «ریشه‌ی ساب‌دامین برای Firecrawl» حذف شود (بخش ۷ آن را بی‌مورد می‌کند).

**`run_detail.html`** (کامل؛ جایگزین هر نسخه‌ی ناتمام).

**`_run_head.html`** (جدید). هدر بالای ستون وسط است و دقیقاً هم‌عرض آن. منوی کشویی مصرف هم هم‌عرض ستون وسط باز می‌شود و جدول مصرف همین پروژه (مدل، کلید، پروفایل، ایجنت) را هر بار که باز شود تازه می‌خواند.

**`_run_stats.html`** (جدید).

**`_flow.html`** (جدید).

**`_flow_phase.html`** (جدید). فقط آخرین فاز کامل رندر می‌شود. فازهای قبلی یک‌خطی‌اند و محتوایشان وقتی باز شوند بارگذاری می‌شود.

**`_flow_lanes.html`** (جدید). اگر فاز فقط یک ایجنت دارد، خط عنوان ایجنت نشان داده نمی‌شود. چند ایجنت موازی هرکدام یک خط جمع‌شدنی دارند و خطی که در حال کار است باز می‌ماند.

**`_flow_item.html`** (جدید).

**`_flow_action_body.html`** (جدید؛ جزئیاتی که با باز کردن سطر بارگذاری می‌شود). هیچ جزئیاتی حذف نشده؛ فقط پشت سطر رفته است.

**`_flow_oob.html`** (جدید؛ تنها پاسخ پولر). کارت تایید فقط با `with_approval` می‌آید و فرم ورودی اصلاً در آن نیست.

**`_strip.html`** (جدید؛ «مرحله‌ی فعلی» دقیقاً به‌جای کادر ورودی و هم‌ارتفاع آن). در حالت `idle` با CSS پنهان می‌شود و فرم ورودی ظاهر می‌شود.

**`_tree.html`** (جدید؛ درخت فایل سمت چپ با دکمه‌های آیکونی دانلود در بالا).

**`_preview.html`** (جدید؛ جای lightbox قدیم). برای اسلاید سه تب دارد: رندر، کد و تغییرات. کلیدهای چپ و راست بین اسلایدها جابه‌جا می‌کنند و `Esc` می‌بندد.

## ۵. ورودی یکپارچه، ضبط صوت، استودیو و پوسته (CSS/JS)

### `_composer.html` (جدید)

یک فرم برای دو حالت دارد. `new` در استودیو است: بوم، سقف هزینه و اسکیل‌ها فقط همین‌جا هستند. `chat` بعد از ساخت است. پیوست از هر نوعی پذیرفته می‌شود، دکمه‌ی ضبط کنار ورودی است و کادر متن تا ۵ خط بلند می‌شود.

### `studio.html` (کامل)

قرارداد `POST /panel/new/` همان فاز ۲۰ است: `topic`، `attach`، `canvas`، `budget`، `skill`، `skill_present`. پس `run_new` دست نمی‌خورد.

### `apps/panel/static/panel/panel.css` (به انتهای فایل اضافه شود؛ چیزی حذف نشود)

### `apps/panel/static/panel/panel.js` (جایگزین کامل)

`lab.html` همان `data-chat-upload` قبلی را دارد و بدون تغییر با `uploadFiles` کار می‌کند؛ به آن دست نزن.

## ۶. چت پروژه: جمع‌بندی رفتار

کد این بخش در بخش ۴ آمده است: `run_chat`، `tools_inputs.run_inputs`، تغییرات `orchestrator_chat` و `prompts` و `chat.capability_problem`. رفتار نهایی:

| پیوست در چت پروژه | چه می‌شود | Orchestrator چطور می‌خواند |
| --- | --- | --- |
| تصویر / SVG | `register_upload` ← `Asset` | `ATTACHED: img_xxxx` ← `look` / `view_image` |
| سند (txt/md/pdf/docx) | متن در `research/inputs/<upload_id>.txt` | `ATTACHED INPUT ... (use read_document)` |
| صوت | فقط `Upload` | `ATTACHED INPUT ... (use transcribe_audio)` و بعد `read_document` |

- `RunMessage.attachments` از این به بعد ترکیبی است: `img_...` و UUID آپلود. `cleanup_uploads` همین حالا UUIDهای `RunMessage.attachments` را «در حال استفاده» حساب می‌کند، پس تغییری لازم ندارد. توضیح فیلد در `models.py` را **عوض نکن** (قاعده‌ی ۳).
- Orchestrator چت **`web_research` نمی‌گیرد.** پژوهش وب فقط در `plan` است (قاعده‌ی ۲۱).
- سند خراب یا بی‌متن ← ۴۲۲ با toast، بدون `RunMessage`، و `busy` هم روشن نمی‌شود.

## ۷. Firecrawl با REST (پیشوند مسیر `base_url` حفظ می‌شود)

`firecrawl-py` پیشوند مسیر را حذف می‌کند (xfail فاز ۱۹). هر سه تماس Firecrawl با یک تابع `httpx` جایگزین می‌شوند. Tavily روی SDK می‌ماند، چون فاز ۱۹ ثابت کرد پیشوند را نگه می‌دارد. اگر شکل payload در `firecrawl/v2/types.py` روشن نبود، **فقط** `firecrawl/v2/methods/search.py` و `scrape.py` در `.venv` را هم فقط‌خواندنی ببین.

### `apps/services/clients.py` (جایگزین کامل)

### `apps/services/keytest.py` (جایگزین کامل)

`apps/panel/labels.py`: در `KEY_ERRORS` اگر کلید `network` نبود اضافه شود. الان هست، پس فقط بررسی کن. پاراگراف Firecrawl در `keys.html` در بخش ۴ حذف شد. `firecrawl-py` در `pyproject.toml` و `doctor` می‌ماند (قاعده‌ی ۳).

## ۸. ریزه‌کاری‌ها و پاک‌سازی

- رویداد `step` در `assemble` («جمع‌بندی و گزارش») و `run_turn` («گفتگو با Orchestrator»): کدش در بخش ۱ است.
- سند در آزمایشگاه: کدش در بخش ۴ (`chat.capability_problem`) است.
- قالب‌های حذف‌شده (فهرست بخش ۴) نباید جای دیگری `include` شوند. با ابزار جست‌وجوی خود Claude Code (نه shell) نام‌هایشان را در `apps/panel` بگرد. `api_runs.py` (`/panel/api/runs/<id>/events/`) API است و **می‌ماند**.
- `runs.html` و `_recent_runs` تغییر نمی‌کنند.
- `docs/README.md`: یک بند کوتاه. صفحه‌ی پروژه سه‌ستونه است (منو، روند کار، فایل‌ها)، پولر واحد `runs/<id>/flow/` دارد و ورودی یکپارچه با ضبط صوت.
- `docs/architecture-agents.md`: یک بند کوتاه درباره‌ی `why` (تزریق در `ToolSpec.schema`)، `finalize` در `run_agent` و REST فایرکراول.
- `CLAUDE.md` قاعده‌های تازه:
  - **۲۳. روند کار:** هر ابزار ایجنت فیلد `why` دارد که فقط `ToolSpec.schema()` تزریق و `run_agent` جدا می‌کند؛ مدل‌های آرگومان ابزارها `why` نمی‌گیرند. هر نود گراف و هر نوبت چت با `events.step` شروع می‌شود. پنل روند کار را فقط از `apps/panel/flow.py` و یک پولر (`runs/<id>/flow/`، ۲۰۴ وقتی چیزی عوض نشده) می‌خواند.
  - **۲۴. فضای کار پروژه:** فرم ورودی و کارت تایید هرگز در پولینگ جایگزین نمی‌شوند. پیش‌نمایش فایل فقط از `tree.preview_ctx` و با همان قواعد مسیر `Workspace` انجام می‌شود. Firecrawl فقط از `clients.firecrawl_post` (REST، نه SDK).

## ۹. اصلاحیه بر بخش‌های ۱ و ۴ (بر توضیحات بالا مقدم است)

**الف) `finalize` در `agent_loop.run_agent`:** تماس بدون ابزار با تاریخچه‌ای که `tool_calls` و پیام `tool` دارد، روی Claude (از طریق gateway) خطای «tool_use بدون tools» می‌دهد. پس قبل از نوبت جمع‌بندی تاریخچه تخت می‌شود.

و در بلوک `if finalize:` به‌جای `messages.append(...)` و `generate(profile, messages, tools=None, ...)`.

**ب) `views.run_resume`:** به‌روزرسانی وضعیت **قبل از** `runner.start` بیاید. اگر بعدش بیاید، ترد ممکن است تا interrupt بعدی برود و ما `waiting_input` تازه را به `running` برگردانیم.

**ج) `views.tree_version`:** رندر دوباره بدون تغییر فایل، وضعیت اسلاید را عوض می‌کند (مثلاً «HTML بعد از رندر ویرایش شد» پاک می‌شود). پس آخرین رویداد `render` هم در نسخه بیاید.

## ابهام‌ها (با تست یا مرورگر قطعی کن و در `STATUS.md` بنویس)

1. **`htmx:load` برای عنصرهای OOB با `hx-swap="none"`:** در کنسول مرورگر ببین بعد از هر تغییر در روند کار آیکون‌ها رندر می‌شوند، باز بودن سطرها حفظ می‌شود و جزئیات سطر باز دوباره بارگذاری می‌شود. اگر `htmx:load` برای OOB نیامد، `schedule` را به `htmx:oobAfterSwap` وصل کن، نه به `setTimeout`.
2. **شکل REST فایرکراول v2:** نام فیلدها (`imageUrl`، `imageWidth`، `imageHeight`، `url`، `description`، `markdown`) و شکل `sources` (رشته یا `{"type": "images"}`) را از کد SDK بخوان و با همان جور کن. تست‌های بخش ۷ را هم با همان شکل بنویس.
3. **صوت ضبط‌شده‌ی بلند:** WAV نُه‌دقیقه‌ای حدود ۱۷MB است و base64 آن حدود ۲۳MB. اگر Gemini تماس inline را با این حجم رد کرد، `REC_MAX_S` در `panel.js` را کم کن (مثلاً ۳۰۰). منطق سمت سرور را عوض نکن.
4. **`why` در عمل:** روی هر provider (Gemini، DeepSeek، Claude) یک اجرا ببین که مدل `why` را پر می‌کند. اگر providerی آن را نمی‌نویسد، عنوان از `labels.action_title` ساخته می‌شود. فقط در `STATUS.md` ثبت کن.
5. **پیام‌های user پشت‌سرهم در `_flatten_tools`:** اگر gateway Claude آن‌ها را رد کرد، در همان تابع پیام‌های user پیاپی را با `\n\n` ادغام کن.
6. **`:has()` در CSS:** نسخه‌ی مرورگر خودت را بررسی کن (Firefox ۱۲۱ به بالا، Chromium ۱۰۵ به بالا). اگر قدیمی بود، در `restoreFlow` کلاس `is-idle` را روی `#composer-slot` بگذار و CSS را با آن بنویس.

## تست‌ها (فقط این پنج فایل)

fixture مشترک (در هر فایل یا `conftest` موجود): `MEDIA_ROOT` روی `tmp_path`، `LANGGRAPH_CHECKPOINTER="memory"` و کاربر staff.

### ۱. `tests/test_tool_why.py`

### ۲. `tests/test_flow.py`

### ۳. `tests/test_workspace_page.py`

### ۴. `tests/test_chat_inputs.py`

### ۵. `tests/test_firecrawl_rest.py`

تست قدیمی `xfail` فاز ۱۹ (حذف پیشوند Firecrawl در `test_base_urls.py`) **بازنویسی شود**: همان ادعا بدون `xfail` و با `clients.httpx.post` مونکی‌پچ‌شده، مثل `test_image_search_keeps_gateway_prefix_and_parses`. تست‌های قدیمی که احتمالاً با این فاز تداخل دارند و باید بازنویسی شوند (نه حذف): `test_studio.py`، `test_e2e_studio.py`، `test_recovery.py` (بنر و پاسخ `run_continue`)، `test_orchestrator_chat.py` (پاسخ `run_chat`)، `test_phase12_hotfixes.py` (۴۰۹ و toast)، `test_settings_pages.py` (متن Firecrawl در `keys.html`)، و هر تستی که `clients.Firecrawl` یا `panel-run-events` / `panel-run-gallery` / `panel-run-chat-poll` را صدا می‌زند.

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ هیچ migration تازه‌ای ساخته نشده.
- [ ] تست guard فاز ۱۳ سبز (بدون ایموجی و پیکان یونیکدی در قالب‌های تازه).
- [ ] **روی ماشین خودت:** از `/panel/` یک سند و یک صوت ضبط‌شده با دکمه‌ی میکروفون پیوست کن و بوم را خودکار بگذار. در صفحه‌ی پروژه ستون راست منو، وسط روند کار و چپ درخت فایل باشد. هر اقدام یک جمله‌ی فارسی هدف داشته باشد و با باز کردنش ورودی، نتیجه، diff و رندر دیده شود.
- [ ] **روی ماشین خودت:** وسط کارت تایید یک رنگ و یک متن را عوض کن و ۱۰ ثانیه صبر کن؛ هیچ‌چیز پاک نشود. بعد از تایید، کارت فوراً برود و کادر «مرحله‌ی فعلی» هم‌ارتفاع ورودی بیاید.
- [ ] **روی ماشین خودت:** در درخت، روی یک اسلاید کلیک کن؛ تب‌های رندر، کد و تغییرات باشد، با چپ و راست بین اسلایدها برو و با `Esc` ببند. هر دو دکمه‌ی ZIP (اسلایدها و رسانه‌ها) فایل درست بدهند.
- [ ] **روی ماشین خودت:** منوی مصرف بالا دقیقاً هم‌عرض ستون وسط باز شود و جدول مدل، کلید و ایجنت همین پروژه را نشان دهد.
- [ ] **روی ماشین خودت:** بعد از پایان، در چت یک صوت پیوست کن و بخواه یک اسلاید را مطابق آن عوض کند؛ در روند کار `transcribe_audio` و بعد `delegate_edit` دیده شود.
- [ ] **روی ماشین خودت:** gateway جدای Firecrawl را با مسیر پیشوندی (مثلاً `https://gw.example/firecrawl`) در `/panel/keys/` بگذار؛ «تست» کلید و یافتن تصویر کار کند.
- [ ] **روی ماشین خودت:** زیر ۱۲۸۰ پیکسل درخت با دکمه‌ی هدر باز و بسته شود؛ زیر ۱۰۲۴ منوی پنل drawer باشد و صفحه اسکرول افقی نداشته باشد.
- [ ] `STATUS.md` با نتیجه‌ی ابهام‌ها و موارد «روی ماشین خودت» فاز ۲۲ به‌روز است. `CLAUDE.md` قاعده‌های ۲۳ و ۲۴ را دارد.

## دام‌ها

- رویداد `toggle` حباب نمی‌زند؛ شنونده‌ی `kept` باید در فاز capture باشد (همان‌طور که در `panel.js` آمده).
- `#composer` و `#approval-card` هرگز داخل پاسخ پولر نیایند. اگر آمدند، ویرایش کاربر پاک می‌شود. `_flow_oob.html` عمداً فرم ورودی را ندارد.
- `{% if it.ok is None %}` را با `{% if not it.ok %}` عوض نکن؛ `False` (ناموفق) و `None` (در حال اجرا) فرق دارند.
- `hx-vals='js:...'` به `htmx.config.allowEval` (پیش‌فرض روشن) نیاز دارد؛ خاموشش نکن.
- سطر بازِ آخرین فاز با هر تغییر دوباره رندر و جزئیاتش دوباره بارگذاری می‌شود. این عمدی و ارزان است؛ برایش کش نساز.
- فاز با `id=0` («ادامه») فقط وقتی پیش می‌آید که رویدادی قبل از هر `step` بیاید. اگر دیدی، نودی `step` را جا انداخته؛ آن نود را درست کن، نه `flow.py` را.
- موضوع می‌تواند تا ۲۰۰KB باشد؛ حباب فقط ۱۵۰۰ کاراکتر نشان می‌دهد. متن کامل در `research/inputs/message.txt` است، اگر از ۴۰۰۰ بایت بیشتر بوده باشد.
- در RTL، کلید «چپ» یعنی «بعدی»؛ دکمه‌ی بعدی آیکون `chevron-left` دارد.
- `dialog.modal-open` با `showModal` باز نمی‌شود، پس `Esc` خودکار کار نمی‌کند؛ `panel.js` آن را می‌بندد.
- ارتفاع `main` روی موبایل `100dvh - 4rem` است (navbar). اگر daisyUI ارتفاع navbar را عوض کرد، همین عدد را در `run_detail.html` عوض کن، نه چیز دیگری.
- `firecrawl_post` کلید را از متن پاسخ خطا پاک می‌کند، ولی هرگز `url` یا `headers` را در پیام خطا نگذار (قاعده‌ی ۲).
