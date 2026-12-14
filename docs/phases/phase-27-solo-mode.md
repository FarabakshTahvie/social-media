# فاز ۲۷ — حالت تک‌نفره: یک ایجنت Chat که تنها همه‌چیز را می‌سازد

*بریف برای Claude Code · 2026-12-11*

**هدف:** هر پروژه هنگام ساخت یکی از دو حالت را داشته باشد:

- **چند نفره (`team`، پیش‌فرض):** دقیقاً رفتار فعلی.
- **تک‌نفره (`solo`):** یک ایجنت به نام **Chat** ورودی‌ها را می‌خواند، پژوهش می‌کند، سناریو و DesignSpec را ثبت می‌کند، تصویر پیدا می‌کند، اسلایدها را می‌نویسد، رندر و اصلاح می‌کند و بعد در چت همان پروژه ویرایش‌ها را خودش انجام می‌دهد.

**پیش‌نیاز:** فازهای ۰ تا ۲۶ سبز.
**وضعیت سند:** مرجع، اجرا نشده. اگر کد مرجع با کد واقعی نخواند، رفتار توصیف‌شده و تست‌ها معیارند.

---

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{models,workspace,prompts,orchestrator_chat,skill_runtime,agent_loop,contracts,events,runner,tools_slides,tools_web,tools_inputs,tools_media}.py`
   - `apps/workflows/graphs/slides.py`
   - `apps/llm/seed.py`
   - `apps/panel/{views,flow,labels,setup}.py`
   - `apps/panel/templates/panel/{_composer,_run_head,runs}.html`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - تست‌ها را فقط وقتی شکست خوردند بخوان.
2. **فایل تازه فقط این دو تا:** `apps/workflows/solo.py` و `tests/test_solo_mode.py`.
3. **دستورهای مجاز:** `uv run python manage.py seed_models`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor` و `git`. دستورهای `makemigrations`، `uv add`، `playwright install` و هر تماس شبکه‌ای ممنوع است. اگر فکر کردی migration لازم است، از مسیر خارج شده‌ای.
4. **دست نزن به:**
   - `agent_loop.py`، `runner.py`، `contracts.py`، `tools_*.py`، `image_finder.py`، `render*.py`
   - `apps/llm/` (جز `seed.py`)
   - پرامپت‌های `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT` و متن خروجی `builder_prompt()`
   - `delegate_edit`، فهرست `CHAT_TOOLS`، نودهای موجود گراف
   - `panel.js`، `panel.css`، `urls.py`، `settings.py`، `tree.py`
5. **ممنوع:**
   - ساب‌ایجنت در حالت تک‌نفره (`delegate_edit`، `web_research`، builder، editor).
   - `interrupt`، `ask_user`، کارت تایید و نود QA در حالت تک‌نفره.
   - فیلد مدل تازه، workflow تازه، URL تازه، صفحه‌ی تازه، JS یا CSS تازه.
   - ابزار تازه‌ای جز `set_plan`. ابزار حذف اسلاید، حافظه یا یادداشت ساخته نشود.
   - ساختن کلاس پایه یا انتزاع مشترک برای «ایجنت‌ها»، و بازنویسی حالت چند نفره برای تمیزی.
   - هر تغییری در رفتار حالت چند نفره، حتی در محتوای `Run.input` آن.
   - تغییر حالت پروژه بعد از ساخت.
   - `async`، retry تازه، ایموجی و پیکان یونیکدی.
6. **تست:** فقط `tests/test_solo_mode.py`. تست قدیمی که تداخل دارد **بازنویسی شود، حذف نشود**.
7. **ابهام:** حدس نزن. با تست یا اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۹) و commit.

---

## تصمیم‌ها

