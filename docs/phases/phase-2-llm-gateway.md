# فاز ۲ — Gateway مدل‌ها: آداپتر، چرخش کلید، fallback، توکن

**هدف:** `generate('web_cleaner', messages)` را صدا بزنی و خودش: کلید مناسب را انتخاب کند، روی خطا طبق قانون به کلید یا مدل بعدی برود، و هر تلاش را با توکن‌ها ثبت کند.
**پیش‌نیاز:** فاز ۱.

## رفتار (این‌ها مشخصات تست‌شده‌اند)
**انتخاب کلید** (داخل یک گام):
- فقط کلیدهای غیر `disabled` و بیرون از cooldown.
- `ordered`: ترتیب `StepKey`؛ اگر خالی بود، `ApiKey.priority`.
- `smart`: کمترین تماس در ۶۰ ثانیه‌ی اخیر، بعد کمترین `fail_count`، بعد قدیمی‌ترین `last_used_at`.
  - **چسبنده برای کش پرامپت:** اگر `run_id` و `agent` داده شود، کلیدی که موفق جواب داد برای همان `(run, agent, گام)` در تماس‌های بعدی اول می‌آید، تا وقتی که cooldown/غیرفعال نشده. چرا: کش پرامپت providerها (Gemini implicit، DeepSeek disk cache، Anthropic) به حساب/کلید وابسته است؛ اگر `smart` وسط یک حلقه‌ی ابزار بین دو کلید بچرخد، پیشوند طولانی (system prompt + تاریخچه) هر بار از نو با قیمت کامل حساب می‌شود. ایجنت‌های مختلف و اجراهای مختلف همچنان بین کلیدها پخش می‌شوند.

**واکنش به خطا** (پیش‌فرض سراسری؛ هر گام با `on_error` تغییرش می‌دهد؛ اولویت: کد HTTP دقیق ← نوع خطا ← پیش‌فرض):

| نوع | معنی | اکشن پیش‌فرض | اثر روی کلید |
| --- | --- | --- | --- |
| `rate_limit` (429) | سرعت | `next_key` | cooldown (`retry-after` یا ۳۰ ثانیه) |
| `quota` | سهمیه‌ی روزانه/اعتبار | `next_key` | cooldown ۳ ساعت |
| `overloaded` (503/529) | شلوغی | `next_model` | — |
| `server` (5xx) | خطای سرور | `retry_same` سپس `next_model` | — |
| `timeout` / `network` | شبکه | `retry_same` سپس `next_model` | — |
| `auth` (401/403) | کلید بد | `disable_key` | `disabled` |
| `content_filter` | فیلتر محتوا | `next_model` | — |
| `bad_request` (400) | درخواست غلط | `fail` (بلافاصله خطا) | — |

اکشن‌ها: `retry_same`، `next_key`، `next_model`، `disable_key`، `fail`. مثال قانون یک گام: `{"503": "next_model", "429": "next_key"}`.

**پارامترها:** `default_params` مدل ← `step.params` ← پارامتر تماس؛ بعد `blocked_params` حذف می‌شود.

**ثبت:** هر تلاش یک `LLMCall` است (موفق یا ناموفق) با اکشن گرفته‌شده. `request` بدون بایت تصویر/صوت و بدون `provider_data` ذخیره می‌شود (`redact`).

**نکته‌های مدل‌ها:**
- OpenAI SDK با `max_retries=0` ساخته می‌شود؛ تلاش مجدد کار روتر است.
- Gemini 3: امضای فکر (`thought_signature`) در `provider_data.gemini_parts` ذخیره و در نوبت بعد عیناً برگردانده می‌شود. اگر تاریخچه از provider دیگری آمده باشد، امضای ساختگیِ مستندات (`skip_thought_signature_validator`) روی اولین function call گذاشته می‌شود. یعنی fallback وسط حلقه‌ی ابزار از DeepSeek به Gemini ممکن است.
- DeepSeek thinking + tools: `reasoning_content` در `provider_data` می‌ماند و فقط برای providerهایی با `echo_reasoning_content=True` ارسال می‌شود.
- ورودی چندرسانه‌ای به صورت OpenAI-style: `image_url` (data URL) و `input_audio` (`{data, format}`)؛ آداپتر Gemini آن‌ها را به `Part.from_bytes` تبدیل می‌کند.

