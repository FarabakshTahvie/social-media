# فاز ۳ — API و پنل شخصی (htmx)

**هدف:** پنل فارسی راست‌چین برای: ثبت کلید، ساخت پروفایل و ترتیب fallback، چت آزمایشی، و دیدن مصرف توکن. HTML از سرور می‌آید (تکه‌تکه با htmx)؛ DRF برای API جیسون.
**پیش‌نیاز:** فاز ۲.

## اصول (الگوی htmx برای Django)
- صفحه‌ی کامل = `page.html` که `base.html` را extend می‌کند؛ تکه‌ها = `_partial.html` (پیشوند `_`).
- `django-htmx` فعال است؛ در view می‌شود `request.htmx` را چک کرد.
- CSRF: روی `<body>` یک بار `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'`.
- هر دکمه‌ی اقدام: `hx-disabled-elt` (جلوگیری از دوبار کلیک) و برای کارهای کند `hx-indicator`.
- خطای فرم را **همان تکه** برگردان: `HX-Retarget` + `HX-Reswap` روی خطا، `HX-Trigger` روی موفقیت.
- کوئری‌ها `select_related/prefetch_related` داشته باشند.
- متن مدل فقط با auto-escape در `<div data-md>` می‌رود و مرورگر آن را با marked + DOMPurify + highlight.js رندر می‌کند. `|safe` روی داده‌ی مدل ممنوع.

## کتابخانه‌های CDN (pin‌شده)
مسیر فایل‌ها داخل بسته‌های npm بررسی شده‌اند و همه‌ی نسخه‌ها قدیمی‌تر از ۱۴ روز هستند.

| کتابخانه | نسخه | فایل |
| --- | --- | --- |
| وزیرمتن | v33.003 | `gh/rastikerdar/vazirmatn@v33.003/Vazirmatn-font-face.css` |
| Tailwind (مرورگری) | 4.3.5 | `npm/@tailwindcss/browser@4.3.5` (برای محصول نهایی با CLI کامپایل کن) |
| daisyUI | 5.8.0 | `daisyui.css` و `themes.css` |
| htmx | 2.0.11 | `htmx.org@2.0.11/dist/htmx.min.js` |
| marked | 18.2.0 | `lib/marked.umd.js` |
| DOMPurify | 3.4.18 | `dist/purify.min.js` |
| highlight.js | 11.12.0 | `@highlightjs/cdn-assets` → `highlight.min.js`، `styles/github.min.css` |
| github-markdown-css | 5.9.0 | `github-markdown.css` |

دو نکته: کد باید همیشه LTR باشد (`.markdown-body pre, code { direction: ltr }`)، و چون marked خروجی را sanitize نمی‌کند، DOMPurify اجباری است. highlight.js بعد از درج HTML روی `pre code` اجرا می‌شود (marked جدید گزینه‌ی highlight ندارد).

## وظایف
1. `apps/llm/keytest.py` و `apps/panel/usage.py` (منطق مشترک API و صفحه‌ها).
2. DRF (`apps/panel/api.py`): CRUD برای provider/key/model/profile، `PUT profiles/<id>/steps/` (جایگزینی اتمیک فهرست گام‌ها)، `calls` (فهرست سبک و جزئیات کامل)، `usage`، `playground`. `secret` فقط نوشتنی است.
3. فرم‌ها (`forms.py`) و view های htmx (`views.py`)، `urls.py`.
4. قالب‌ها: `base`، چت، کلیدها (LLM و سرویس)، پروفایل‌ها، مصرف، جزئیات یک تماس (modal با JSON هایلایت‌شده).
5. صفحه‌های اجراها در فاز ۴ می‌آیند (لینکشان در منو هست).

## قابلیت‌های پنل که باید ببینی
- **کلیدها:** افزودن (با خطای فرم داخل همان فرم)، تست واقعی کلید، ریست، فعال/غیرفعال، حذف؛ وضعیت با رنگ و زمان پایان cooldown و آخرین خطا.
- **پروفایل‌ها:** هر گام: مدل، **effort (متن آزاد با پیشنهاد datalist و هشدار برای مقدار ناشناخته)**، قانون خطا (JSON با اعتبارسنجی)، تلاش مجدد، timeout، و کلیدهای گام با **شماره‌ی ترتیب**؛ بالا/پایین، افزودن و حذف گام؛ انتخاب `ordered/smart`.
- **چت:** پروفایل را انتخاب می‌کنی؛ زیر هر پاسخ: مدل، کلید، شماره‌ی تلاش، توکن ورودی/خروجی/reasoning/cache، تاخیر و دکمه‌ی «جزئیات» (request و response کامل).
- **مصرف:** جمع و تفکیک بر اساس مدل، کلید و پروفایل؛ هر ۱۰ ثانیه تازه می‌شود.