1. حالت در `Run.input["agent_mode"] = "solo"` ذخیره می‌شود. کلید فقط برای تک‌نفره نوشته می‌شود؛ نبودنش یعنی چند نفره.
2. `workflow` همان `slides` می‌ماند. بعد از `init` یک یال شرطی هست: `plan` (چند نفره) یا `solo` (تک‌نفره) و بعد `END`.
3. ایجنت `chat` از پروفایل تازه‌ی `chat_agent` استفاده می‌کند. پروفایل `chat` آزمایشگاه دست نمی‌خورد.
4. کارت تایید ندارد. اگر واقعاً چیزی کم باشد، ایجنت نوبت را با یک پرسش تمام می‌کند و کاربر از کادر پیام جواب می‌دهد.
5. قرارداد مشترک حفظ می‌شود. ابزار `set_plan` همان `ScenarioPackage` و `DesignSpec` را می‌گیرد و در `Run.output["scenario"]` می‌نویسد. پس درخت فایل، `slide_card`، `find_image`، دانلود و اسکیل‌ها بدون تغییر کار می‌کنند.
6. QA کور ندارد. خود ایجنت در پایان یک بار کل دک را با `contact_sheet` یا `look_slide` بررسی می‌کند.
7. سقف‌ها: `MAX_STEPS=60`، `MAX_TOKENS=16000` برای هر تماس، `MAX_WEB_CALLS=8` برای هر پیام.
8. چون کل ساخت یک نود است، لغو باید **قبل از هر تماس مدل** بررسی شود.

| مورد | چند نفره | تک‌نفره |
| --- | --- | --- |
| ایجنت‌ها | Orchestrator، Builderها، Editor، QA | فقط Chat |
| پروفایل اصلی | `orchestrator`، `builder`، `search_agent` | `chat_agent` |
| تایید سناریو | دارد | ندارد |
| ساخت اسلاید | موازی | پشت‌سرهم |
| ویرایش بعدی | `delegate_edit` | خودش با `fs_edit` |
| مشترک | `Workspace`، lint، رندر، `image_finder`، `vision`، `web_cleaner`، `transcript` | همان |

---

## نقشه‌ی کار از ۰ تا ۱۰۰

0. تست‌های فعلی را اجرا کن و مطمئن شو سبزند (`make test`).
1. `Run.is_solo` و scope تازه‌ی `solo`.
2. پروفایل `chat_agent`، برچسب‌ها و نقش اسکیل.
3. پرامپت ایجنت Chat.
4. ماژول `solo.py`.
5. یال شرطی و نود `solo` در گراف.
6. هدایت چت پروژه به ایجنت Chat.
7. پنل: انتخاب حالت، باز ماندن کادر پیام، برچسب «تک‌نفره».
8. تست‌ها.
9. اسناد.
10. اجرای کامل، commit و تست روی ماشین واقعی.

---

## بخش ۱ — مدل و Workspace

### `apps/workflows/models.py`

در کلاس `Run` بعد از property `thread_id` (فقط property؛ **بدون فیلد و بدون migration**) یک property به نام `is_solo` اضافه شود که `(self.input or {}).get("agent_mode") == "solo"` است (یک ایجنت «Chat» همه‌ی کار را می‌کند؛ نبودن کلید = چند نفره).

### `apps/workflows/workspace.py`

در `SCOPES` بعد از `orchestrator` یک scope تازه‌ی `solo` اضافه شود: خواندن از `slide-kit/`، `assets/`، `slides/`، `renders/`، `notes/` و `research/`، و نوشتن فقط در `slides/` و `notes/`.

---

## بخش ۲ — پروفایل، برچسب و نقش اسکیل

### `apps/llm/seed.py`

در `PROFILES` بعد از `orchestrator` پروفایل `chat_agent` اضافه شود: نام «Chat agent (solo mode)»، استراتژی `ordered` و زنجیره‌ی `claude-sonnet-5-5` و `gemini-3-6-flash`.

### `apps/workflows/skill_runtime.py`

در `ROLES` نقش `"solo": Role("ایجنت Chat (تک‌نفره)", True)` اضافه شود.

### `apps/panel/labels.py`