## reasoning effort (متن آزاد + قالب نگاشت)
مدل‌ها مقدارهای جدید (`xhigh`، `max`، …) اضافه می‌کنند و هر provider اسم پارامتر خودش را دارد؛ پس:
- **مقدار** = متن آزاد روی `ProfileStep.effort` (خالی = پیش‌فرض خود مدل؛ هیچ پارامتری فرستاده نمی‌شود). می‌شود در هر تماس با `generate(..., effort="high")` هم عوضش کرد.
- **نگاشت** = داده روی `LLMModel`: `effort_template` (پارامترها با جای‌گذار `{effort}`)، `effort_overrides` (برای یک مقدار خاص، مثلاً `none` ← خاموش کردن thinking)، `effort_choices` (فقط پیشنهاد UI؛ هر متنی پذیرفته می‌شود).
- مدلی که `effort_template` ندارد، effort را نادیده می‌گیرد (نه خطا)، و پنل هشدار می‌دهد.
- مقدارهای سید (بررسی‌شده با مستندات ۳۰ نوامبر ۲۰۲۶): Gemini `thinking_level` ∈ minimal/low/medium/high (پشتیبانی هر مدل فرق دارد)؛ DeepSeek `reasoning_effort` ∈ low/high/max و `none` ← `thinking: disabled`؛ Claude `low/medium/high/xhigh/max` که از طریق endpoint سازگار با OpenAI معمولاً `reasoning_effort` است **ولی به gateway شما بستگی دارد: قالب را ویرایش کن**.
- در سید effort عمداً خالی است تا روی endpointی که پارامتر را رد می‌کند چیزی نشکند. پیشنهاد بعد از تست: cleaner/ترنسکریپت کم، Builder متوسط، Orchestrator بالا.
- `LLMCall.effort` ثبت می‌شود و در چت، تایم‌لاین و جزئیات تماس دیده می‌شود. توکن‌های reasoning هم جدا شمرده می‌شوند.

## کش پرامپت و هزینه (مهم)
- کش providerها **پیشوندی** است: فقط ابتدای پرامپت که بایت‌به‌بایت با تماس قبل یکی باشد ارزان حساب می‌شود. پس تاریخچه باید append-only باشد: چیزی را وسط آن عوض یا حذف نکن.
- `LLMCall.cached_tokens` همین را اندازه می‌گیرد؛ در پنل (چت و تایم‌لاین) دیده می‌شود. اگر در حلقه‌ی ایجنت عدد cache از تماس دوم به بعد صفر بود، یا کلید عوض شده یا پیشوند تغییر کرده.
- Claude از طریق endpoint سازگار با OpenAI: بسته به `base_url` شما ممکن است کش اصلاً فعال نباشد (کش صریح Anthropic به `cache_control` نیاز دارد). این را روی endpoint خودت بسنج.
- fallback وسط حلقه (تغییر provider) ناگزیر کش را از دست می‌دهد؛ برای همین فقط روی خطا اتفاق می‌افتد.

## وظایف
1. `types.py`، `errors.py`.
2. آداپترها: `adapters/base.py`، `openai_compat.py`، `gemini.py`.
3. `router.py` (`generate`).
4. تست‌های روتر و آداپتر.

## فایل‌های پیاده‌سازی
**`apps/llm/types.py`** — سه دیتاکلاسِ قرارداد بین روتر و آداپترها:
- `ToolCall(id, name, arguments: dict)`؛ `arguments` همیشه dict است (JSON در آداپتر پارس می‌شود، نه در ایجنت).
- `Usage` با چهار شمارنده‌ی پیش‌فرض‌صفر: `input_tokens`، `output_tokens`، `reasoning_tokens`، `cached_tokens`. آداپتر موظف است هر چهارتا را پر کند؛ هزینه و بودجه روی همین‌ها ساخته می‌شود.
- `ChatResult` با `text`، `tool_calls`، `usage`، `finish_reason`، `assistant_message` (پیام assistant به سبک OpenAI که مستقیم به تاریخچه append می‌شود؛ داده‌ی اختصاصی provider مثل امضای Gemini داخل `provider_data` همان پیام می‌نشیند)، `raw` (پاسخ خام برای `LLMCall.response`) و `call_id` که روتر بعد از ثبت ردیف موفق پر می‌کند تا مصرف‌کننده به همان تماس ارجاع بدهد.