## فایل‌های پیاده‌سازی
**`apps/llm/keytest.py`** — تابع `test_key(key)`:
- یک تماس واقعی و کوچک با **همین** کلید روی اولین مدل فعال همان provider (`key.provider.models.filter(is_active=True).first()`). پیام ثابت «Reply with the single word OK»، `tools=None`، `params={}` و `timeout=30`.
- اگر provider مدل فعال نداشته باشد، بدون تماس برمی‌گردد: `{"ok": False, "error": "provider has no active model"}`.
- روی `LLMError` خروجی `{"ok": False, "kind", "status", "error"}` است و پیام خطا به ۳۰۰ کاراکتر بریده می‌شود (پیام SDK ممکن است URL یا header داشته باشد).
- روی موفقیت: `ok`، `model` (یعنی `model.model_id`)، `reply` (۵۰ کاراکتر اول) و `tokens` = ورودی + خروجی.
- نکته: این تابع مستقیم `router.ADAPTERS[key.provider.kind].chat` را صدا می‌زند، نه `router.generate`؛ هیچ نوشتنی روی `status`/`fail_count`/`last_error` کلید در آن نیست، پس تست کلید وضعیت کلید را تغییر نمی‌دهد.

**`apps/panel/usage.py`** — تجمیع مصرف:
- دیکشنری `AGG` هفت تجمیع دارد: `calls` (`Count("id")`)، `ok` (`Count` با فیلتر `ok=True`) و `Sum` روی `input_tokens`، `output_tokens`، `reasoning_tokens`، `cached_tokens`، `cost_usd`.
- `_clean` هر ردیف را نرمال می‌کند: `None` → ۰ و `cost_usd` → `float`.
- `summarize(run_id=None, days=7)`: با `run_id` فقط همان اجرا، وگرنه بازه‌ی `created_at >= now - days`.
- خروجی چهار کلید دارد: `total` (aggregate کل) و سه فهرست `by_model` (روی `model__display_name`)، `by_key` (روی `key__label`) و `by_profile` (روی `profile`)؛ همه با `order_by("-calls")`.
- نکته: چون از `values(field)` استفاده می‌شود، نام کلید گروه‌بندی در خود دیکشنری می‌ماند — ردیف‌های `by_key` فیلد `key__label` دارند نه `label`. قالب و تست به همین نام تکیه دارند.

**`apps/panel/api.py`** — لایه‌ی DRF:
- `ApiKeySerializer`: `secret` با `write_only=True` (هیچ‌وقت برنمی‌گردد)، `masked` فقط‌خواندنی، و `status/cooldown_until/fail_count/last_error/last_used_at` در `read_only_fields`. در `validate`، ساخت کلید بدون `secret` خطای ۴۰۰ روی همان فیلد می‌دهد؛ ویرایش (PATCH) نیازی به فرستادن دوباره‌ی secret ندارد. `ServiceKeySerializer` از آن ارث می‌برد و `service` و `calls_total` (فقط‌خواندنی) را اضافه می‌کند.
- `StepSerializer`: `keys` را با `SerializerMethodField` از `stepkey_set.order_by("order")` به فهرست شناسه‌ی کلیدها تبدیل می‌کند و `model_slug` را از `model.slug` می‌آورد. `ProfileSerializer` گام‌ها را تودرتو و فقط‌خواندنی نشان می‌دهد؛ فیلدهای پروفایل: `slug`، `name`، `description`، `key_strategy`، `max_attempts`، `is_active`، `steps`.
- `StepInput` قرارداد نوشتن گام است: `model` (PK)، `keys` (پیش‌فرض `[]`)، `on_error` (پیش‌فرض `{}`)، `effort` (پیش‌فرض خالی، حداکثر ۲۰ کاراکتر)، `params`، `max_retries_same` (پیش‌فرض ۱، کمینه ۰) و `timeout_s` (پیش‌فرض ۱۲۰، کمینه ۵).
- `LLMCallListSerializer` فیلدهای `request`، `response` و `params` را `exclude` می‌کند و `model_name`/`key_label` را اضافه می‌کند؛ `LLMCallDetailSerializer` همان را با `fields = "__all__"` کامل می‌کند.
- `ApiKeyViewSet` دو action دارد: `reset` (وضعیت `ok`، `cooldown_until` تهی، `fail_count` صفر، `last_error` خالی) و `test` (خروجی `test_key`). `ServiceKeyViewSet` از آن ارث می‌برد ولی `test` را با ۵۰۱ و `{"ok": False, "error": "not implemented"}` خنثی می‌کند — پینگ سرویس‌ها per-service است.
- `ProfileViewSet.steps` (فقط `PUT`): `StepInput(data, many=True)` را اعتبارسنجی می‌کند، سپس داخل `transaction.atomic()` **همه‌ی** گام‌های پروفایل را حذف و از نو می‌سازد. `order` گام از ۱ شروع می‌شود، `effort` با `strip().lower()` نرمال می‌شود و `StepKey.order` از ۰ ایندکس می‌گیرد (اختلاف عمدی با `order` گام؛ همین چیزی است که UI کشیدن‌ورهاکردن می‌فرستد).
- `LLMCallViewSet` فقط‌خواندنی است؛ در `retrieve` سریالایزر کامل و در `list` سبک برمی‌گردد. فیلترهای کوئری‌استرینگ: `run_id`، `profile`، `agent` و `ok` (`0`/`1`). `UsageView` پارامترهای `run_id` و `days` (پیش‌فرض ۷) را به `summarize` می‌دهد.
- `PlaygroundView` (فقط POST): پروفایل پیش‌فرض `chat`؛ اگر `messages` خالی باشد ۴۰۰ با `{"error": "messages required"}`. `router.generate` با `agent="playground"` صدا زده می‌شود. `AllAttemptsFailed` → ۵۰۲ با `{"error": "all attempts failed", "attempts": …}` و `LLMError` → ۵۰۲ با `{"error": kind, "detail": message}`. موفقیت: `text`، `call_id`، `model` (نام نمایشی)، `key` (برچسب)، `attempt`، `usage` (چهار شمارنده) و `latency_ms` — همه از ردیف `LLMCall` خوانده می‌شوند، نه از پاسخ آداپتر.