در `PROFILE_LABELS` ردیف `"chat_agent": ("ایجنت Chat (تک‌نفره)", "یک ایجنت همه‌ی کار را می‌کند؛ مدل قوی با ابزار و vision")` اضافه شود.

در `PROFILE_ORDER` بلافاصله بعد از `"orchestrator"` مقدار `"chat_agent"` را اضافه کن.

در `AGENT_LABELS` مقدار `"chat": "ایجنت Chat"` اضافه شود.

در `TOOL_FA` مقدار `"set_plan": "ثبت سناریو و طراحی"` اضافه شود.

---

## بخش ۳ — پرامپت: `apps/workflows/prompts.py`

تابع کمکی `_network_line()` بالای `builder_prompt` اضافه شود: با `render_config.get_policy()` حالت شبکه را می‌خواند و یک خط انگلیسی برمی‌گرداند — در `offline` «شبکه‌ای نیست، فقط فایل محلی»، در `allowlist` فهرست میزبان‌های مجاز و در بقیه «هر میزبان عمومی https»؛ به‌علاوه‌ی الزام pin کردن نسخه‌ی دقیق، اسکریپت‌های deterministic و خاموش بودن انیمیشن.

در `builder_prompt()` کل محاسبه‌ی `net` (import، خواندن policy و `if/else`) با یک خط `net = _network_line()` عوض شود. f-string برگشتی **بدون تغییر** می‌ماند.

انتهای فایل اضافه کن: ثابت `SOLO` (نقش ایجنت Chat که تنها همه‌ی کار را می‌کند: خواندن ورودی‌ها و ترنسکریپت، پژوهش وب فقط در نبود ورودی، `set_plan` با ۵ تا ۱۰ صحنه و یک قرارداد طراحی و انتخاب یکی از چهار بوم در حالت AUTO، تصویر فقط جایی که کمک می‌کند، خواندن یک‌باره‌ی `base.css` و بعد ساخت/رندر/اصلاح هر اسلاید، بازبینی یک‌باره‌ی کل دک، و پاسخ پایانی کوتاه؛ به‌علاوه‌ی رفتار پیام‌های بعدی با `CURRENT PLAN`، پیوست‌ها، پیکسل یک‌نوبتی، «system fault»، و مصاحبه‌ی اجباری قبل از `create_skill`) و تابع `solo_prompt()` که `SOLO` را با بخش «قواعد اسلاید» کامل می‌کند (لینک هر دو CSS به همان ترتیب، فقط متغیرهای قرارداد طراحی، کلاس layout برگشتی `set_plan`، لوگوها با کلاس `logo`، `lang="fa" dir="rtl"`، خط شبکه، و عکس فقط از `../../assets/` موجود با استفاده از `aspect`/`luminance`/`lum_top`/`lum_bottom`).

---

## بخش ۴ — فایل تازه: `apps/workflows/solo.py`

