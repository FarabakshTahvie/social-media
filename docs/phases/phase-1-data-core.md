# فاز ۱ — هسته‌ی داده: مدل‌ها، کلیدها، سید

**هدف:** جدول‌هایی که «مدل‌ها، کلیدها و ترتیب fallback» را نگه می‌دارند، با کلیدهای رمزنگاری‌شده، ادمین و سید اولیه‌ی همه‌ی مدل‌ها (بدون کلید).
**پیش‌نیاز:** فاز ۰ سبز.

## طراحی
| جدول | کار |
| --- | --- |
| `Provider` | نوع (`openai_compat` یا `gemini`) و `base_url`. برای Claude و DeepSeek آدرس را شما می‌گذارید. فلگ `echo_reasoning_content` برای DeepSeek. |
| `ApiKey` | کلید رمزنگاری‌شده، برچسب، `priority`، وضعیت (`ok/cooldown/disabled`)، `cooldown_until`، آخرین خطا |
| `LLMModel` | `model_id` (دقیقاً همان که به API می‌رود)، vision/tools/json، قیمت، `blocked_params`، `default_params`، **`effort_template` / `effort_overrides` / `effort_choices`** |
| `Profile` | نقش با نام ثابت و `key_strategy` (`ordered` / `smart`) و `max_attempts` |
| `ProfileStep` | یک مدل در پروفایل، ترتیب، قانون خطا (`on_error` JSON)، **`effort` (متن آزاد)**، `max_retries_same`، `timeout_s` |
| `StepKey` | کلیدهای مجاز یک گام با ترتیب؛ خالی یعنی همه‌ی کلیدهای provider |
| `LLMCall` | هر تلاش: مدل، کلید، توکن‌ها (ورودی/خروجی/reasoning/cache)، تاخیر، خطا، اکشن fallback، request و response |
| `ServiceKey` | کلید Tavily/Firecrawl: فقط ترتیب و وضعیت، بدون سوئیچ مدل |

قاعده‌ها: اگر یک provider هیچ کلید قابل‌استفاده‌ای نداشته باشد، گام‌های آن **رد می‌شوند** (نه خطا). پس پروفایلی که گام Claude دارد ولی هنوز کلید Claude ثبت نشده، بی‌صدا به گام بعد می‌رود.

## وظایف
1. `apps/core/crypto.py`: فیلد رمزنگاری Fernet و `mask()`.
2. مدل‌های `apps/llm/models.py` و `apps/services/models.py`.
3. `makemigrations llm services` و `migrate`.
4. ادمین برای همه‌ی مدل‌ها (کلید فقط `masked`، پروفایل با inline گام‌ها).
5. `apps/llm/seed.py` و دستور `seed_models` (idempotent؛ ویرایش‌های شما را بازنویسی نمی‌کند مگر با `--force`؛ providerها هرگز بازنویسی نمی‌شوند).
6. تست‌های این فاز.

## فایل‌های پیاده‌سازی

**`apps/core/crypto.py`** — `_fernet()` کلید را از `settings.FIELD_ENCRYPTION_KEY` می‌خواند و اگر خالی باشد `RuntimeError` («FIELD_ENCRYPTION_KEY is empty») می‌دهد؛ نبودِ کلید فقط اولین خواندن/نوشتنِ راز را می‌شکند، نه import را.
- `EncryptedTextField` (زیرکلاس `TextField`): `get_prep_value` غیرخالی را رمز می‌کند (DB ciphertext، پایتون plaintext)، `from_db_value` رمزگشایی؛ مقدار خالی/`None` دست‌نخورده رد می‌شود. `InvalidToken` (کلید عوض شده) به `ValueError` («cannot decrypt secret: wrong FIELD_ENCRYPTION_KEY?») تبدیل می‌شود.
- `mask(secret)`: خالی → خالی؛ طول ≤ ۸ → «•» به تعداد کاراکترها؛ وگرنه ۴ اول + «…» + ۲ آخر (`AIza…yZ`).