**`apps/panel/forms.py`** — فرم‌های HTML:
- ثابت `INPUT` کلاس مشترک ورودی‌های daisyUI است؛ `_Styled` در `__init__` به هر فیلد کلاس می‌دهد (`select select-bordered w-full` برای `Select`، وگرنه `INPUT`) و روی `secret` و `label` کلاس `ltr` هم می‌گذارد. فیلد `secret` با `PasswordInput(render_value=False, autocomplete="off")` است تا مقدار ذخیره‌شده در فرم ویرایش دوباره نمایش داده نشود.
- `ApiKeyForm` = `provider, label, secret, priority`؛ `ServiceKeyForm` = `service, label, secret, priority`.
- `StepForm`: `on_error` رشته‌ی آزاد، `effort` حداکثر ۲۰، `max_retries_same` بین ۰ و ۵، `timeout_s` بین ۵ و ۶۰۰. `clean_effort` مقدار را `strip().lower()` می‌کند (پس « High » به `high` تبدیل می‌شود).
- `clean_on_error` رشته‌ی خالی را `{}` می‌گیرد، خطای `json.JSONDecodeError` را به «JSON نامعتبر: …» تبدیل می‌کند و مقدارها را در مجموعه‌ی `{retry_same, next_key, next_model, disable_key, fail}` محدود می‌کند؛ هم نوع غیر-dict و هم مقدار ناشناخته با «مقدارها باید یکی از …» رد می‌شوند.
- نکته: سقف‌های فرم (`max_retries_same ≤ 5`، `timeout_s ≤ 600`) در `StepInput` وجود ندارند — API فقط کمینه‌ها را چک می‌کند.

