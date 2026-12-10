# فاز ۱۵ — آزمایشگاه مدل‌ها: تاریخچه، پیوست و هشدار انقضای کش

**هدف:** صفحه‌ی «چت» که به همه‌ی ایجنت‌ها وصل بود و کاربر را گیج می‌کرد، به **آزمایشگاه مدل‌ها** تبدیل شود: ابزار تست پروفایل و کلید، با تاریخچه‌ی ذخیره‌شده، پیوست تصویر و صوت، و **مودال هشدار هزینه** وقتی گفتگوی قدیمی ادامه پیدا می‌کند. همان مودال و پیوست در چت Orchestrator هر پروژه هم کار کند.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۴ (مدل `Upload`، آپلود و toast).
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- `/panel/playground/` هر بار تاریخچه را پاک می‌کند (`request.session["pg"] = []`) و هیچ مدلی برای گفتگو نیست؛ رفرش یعنی از دست رفتن همه‌چیز.
- منوی پروفایل ۹ پروفایل داخلی را نشان می‌دهد (`web_cleaner`, `builder`, `skill_author` ...) و کاربر فکر می‌کند اینجا جای ساخت اسلاید است؛ در حالی که فقط یک `router.generate` ساده بدون ابزار و گراف است.
- گفتگو `run_id` ندارد، پس کلید چسبنده کار نمی‌کند: با استراتژی `smart` هر نوبت روی کلید دیگری می‌رود و کش هر بار می‌پرد.
- هیچ هشداری نیست که کش پیشوندی ارائه‌دهنده منقضی می‌شود و ادامه‌ی گفتگوی قدیمی کل کانتکست را دوباره با قیمت کامل حساب می‌کند.
- نه چت آزمایشگاه و نه چت پروژه پیوست ندارند، با آنکه آداپتر Gemini از `image_url` و `input_audio` پشتیبانی می‌کند.

## تصمیم‌ها

1. **نام و نقش:** «آزمایشگاه مدل‌ها»؛ پیش‌فرض فقط پروفایل‌های `chat`، `vision`، `transcript` را نشان می‌دهد و یک گزینه‌ی «نمایش همه‌ی پروفایل‌ها» دارد. بالای صفحه یک خط توضیح: «اینجا برای آزمودن مدل و کلید است؛ برای ساخت اسلاید از "پروژه‌ی جدید" شروع کن.»
2. **دامنه‌ی چسبندگی کلید:** `ChatThread.id` به‌عنوان `run_id` و `agent="lab"` به `router.generate` می‌رود (فاز ۱۲)، پس کلید گفتگو ثابت می‌ماند و کش هم می‌ماند.
3. **تاریخچه append-only:** پیام‌ها و پیوست‌ها هرگز وسط تاریخچه عوض نمی‌شوند (قاعده‌ی کش پیشوندی). تصویر پیوست‌شده در همه‌ی نوبت‌های بعد با **همان بایت‌ها** فرستاده می‌شود؛ بنابراین نسخه‌ی کوچک‌شده‌ی ثابت (`image_data_url`) از روی فایل ذخیره‌شده ساخته می‌شود. سقف: ۶ پیوست در هر گفتگو و یک نشانگر «حجم کانتکست».
4. **TTL کش داده است:** فیلد `Provider.cache_ttl_seconds` (پیش‌فرض ۳۰۰ ثانیه، در ادمین ویرایش‌پذیر). مقدار واقعی هر provider را با نگاه به ستون `cached_tokens` تنظیم کن؛ من اعداد رسمی را نمی‌دانم و پیش‌فرض عمداً محافظه‌کارانه است.
5. **مودال فقط وقتی می‌آید که ارزشش را داشته باشد:** گفتگو آخرین تماس موفق قدیمی‌تر از TTL و حجم کانتکست ≥ `CACHE_WARN_MIN_TOKENS` (پیش‌فرض ۳۰۰۰).
6. ضبط صدا از میکروفون در این فاز نیست: مرورگر `webm` تولید می‌کند و `FORMATS` آن را ندارد. فقط آپلود فایل.

