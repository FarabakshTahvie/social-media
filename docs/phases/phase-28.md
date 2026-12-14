# فاز ۲۸ — زیرساخت: رشته‌ی پایدار، پنجره‌ی تصویر، هزینه‌ی cache‌دار

**هدف:** چهار ابزار پایه برای معماری جدید، بدون عوض‌کردن رفتار هیچ حالتی به‌جز پنجره‌ی تصویر:

- هر ایجنت بتواند گفتگوی پایدار داشته باشد (`AgentThread` و `run_agent(thread=)`).
- تصویرِ دیده‌شده در حافظه‌ی همان اجرا بماند و با پنجره‌ی لغزان دسته‌ای حذف شود.
- هر ابزار تصویرساز یادداشت متنی vision بدهد.
- هزینه‌ی cache جدا حساب شود.

**پیش‌نیاز:** فازهای ۰ تا ۲۷ سبز.
**وضعیت سند:** مرجع، اجرا نشده. اگر کد با کد واقعی نخواند، رفتار توصیف‌شده و تست‌ها معیارند.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/llm/{models,router}.py`
   - `apps/panel/usage.py`، `apps/panel/templates/panel/_usage.html`
   - `apps/workflows/{models,agent_loop,tools_media,orchestrator_chat,prompts,solo}.py`
   - `apps/workflows/graphs/slides.py` (فقط نود `review`)
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - از تست‌ها فقط آن‌هایی که شکست خوردند.
2. **دستورهای مجاز:** `uv run python manage.py makemigrations llm workflows`، `migrate`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`. `uv add` و هر تماس شبکه‌ای ممنوع است. دقیقاً **دو** migration تازه (یکی `llm`، یکی `workflows`).
3. **دست نزن به:** `router.generate` (جز `_cost`)، آداپترها، `contracts.py`، `runner.py`، `render*.py`، `image_finder.py`، `skills*.py`، `flow.py`، `views.py`، قالب‌ها (جز `_usage.html`)، `panel.js`/`panel.css`، نودهای گراف جز `review`، `delegate_edit` و `ask_user`. رفتار فعلی `pauses` و `ASK_USER_TOOL` همین‌طور بماند، چون فاز ۲۹ آن‌ها را برمی‌دارد.
4. **ممنوع:**
   - ذخیره‌ی پیکسل در DB، thread ذخیره‌شده، `RunEvent` یا state گراف.
   - حذف ابزار از لیست `tools` وسط کار (کش را می‌شکند؛ فقط متن rate-limit بده).
   - تغییر وسط‌تاریخچه جز حذف دسته‌ایِ پنجره.
   - `async` و کتابخانه‌ی تازه.