**`apps/panel/views.py`** — view های HTML:
- دکوراتور `staff` روی همه‌ی صفحه‌ها `staff_member_required(login_url="/admin/login/")` می‌گذارد؛ ناشناس یا غیر-staff به لاگین ادمین redirect می‌شود.
- `playground` در هر باز شدن صفحه `request.session["pg"] = []` می‌گذارد (هر ورود، گفتگوی تازه) و فقط پروفایل‌های `is_active` را می‌فرستد.
- `playground_send` (POST): متن خالی → ۲۰۴ بی‌بدنه. پیام کاربر به تاریخچه‌ی session اضافه و **در صورت خطا pop می‌شود** تا تاریخچه‌ی ارسالی به مدل خراب نشود. `AllAttemptsFailed` → «همه‌ی تلاش‌ها ناموفق بود» + `attempts` به JSON (`ensure_ascii=False`, `indent=1`)؛ `LLMError` → `kind: message[:300]`. موفقیت: پیام assistant به تاریخچه و ردیف `LLMCall` به قالب می‌رود.
- `call_detail` فقط `request` و `response` را با `json.dumps(..., indent=1)` آماده می‌کند.
- کلیدها با دو دیکشنری پارامتری می‌شوند: `KEY_MODELS` و `KEY_FORMS` با کلیدهای `llm`/`service`. `key_create` روی موفقیت ردیف تازه + هدر `HX-Trigger: key-created` می‌دهد (فرم با همان رویداد reset می‌شود)؛ روی خطا خود فرم را با `HX-Retarget: #key-form-{kind}` و `HX-Reswap: outerHTML` برمی‌گرداند تا خطا داخل همان فرم بنشیند.
- `key_action` چهار حالت دارد: `delete` (حذف و **۲۰۰ خالی**)، `reset`، `toggle` (`ok` ↔ `disabled`) و `test` (فقط `llm`؛ برای سرویس `{"ok": None, "error": "تست فقط برای کلید مدل‌ها"}`). اقدام ناشناخته ۴۰۴. خروجی همیشه ردیف (`_key_row.html`) است تا با `hx-swap="outerHTML"` جای خودش را بگیرد.
- `_profile_ctx` برای هر گام: کلیدهای همان provider با شماره‌ی فعلی (`order + 1`، خالی اگر انتخاب نشده)، `effort_warning` وقتی effort پر است و مدل `effort_choices` دارد ولی مقدار در آن نیست، `no_effort_knob` وقتی effort پر است و مدل `effort_template` ندارد، و `on_error` به JSON.
- `profile_action` همه‌ی حالت‌ها را داخل `transaction.atomic()` انجام می‌دهد: `strategy`، `add_step` (order = بیشترین order + ۱)، `delete_step` (حذف و بازشماره‌گذاری از ۱)، `up`/`down` و `save_step`.
- جابه‌جایی گام سه update پشت‌سرهم است و گام متحرک موقتاً `order=0` می‌گیرد، چون `(profile, order)` یکتاست و swap مستقیم قید را نقض می‌کند.
- `save_step` فرم را اعتبارسنجی می‌کند؛ روی خطا پیام‌ها با `"; "` چسبانده و در همان کارت پروفایل نشان داده می‌شوند (بدون استثنا). ترتیب کلیدها از فیلدهای `key_<id>` می‌آید: جفت `(مقدار, شناسه)` مرتب می‌شود، پس عدد هر ورودی همان جایگاه است؛ بعد `StepKey`های قبلی حذف و از نو با `order` صفر-پایه ساخته می‌شوند.
- `usage` صفحه‌ی خالی و `usage_table` تکه‌ی `_usage.html` را با `summarize(run_id or None, days)` می‌دهد.
- `runs`/`_workflows` گراف‌ها را lazy ایمپورت می‌کنند (`from apps.workflows import graphs`) تا ثبت workflowها انجام شود، بعد `registry.WORKFLOWS` خوانده می‌شود.
- `run_create` ورودی JSON را پارس می‌کند و روی خطا `div.alert-error` با «JSON نامعتبر: …» می‌دهد. اجرا با `token_budget` خالی → `None` ساخته می‌شود، بعد `runner.start(run.id)` و ۲۰۴ با `HX-Redirect` به صفحه‌ی اجرا.
- `run_detail` مصرف همان اجرا، پیام‌ها و `can_chat` (فقط وقتی وضعیت `done` است و `scenario` در `output` هست) را می‌دهد.
- `_events_ctx` قلب تایم‌لاین است: `refresh_from_db`، حداکثر ۳۰۰ رویداد با `id > after`، اتصال `LLMCall`ها با یک کوئری (`pk__in`)، و اگر وضعیت `waiting` باشد آخرین رویداد `interrupt` باز می‌شود: `payload["payload"][0]` → `kind` و `images`؛ تصاویر از JSON نمایشی حذف می‌شوند چون به‌صورت تصویر نشان داده می‌شوند. `after` = شناسه‌ی آخرین رویداد و `polling` فقط وقتی `queued`/`running` است یا `run.busy`.
- `run_resume`: اگر وضعیت `waiting` نباشد ۴۰۹ با `div#slot` خالی. مقدار `{"approved": decision == "approve"}` است و `scenario` پر با JSON پارس می‌شود (خطا → همان alert). بعد `runner.start(run.id, resume=value)` و رندر تایم‌لاین با `polling=True` — پاسخ بلافاصله یک poller تازه می‌دهد و poll بعدی وضعیت نهایی را می‌بیند.
- `run_cancel` با یک `update()` وضعیت را `cancelled` می‌کند و `done`/`failed` را کنار می‌گذارد؛ ۲۰۴.
- `run_chat`: متن خالی → ۲۰۴؛ اگر `busy` است یا `done` نیست → ۴۰۹ با «اجرا هنوز مشغول است.» پیام کاربر ساخته می‌شود و **`busy=True` قبل از شروع thread** ست می‌شود تا دوبار کلیک دو اجرا نسازد.
- `run_chat_poll` پیام‌های `id > after` را می‌دهد و `pending` را وقتی `busy` است یا آخرین پیام از کاربر است true می‌کند.
- اسکیل‌ها: `_skill_ctx` نسخه‌ها و `templates` منیفست نسخه‌ی جاری را می‌دهد؛ `skill_version_action` فقط `approved`/`rejected` را می‌پذیرد (بقیه ۴۰۴) و `skills.SkillError` را به متن خطا تبدیل می‌کند.
- `skill_logo_upload`: فایل + `key` + `name` اجباری؛ `key` باید `[a-z0-9_]{1,30}` باشد و حجم بیش از ۵٬۰۰۰٬۰۰۰ بایت رد می‌شود («logo is larger than 5 MB»). دو op ساخته می‌شود: `add_asset` و در صورت انتخاب قالب `append_data` روی مسیر `logos`؛ سپس `skills.new_version` — آپلود یک نسخه‌ی **draft** می‌سازد و تا تایید نشود چیزی عوض نمی‌شود.
- `skill_file` مسیر را با `skills.safe_file` حل می‌کند (خطا → ۴۰۴)، content-type را از `mimetypes` حدس می‌زند و دو هدر می‌گذارد: `X-Content-Type-Options: nosniff` و CSP با `default-src 'none'; style-src 'unsafe-inline'; sandbox` تا SVG باز‌شده‌ی مستقیم چیزی اجرا نکند.