ماژول تک‌نفره: یک ایجنت «Chat» کل کار را می‌کند و تنها مخاطب کاربر است؛ همان `Workspace`، lint، رندرر، `image_finder` و روتر تیم، بدون ساب‌ایجنت، بدون interrupt تایید و بدون QA کور. ثابت‌ها: `SOLO_PROFILE="chat_agent"`، `SOLO_AGENT="chat"`، `MAX_STEPS=60`، `MAX_TOKENS=16000`، `MAX_WEB_CALLS=8`، مجموعه‌ی `FROM_CHAT` (ابزارهای چت که تک‌نفره هم می‌گیرد) و متن `NO_REPLY`؛ کلاس `RunCancelled`. توابع: `_plan` (طرح ذخیره‌شده)؛ `set_plan(ctx, pkg)` که بوم را از `canvas_fixed` یا طرح قبلی یا `snap_canvas` تعیین می‌کند، طرح و DesignSpec قبلی را وقتی فیلدشان فرستاده نشده نگه می‌دارد، `asset_ids` و `logo_asset_ids` را به assetهای موجود فیلتر می‌کند، `canvas.json` و `slide-kit/design.*` را می‌نویسد، `Run.output["scenario"]` را به‌روز می‌کند و خط‌های راهنما (تعداد صحنه، بوم، کلاس layout هر صحنه، و «طرح/بوم عوض شد: همه را دوباره رندر کن») برمی‌گرداند؛ `_plan_first` (نوشتن زیر `slides/` قبل از `set_plan` را رد می‌کند)؛ `_capped` (سقف `MAX_WEB_CALLS` روی ابزارهای وب)؛ `solo_tools()` (ابزار `set_plan`، `SLIDE_TOOLS` با `_plan_first` روی `fs_write`، ابزارهای وب سقف‌دار، ابزارهای ورودی چت، ابزارهای `FROM_CHAT`، و `LOOK_TOOL`/`VIEW_TOOL`)؛ `_guarded` (لغو و `max_tokens`)؛ `_run` (Ctx با renderer/generate/skills/inputs/canvas_fixed و `run_agent` با `finalize=oc.FINALIZE_CHAT`)؛ `_snapshot` (وضعیت زنده‌ی اسلایدها در شکل `Run.output`)؛ `sync_output`؛ `build(run_id, *, task, inputs, canvas_fixed, renderer)` (نود گراف: `step`، پیام «RESUMED» بعد از ری‌استارت، تبدیل `RunCancelled` به `{"result": {}}`، ذخیره‌ی یک‌باره‌ی پاسخ)؛ و `chat_turn(run, task, history, *, renderer, generate=None)` (نوبت‌های بعدی با تاریخچه و `CURRENT PLAN` و در `finally` `sync_output`).

---

## بخش ۵ — گراف: `apps/workflows/graphs/slides.py`

۱) در خط import ماژول‌ها `solo` را اضافه کن (کنار `documents`, `image_finder`, `prompts`, `qa`, `render`, `runner`, `skill_runtime`).

۲) در `State` کلید `agent_mode: str` اضافه شود («solo» یا نبودن = team).

۳) بعد از تابع `plan_task` اضافه کن: `route_agents(state)` که `"solo"` یا `"plan"` برمی‌گرداند، و نود `solo_build(state, config)` که `solo.build` را با `plan_task(state)`، `inputs` به شکل `{id: kind}`، `canvas_fixed` (فقط در حالت `fixed`) و `RENDERER` صدا می‌زند.

۴) در `build()`:

- خط `g.add_edge("init", "plan")` را **حذف** کن و جایش بگذار: نود `solo` اضافه شود، `add_conditional_edges("init", route_agents, ["plan", "solo"])` و یال `solo → END`.

بقیه‌ی یال‌ها دست‌نخورده می‌مانند.

---

## بخش ۶ — چت پروژه: `apps/workflows/orchestrator_chat.py`

فقط تابع `run_turn` را با این جایگزین کن: import لازی `solo`؛ renderer پیش‌فرض از گراف؛ خواندن `Run` و پیام‌های قبلی (با `user_message_id` فقط `id__lt` آن، وگرنه ساخت پیام کاربر)؛ ساخت تاریخچه‌ی متنی با `_format_user_message` برای پیام‌های کاربر؛ `task_text` از همان تابع؛ `busy=True`؛ `step` با برچسب «گفتگو با ایجنت Chat» یا «گفتگو با Orchestrator»؛ اگر `run.is_solo` بود `solo.chat_turn` وگرنه همان مسیر Orchestrator (باندل اسکیل، Ctx، `run_agent` با `ORCHESTRATOR_CHAT`، `max_steps=16` و `finalize=FINALIZE_CHAT`)؛ پاسخ `res.text` یا «(stopped: …)»؛ هر استثنا به «خطا در این نوبت: …» پاک‌شده با `scrub` و کلیدهای ذخیره‌شده تبدیل شود؛ `finally` همیشه `busy=False`؛ و در پایان یک `RunMessage` با نقش `assistant`.

---

## بخش ۷ — پنل