**`apps/llm/errors.py`** — نرمال‌سازی خطا و سیاست fallback:
- `LLMError(kind, message, *, status=None, retry_after=None)`؛ متن استثنا `"{kind}: {message}"` است. `status` کد HTTP و `retry_after` ثانیه‌های اعلامی provider است.
- `BudgetExceeded` عمداً از `Exception` ارث می‌برد نه `LLMError`؛ اگر `LLMError` بود، `except LLMError` در روتر آن را می‌بلعید و fallback مخفیانه ادامه می‌داد.
- `AllAttemptsFailed(attempts)` متن `all attempts failed (N)` و فهرست تلاش‌ها را نگه می‌دارد؛ پنل از همین فهرست دلیل شکست را می‌سازد.
- مجموعه‌ی `kind`ها ثابت است: `rate_limit quota overloaded server timeout network auth bad_request content_filter unknown`. `DEFAULT_ACTIONS` نگاشت هر kind به اکشن پیش‌فرض است و `DEFAULT_COOLDOWNS` فقط دو کلید دارد: `rate_limit` ۳۰ ثانیه و `quota` سه ساعت.
- `decide_action(on_error, err)` سه‌پله است: اگر `str(err.status)` کلید `on_error` باشد همان، وگرنه `err.kind`، وگرنه `DEFAULT_ACTIONS` با پیش‌فرض نهایی `next_model`. کلیدهای `on_error` رشته‌اند (`"503"`، `"429"`)، نه عدد.

**`apps/llm/adapters/base.py`** — قرارداد آداپتر و پاک‌سازی پیام:
- `Adapter` یک `Protocol` است با متد `chat(*, provider, api_key, model, messages, tools, params, timeout) -> ChatResult`؛ همه‌ی آرگومان‌ها keyword-only‌اند.
- `clean_messages(messages, *, echo_reasoning=False)` کلید `provider_data` را از هر پیام حذف می‌کند (این داده هرگز از پروسه بیرون نمی‌رود) و `reasoning_content` را فقط وقتی دوباره می‌چسباند که `echo_reasoning` روشن باشد و آن پیام چنین کلیدی داشته باشد. برای DeepSeek در حالت thinking + tool calls این echo اجباری است.

**`apps/llm/adapters/openai_compat.py`** — Claude/DeepSeek/هر endpoint سازگار با Chat Completions:
- `map_openai_error` **اول** `APITimeoutError` را چک می‌کند چون زیرکلاس `APIConnectionError` است؛ اگر ترتیب برعکس شود هر timeout به `network` تبدیل می‌شود. بعد `APIConnectionError` ← `network`، بعد `APIStatusError`.
- نگاشت کد وضعیت: 401/403 ← `auth`؛ 402 یا (429 با «quota»/«insufficient» در متن) ← `quota`؛ 429 خالی ← `rate_limit`؛ 503/529 ← `overloaded`؛ 408 ← `timeout`؛ بقیه‌ی 5xx ← `server`؛ 400/404/422 فقط اگر متن هم «content» و هم «filter»/«policy» داشته باشد `content_filter` وگرنه `bad_request`؛ هر چیز دیگر `unknown`.
- `retry_after` از هدر `retry-after` پاسخ با `float()` خوانده می‌شود و هر خطای تبدیل یا نبودِ هدر بی‌صدا `None` می‌شود — این عدد بعداً به `_apply_key_effects` می‌رسد.
- `client()` یک `OpenAI` با `base_url=provider.base_url or None`، `timeout` گام و `max_retries=0` می‌سازد؛ صفر بودن عمدی است چون تلاش مجدد کار روتر است و دو لایه retry شمارش تلاش‌ها و cooldown را خراب می‌کند.
- در `chat`، `tools` فقط وقتی به kwargs اضافه می‌شود که غیرخالی باشد (بعضی endpointها `tools: null` را رد می‌کنند). `params` با `**` روی `model`/`messages` می‌نشیند.
- پارس tool call: `json.loads(arguments or "{}")`؛ اگر JSON خراب باشد به‌جای پرتاب خطا `{"__invalid_json__": <متن خام>}` گذاشته می‌شود تا مدل در نوبت بعد خودش اصلاح کند.
- usage: `prompt_tokens`/`completion_tokens`، reasoning از `completion_tokens_details.reasoning_tokens`، cached از `prompt_tokens_details.cached_tokens` و اگر صفر بود fallback به `prompt_cache_hit_tokens` (اسم DeepSeek). همه با `or 0` محافظت شده‌اند چون SDK این فیلدها را همیشه نمی‌فرستد.
- پیام assistant خروجی: `role/content`، اگر `reasoning_content` داشت زیر `provider_data`، و `tool_calls` با `arguments` به‌صورت **رشته‌ی خام** (همان چیزی که provider فرستاد) تا round-trip بایت‌به‌بایت بماند. `raw=resp.model_dump(mode="json")`.