**`apps/panel/templatetags/panel_extras.py`** — فیلتر `pretty`: dict/list را با `json.dumps(ensure_ascii=False, indent=1, default=str)` به متن تبدیل می‌کند. خروجی `str` ساده است (نه `SafeString`)، پس Django هنوز آن را escape می‌کند.

### قالب‌ها
**`panel/base.html`** — تنها صفحه‌ی کامل؛ بقیه extend یا include می‌شوند.
- `<html lang="fa" dir="rtl" data-theme="light">`؛ عنوان از `{% block title %}` با پیش‌فرض `Slidegen`.
- ترتیب لود CDNها: فونت وزیرمتن، `daisyui.css`، `themes.css`، `github-markdown.css`، استایل highlight، بعد `@tailwindcss/browser`، `htmx.min.js`، `marked.umd.js`، `purify.min.js` و `highlight.min.js`. یک بلوک `type="text/tailwindcss"` فونت sans را روی Vazirmatn می‌گذارد.
- استایل‌های حیاتی: `.markdown-body` با پس‌زمینه‌ی شفاف، `pre/code` با `direction: ltr` و `unicode-bidi: plaintext`، کلاس `.ltr`، و قواعد `.htmx-indicator` (پیش‌فرض پنهان، در `.htmx-request` نمایان).
- `<body>` هدر CSRF را یک‌جا دارد؛ نوار بالا هفت لینک دارد (چت، اجراها، اسکیل‌ها، کلیدها، مدل‌ها و پروفایل‌ها، مصرف، ادمین) و هر لینک با مقایسه‌ی `page` کلاس `menu-active` می‌گیرد؛ محتوا در `main` و یک `div#modal-slot` برای modalها.
- تابع `enhance()`: هر `[data-md]` بدون `data-done` را یک بار با `DOMPurify.sanitize(marked.parse(el.textContent))` پر می‌کند (از `textContent` می‌خواند، پس HTML مدل هرگز به‌عنوان HTML وارد نمی‌شود)، بعد هر `pre code` بدون `data-hl` را با `hljs.highlightElement` هایلایت می‌کند. روی `DOMContentLoaded` و `htmx:afterSettle` صدا زده می‌شود — همین دو قلاب تکه‌های تازه‌سواپ‌شده را هم رندر می‌کند.

**`panel/playground.html`** — کارت چت: `select` پروفایل با `form="chat-form"` (بیرون فرم است و با attribute به آن وصل می‌شود)، `div#log`، و فرمی با `hx-post` به `panel-pg-send`، `hx-target="#log"`، `hx-swap="beforeend scroll:bottom"` (پاسخ به انتهای لاگ اضافه و اسکرول می‌شود)، `hx-disabled-elt="find button"`، `hx-indicator="#spin"` و `hx-on::after-request` که در موفقیت `textarea` را خالی می‌کند.

**`panel/_chat_turn.html`** — یک نوبت گفتگو:
- پیام کاربر در حباب `chat-end` با `whitespace-pre-wrap`.
- خطا: `alert-error` با متن فارسی و در صورت وجود، `attempts` داخل `pre > code.language-json`.
- پاسخ: `div.markdown-body[data-md]` با متن خام، و زیرش ردیف نشان‌ها: نام نمایشی مدل، `key: <label>`، `attempt`، نشان `effort` اگر پر باشد، خط شمارنده‌ها به شکل `in X · out Y · reasoning Z · cached W`، `latency_ms` و دکمه‌ی «جزئیات» با `hx-get` به `panel-call` و `hx-target="#modal-slot"`.

**`panel/_call_detail.html`** — `<dialog class="modal modal-open">` با عرض `max-w-5xl`: سرصفحه مدل · کلید · attempt · effort؛ خط دوم زمان (`Y-m-d H:i:s`)، تاخیر، چهار شمارنده و در صورت وجود `cost_usd`؛ اگر `call.ok` نباشد alert هشدار با `error_kind`، `http_status`، `action` و `error_message`؛ دو تب (radio + `tab-content`) برای `request_json` و `response_json` با `max-h-[60vh]` و `code.language-json`؛ دکمه‌ی بستن خود عنصر dialog را از DOM حذف می‌کند.

**`panel/keys.html`** — دو include از `_key_section.html` (یکی `kind="llm"` با عنوان «کلیدهای مدل‌ها» و یکی `kind="service"` با عنوان «کلیدهای سرویس‌ها (Tavily و Firecrawl)») با یک `divider` بینشان.

**`panel/_key_section.html`** — کارت با عنوان، جدولی که ستون اولش برای `llm` «ارائه‌دهنده» و برای `service` «سرویس» است، `tbody#rows-{kind}` که `_key_row` را برای هر ردیف include می‌کند، و در پایان `_key_form.html`.

**`panel/_key_form.html`** — فرم `id="key-form-{kind}"` با `hx-post` به `panel-key-create`، `hx-target="#rows-{kind}"`، `hx-swap="beforeend"`، `hx-disabled-elt="find button"` و `hx-on:key-created="this.reset()"`. هر فیلد با خطاهایش زیر خودش رندر می‌شود.