**`apps/llm/models.py`** — هفت مدل.
- `Provider`: `slug` یکتا، `kind`، `base_url` (فقط openai_compat)، `echo_reasoning_content` پیش‌فرض `False`، `is_active`.
- `ApiKey`: `secret` رمزنگاری‌شده؛ `priority` پیش‌فرض ۱۰۰ و **کمتر = زودتر** در ordered؛ `status` پیش‌فرض `ok`؛ `cooldown_until`، `fail_count`، `last_error`، `last_used_at`؛ ترتیب `provider, priority, id`؛ پراپرتی `masked`.
- `LLMModel`: `model_id` رشته‌ی دقیقِ ارسالی به API (نه slug)؛ `supports_vision` پیش‌فرض `False` ولی `supports_tools`/`supports_json` `True`؛ قیمت‌ها دسیمال ۱۰٫۴ و nullable؛ `blocked_params` (پیش‌فرض خالی) پارامترهایی که قبل از ارسال حذف می‌شوند؛ `default_params`.
- سه فیلد effort «داده»‌اند نه کد، چون تبدیل مقدار به پارامتر API بین providerها فرق دارد: `effort_template` با جای‌نگهدار `{effort}` (خالی = مدل knob ندارد)، `effort_overrides` برای یک مقدار خاص (مثل `none`)، `effort_choices` فقط پیشنهاد datalist — هر متن دیگری هم پذیرفته می‌شود. مقدار effort روی `ProfileStep` متن آزاد است.
- `Profile`: `slug` یکتا، `key_strategy` پیش‌فرض `smart`، `max_attempts` پیش‌فرض ۸.
- `ProfileStep`: `order`، FK `model`، M2M `keys` با `through="StepKey"` و `blank=True` (خالی = همه‌ی کلیدهای provider)، `on_error` JSON مثل `{"503": "next_model", "rate_limit": "next_key"}`، `effort` (`max_length=20`، خالی = پیش‌فرض مدل)، `params`، `max_retries_same` پیش‌فرض ۱، `timeout_s` پیش‌فرض ۱۲۰؛ قید `uniq_step_order` روی `(profile, order)`.
- `StepKey`: واسط با `order` (پیش‌فرض ۰) و قید `uniq_step_key` روی `(step, key)`.
- `LLMCall`: منبع حقیقت پنل. `run_id` یک `UUIDField` nullable و index‌دار است، **نه FK** — همین `LLMCall` را از اپ workflows جدا نگه می‌دارد و بعداً چت آزمایشگاه هم می‌تواند شناسه‌ی گفتگو را همان‌جا بگذارد. `agent`، `profile` (رشته)، `step_order`، `attempt` (۱)، `ok` (پیش‌فرض `False`)، `error_kind`، `http_status`، `error_message`، `effort`، `action`، `latency_ms`، چهار شمارنده‌ی `input/output/reasoning/cached`، `cost_usd` (۱۲٫۶)، `params`/`request`/`response` JSON؛ `model` و `key` با `SET_NULL`؛ ترتیب `-id`.

**`apps/services/models.py`** — `ServiceKey`: `service` (`tavily`/`firecrawl`)، `secret` رمزنگاری‌شده، `priority` پیش‌فرض ۱۰۰، `status`، `cooldown_until`، `fail_count`، `last_error`، `last_used_at`، `calls_total`؛ فقط چرخش کلید، بدون سوئیچ مدل؛ ترتیب `service, priority, id`.

**`apps/llm/seed.py`** — داده‌ی اولیه، بدون هیچ کلیدی.
- providerها: `gemini` (kind `gemini`، `base_url` خالی)، `deepseek` (openai_compat، `https://api.deepseek.com`، `echo_reasoning_content=True`)، `claude` (openai_compat، `base_url` خالی — در پنل بگذارید).
- `NO_SAMPLING` = `temperature`, `top_p`, `top_k`؛ Gemini 3.5+ ردشان می‌کند و gateway قبل از ارسال حذفشان می‌کند.
- `GEMINI_EFFORT` (`thinking_level`، گزینه‌های `minimal/low/medium/high`)؛ `DEEPSEEK_EFFORT` (`reasoning_effort` + `extra_body.thinking.type=enabled`، override برای `none` → `disabled`، گزینه‌های `none/low/high/max`؛ سرور minimal→low و medium/xhigh→high)؛ `CLAUDE_EFFORT` (`reasoning_effort`، `low/medium/high/xhigh/max` — نام پارامتر به gateway شما بستگی دارد و template باید ویرایش شود).
- شش مدل: `gemini-3-5-flash-lite`، `gemini-3-1-flash-lite`، `gemini-3-6-flash` (هر سه vision؛ اولی و سومی `blocked_params=NO_SAMPLING`)، `deepseek-flash`، `claude-sonnet-5-5` و `claude-haiku-5-5` (vision).
- نُه پروفایل: `chat` smart [3-5-flash-lite, deepseek-flash]، `transcript` smart [3-5]، `web_cleaner` smart [3-5, 3-1, deepseek]، `search_agent` smart [haiku, deepseek]، `orchestrator` ordered [sonnet, 3-6]، `builder` ordered [haiku, deepseek]، `skill_author` ordered [sonnet, 3-6]، `image_query` smart [3-5, deepseek]، `vision` smart [3-5, 3-1].
- effortها عمداً خالی (= پیش‌فرض مدل) تا روی درگاهی که پارامتر را رد می‌کند نشکند؛ پیشنهاد بعد از تأیید: cleaner/transcript low، builder medium، orchestrator high.