**`apps/llm/adapters/gemini.py`** — تبدیل دوطرفه‌ی تاریخچه‌ی OpenAI-style به `google-genai`:
- `SKIP_SIGNATURE = b"skip_thought_signature_validator"` امضای ساختگیِ مستندات است؛ فقط روی **اولین** function call تاریخچه‌ای که از provider دیگری آمده گذاشته می‌شود.
- `map_gemini_error`: `httpx.TimeoutException` ← `timeout`، `httpx.TransportError` ← `network`، بعد `genai_errors.APIError`. `retryDelay` با regex روی `json.dumps(exc.details)` استخراج می‌شود (قالب `"retryDelay": "17s"`)، نه از هدر. 429 فقط وقتی `quota` است که `PerDay` یا «per day» در blob باشد؛ وگرنه `rate_limit`. 408/504 ← `timeout`، 503 ← `overloaded` (با retry_after)، بقیه‌ی ≥500 ← `server`، 400/404 ← `bad_request`.
- `_user_parts`: رشته ← یک `Part(text)`؛ لیست ← هر آیتم: `text`، `image_url` و `input_audio`. تصویر **فقط** data URL پذیرفته می‌شود؛ regex `data:(.+?);base64,(.*)` با `re.S` و در غیر این صورت `LLMError("bad_request", "only data: URLs are supported for images")`. صدا به `Part.from_bytes` با `mime_type=f"audio/{format or 'mp3'}"` تبدیل می‌شود. آیتم با type ناشناخته بی‌صدا رد می‌شود.
- `to_gemini(messages)` سیستم‌پرامپت‌ها را با `"\n\n"` به هم می‌چسباند (یا `None`) و بقیه را به `contents` تبدیل می‌کند. نکته‌ی کلیدی: پیام‌های `tool` و `user` پشت‌سرهم در **یک** نوبت `user` ادغام می‌شوند (`pending` + `flush`)، چون Gemini نقش `tool` جدا ندارد و پاسخ ابزار باید `function_response` داخل نوبت کاربر باشد.
- پاسخ ابزار: `Part.from_function_response(name=..., response={"result": content})`؛ نام تابع از نگاشت `call_names` (id ← name) می‌آید که از `tool_calls` پیام‌های assistant قبل پر شده، با fallback به فیلد `name` پیام.
- پیام assistant: اگر `provider_data.gemini_parts` موجود باشد، اجزا **عیناً** بازسازی می‌شوند (متن/`thought`، `function_call` با `id`، و `thought_signature` که از base64 دیکد می‌شود) تا امضا سر جای خودش برگردد. اگر نباشد (تاریخچه از provider دیگر)، متن + یک `function_call` به‌ازای هر tool call ساخته و امضای skip روی اولی گذاشته می‌شود.
- `to_gemini_tools` هر function را به `FunctionDeclaration(name, description, parameters_json_schema=...)` تبدیل و در یک `Tool` می‌پیچد؛ ورودی خالی ← `None`.
- `build_config`: `max_tokens` به `max_output_tokens` تغییر نام می‌دهد، `thinking_level` را pop می‌کند و به `ThinkingConfig(thinking_level=...)` تبدیل می‌کند. هر پارامتر ناشناخته‌ای که pydantic رد کند به `LLMError("bad_request", "invalid Gemini params: ...")` تبدیل می‌شود — همان جایی که `blocked_params` جلوی شکستن را می‌گیرد.
- `client()` تایم‌اوت را **میلی‌ثانیه** می‌خواهد: `HttpOptions(timeout=int(timeout * 1000))`.
- در `chat`، `prompt_feedback.block_reason` ← `content_filter` با متن `blocked: ...`؛ نبودِ candidate یا content ← `content_filter` با `empty response: <finish_reason>` (یا `NO_CANDIDATES`).
- پارس پاسخ: هر `function_call` یک `ToolCall` می‌شود و اگر `fc.id` خالی باشد `call_{uuid4().hex[:12]}` ساخته می‌شود. متنِ غیر-thought به `text` خروجی می‌چسبد؛ متن thought فقط در `gemini_parts` می‌ماند. امضا base64-encode می‌شود. usage از `usage_metadata`: `prompt_token_count`، `candidates_token_count`، `thoughts_token_count`، `cached_content_token_count`.
- `raw=resp.model_dump(mode="json", exclude_none=True)`.