### `apps/panel/flow.py` (فقط `composer_state`)

شاخه‌ی `DONE` را عوض کن. پروژه‌ی تک‌نفره حتی وقتی هنوز سناریو ندارد (فقط پرسیده) باید کادر پیام داشته باشد: در `DONE` اگر `run.workflow == "slides"` بود و («scenario» در `Run.output` بود یا `run.is_solo`) `"idle"` وگرنه `"closed"`.

### `apps/panel/views.py`

۱) در بلوک `from apps.workflows import (...)` مقدار `solo` را اضافه کن.

۲) بالای `run_new` تابع `_solo_ready()` اضافه شود: پروفایل `solo.SOLO_PROFILE` را می‌گیرد و `bool(profile) and setup.profile_ready(profile)[0]` برمی‌گرداند.

۳) در `run_new` بلوک اعتبارسنجی `err` را به این شکل کن: `solo_mode = p.get("agent_mode") == "solo"`؛ خطای «موضوع را بنویس یا فایلی پیوست کن» وقتی نه موضوع هست نه پیوست؛ خطای طول متن بیش از ۲۰۰ کیلوبایت؛ و در حالت `solo_mode` اگر `_solo_ready()` نبود خطای «پروفایل «ایجنت Chat» آماده نیست: seed_models را اجرا کن و برای مدلش کلید بگذار».

۴) در `run_new` بلافاصله بعد از خط `data: dict = {"topic": topic, "files": [], "refs": []}`: اگر `solo_mode` بود `data["agent_mode"] = "solo"`.

۵) در `run_chat` خط `st = chat.cache_state(run.pk, agent="orchestrator")` را این‌طور کن: `st = chat.cache_state(run.pk, agent=solo.SOLO_AGENT if run.is_solo else "orchestrator")`.

### `apps/panel/templates/panel/_composer.html`

۱) داخل بلوک `{% if mode == "new" %}`، **قبل از** label انتخاب بوم (همان که آیکون `ratio` دارد) یک label با آیکون `users` و `<select name="agent_mode">` اضافه شود که دو گزینه دارد: `team` («چند نفره (تیم ایجنت‌ها)»، انتخاب‌شده) و `solo` («تک‌نفره (ایجنت Chat)»).

۲) ویژگی `aria-label` تگ `textarea` را عوض کن: در حالت `new` «موضوع یا متن»، برای پروژه‌ی تک‌نفره «پیام به ایجنت Chat» و وگرنه «پیام به Orchestrator».

### `apps/panel/templates/panel/_run_head.html`

بلافاصله بعد از تگ `h1`: اگر `run.is_solo` بود یک نشان `badge badge-sm badge-ghost` با متن «تک‌نفره».

### `apps/panel/templates/panel/runs.html`

بعد از خط `<div class="ltr mono text-xs text-3">{{ it.r.workflow }}</div>`: اگر `it.r.is_solo` بود همان نشان «تک‌نفره».

---

## بخش ۸ — تست: `tests/test_solo_mode.py`

تست‌ها: ساخت یک اسلاید توسط یک ایجنت و باز ماندن چت (وضعیت `DONE`، خروجی `slides`/`failed`/`attention`، طرح ذخیره‌شده، `request`، پیام دستیار، `composer_state == "idle"`، همه‌ی تماس‌ها با agent و پروفایل تک‌نفره، `max_tokens` در `params`، وجود ابزارهای لازم و نبود `delegate_edit`/`web_research`/`ask_user`، رد شدن `fs_write` قبل از `set_plan`، و نبود رویداد `interrupt`)؛ رفتن پیام بعدی به همان ایجنت با تاریخچه و طرح؛ نگه‌داشتن طرح و بوم قبلی در `set_plan` و رعایت بوم ثابت؛ توقف حلقه با لغو قبل از تماس بعدی؛ سقف ابزارهای وب در هر پیام؛ ذخیره‌ی حالت در فرم و نیاز به کلید برای تک‌نفره (و نبود کلید `agent_mode` برای پست بدون فیلد)؛ و پروفایل/نقش/برچسب‌ها و مسیر `route_agents`.