## مدل‌ها

`apps/panel/models.py` (`makemigrations panel`): `ChatThread` با `id` UUID، `title` ۲۰۰، `profile` ۶۰ (پیش‌فرض `chat`)، `created_at`، `updated_at` (`auto_now`، `db_index`) و `ordering = ["-updated_at"]`؛ `ChatMessage` با `thread` (CASCADE، `related_name="messages"`)، `role` ۱۰ (`user`/`assistant`)، `content`، `attachments` JSON (uuid آپلودها **به ترتیب**)، `llm_call_id` تهی‌پذیر، `error`، `created_at` و `ordering = ["id"]`.

`apps/llm/models.py` (+ migration): `Provider.cache_ttl_seconds` (`PositiveIntegerField`، پیش‌فرض ۳۰۰، help_text «After this idle time the provider-side prompt cache may be gone.») و افزودنش به `ProviderAdmin.list_display`. در `settings.py`: `CACHE_WARN_MIN_TOKENS = env.int("CACHE_WARN_MIN_TOKENS", default=3000)` و `LAB_PROFILES = ("chat", "vision", "transcript")`.

## منطق مشترک

`apps/panel/chat.py` با `MAX_ATTACHMENTS = 6`:

- `upload_part(u)`: صدا ← `input_audio` با `data` (base64) و `format` از `FORMATS[ext]`؛ بقیه ← `image_url` با `image_data_url(path)` (نسخه‌ی ثابت هر نوبت).
- `build_messages(thread)`: پیام `assistant` بدون `content` (خطا) فرستاده نمی‌شود؛ پیام `user` با پیوست ← parts: متن (`content` یا «(بدون متن)») + پیوست‌ها به ترتیب `attachments`؛ آپلود گمشده رد می‌شود.
- `cache_state(scope_id, agent=None)`: آخرین `LLMCall` با `ok=True` (و `agent`)؛ نبودش `None`؛ خروجی `age`، `ttl`، `tokens = input+output`، `model`، `last_at`، `max_usd = input_tokens * price_in_per_m / 1_000_000` (یا `None`) و `stale = age > ttl and tokens >= CACHE_WARN_MIN_TOKENS`.
- `capability_problem(profile_slug, uploads)`: بی‌پیوست `None`؛ اولین گام فعال پروفایل؛ نبودش «این پروفایل هیچ مدل فعالی ندارد»؛ تصویر/لوگو با مدل بی‌`supports_vision` ← پیام با `display_name` و پیشنهاد `vision`/`chat`؛ صدا با provider غیر `gemini` ← «فقط Gemini (پروفایل transcript)». لازم است چون `bad_request` در router یعنی «fail» و fallback خطا را پنهان نمی‌کند.

## نمایش‌ها (`views.py`) و مسیرها

| مسیر | کار |
| --- | --- |
| `GET /panel/lab/` | فهرست گفتگوها و حالت خالی |
| `POST /panel/lab/new/` | ساخت گفتگو (`profile`) و `HX-Redirect` |
| `GET /panel/lab/<uuid>/` | گفتگو (سایدبار تاریخچه + پیام‌ها + نوشتن) |
| `POST /panel/lab/<uuid>/send/` | ارسال پیام |
| `POST /panel/lab/<uuid>/rename/`، `/delete/` | تغییر نام و حذف |
| `GET /panel/playground/` | ریدایرکت 302 به `/panel/lab/` |

`lab_send` (`@staff`، `@require_POST`): متن خالی و بی‌پیوست ← ۲۰۴؛ ترتیب پیوست‌ها با نگاشت `order` از `getlist("upload")`؛ مجموع پیوست‌های پیام‌ها + تازه‌ها > ۶ ← ۴۲۲ با toast «هر گفتگو حداکثر ۶ پیوست دارد؛ گفتگوی تازه شروع کن»؛ سپس `capability_problem` ← ۴۲۲ با toast.