**`apps/llm/router.py`** — تنها نقطه‌ی تماس با آداپترها:
- `ADAPTERS = {"openai_compat": ..., "gemini": ...}` نگاشت `Provider.kind` به نمونه‌ی آداپتر؛ تست‌ها با `monkeypatch.setitem` همین دیکشنری را جایگزین می‌کنند. `sleep = time.sleep` هم به همین دلیل متغیر ماژول است.
- `_STICKY` دیکشنری سطح‌ماژول با کلید `(str(run_id), agent, step.order)` است — در حافظه، نه دیتابیس؛ ری‌استارت پروسه فقط کش را از دست می‌دهد.
- `_candidate_keys(step, profile, sticky_id)`: ابتدا `StepKey`های گام به ترتیب `order`؛ کوئری روی `ApiKey` فیلتر provider مدل، حذف `DISABLED`، محدود به همان کلیدهای صریح اگر وجود دارند، و `cooldown_until` خالی یا گذشته. با `Count("calls", filter=created_at >= now-60s)` ستون `recent` اضافه می‌شود. برای `smart` مرتب‌سازی سه‌کلیدی `(recent, fail_count, last_used_at or EPOCH)` است و بعد یک مرتب‌سازی **پایدار** روی `k.pk != sticky_id` کلید چسبنده را به صدر می‌آورد بدون اینکه ترتیب بقیه به‌هم بخورد. برای `ordered` با کلید صریح، ترتیب از `explicit.index` می‌آید؛ وگرنه `(priority, pk)`.
- `effort_params(model, effort)`: effort خالی ← `{}`؛ اگر مقدار در `effort_overrides` باشد همان دیکشنری کپی می‌شود (کل قالب را جایگزین می‌کند، مثلاً `none` ← `{"extra_body": {"thinking": {"type": "disabled"}}}`)؛ وگرنه `_subst` روی `effort_template` با جای‌گذاری بازگشتی `{effort}` در رشته/دیکشنری/لیست. مدل بدون قالب ← `{}` و effort بی‌اثر.
- `_merge` ادغام سطحی است **به‌جز** `extra_body` که یک سطح عمیق‌تر ادغام می‌شود؛ بدون این استثنا، پارامتر تماس کل `extra_body` مدل (مثل `thinking`) را دور می‌ریخت.
- `_final_params(step, extra, effort)`: `effort_params` با `effort` تماس و در نبودش `step.effort` ← ادغام با `default_params` ← ادغام با `step.params` و `extra` ← حذف هر نام در `blocked_params`. ترتیب مهم است: پارامتر تماس برنده است.
- `_cost(model, usage)`: اگر `price_in_per_m` یا `price_out_per_m` `None` باشد `None` برمی‌گرداند (نه صفر) تا «قیمت نامعلوم» از «رایگان» تفکیک شود. فرمول: `(in*price_in + (out+reasoning)*price_out) / 1_000_000` با `Decimal`.
- `redact(messages)`: `provider_data` را حذف می‌کند، رشته‌های بلندتر از ۵۰٬۰۰۰ کاراکتر را می‌برد و `…[+N chars]` می‌گذارد، و بایت تصویر/صوت را با `[image N chars]` / `[audio N chars]` (با حفظ `format`) جایگزین می‌کند. این نسخه **یک‌بار** قبل از حلقه ساخته می‌شود و در `request` همه‌ی تلاش‌ها استفاده می‌شود.
- `_apply_key_effects(key, err, action)`: `last_error` را تا ۵۰۰ کاراکتر می‌نویسد، `fail_count` را یکی زیاد می‌کند، برای `disable_key` وضعیت را `disabled` می‌کند و برای kindهای داخل `DEFAULT_COOLDOWNS` وضعیت را `cooldown` با `cooldown_until = now + (retry_after or پیش‌فرض)`.
- `generate(profile_slug, messages, *, tools, params, run_id, agent, effort)`: اول `enforce_budget(run_id)` (اگر `run_id` داده شده)، بعد `Profile` فعال با slug، بعد گام‌هایی که هم مدل و هم providerشان `is_active` است با `select_related("model__provider")`.
- حلقه‌ی گام‌ها: کلید چسبنده از `_STICKY` خوانده می‌شود؛ گامی که هیچ کلید قابل‌استفاده‌ای ندارد با `{"step", "model", "skipped": "no_usable_key"}` در `attempts` ثبت و **رد** می‌شود (نه خطا).
- حلقه‌ی کلیدها با شمارنده‌ی سراسری `n` کار می‌کند که با `profile.max_attempts` مقایسه می‌شود؛ عبور از سقف ← `AllAttemptsFailed(attempts)`. هر تلاش `base` مشترکی دارد: `run_id`، `agent`، `profile`، `step_order`، `model`، `key`، `attempt=n`، `params`، `effort`، و `request={"messages": safe_request, "tools": tools}`.
- روی `LLMError`: اکشن از `decide_action(step.on_error, err)`؛ اگر `retry_same` بود و `same >= step.max_retries_same`، به `next_model` ارتقا می‌یابد. ردیف `LLMCall` با `ok=False`، `error_kind`، `http_status`، `error_message[:2000]`، `action` و `latency_ms` نوشته می‌شود. `fail` بلافاصله همان استثنا را بالا می‌دهد (بدون ثبت اثر روی کلید). `retry_same` شمارنده‌ی `same` را زیاد می‌کند و `sleep(min(2**same, 10))` می‌خوابد؛ `next_key`/`disable_key` ایندکس کلید را جلو می‌برد و `same` را صفر می‌کند؛ `next_model` از حلقه بیرون می‌زند.
- روی موفقیت: `LLMCall` با `ok=True`، چهار شمارنده‌ی توکن، `cost_usd`، `response=result.raw` و latency؛ سپس کلید چسبنده ثبت می‌شود، `last_used_at` به‌روز، `fail_count = 0` و اگر در cooldown بود به `ok` برمی‌گردد. `result.call_id` پر و نتیجه برگردانده می‌شود.
- اگر همه‌ی گام‌ها بدون موفقیت تمام شوند، `AllAttemptsFailed(attempts)` بالا می‌رود.