5. **تست:** فقط سه فایل بخش تست‌ها. تست قدیمی که با رفتار تازه‌ی تصویر تداخل دارد **بازنویسی شود، حذف نشود** (فهرست در بخش ۹).
6. **ابهام:** حدس نزن. با تست یا اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۱۰) و commit با پیام `phase-28: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| کش و حذف عکس | حذف عکس وسط تاریخچه کش را **از همان پیام به بعد** می‌شکند. پس حذف دسته‌ای است: وقتی تعداد از پنجره گذشت، قدیمی‌ترها تا نصف پنجره حذف می‌شوند. تصویرهای تازه هرگز حذف نمی‌شوند. |
| پنجره | تعداد تصویرِ هم‌زمان در کانتکست: سازنده ۵، Orchestrator ۱۰، تک‌نفره ۱۰. |
| بودجه‌ی دیدن | سقف کل تصویر در یک فراخوانی `run_agent`: سازنده ۲۰، Orchestrator و تک‌نفره ۴۰. بعد از سقف، ابزار در لیست می‌ماند و فقط متن «IMAGE LIMIT» می‌دهد (ضدحلقه). |
| اندازه | تصویر نگاه مستقیم ۷۶۸ پیکسل. `look` و یادداشت vision روی ۱۲۸۰ می‌مانند. |
| جایگزین | یک متن ثابت. حافظه‌ی ایجنت همان یادداشت متنی است. |
| یادداشت خودکار | هر ابزاری که تصویر بدهد و خودش یادداشت نداده باشد، در `run_agent` یک یادداشت vision می‌گیرد. |
| رشته‌ی پایدار | `AgentThread(run, key)` پیام‌های بعد از system را به‌صورت JSON نگه می‌دارد، **بدون پیکسل**. ذخیره فقط در مرز هر قدم انجام می‌شود، پس `tool_call` بی‌جواب ذخیره نمی‌شود. `repair` فقط محافظ است. |
| هزینه | `LLMModel.price_cached_per_m`؛ خالی یعنی مثل قیمت ورودی (رفتار فعلی). |

## بخش ۱ — هزینه‌ی cache‌دار

### `apps/llm/models.py`

در `LLMModel` بلافاصله بعد از `price_out_per_m` فیلد `price_cached_per_m` اضافه شود: `DecimalField` با `max_digits=10`، `decimal_places=4`، `null=True`، `blank=True` و راهنمای «قیمت یک توکن ورودی که از کش provider سرو می‌شود؛ خالی = مثل `price_in_per_m`».

### `apps/llm/router.py` — تابع `_cost` را کامل با این جایگزین کن

`_cost(model, usage)` بدون قیمت `None` برمی‌گرداند؛ وگرنه `cached = min(usage.cached_tokens, usage.input_tokens)` (چون `input_tokens` بخش کش‌شده را هم شامل است)، قیمت کش از `price_cached_per_m` و در نبودش `price_in_per_m` گرفته می‌شود، و هزینه = `(input - cached) * price_in + cached * price_cached + (output + reasoning) * price_out` تقسیم بر یک میلیون.

### `apps/panel/usage.py`

در دیکشنری برگشتیِ `summarize` یک کلید اضافه کن: `"unpriced": qs.filter(ok=True, cost_usd__isnull=True).count()`.

### `apps/panel/templates/panel/_usage.html`

بلوک چهارم (هزینه‌ی تخمینی) همان عدد `cost_usd` را با `floatformat:4` نشان دهد و اگر `u.unpriced` بود یک خط هشدار کوچک اضافه کند: «<n> تماس بدون قیمت در این جمع نیست».

## بخش ۲ — مدل `AgentThread`

### `apps/workflows/models.py` — انتهای فایل

مدل `AgentThread` با `run` (FK به `Run`، `CASCADE`، `related_name="threads"`)، `key` (۶۰ نویسه؛ `orchestrator | builder:<scene> | image | chat`)، `messages` (`JSONField` با پیش‌فرض لیست خالی) و `updated_at` (`auto_now`)، به‌علاوه‌ی قید یکتایی `uniq_run_thread` روی `(run, key)`. فقط متن (پیام‌های سبک OpenAI با `provider_data`)؛ پیکسل هرگز ذخیره نمی‌شود.

سپس `uv run python manage.py makemigrations llm workflows` و `migrate`.

## بخش ۳ — فایل تازه: `apps/workflows/threads.py`

ماژول گفتگوهای پایدار ایجنت‌ها (فقط متن): `IMAGE_PLACEHOLDER` (متن ثابت جای تصویر) و `INTERRUPTED` (متن خطای `tool_call` بی‌جواب)؛ `strip_images(messages)` که کپی پیام‌ها را با جایگزینی هر `image_url` به همان متن ثابت برمی‌گرداند (همان چیزی که ذخیره می‌شود)؛ `repair(messages)` که برای هر `tool_call` بی‌جواب یک پیام `tool` با متن `INTERRUPTED` می‌سازد تا providerها تاریخچه را رد نکنند؛ `load(run_id, key)` که ردیف را می‌خواند و `repair` می‌زند؛ `save(run_id, key, messages)` که با `update_or_create` و `strip_images` ذخیره می‌کند؛ و `exists(run_id, key)`.

## بخش ۴ — `apps/workflows/agent_loop.py` (جایگزین کامل)

تغییرها نسبت به فاز ۲۶: پارامترهای `thread` و `images`، پنجره‌ی تصویر، بودجه‌ی دیدن، یادداشت خودکار و ذخیره‌ی هر قدم. بقیه عیناً همان است. `ASK_USER_TOOL` و `pauses` هنوز می‌مانند. جزئیات: ثابت `VIEW_SIDE = 768` و سه جفت `IMAGES_ORCHESTRATOR = (10, 40)`، `IMAGES_BUILDER = (5, 20)` و `IMAGES_SOLO = (10, 40)` (پنجره، بودجه)، متن `IMAGE_TURN_RULE` (تصویرها می‌مانند و بعداً حذف می‌شوند، پس قبل از هر ابزار آنچه دیده می‌شود نوشته شود) و `IMAGE_LIMIT_TEXT`؛ `_image_slots` (جای هر تصویر در پیام‌ها) و `evict_images(messages, window, protect=0)` که وقتی تعداد از پنجره گذشت قدیمی‌ترها را تا نصف پنجره با متن ثابت جایگزین می‌کند و `protect` تصویرهای تازه را نگه می‌دارد؛ `_auto_notes` که با `tools_media.describe_images` یادداشت متنی می‌گیرد و هرگز حلقه را نمی‌شکند؛ و `run_agent` با پارامترهای `thread` و `images`: `history` و `thread` با هم ممنوع، بارگذاری تاریخچه از `threads.load`، `save()` اول کار (تسک حتی اگر اولین تماس مدل شکست بخورد می‌ماند) و در مرز هر قدم، شمارش `views` و اعمال بودجه (تصویرهای اضافه بریده می‌شوند و متن `IMAGE LIMIT` به نتیجه اضافه می‌شود، ابزار در لیست می‌ماند)، یادداشت خودکار وقتی نتیجه `VISION NOTES` ندارد، و افزودن تصویرهای معلق به‌صورت یک پیام `user` با قاعده و برچسب `image: <نام>` و بعد `evict_images`.

## بخش ۵ — `apps/workflows/tools_media.py` (اضافه‌ها)

بعد از تابع `ask_vision` و قبل از `look` اضافه کن: متن‌های `IMAGES_SYSTEM` و `DESCRIBE_IMAGES`؛ تابع `describe_images(ctx, paths, hint="")` که برای هر تصویر یک برچسب `image: <نام>` می‌گذارد و با `ask_vision` (suffix `notes`) یادداشت متنی می‌گیرد؛ `asset_line(a)` که یک خط از asset می‌سازد (`asset_id`، منبع، ابعاد، `aspect`، `luminance`، `lum_top`/`lum_bottom`، `caption` و در صورت وجود `note` از `alt`)؛ `NoArgs`؛ `list_assets` که همه‌ی assetهای اجرا را خط‌به‌خط می‌دهد (یا «no images yet»)؛ و `LIST_ASSETS_TOOL` با توضیح «همه‌ی تصویرهای این پروژه با اندازه، روشنایی و یادداشت‌ها».

و در همین فایل توضیح `VIEW_TOOL` را عوض کن: «See an image yourself (only if your model has vision). It stays visible for a while, then is removed from memory.»

## بخش ۶ — متن‌هایی که دیگر درست نیستند

۱) `orchestrator_chat.view_slide`: فهرست `lines` اول تابع این‌طور شود: خط «picture of … (attached to your next message)» و خط «تصویرها مدتی دیده می‌شوند و بعد از حافظه حذف می‌شوند؛ در پیام بعدی قبل از هر ابزار بنویس چه می‌بینی، یک خط برای هر اسلاید».

۲) `orchestrator_chat.CHAT_TOOLS`: توضیح `view_slide` را به این تغییر بده:
`"SEE the renders of up to 4 slides together (pictures stay visible for a while; a saved text description of each is returned too)."`

۳) `prompts.ORCHESTRATOR_CHAT`: جمله‌ی «Pictures are NOT memory. A picture from view_slide or view_image is attached to your NEXT message only and is gone after it.» را با این عوض کن (عبارت «NOT memory» باید بماند):
`Pictures are NOT memory: a picture from view_slide or view_image stays visible for a while and is then removed.`

۴) `prompts.SOLO`: «Pictures are attached for ONE turn only: write what you see before any tool call.» ← `Pictures stay visible only for a while: write what you see before any tool call.`

## بخش ۷ — سیم‌کشی پنجره‌ها

- `solo._run`: به `run_agent(...)` اضافه کن `images=IMAGES_SOLO`، و `IMAGES_SOLO` را از `agent_loop` import کن.
- `orchestrator_chat.run_turn` (شاخه‌ی team) و نود `review` در `graphs/slides.py`: `images=IMAGES_ORCHESTRATOR`.
- سازنده‌ها و ویرایشگر مقدار پیش‌فرض `IMAGES_BUILDER` را می‌گیرند و تغییری نمی‌خواهند.

## بخش ۸ — تست‌ها (فقط این سه فایل + یک کمکی)

### `tests/agent_fakes.py` (کمکی؛ فاز ۲۹ هم از آن استفاده می‌کند)

`tool(name, **args)` که یک `ChatResult` با `tool_calls` و `assistant_message` درست می‌سازد (شناسه‌ها از یک شمارنده‌ی `itertools.count`)، `say(text)` برای پاسخ متنی، و کلاس `Script` که از یک فهرست ثابت پاسخ می‌دهد (آیتم `Exception` را raise می‌کند) و پیام‌ها و فهرست ابزارهای هر تماس را در `seen`/`tools` نگه می‌دارد.

### `tests/test_cost_cached.py`

توکن‌های کش‌شده با قیمت کش حساب می‌شوند (یک میلیون ورودی با ۹۰۰ هزار کش و قیمت کش ۰٫۱ و خروجی ۵۰۰ هزار ← `1.19`)؛ بدون `price_cached_per_m` همه با قیمت ورودی حساب می‌شود؛ `cached` هرگز از `input` بیشتر نمی‌شود؛ مدل بی‌قیمت هزینه ندارد؛ و `summarize` تعداد تماس‌های بدون قیمت را در `unpriced` می‌شمارد.

### `tests/test_agent_threads.py`

رشته ذخیره و در تماس بعدی ادامه داده می‌شود (پیام‌های تماس دوم = `system`، تسک اول، پاسخ، تسک دوم)؛ `tool_call` بی‌جواب در `load` با پیام `ERROR: interrupted` ترمیم می‌شود؛ هر قدم ذخیره می‌شود پس خطای provider چیزی را از دست نمی‌دهد (`user`، `assistant`، `tool` می‌مانند)؛ پیکسل هرگز در `AgentThread.messages` نیست (`data:image` وجود ندارد و متن «[picture removed» هست)؛ و `history` و `thread` با هم `ValueError` می‌دهند.

### `tests/test_image_window.py`

تصویرهای قدیمی یک‌جا (دسته‌ای) حذف می‌شوند و پیشوند قبل از آن‌ها هرگز عوض نمی‌شود (تعداد تصویر در هر تماس `0,1,2,3,4,2` و سه تصویر جایگزین‌شده)؛ نمای بزرگ (سه تصویر در یک تماس) با پنجره‌ی ۲ حذف نمی‌شود؛ بودجه‌ی دیدن تصویر اضافه را می‌بندد ولی ابزار در لیست می‌ماند (متن `IMAGE LIMIT` فقط از تصویر سوم)؛ تصویر نگاه مستقیم با `max_side=768` فرستاده می‌شود؛ و هر ابزار تصویرساز یادداشت vision خودکار می‌گیرد (`VISION NOTES` در نتیجه‌ی ابزار و agent به شکل `<agent>:notes`).

## بخش ۹ — تست‌های قدیمی که باید بازنویسی شوند (نه حذف)

- `test_agent_loop_guards.py::test_image_turn_demands_notes_and_the_picture_is_gone_next_turn`: حالا تصویر در تماس بعدی هم هست؛ فقط قاعده با `startswith("Attached images")` و برچسب `image: <نام>` سنجیده شود.
- `test_vision_tools.py::test_view_slide_attaches_pictures_and_also_saves_a_text_description`: عبارت «attached to your next message».
- هر تستی که عبارت «shown for this turn only» یا `"[تصویر حذف شد]"` را می‌سنجد.
- FakeLLMهایی که تعداد تماس `vision` را می‌شمارند: یادداشت خودکار agent `<agent>:notes` تماس اضافه می‌زند. نتیجه‌اش با فیلتر `agent` بسنجید.

## بخش ۱۰ — اسناد

**`CLAUDE.md`:**
- قاعده‌ی ۴ را این کن: «**تصویر فقط با `asset_id` جابه‌جا می‌شود.** پیکسل فقط در حافظه‌ی یک `run_agent` زنده است (پنجره‌ی لغزان `IMAGES_*`، حذف دسته‌ای) و هرگز در DB، `AgentThread`، state گراف، `RunEvent` یا `RunMessage` نمی‌ماند.»
- قاعده‌ی ۲۸ را این کن: «حافظه‌ی دیدن متن است: هر ابزار تصویرساز یادداشت vision می‌گیرد (`agent_loop._auto_notes`)؛ تصویر در پنجره می‌ماند و دسته‌ای حذف می‌شود؛ بعد از بودجه‌ی دیدن ابزار در لیست می‌ماند و فقط متن محدودیت می‌دهد.»
- دام «`view_image` پیکسل را فقط برای یک نوبت می‌دهد (`strip_old_images`)» را با این جایگزین کن: «حذف تصویر وسط تاریخچه کش را از همان پیام به بعد می‌شکند؛ پس فقط دسته‌ای و تا نصف پنجره حذف می‌شود.»

**`STATUS.md`:** ردیف فاز ۲۸ با وضعیت ⚠ بیفزا. «روی ماشین خودت»: (۱) `price_cached_per_m` مدل‌ها را از قیمت gateway خودت در ادمین بگذار و هزینه‌ی یک اجرا را با قبل مقایسه کن؛ (۲) در یک اجرای تک‌نفره ستون `cached_tokens` را ببین: بعد از هر حذف دسته‌ای باید یک افت و بعد برگشت باشد؛ (۳) در آزمایشگاه یک عکس به پروفایل DeepSeek بده و ببین واقعاً می‌بیند.

**`docs/README.md`:** ردیف ۲۸ «زیرساخت: `AgentThread`، پنجره‌ی تصویر، هزینه‌ی cache‌دار».

## معیار پذیرش فاز ۲۸

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و دقیقاً دو migration ساخته شده.
- [ ] تست‌های بخش ۸ سبز.
- [ ] رفتار حالت‌های فعلی عوض نشده، جز پنجره‌ی تصویر و یادداشت خودکار.
- [ ] **روی ماشین خودت:** `price_cached_per_m` را بگذار و هزینه‌ی صفحه‌ی مصرف کمتر از قبل شود. تماس‌های بی‌قیمت در یادداشت «بدون قیمت» دیده شوند.

## دام‌ها

- یادداشت خودکار یک تماس vision اضافه است (ارزان). اگر پروفایل `vision` کلید نداشته باشد بی‌صدا حذف می‌شود و دیدن نمی‌شکند.
- `AgentThread` تا فاز ۲۹ فقط در تست استفاده می‌شود.
- بودجه‌ی دیدن برای هر فراخوانی `run_agent` از صفر شروع می‌شود، نه برای کل عمر پروژه.