**`panel/_key_row.html`** — یک `<tr id="key-{kind}-{pk}">`:
- ستون‌ها: provider slug یا `service`، برچسب، `masked` با فونت mono، وضعیت، اولویت، آخرین استفاده (یا `—`).
- نشان وضعیت رنگ‌دار است: `ok` → سبز، `cooldown` → زرد، بقیه → قرمز؛ زیرش ساعت پایان cooldown و `last_error` کوتاه‌شده با `title` کامل.
- اگر نتیجه‌ی تست پاس داده شده باشد، یک خط سبز/قرمز: `OK · model · N tokens` یا `kind error`.
- چهار دکمه (تست، ریست، فعال/غیرفعال، حذف) همه با `hx-target="closest tr"` و `hx-swap="outerHTML"`؛ حذف `hx-confirm` دارد و تست `hx-disabled-elt="this"`.

**`panel/profiles.html`** — یک alert توضیحی (پروفایل = نقش با فهرست مرتب مدل‌ها و قانون خطای هر گام)، بعد include کارت هر پروفایل، و در پایان جدول «همه‌ی مدل‌ها» با ستون‌های name/provider/model_id/vision/blocked params/قیمت ورودی-خروجی هر ۱M و لینک «ویرایش» به صفحه‌ی change ادمین. متن پایانی می‌گوید مدل و provider جدید از ادمین اضافه می‌شوند و `model_id` داده است نه کد ثابت.

**`panel/_profile.html`** — کارت `id="profile-{pk}"`:
- سرصفحه: `slug`، نام، و فرم انتخاب استراتژی کلید (`ordered` = «ترتیبی (دستی)»، `smart` = «هوشمند») که با `hx-trigger="change"` بلافاصله پست می‌شود و کل کارت را با `outerHTML` عوض می‌کند.
- هر گام یک فرم جداست: نشان `order`، نام نمایشی مدل، `model_id · provider slug`، دکمه‌های ↑/↓/حذف (با `hx-vals='{"step": ...}'` و `type="button"` تا فرم را نفرستند)، و چهار فیلد: `on_error` (با placeholder نمونه‌ی `{"503": "next_model", "rate_limit": "next_key"}`)، `effort` با `list="effort-{pk}"` و `datalist` از `model.effort_choices` به‌همراه دو هشدار (`effort_warning` و `no_effort_knob`)، `max_retries_same` و `timeout_s`.
- فهرست کلیدهای provider: برای هر کلید یک ورودی عددی `name="key_{pk}"` با جایگاه فعلی (خالی = استفاده نشود) و یک نقطه‌ی رنگی وضعیت؛ راهنما می‌گوید اگر همه خالی باشند همه‌ی کلیدهای provider استفاده می‌شوند و اگر provider کلیدی نداشته باشد گام در اجرا نادیده گرفته می‌شود.
- دکمه‌ی «ذخیره‌ی گام» کلاس `save` دارد تا `hx-disabled-elt="find button.save"` فقط همان را قفل کند. پایین کارت فرم «+ افزودن گام» با `select` مدل‌های فعال.

**`panel/usage.html`** — `select` روزها (۱/۷/۳۰ با ۷ انتخاب‌شده) که با `hx-trigger="change"` جدول را عوض می‌کند، و `div#usage` با `hx-trigger="load, every 10s [document.activeElement.tagName!='SELECT']"` — تازه‌سازی هر ۱۰ ثانیه، ولی وقتی کاربر روی یک select فوکوس دارد متوقف می‌شود.

**`panel/_usage.html`** — چهار `stat`: `calls` (با توضیح «N ok»)، `input`، `output` (با توضیح reasoning و cached) و `cost (est.)` با `floatformat:4`؛ بعد سه include از `_usage_table.html` برای مدل، کلید و پروفایل.

**`panel/_usage_table.html`** — جدول کوچک با ستون‌های calls/in/out/$؛ ستون اول نام گروه را با `{% for k, v in r.items %}{% if forloop.first %}` برمی‌دارد، یعنی به ترتیب کلیدهای دیکشنری تکیه دارد (کلید گروه همیشه اول است چون از `values()` آمده).

### آدرس‌ها
در این فاز فقط مسیرهای کلید/مدل/پروفایل/چت/مصرف را نگه دار؛ مسیرهای `runs/…` و `api_runs` در فاز ۴ اضافه می‌شوند.