### تست‌ها (مشخصات اجرایی رفتار)
**`tests/test_llm_router.py`** — همه با `pytest.mark.django_db`. کلاس `Scripted` آداپتر جعلی است: خروجی‌ها با کلید `(model_id, key_label)` نگاشت شده‌اند و هر بار از لیست مصرف می‌شوند؛ یک `Exception` در لیست یعنی «این بار پرتاب کن»، یک رشته یعنی متن پاسخ موفق (با `Usage(10, 5)`). چون `Fernet` غیرقطعی است، کلید را نمی‌شود با `filter(secret=...)` در SQL پیدا کرد؛ `Scripted` ناچار کلیدهای provider را decrypt می‌کند و برچسب را با مقایسه‌ی `secret` پیدا می‌کند. fixture با `seed_models`، `monkeypatch` روی `router.sleep`، دو کلید Gemini (`g1` priority 1، `g2` priority 2)، یک کلید DeepSeek (`d1`) و `web_cleaner` روی `ordered` کار می‌کند. ثابت‌ها: `M35 = gemini-3.5-flash-lite`، `M31 = gemini-3.1-flash-lite`، `DS = deepseek-flash`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_rate_limit_rotates_key_and_sets_cooldown` | 429 با `retry_after=9` روی `g1` به `g2` می‌رود؛ `g1` وضعیت `cooldown` با `cooldown_until` می‌گیرد و دقیقاً یک `LLMCall` ناموفق با `action="next_key"` ثبت می‌شود. |
| `test_503_goes_to_next_model` | `overloaded` همان کلید را رها می‌کند و مدل بعدی (`M31`) با `g1` جواب می‌دهد. |
| `test_per_step_override_beats_default` | `on_error={"429": "next_model"}` پیش‌فرض `next_key` را می‌شکند؛ چون `g1` در cooldown است، مدل دوم با `g2` سرو می‌شود. |
| `test_server_error_retries_same_then_next_model` | دو `500` پشت‌سرهم روی `(M35, g1)` و بعد موفقیت روی `M31` — یعنی `retry_same` تا سقف `max_retries_same` تکرار و بعد مدل عوض می‌شود. |
| `test_auth_disables_key` | `401` کلید `g1` را `disabled` می‌کند و تماس با `g2` ادامه می‌یابد. |
| `test_bad_request_fails_fast` | `400` بلافاصله `LLMError` می‌دهد و فقط **یک** ردیف `LLMCall` ساخته می‌شود. |
| `test_step_without_keys_is_skipped_and_all_fail_raises` | با غیرفعال‌کردن کلیدهای Gemini، گام‌ها با `skipped="no_usable_key"` رد می‌شوند، فقط DeepSeek صدا زده می‌شود و در نهایت `AllAttemptsFailed` با فهرست تلاش‌ها می‌آید. |
| `test_blocked_params_are_stripped_and_tokens_logged` | با `params={"temperature": 0.2, "max_tokens": 100}`، آداپتر فقط `{"max_tokens": 100}` می‌بیند (temperature برای 3.5 blocked است) و ردیف `LLMCall` توکن ۱۰/۵ و `agent="t"` را ثبت می‌کند. |
| `test_smart_strategy_prefers_least_recently_used` | دو تماس پیاپی بین `g1` و `g2` می‌چرخند، نه همیشه `g1`. |
| `test_secret_is_encrypted_at_rest` | ستون خام `secret` در DB با مقدار اصلی یکی نیست و «SECRET» در آن نیست؛ خواندن از ORM مقدار اصلی و `masked == "AIza…56"` می‌دهد. |
| `test_smart_keys_are_sticky_per_run_and_agent_for_prompt_caching` | چهار تماس با `run_id` و `agent="builder:s1"` فقط یک کلید می‌گیرند (کش پرامپت می‌شکند اگر عوض شود)؛ `builder:s2` روی همان run به کلید دیگری پخش می‌شود. |
| `test_sticky_key_is_dropped_when_it_goes_into_cooldown` | کلید چسبنده که 429 می‌گیرد رها می‌شود و تماس بعدی به کلید جدید می‌چسبد. |
| `test_effort_is_free_text_and_translated_per_model_template` | `high` روی Gemini ← `{"thinking_level": "high"}`؛ `xhigh` روی Claude ← `{"reasoning_effort": "xhigh"}`؛ `max` روی DeepSeek ← `reasoning_effort` به‌همراه `extra_body.thinking.type=enabled`؛ `none` روی DeepSeek کل قالب را با `thinking.type=disabled` جایگزین می‌کند. |
| `test_empty_effort_sends_nothing_and_unknown_knob_is_ignored` | effort خالی هیچ پارامتری نمی‌فرستد و مدل با `effort_template={}` هم effort را بی‌خطا نادیده می‌گیرد. |
| `test_explicit_params_and_per_call_effort_win_and_extra_body_merges` | `effort="max"` در تماس بر `step.effort` می‌چربد، `max_tokens` تماس می‌ماند و `extra_body` تماس با `extra_body` مدل (`thinking`) یکی می‌شود؛ `temperature` روی Gemini حذف می‌شود. |
| `test_effort_reaches_the_adapter_and_is_logged` | `step.effort="high"` به آداپتر می‌رسد و `LLMCall.effort` هم `high` ثبت می‌شود. |

**`tests/test_llm_adapters.py`** — بدون دیتابیس؛ پاسخ‌های SDK با `SimpleNamespace`/`model_validate` جعل و `client` آداپتر monkeypatch می‌شود.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_openai_error_mapping` | هدر `retry-after: 7` ← `retry_after=7.0`؛ متن «quota» روی 429 ← `quota`؛ 401 ← `auth`؛ 503 ← `overloaded`؛ 500 ← `server`؛ 400 ← `bad_request`؛ `APITimeoutError` ← `timeout` (نه `network`)؛ `APIConnectionError` ← `network`. |
| `test_decide_action_priority` | `{}` ← `next_model`؛ `{"overloaded": ...}` برنده‌ی پیش‌فرض است؛ `{"503": ...}` بر `{"overloaded": ...}` اولویت دارد. |
| `test_openai_adapter_parses_tool_calls_and_usage` | tool call به `ToolCall("fs_read", {"path": "a.html"})` تبدیل می‌شود؛ usage دقیقاً `(11, 7, 3, 5)` است؛ `reasoning_content` تاریخچه برای DeepSeek echo می‌شود و `provider_data` در پیام ارسالی نیست؛ `reasoning_content` پاسخ داخل `assistant_message.provider_data` می‌نشیند و `clean_messages` دوباره پاکش می‌کند. |
| `test_gemini_error_mapping` | `quotaId: GenerateRequestsPerDay` ← `quota`؛ `retryDelay: "17s"` ← `retry_after=17.0`؛ 503 ← `overloaded`؛ 403 ← `auth`؛ `httpx.ReadTimeout` ← `timeout`. |
| `test_gemini_history_conversion_and_signature_roundtrip` | سیستم‌پرامپت جدا می‌شود؛ نقش‌ها `[user, model, user]` می‌شوند (پیام tool و پیام چندرسانه‌ای در یک نوبت ادغام شده‌اند)؛ امضای `b"SIG123"` عیناً برمی‌گردد؛ `function_response.name == "fs_read"` و `inline_data.mime_type == "image/png"`. |
| `test_gemini_foreign_history_gets_skip_signature` | تاریخچه‌ی بدون `gemini_parts` روی اولین function call امضای `SKIP_SIGNATURE` می‌گیرد. |
| `test_gemini_chat_parses_response` | tool call و usage `(10, 3, 2, 1)` درست پارس می‌شوند؛ `max_tokens=99` به `config.max_output_tokens` می‌رسد؛ امضا در `gemini_parts` ذخیره می‌شود و تبدیل دوم همان امضا را بازمی‌گرداند. |
| `test_gemini_block_reason_is_content_filter` | `prompt_feedback.block_reason="SAFETY"` به `LLMError(kind="content_filter")` تبدیل می‌شود. |
| `test_audio_part_and_redaction` | `input_audio` با `format="mp3"` به `inline_data.mime_type == "audio/mp3"` می‌رسد و `redact` داده را با رشته‌ی `[audio...` جایگزین می‌کند (base64 اصلی در خروجی نیست). |