### تست‌های قدیمی که ممکن است تداخل داشته باشند (بازنویسی، نه حذف)

- هر تستی که تعداد نقش‌های اسکیل یا ستون‌های ماتریس را عدد ثابت گرفته (`test_playbook_skills.py`).
- هر تستی که تعداد یا ترتیب کامل پروفایل‌ها را عدد ثابت گرفته (`test_settings_pages.py`).
- تست‌های حالت چند نفره نباید هیچ تغییر منطقی لازم داشته باشند. اگر لازم شد، اشتباه در کد این فاز است.

---

## بخش ۹ — اسناد

### `CLAUDE.md`

بعد از قانون ۲۹:

- **۳۰. حالت پروژه:** `Run.input["agent_mode"]="solo"` یعنی تک‌نفره و نبودنش یعنی چند نفره (`Run.is_solo`). در تک‌نفره فقط ایجنت `chat` (پروفایل `chat_agent`، فایل `apps/workflows/solo.py`) کار می‌کند: نود `solo` بعد از `init` و نوبت‌های بعدی از `orchestrator_chat.run_turn`. ساب‌ایجنت، `interrupt`/`ask_user`، کارت تایید و نود QA در این حالت ممنوع‌اند. هیچ اسلایدی پیش از `set_plan` نوشته نمی‌شود. قانون‌های ۱۱ و ۲۲ فقط برای حالت چند نفره‌اند؛ بقیه‌ی قانون‌ها برای هر دو حالت برقرارند.

در «دام‌های شناخته‌شده»:

- ایجنت `chat` (حالت تک‌نفره، پروفایل `chat_agent`) با پروفایل `chat` آزمایشگاه یکی نیست.

### `STATUS.md`

- ردیف تازه: «۲۷ · حالت تک‌نفره (ایجنت Chat) · ⚠ تمام ولی مورد باز دارد» با یادداشت: `solo.py`، پروفایل `chat_agent`، ابزار `set_plan`، یال شرطی بعد از `init`، هدایت `run_turn`، انتخاب حالت در استودیو، `tests/test_solo_mode.py` و تعداد تست‌های سبز.
- «فاز جاری» و «سشن بعدی از اینجا شروع کند» را به‌روز کن.
- موارد «روی ماشین خودت» (بخش معیار پذیرش) را به فهرست باز اضافه کن.

### `docs/README.md`

ردیف ۲۷ با عنوان «حالت تک‌نفره (ایجنت Chat)» و خروجی «انتخاب چند نفره/تک‌نفره، نود `solo`، ابزار `set_plan`، ویرایش مستقیم در چت» و لینک `phases/phase-27-solo-mode.md`.

### `docs/architecture-agents.md`

بخش «۱۱.۸ حالت تک‌نفره (`solo`)»: با `Run.input["agent_mode"]="solo"` گراف بعد از `init` به نود `solo` می‌رود و ایجنت `chat` (پروفایل `chat_agent`) با ابزارهای فایل، رندر، وب، تصویر و دیدن به‌علاوه‌ی `set_plan` کل دک را می‌سازد؛ تایید انسانی، ساب‌ایجنت و QA کور ندارد؛ نوبت‌های بعدی از همان `run_turn` می‌آیند و ایجنت خودش ویرایش می‌کند.

---

## ترتیب اجرا و دستورها

1. بخش‌های ۱ تا ۳.
2. بخش‌های ۴ تا ۶.
3. بخش‌های ۷ و ۸.
4. بخش ۹.
5. اجرای کامل: `tests/test_solo_mode.py` و بعد تست‌های وابسته (`test_e2e_slides.py`، `test_studio.py`، `test_orchestrator_chat.py`، `test_playbook_skills.py`، `test_settings_pages.py`، `test_workspace_page.py`، `test_panel_shell.py`)، سپس `make lint`، `make test`، `seed_models`، `doctor` و commit با پیام `phase-27: solo mode, one Chat agent builds the whole deck`.