**`apps/panel/urls.py`** — دو خانواده‌ی مسیر زیر یک پیشوند `panel/`:
- API: یک `DefaultRouter` با ثبت `providers`، `keys`، `service-keys`، `models`، `profiles`، `calls` و `runs` (آخری به `api_runs.RunViewSet` که فاز ۴ می‌آورد) زیر `api/`؛ به‌علاوه `api/usage/`، `api/playground/` و `media/<uuid:run_id>/<path:path>` که به `api_runs.media` می‌رود.
- صفحه‌ها و تکه‌ها با نام‌های معکوس‌پذیر: `panel-home` و `panel-playground` (هر دو `playground`؛ ریشه‌ی پنل هم همان چت است)، `panel-pg-send` (`playground/send/`)، `panel-call` (`calls/<int:pk>/`)، `panel-keys`، `panel-key-create` (`keys/<kind>/create/`)، `panel-key-action` (`keys/<kind>/<pk>/<action>/`)، `panel-models` (`models/`)، `panel-profile-action` (`profiles/<pk>/<action>/`)، `panel-skills`، `panel-skill-logo`، `panel-skill-action`، `panel-skill-file`، `panel-usage` و `panel-usage-table` (`usage/table/`).
- مسیرهای اجرا که در همین فایل تعریف شده‌اند: `panel-runs`، `panel-run-create`، `panel-run` (`runs/<uuid:pk>/`)، `panel-run-events`، `panel-run-resume`، `panel-run-cancel`، `panel-run-chat` و `panel-run-chat-poll`.
- نکته: مسیرهای صفحه‌ای با نام ثبت می‌شوند و قالب‌ها فقط با `{% url %}` به آن‌ها اشاره می‌کنند؛ هیچ URLای در HTML هاردکد نشده (به‌جز لینک‌های ثابت منو و ادمین).

## تست‌ها
**`tests/test_panel_api.py`** — API با `APIClient`. fixture `client`: `seed_models`، ساخت کاربر staff و `force_authenticate`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_requires_admin` | درخواست بدون احراز هویت به `/panel/api/keys/` با ۴۰۱ یا ۴۰۳ رد می‌شود. |
| `test_key_secret_is_write_only_and_masked` | ساخت کلید ۲۰۱ است، پاسخ `secret` ندارد و `masked` برابر `AIza…23` است؛ متن کامل کلید در پاسخ فهرست نیست؛ ساخت بدون `secret` ۴۰۰ می‌دهد؛ `PATCH` برچسب بدون فرستادن دوباره‌ی secret کار می‌کند و مقدار ذخیره‌شده دست‌نخورده می‌ماند. |
| `test_replace_profile_steps_atomically` | `PUT` روی `profiles/<id>/steps/` ترتیب `model_slug`ها را همان‌طور که فرستاده شده برمی‌گرداند و `keys` و `on_error` گام اول حفظ می‌شوند. |
| `test_playground_and_usage` | با آداپتر `Fake` (پاسخ `**salam**`، `Usage(12, 4, 1, 2)`): پاسخ چت متن، کلید `g1` و `cached == 2` را دارد؛ `usage` مجموع `input == 12` و `by_key[0]["key__label"] == "g1"`؛ فهرست `calls` فیلد `request` ندارد ولی جزئیات همان تماس `request.messages[0].content == "hi"` را دارد. |
| `test_playground_all_failed_returns_502` | بدون هیچ کلید، پاسخ ۵۰۲ است و `attempts[0]["skipped"] == "no_usable_key"`. |
| `test_panel_page_renders_with_cdn_assets` | HTML صفحه شامل `Vazirmatn-font-face.css`، `daisyui@`، `@tailwindcss/browser@`، `marked@`، `dompurify@`، `highlight.min.js` و `dir="rtl"` است؛ کاربر ناشناس ۳۰۲ می‌گیرد. |

**`tests/test_panel_htmx.py`** — صفحه‌ها و تکه‌ها با `django.test.Client`. fixture `c`: `LANGGRAPH_CHECKPOINTER="memory"`، `MEDIA_ROOT` روی `tmp_path`، `runner._checkpointer = None` و `runner.start` با `monkeypatch` به `runner.execute` وصل می‌شود (اجرا همگام و در همان تست تمام می‌شود)؛ همه‌ی درخواست‌ها هدر `HTTP_HX_REQUEST: "true"` دارند.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_pages_are_staff_only_and_load_htmx_from_cdn` | پنج صفحه (`playground`، `keys`، `models`، `usage`، `runs`) برای ناشناس ۳۰۲ و برای staff ۲۰۰ هستند و HTML شامل `htmx.org@2.0.11/dist/htmx.min.js`، `hx-headers` و `csrf` است. |
| `test_playground_turn_shows_tokens_and_escapes_html` | پاسخ مدل با `<script>alert(1)</script> **hi**`: خروجی شامل `in 12 · out 4 · reasoning 1 · cached 2` و `key: g1` است و `<script>` به `&lt;script&gt;` escape شده؛ تکه‌ی جزئیات `language-json` و متن پیام را دارد. |
| `test_playground_failure_shows_attempts` | بدون کلید، «همه‌ی تلاش‌ها ناموفق بود» و `no_usable_key` در HTML دیده می‌شود. |
| `test_key_crud_via_htmx` | ساخت کلید `HX-Trigger: key-created` می‌دهد و فقط `AIza…23` را نشان می‌دهد؛ فرم ناقص `HX-Retarget: #key-form-llm` و کلاس `text-error` دارد؛ `toggle` وضعیت `disabled` می‌دهد؛ `test` (با `test_key` مونکی‌پچ‌شده) `OK · m · 7 tokens`؛ `reset` کلید cooldown را `ok` می‌کند؛ `delete` بدنه‌ی خالی برمی‌گرداند و ردیف از دیتابیس می‌رود؛ ساخت کلید سرویس (`firecrawl`) هم ۲۰۰ است. |
| `test_profile_editor_actions` | `down` ترتیب گام‌ها را عوض می‌کند؛ `save_step` قانون خطا و `max_retries_same` را ذخیره می‌کند و ترتیب کلیدها را از شماره‌ها می‌سازد (کلیدی با شماره‌ی ۱ اول می‌آید)؛ JSON نامعتبر «JSON نامعتبر» می‌دهد و مقدار ناشناخته «باید یکی از»؛ `add_step` تعداد را ۴ و `delete_step` ترتیب را دوباره `[1, 2, 3]` می‌کند؛ `strategy` ذخیره می‌شود. |
| `test_usage_fragment` | تکه‌ی مصرف شامل `cost (est.)` و «هر مدل» است. |
| `test_run_timeline_poll_approve` | `runs/create` ۲۰۴ با `HX-Redirect` می‌دهد؛ صفحه `hx-trigger="load"` دارد؛ تکه‌ی رویدادها «منتظر تایید شماست»، `approve_scenario` و `hx-swap-oob="true"` را دارد و poller (`every 1s`) در حالت انتظار خاموش است؛ بعد از approve وضعیت `done` است و پاسخ resume عمداً هنوز یک poller دارد، ولی poll بعدی آن را قطع می‌کند و `>done<` نشان می‌دهد؛ resume دوم ۴۰۹ می‌دهد؛ ورودی JSON خراب «JSON نامعتبر» می‌گیرد. |
| `test_timeline_shows_image_finder_report` | رویداد `find` با `verified` و شمارنده‌ها به «image finder»، `vision ✓` و `candidates 9 → downloaded 3` رندر می‌شود و رویداد `asset` نشان «انتخاب‌شده» و مشکل «not an image» را نشان می‌دهد. |
| `test_profile_editor_saves_free_text_effort_and_warns_on_unknown` | `" High "` به `high` نرمال می‌شود و هشداری نمی‌دهد؛ `ultra` ذخیره می‌شود ولی «خارج از پیشنهادها» نمایش داده می‌شود (متن آزاد فقط هشدار می‌گیرد، رد نمی‌شود)؛ مقدار خالی، effort را پاک می‌کند. |
| `test_skills_page_upload_logo_creates_a_draft_that_needs_approval` | آپلود لوگو نسخه‌ی `v2` با وضعیت `draft` می‌سازد و `skills.resolve` هنوز نسخه‌ی ۱ را می‌دهد؛ SVG جعلی (`<html>…`) رد می‌شود و نسخه‌ای نمی‌سازد (تعداد روی ۲ می‌ماند)؛ درخواست بدون فایل «required» می‌گیرد؛ بعد از approve، `resolve` نسخه‌ی ۲ می‌شود و رد کردن نسخه‌ی approved با «immutable» رد می‌شود. |
| `test_skill_files_are_served_safely` | فایل اسکیل با CSP شامل `sandbox` و `X-Content-Type-Options: nosniff` سرو می‌شود؛ مسیر traversal (`../../../../etc/passwd`) و نسخه‌ی ناموجود ۴۰۴ می‌دهند؛ صفحه برای ناشناس ۳۰۲ است. |
| `test_skill_approval_shows_original_and_reproduced_pictures` | در interrupt نوع `approve_skill`، تصاویر `renders/main/...` و `renders/_verify/...` با captionهایشان رندر می‌شوند و ویرایشگر `scenario` (فیلد `name="scenario"`) ظاهر نمی‌شود — آن فقط برای تایید سناریو است. |