## معیار پذیرش
- [ ] هر دو فایل تست سبز (از جمله «کلید چسبنده» و «رها شدن کلید چسبنده بعد از cooldown»).
- [ ] **روی ماشین خودت:** با یک کلید Gemini واقعی، `generate('transcript', [{'role':'user','content':'سلام'}])` جواب بدهد و یک ردیف `LLMCall` با توکن‌های غیرصفر ثبت شود.
- [ ] **روی ماشین خودت:** یک حلقه‌ی ایجنت چندنوبتی با Gemini یا DeepSeek اجرا کن و `cached_tokens` را در تایم‌لاین ببین؛ از نوبت دوم باید غیرصفر شود.
- [ ] **روی ماشین خودت:** یک کلید عمداً غلط بگذار؛ کلید `disabled` شود و تماس با کلید بعدی ادامه یابد.
- [ ] **روی ماشین خودت:** `base_url` و کلید Claude را بگذار و یک تماس بزن؛ اگر endpoint شما پارامتر ناشناسی را رد کرد، همان را در `LLMModel.blocked_params` بگذار.

## دام‌ها
- نام فیلد مصرف در SDK جدید Gemini: `candidates_token_count` و `thoughts_token_count` (در پاسخ)؛ در تست‌ها ثابت شده‌اند.
- کولداون کلید بین گام‌ها مشترک است: کلیدی که برای یک مدل 429 گرفت، مدل بعدیِ همان provider را هم از آن کلید نمی‌گیرد.
- `max_attempts` پروفایل سقف کل تلاش‌هاست؛ بعد از آن `AllAttemptsFailed` با فهرست تلاش‌ها پرتاب می‌شود.

## یادداشت
`enforce_budget` (سقف توکن هر Run) داخل `router.py` هست و فقط وقتی `run_id` داده شود، با import تنبل از `apps.workflows.models.Run` کار می‌کند؛ تا فاز ۴ که `Run` وجود ندارد، تماس‌ها بدون `run_id` هستند و این مسیر اجرا نمی‌شود. تست و جزئیاتش در فاز ۹ است.