- بدون `confirm_stale`: `cache_state(thread.pk, agent="lab")`؛ اگر `stale` بود `panel/_stale_modal.html` با `post_url`، `target="#log"`، `swap="beforeend scroll:bottom"`، `new_url=panel-lab-new` و `fields={message, upload, confirm_stale}` رندر و با `HX-Retarget: #modal-slot`/`HX-Reswap: innerHTML` برمی‌گردد؛ مدل صدا نمی‌خورد.
- سپس پیام کاربر (`attachments` = uuidهای رشته‌ای)؛ `title` خالی از متن یا نام اولین آپلود، بریده به ۵۰.
- `router.generate(thread.profile, build_messages(thread), run_id=thread.pk, agent="lab")`؛ `AllAttemptsFailed` ← `json.dumps(exc.attempts)` در `error`، `LLMError` ← `"{kind}: {message[:300]}"`؛ در هر دو پیام assistant بدون `content` ذخیره می‌شود و پیام کاربر می‌ماند؛ موفق ← `content` + `llm_call_id=res.call_id`. خروجی `_lab_turn.html` با `user`/`bot`/`call`.
- `BudgetExceeded` در آزمایشگاه رخ نمی‌دهد (شناسه‌ی گفتگو `Run` نیست)؛ هزینه را همان نشانگر نشان می‌دهد.

`_stale_modal.html` (مشترک): `<dialog class="modal modal-open" id="stale-modal">` با «آخرین پاسخ … پیش بوده»، `ttl`، `tokens` و در صورت وجود `max_usd` با `floatformat:4`؛ فرم با `hx-post` روی `post_url`/`target`/`swap` و `hx-on::after-request` برای حذف مودال؛ `fields` فیلدهای مخفی‌اند (برای `upload` یک `<input name="upload">` به ازای هر uuid)؛ «انصراف» مودال را حذف می‌کند و «گفتگوی تازه» به `new_url` با `profile` می‌رود و پیام را در `session["draft"]` می‌گذارد تا در جعبه‌ی نوشتن گفتگوی جدید پر شود.

**چت پروژه** (`run_chat`): پیش از ساخت `RunMessage` همان `cache_state(run.pk, agent="orchestrator")` و همان مودال، با `target="#chat-slot"`، `swap="outerHTML"` و بدون «گفتگوی تازه».

## پیوست در چت پروژه

- `RunMessage.attachments = JSONField(default=list)` (migrate `workflows`).
- هر `Upload` با `register_upload` به `Asset` تبدیل می‌شود و متن پیام یک خط می‌گیرد: `ATTACHED: img_ab12cd34 (logo, "acme.svg", 512x256)`؛ این خط از `attachments` بازسازی می‌شود تا بایت‌به‌بایت ثابت بماند و **هیچ بایت تصویر در تاریخچه نیست** (قاعده‌ی ۴).
- `LOOK_TOOL` و `VIEW_TOOL` (از `tools_media`) به `CHAT_TOOLS` تا Orchestrator با `asset_id` تصویر را ببیند و به `delegate_edit` بگوید «`img_ab12cd34` را در اسلاید ۲ بگذار».
- در `prompts.ORCHESTRATOR_CHAT`: پیوست‌ها با `ATTACHED:` می‌آیند؛ قبل از استفاده با look یا view_image نگاهشان کن.

## رابط

- **سایدبار تاریخچه** (۲۶۰px): «گفتگوی تازه»، فهرست با عنوان، پروفایل (چیپ) و زمان نسبی؛ ردیف فعال با پله‌ی سطح؛ هاور: تغییر نام و حذف (`hx-confirm`).
- **هدر گفتگو:** انتخاب پروفایل (فقط گفتگوی خالی؛ بعد قفل)، «نمایش همه‌ی پروفایل‌ها»، نشانگر حجم کانتکست (`~N توکن`، نوار نسبت به `context_window` مدل آخر).
- **جعبه‌ی نوشتن:** textarea (Enter ارسال، Shift+Enter خط تازه)، گیره‌ی کاغذ (`paperclip`) که `POST /panel/uploads/` می‌زند و چیپ‌ها را بالای جعبه می‌گذارد، دکمه‌ی ارسال.
- **هر پاسخ:** متن + نوار ریز مدل، کلید، تلاش، توکن (`num mono`)، تاخیر، «جزئیات».
- **پیام خطا** با پس‌زمینه‌ی ملایم و «جزئیات تلاش‌ها»؛ پیام کاربر می‌ماند.
- حالت خالی: سه مثال («سلام»، «این تصویر را توصیف کن»، «این صوت را پیاده کن») با توضیح کوتاه کارکرد پروفایل.