(تست‌های `runs` داخل فایل بالا به فاز ۴ تعلق دارند؛ تا آن فاز می‌توانی `test_run_timeline_poll_approve` را skip کنی.)

## معیار پذیرش
- [ ] تست‌های بالا سبز؛ بدون لاگین staff همه‌ی صفحه‌ها redirect و API رد می‌شود.
- [ ] کلید ثبت‌شده در هیچ پاسخ HTML یا JSON کامل دیده نمی‌شود (فقط `AIza…23`).
- [ ] خطای فرم کلید داخل همان فرم نمایش داده می‌شود، نه کل صفحه.
- [ ] متن `<script>` از مدل در چت اجرا نمی‌شود (تست XSS).
- [ ] **روی ماشین خودت:** صفحه با RTL و وزیرمتن درست دیده می‌شود، CDNها لود می‌شوند، کد هایلایت و LTR است، و چت با کلید واقعی جواب می‌دهد.

## دام‌ها
- `hx-on:key-created` فقط با نام kebab-case کار می‌کند؛ نام camelCase در HTML به حروف کوچک تبدیل می‌شود.
- حذف ردیف: پاسخ **200 خالی** با `hx-swap="outerHTML"` ردیف را برمی‌دارد (پاسخ 204 چیزی عوض نمی‌کند).
- جابه‌جایی ترتیب گام‌ها به خاطر یکتا بودن `(profile, order)` از طریق ترتیب موقت انجام می‌شود.