**`apps/llm/management/commands/seed_models.py`** — `seed_models` با فلگ `--force`، کل بدنه در `transaction.atomic`.
- providerها `get_or_create` روی `slug` و **هرگز** به‌روزرسانی نمی‌شوند، حتی با `--force`.
- مدل‌ها بدون `--force` فقط `get_or_create` (ویرایش ادمین می‌ماند)؛ با `--force` `update_or_create` و بازگشت به مقدار سید.
- گام‌ها **فقط** وقتی پروفایل تازه ساخته شده یا `--force` داده شده حذف و بازسازی می‌شوند؛ هر ورودی یا slug مدل است یا تاپل `(slug, effort)` و `order` از ۱ شروع می‌شود. پایان کار یک خط خلاصه با تعداد provider/model/profile چاپ می‌کند.

**`apps/llm/admin.py` و `apps/services/admin.py`** — `ApiKeyAdmin` ستون `masked` را نشان می‌دهد (نه `secret`)، فیلتر provider/status دارد و `last_error`/`last_used_at`/`fail_count` را readonly می‌گذارد. `ProfileAdmin` گام‌ها را با `ProfileStepInline` (StackedInline، `extra=0`، `show_change_link=True`) دارد و `ProfileStepAdmin` هم `StepKeyInline` (TabularInline، `extra=0`)؛ `LLMCallAdmin` روی `ok`/`profile`/`error_kind` فیلتر می‌شود و `ServiceKeyAdmin` ستون `calls_total` دارد.

## تست‌ها
**`tests/test_phase1_core.py`** — همه با `pytestmark = pytest.mark.django_db`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_secret_is_encrypted_at_rest_and_masked` | ستون `secret` جدول `llm_apikey` با `connection.cursor()` خام خوانده می‌شود: نه متن اصلی است نه زیررشته‌ی `SECRET` دارد؛ ولی مدل بازخوانی‌شده plaintext کامل و `masked` برابر `AIza…56` می‌دهد. |
| `test_seed_is_idempotent_and_never_creates_keys` | اجرای دوباره‌ی `seed_models` هیچ‌کدام از چهار شمارش Provider/LLMModel/Profile/ProfileStep را عوض نمی‌کند و `ApiKey` صفر می‌ماند. |
| `test_seed_keeps_user_edits_unless_forced` | تغییر `model_id` و `base_url` بعد از سید می‌ماند؛ با `--force` فقط `model_id` برمی‌گردد و `base_url` provider **باز هم** تغییر نمی‌کند. |
| `test_seeded_profiles_match_the_plan` | ترتیب گام‌های `web_cleaner` دقیقاً `gemini-3-5-flash-lite, gemini-3-1-flash-lite, deepseek-flash` و `transcript` تک‌گام است. |

## معیار پذیرش
- [ ] `seed_models` دوبار اجرا شود → تعداد ردیف‌ها تغییر نکند، و `ApiKey` هیچ‌وقت ساخته نشود.
- [ ] ستون `secret` در دیتابیس متن خام ندارد (تست بالا) و در ادمین فقط `AIza…23` دیده می‌شود.
- [ ] پروفایل `web_cleaner` دقیقاً این ترتیب را دارد: gemini-3.5-flash-lite ← gemini-3.1-flash-lite ← deepseek-flash.
- [ ] ویرایش `model_id` و `base_url` در ادمین با اجرای دوباره‌ی سید از بین نمی‌رود.

## نکته‌ها
- **هرگز** `ApiKey.objects.filter(secret=...)` ننویس؛ Fernet هر بار خروجی متفاوت می‌دهد. برای پیدا کردن کلید از `id` یا `label` استفاده کن.
- `blocked_params`: Gemini 3.5 Flash-Lite و 3.6 Flash پارامترهای `temperature`، `top_p`، `top_k` را قبول نمی‌کنند؛ در سید برای آن‌ها گذاشته شده و Gateway قبل از ارسال حذفشان می‌کند.
- `model_id` دیپ‌سیک: مستندات رسمی جدید `deepseek-flash` می‌گوید و `deepseek-v4-flash` را هم پذیرفته‌شده می‌داند. قبل از تکیه با کلید خودت امتحان کن؛ اگر فرق داشت فقط در ادمین عوض کن.
- مدل‌های Claude در سید با `base_url` خالی آمده‌اند؛ آدرس را خودتان در ادمین یا پنل بگذارید.