## تست‌ها

**`tests/test_lab.py`** — تست‌ها:

- `test_thread_history_survives_reload_and_orders_messages` — تاریخچه بعد از رفرش، ترتیب `id`.
- `test_lab_uses_one_key_per_thread_across_turns` (`two_keys`) — چسبندگی با `run_id=thread.id`.
- `test_attachment_goes_as_image_part_every_turn_with_identical_bytes` — نوبت دوم همان data URL (`==`).
- `test_image_to_non_vision_first_step_is_blocked_before_calling` — ۴۲۲ پیش از تماس.
- `test_audio_needs_gemini_first_step` — صدا فقط با گام Gemini.
- `test_attachment_cap_is_six_per_thread` — سقف ۶.
- `test_stale_thread_shows_modal_and_does_not_call_the_model` (`age=1000`) — `created_at` قدیمی؛ مودال و بدون تماس آداپتر.
- `test_confirm_stale_proceeds` — با `confirm_stale` ادامه می‌یابد.
- `test_small_context_never_warns` — `tokens < CACHE_WARN_MIN_TOKENS`.
- `test_error_turn_is_saved_and_not_sent_to_the_model_next_time` — خطا ذخیره، به مدل نمی‌رود.
- `test_project_chat_has_the_same_modal` — همان مودال در چت پروژه.
- `test_project_chat_attachment_becomes_asset_and_history_stays_text` — `Asset` ساخته می‌شود، تاریخچه متنی می‌ماند.
- `test_playground_redirects_to_lab` — ۳۰۲ به `/panel/lab/`.

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** گفتگو را رفرش می‌کنی و همه‌چیز می‌ماند؛ فهرست تاریخچه کار می‌کند.
- [ ] **روی ماشین خودت:** دو نوبت پشت‌هم با Gemini؛ در نوبت دوم `cached_tokens` غیرصفر است (کلید چسبنده + تاریخچه‌ی ثابت).
- [ ] **روی ماشین خودت:** `cache_ttl_seconds` را موقتاً ۱۰ بگذار، ده ثانیه صبر کن و ارسال کن؛ مودال می‌آید و «ادامه» کار می‌کند. همین در چت یک پروژه‌ی تمام‌شده.
- [ ] **روی ماشین خودت:** عکس و بعد mp3 را به مدل مناسب می‌دهی و درست توصیف می‌کند؛ در چت پروژه لوگو می‌فرستی و Orchestrator آن را در یک اسلاید می‌گذارد.

## دام‌ها
- دو لحظه‌ی کلید: اگر کلید چسبنده cooldown شود، کلید بعدی کش را از صفر شروع می‌کند؛ مودال این را نمی‌داند، فقط TTL و حجم را می‌سنجد.
- `cache_state` مدل آخرین تماس را می‌بیند؛ اگر تماس بعدی به‌خاطر fallback روی مدل دیگری برود، کش ناگزیر پریده است.
- تصویر پیوست‌شده در هر نوبت دوباره base64 می‌شود؛ هزینه‌ی ورودی (کش‌شده) دارد. نشانگر حجم همین را نشان می‌دهد.
- حذف گفتگو `Upload` را پاک نمی‌کند (ممکن است جای دیگر ارجاع باشد)؛ پاک‌سازی در فاز ۱۸.
- `HX-Retarget` برای مودال فقط وقتی کار می‌کند که `#modal-slot` در `base.html` باشد (هست).