---

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت:** بعد از `seed_models` پروفایل «ایجنت Chat (تک‌نفره)» در `/panel/models/` دیده شود و کلید آماده داشته باشد.
- [ ] **روی ماشین خودت:** یک پروژه‌ی تک‌نفره فقط با موضوع بساز. در روند کار فقط ایجنت Chat (و یابنده‌ی تصویر) دیده شود، کارت تایید نیاید، اول `set_plan` و بعد نوشتن و رندر باشد، اسلایدها در درخت بیایند و در پایان کادر پیام باز شود.
- [ ] **روی ماشین خودت:** بنویس «عنوان اسلاید ۲ را کوتاه‌تر کن». باید `fs_edit` و `render_slide` ببینی و `delegate_edit` نبینی.
- [ ] **روی ماشین خودت:** یک PDF فارسی با بوم خودکار بده و ببین بدون جستجوی وب از متن سند می‌سازد.
- [ ] **روی ماشین خودت:** وسط ساخت «لغو» بزن؛ باید حداکثر بعد از ابزار در حال اجرا متوقف شود.
- [ ] **روی ماشین خودت:** وسط ساخت سرور را ببند و دوباره بالا بیاور؛ «ادامه» باید بقیه‌ی اسلایدها را بسازد.
- [ ] **روی ماشین خودت:** یک پروژه‌ی چند نفره بساز؛ رفتارش باید دقیقاً مثل قبل باشد.
- [ ] **روی ماشین خودت:** یک موضوع یکسان را در هر دو حالت بساز و توکن ورودی، `cached_tokens`، هزینه و زمان را در `STATUS.md` مقایسه کن.

---

## دام‌ها

- تک‌نفره لزوماً ارزان‌تر نیست. HTML اسلایدها در تاریخچه‌ی یک ایجنت جمع می‌شود و در هر قدم دوباره فرستاده می‌شود. برای پروژه‌ی آزمایشی سقف توکن بگذار.
- اسلایدها پشت‌سرهم ساخته می‌شوند، پس از حالت چند نفره کندتر است.
- `bad_request` در روتر یعنی شکست فوری. اگر gateway مقدار `max_tokens=16000` را رد کرد، فقط `MAX_TOKENS` را کم کن.
- بعد از ری‌استارت و «ادامه»، نود `solo` از اول اجرا می‌شود. گفتگوی داخلی از دست می‌رود ولی پلن و فایل‌ها می‌مانند.
- وقتی ایجنت با پرسش نوبت را تمام می‌کند، وضعیت پروژه «تمام شد» است و کادر پیام باز. عمدی است.
- دک بزرگ ممکن است به سقف ۶۰ قدم برسد. ایجنت جمع‌بندی می‌نویسد و با پیام «ادامه بده» ادامه می‌دهد.
- حذف اسلاید در هیچ‌کدام از دو حالت پشتیبانی نمی‌شود و این فاز اضافه‌اش نمی‌کند.
- دکمه‌ی «شروع ساخت» همچنان با موارد مسدودکننده‌ی چک‌لیست حالت چند نفره غیرفعال می‌شود، حتی اگر تک‌نفره انتخاب شده باشد.

---

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا gateway برای مدل Claude مقدار `max_tokens=16000` را می‌پذیرد؟
2. آیا Gemini (گام fallback) schema ابزار `set_plan` را می‌پذیرد (`$defs`، فیلدهای `dict` و `pattern`)؟ پروفایل را موقتاً فقط با Gemini تست کن.
3. آیا مدل واقعاً بدون توقف وسط کار تا ساخت همه‌ی اسلایدها جلو می‌رود؟ اگر زود متوقف شد، فقط متن `SOLO` را دقیق‌تر کن و دروازه یا حلقه‌ی تازه نساز.
4. آیا `cached_tokens` از قدم دوم به بعد غیرصفر است؟
