# فاز ۲۳ — رونویسی با API اختصاصی (Whisper و مشابه: `POST /v1/audio/transcriptions`)

**هدف:** علاوه بر حالت فعلی (مدل چندرسانه‌ای مثل Gemini که صوت را داخل پیام چت می‌گیرد)، بشود مدل‌های رونویسی با endpoint اختصاصی (`whisper-1`، `gpt-4o-transcribe`، Groq و هر gateway سازگار با OpenAI) را هم در پروفایل `transcript` گذاشت؛ به‌عنوان گام اول، گام fallback، یا تنها گام. بقیه‌ی سیستم (`transcribe_audio`، ابزار `transcribe_audio` در Orchestrator، گراف `transcript`) بدون تغییر کار می‌کند.
**پیش‌نیاز:** فازهای ۰ تا ۲۲ سبز.
**وضعیت سند:** پیش‌نویس مرجع، اجرا نشده. بخش «ابهام‌ها» را روی gateway خودت قطعی کن و نتیجه را در `STATUS.md` بنویس.

## چرا تا امروز نمی‌شد

- `transcribe_audio` ← `generate_model("transcript")` ← `router.generate` ← `OpenAICompatAdapter.chat` ← `chat.completions.create`. در این مسیر صوت فقط به‌شکل part `input_audio` داخل پیام چت می‌رود؛ این را فقط مدل‌های چندرسانه‌ای می‌فهمند.
- Whisper یک endpoint دیگر است: آپلود فایل به‌صورت multipart روی `{base_url}/audio/transcriptions` و پاسخ `verbose_json` (متن + سگمنت‌های زمان‌دار). روی `/chat/completions` به‌جای آن خطای 400 می‌گیری.

## قواعد سخت کار (برای Claude Code؛ نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/llm/{models,admin,router,types,structured,keytest,seed}.py`، `apps/llm/adapters/{base,openai_compat}.py`، `apps/workflows/transcript.py`، `apps/panel/{chat,labels}.py`. فقط اگر تستی شکست خورد، تست مربوط را هم بخوان: `tests/{test_llm_router,test_llm_adapters,test_transcript,test_lab,test_settings_pages}.py`. چیز دیگری نخوان؛ `adapters/gemini.py` و `seed_models.py` تغییری نمی‌خواهند.
2. **دستورهای مجاز:** `uv run python manage.py makemigrations llm` (فقط **یک** migration تازه؛ اگر چیز دیگری ساخت از مسیر خارج شده‌ای)، `uv run python manage.py migrate`، `uv run python manage.py seed_models`، `make lint`، `make test`، `uv run pytest <فایل> -q`، `uv run python manage.py doctor`. `uv add` و هر تماس شبکه‌ای ممنوع است (SDK `openai` همین حالا `client.audio.transcriptions` را دارد).
3. **دست نزن به:** `adapters/gemini.py`، `apps/workflows/tools_inputs.py`، `graphs/`، قالب‌ها، `panel.js`/`panel.css`، `views.py`، `urls.py`، `settings.py`، `pyproject.toml`، `PROFILES` در `seed.py` (پروفایل `transcript` همان تک‌گام Gemini می‌ماند؛ تست فاز ۱ آن را گارد می‌کند)، `contracts.py`.
4. **ممنوع:** تابع یا endpoint جدید در روتر (`router.transcribe` نداریم؛ همه‌چیز از `router.generate`)؛ `import openai` بیرون از آداپتر و `keytest`؛ `async`؛ فیلد تازه‌ای جز `LLMModel.api`؛ تغییر `ProfileStep`؛ UI تازه برای انتخاب موتور رونویسی (انتخاب با ترتیب گام‌های پروفایل در `/panel/models/` انجام می‌شود)؛ پردازش یا تبدیل صوت در سمت سرور (ffmpeg و مشابه).
5. **تست:** فقط دو فایل بخش «تست‌ها» را بنویس. تست قدیمی که با این فاز تداخل دارد **بازنویسی شود، حذف نشود.**
6. **ابهام:** حدس نزن؛ با تست یا gateway واقعی روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قاعده‌ی ۲۵ پایین)، `docs/README.md`، `docs/architecture-agents.md` (یک بند کوتاه) و commit با پیام `phase-23: ...`.

## تصمیم‌ها

1. **فیلد `LLMModel.api`** (`chat` پیش‌فرض | `transcriptions`) تعیین می‌کند آداپتر کدام متد را صدا بزند. همه‌ی مدل‌های موجود `chat` می‌مانند.
2. **یک مسیر واحد:** `router.generate` برای گام `transcriptions` به‌جای `adapter.chat` متد `adapter.transcribe` را صدا می‌زند؛ چرخش کلید، fallback، ثبت `LLMCall`، `scrub` و بودجه دقیقاً مثل قبل کار می‌کنند.
3. **ورودی همان پیام قبلی است:** `transcribe_audio` تغییری جز یک کلید راهنما (`language`) ندارد. آداپتر رونویسی آخرین part `input_audio` را از `messages` پیدا می‌کند و بقیه‌ی پیام (دستورهای متنی، schema) را نادیده می‌گیرد.
4. **زبان** از `input_audio.language` می‌آید (کد دو یا سه‌حرفی مثل `fa`؛ غیر آن حذف می‌شود و Whisper خودش تشخیص می‌دهد). Gemini آن را نمی‌خواند و `clean_messages` قبل از ارسال به API چت آن را حذف می‌کند.
5. **گام رونویسی هرگز خطا نمی‌دهد وقتی نمی‌تواند سرویس بدهد؛ رد می‌شود** (مثل `no_usable_key`): بدون بخش صوتی ← `needs_audio`، قالب `aac` ← `unsupported_audio_format`، آداپتری که `transcribe` ندارد ← `unsupported_api`. چون `bad_request` در روتر یعنی «فوراً شکست»، استفاده از آن، fallback به Gemini را می‌کشت.
6. **خروجی دو شکل دارد:** `ChatResult.text` متن ساده‌ی رونویسی است (برای آزمایشگاه)، و فیلد جدید `ChatResult.json_text` همان رونویسی به شکل JSON `TranscriptDoc` است. `generate_model` اگر `json_text` بود آن را می‌خواند؛ پس گام Whisper در زنجیره‌ی `transcript` بی‌هیچ شاخه‌ای در `transcribe_audio` کار می‌کند.
7. **پارامترهای هر مدل داده است نه کد:** `whisper-1` با `default_params={"response_format": "verbose_json", "timestamp_granularities": ["segment"]}` سگمنت زمان‌دار می‌دهد؛ `gpt-4o-transcribe` فقط `{"response_format": "json"}` را قبول می‌کند و یک سگمنت بی‌زمان می‌دهد.
8. **توکن و هزینه:** Whisper با ثانیه حساب می‌شود نه توکن. `Usage()` صفر می‌ماند، `cost_usd` خالی است و مدت صوت در `LLMCall.response` (`duration`) می‌ماند.
9. **تست کلید:** برای مدل `transcriptions` با یک WAV ساکت یک‌ثانیه‌ای (ساخته‌شده در حافظه) انجام می‌شود.

## ۱. مدل داده: `LLMModel.api`

**`apps/llm/models.py`** — در کلاس `LLMModel`، درست بعد از خط `class LLMModel(models.Model):` (همان‌طور که `Provider` کلاس `Kind` دارد).

و بعد از فیلد `model_id`.

سپس `uv run python manage.py makemigrations llm` و `migrate`.

**`apps/llm/admin.py`** — `LLMModelAdmin.list_display`.

## ۲. توابع خالص رونویسی: `apps/llm/adapters/transcription.py` (جدید)

## ۳. `ChatResult.json_text` و `generate_model`

**`apps/llm/types.py`** — در `ChatResult` بعد از `call_id`.

**`apps/llm/structured.py`** — حلقه‌ی `generate_model` را این‌طور عوض کن (بقیه‌ی تابع دست‌نخورده).

## ۴. آداپتر OpenAI-compat: `transcribe` و پاک‌سازی راهنمای زبان

**`apps/llm/adapters/base.py`** — تابع کمکی تازه و تغییر `clean_messages`.

**`apps/llm/adapters/openai_compat.py`** — importها: `import base64` و `from apps.llm.adapters import transcription`. متد تازه در `OpenAICompatAdapter`، بعد از `chat`.

## ۵. روتر

**`apps/llm/router.py`**

importها.

دو تابع تازه، درست قبل از `generate`.

در `generate`، دو تغییر دقیق:

۱) اول حلقه‌ی `for step in steps:` و **قبل از** خط `keys = _candidate_keys(...)`.

۲) داخل `try:` تماس آداپتر، عبارت `result = ADAPTERS[step.model.provider.kind].chat(...)` (همه‌ی آرگومان‌هایش) با این یک خط جایگزین شود.

## ۶. تست کلید: `apps/llm/keytest.py` (جایگزین کامل)

## ۷. راهنمای زبان در `transcribe_audio`

**`apps/workflows/transcript.py`** — فقط part `input_audio` در `transcribe_audio`؛ کلید `language` اضافه شود (Gemini آن را نمی‌خواند، آداپتر چت آن را پاک می‌کند، آداپتر رونویسی از آن زبان را می‌گیرد).

هیچ تغییر دیگری در این فایل نیست (prompt و `generate_model` همان‌اند).

## ۸. سید، برچسب و آزمایشگاه

**`apps/llm/seed.py`** — به `PROVIDERS` (provider پروفایل‌ها دست نمی‌خورد؛ `seed_models` هرگز provider موجود را بازنویسی نمی‌کند).

و به `MODELS`.

`PROFILES` **دست نخورد**: بعد از `seed_models` مدل فقط موجود می‌شود و گام آن را کاربر از پنل اضافه می‌کند (بخش ۹).

**`apps/panel/labels.py`** — فقط توضیح `PROFILE_LABELS["transcript"]`.

**`apps/panel/chat.py`** — `capability_problem` را کامل با این جایگزین کن (پیام‌های قبلی کلمه‌به‌کلمه می‌مانند؛ مدل رونویسی فقط صوت می‌خواند و تاریخچه‌ی قدیمی را دوباره رونویسی نمی‌کند، پس هر پیامش باید صوت داشته باشد).

## ۹. نحوه‌ی استفاده (بدون هیچ کد تازه‌ای)

1. `uv run python manage.py migrate` و `uv run python manage.py seed_models` (مدل `Whisper` و provider `whisper` ساخته می‌شوند).
2. `/panel/keys/`: برای provider «Whisper» کلید بگذار. اگر gateway تو آدرس دیگری دارد، همان‌جا `base_url` را عوض کن (باید طوری باشد که `{base_url}/audio/transcriptions` درست شود؛ مثلاً `https://host/v1`). دکمه‌ی «تست» باید `OK` بدهد.
3. `/panel/models/` ← پروفایل «تبدیل صوت به متن»:
   - **Whisper به‌عنوان fallback Gemini:** «افزودن گام» ← Whisper.
   - **Whisper اول:** همان گام را با پیکان بالا ببر.
   - **فقط Whisper:** گام Gemini را حذف کن.
4. `timeout_s` گام Whisper را برای صوت‌های چند دقیقه‌ای روی ۳۰۰ بگذار (پیش‌فرض ۱۲۰).
5. مدل‌های دیگر از ادمین (`/admin/llm/llmmodel/add/`): `api=transcriptions` و:
   - `gpt-4o-transcribe` / `gpt-4o-mini-transcribe`: `default_params={"response_format": "json"}` (`verbose_json` را قبول نمی‌کنند؛ خروجی یک سگمنت بی‌زمان است).
   - Groq یا هر gateway دیگر: یک provider `openai_compat` با `base_url` خودش و `model_id` مثل `whisper-large-v3`.
6. پارامترهای اختیاری Whisper (مثل `prompt` برای واژگان تخصصی یا `temperature`) را در `ProfileStep.params` از ادمین بگذار.

## ابهام‌ها (روی gateway خودت قطعی کن و در `STATUS.md` بنویس)

1. آیا gateway مقدار `response_format=verbose_json` و `timestamp_granularities` را می‌پذیرد؟ اگر 400 داد، `default_params` مدل را در ادمین به `{"response_format": "json"}` تغییر بده؛ منطق را عوض نکن.
2. سقف حجم فایل در gateway (OpenAI: ۲۵MB). سقف آپلود پروژه ۱۸MB است و ضبط مرورگر (WAV تا ۹ دقیقه) زیر آن می‌ماند؛ اگر gateway سقف کمتری دارد، `REC_MAX_S` در `panel.js` را خودت بعداً کم کن (در این فاز دست نزن).
3. آیا `language="fa"` پذیرفته می‌شود؟ اگر نه، `ProfileStep.params={"language": ""}` را تست کن یا از ادمین آن گام را بی‌زبان بگذار.
4. کیفیت واقعی فارسی Whisper در برابر Gemini را روی یک صوت واقعی خودت بسنج.

## تست‌ها (فقط این دو فایل)

### ۱. `tests/test_transcription_api.py` (بدون دیتابیس)

### ۲. `tests/test_transcription_router.py` (با دیتابیس)

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ دقیقاً **یک** migration تازه (`llm`) ساخته شده؛ تست فاز ۱ (`transcript` تک‌گام Gemini) و `test_transcript.py` بدون تغییر سبزند.
- [ ] **روی ماشین خودت:** `migrate` + `seed_models`؛ کلید provider «Whisper» را در `/panel/keys/` بگذار و «تست» `OK` بدهد.
- [ ] **روی ماشین خودت:** در `/panel/models/` گام Whisper را به پروفایل «تبدیل صوت به متن» اضافه و اول کن؛ در `/panel/lab/` با پروفایل `transcript` یک mp3 یا wav پیوست کن؛ متن ساده برگردد و در «جزئیات» تماس، مدل Whisper و `duration` دیده شود. بدون پیوست صوتی، پیام «این مدل فقط صوت را رونویسی می‌کند» بیاید.
- [ ] **روی ماشین خودت:** از `/panel/` یک صدای ضبط‌شده با میکروفون بده؛ در روند کار `transcribe_audio` اجرا شود و سناریو از متن رونویسی ساخته شود.
- [ ] **روی ماشین خودت:** ترتیب را برگردان (Gemini اول، Whisper دوم) و کلید Gemini را موقتاً غیرفعال کن؛ رونویسی با Whisper انجام شود و اجرا نشکند.
- [ ] **روی ماشین خودت:** یک فایل `.aac` آپلود کن؛ گام Whisper رد شود (نه خطا) و Gemini جواب بدهد.
- [ ] `CLAUDE.md` قاعده‌ی ۲۵ را دارد؛ `STATUS.md` و `docs/README.md` به‌روزند.

## دام‌ها

- Whisper توکن ندارد: در صفحه‌ی مصرف توکن‌های آن صفر و هزینه‌اش خالی می‌ماند؛ فقط تعداد فراخوانی و تاخیر دیده می‌شود. چون توکن صفر است، سقف توکن هر پروژه (`token_budget`) هم آن را نمی‌شمارد.
- Whisper روی سکوت یا نویز گاهی جمله‌ی ساختگی می‌نویسد (مثلاً «ممنون که تماشا کردید»)؛ این رفتار مدل است. اگر پیش آمد، صوت را کوتاه‌تر یا تمیزتر بده.
- Whisper گوینده‌ها را جدا نمی‌کند؛ `speaker` همیشه خالی است. اگر جداسازی گوینده لازم است، Gemini را اول بگذار.
- `.aac` به endpoint رونویسی فرستاده نمی‌شود (گام رد می‌شود)؛ ضبط مرورگر در پروژه WAV است و مشکلی ندارد.
- در آزمایشگاه، مدل رونویسی تک‌نوبتی است: هر پیام باید صوت داشته باشد و فقط جدیدترین صوت رونویسی می‌شود (تاریخچه‌ی قبلی دوباره رونویسی نمی‌شود). اگر وسط زنجیره‌ی `transcript` از Gemini به Whisper fallback شود، پاسخ آزمایشگاه متن ساده است نه JSON.
- اگر بخواهی از خود `gpt-4o-transcribe` استفاده کنی و `default_params` را روی `verbose_json` نگذاشته باشی، سگمنت زمان‌دار نداری؛ رونویسی یک سگمنت بی‌زمان می‌شود.
- صدای طولانی با `timeout_s=120` ممکن است timeout شود؛ مقدار گام را در پنل بالا ببر (پیشنهاد ۳۰۰).
- مقدار `language` فقط راهنماست و اگر `ProfileStep.params` یا `default_params` مدل خودش `language` داشته باشد، آن برنده است.

## به‌روزرسانی اسناد

- **`CLAUDE.md`** — قاعده‌ی تازه:
  - **۲۵. رونویسی با API اختصاصی (Whisper و مشابه):** فقط با `LLMModel.api="transcriptions"` و از همان `router.generate` (گامش در پروفایل `transcript` کنار مدل‌های چندرسانه‌ای می‌نشیند)؛ آداپتر از `adapters/transcription.py` استفاده می‌کند. گام رونویسی که نمی‌تواند سرویس بدهد (بدون صوت، قالب `aac`، آداپتر بدون `transcribe`) **رد (skip)** می‌شود، نه خطا. زبان از `input_audio.language` می‌آید و `clean_messages` آن را از API چت حذف می‌کند. `ChatResult.json_text` را فقط آداپتر رونویسی پر می‌کند.

  و در «دام‌های شناخته‌شده»: *Whisper با ثانیه حساب می‌شود؛ توکن و هزینه‌اش صفر ثبت می‌شود. `gpt-4o-transcribe` فقط `response_format=json` می‌پذیرد.*
- **`STATUS.md`** — ردیف فاز ۲۳ (☑، با یادداشت: `LLMModel.api`، `adapters/transcription.py`، `OpenAICompatAdapter.transcribe`، `ChatResult.json_text`، skip گام رونویسی در روتر، تست کلید با WAV ساکت، تعداد تست‌ها)، «فاز جاری» و «سشن بعدی از اینجا شروع کند» و یک مورد «روی ماشین خودت (فاز ۲۳)»: *Whisper واقعی با gateway خودت را تست کن (`verbose_json`، `language=fa`، سقف حجم، کیفیت فارسی) و نتیجه‌ی ابهام‌ها را اینجا بنویس.*
- **`docs/README.md`** — ردیف جدول فازها:

  | ۲۳ | رونویسی با API اختصاصی (Whisper) | `LLMModel.api`، متد `transcribe` آداپتر، گام رونویسی در پروفایل `transcript` کنار مدل چندرسانه‌ای | [phase-23](phases/phase-23-whisper-transcription.md) |

- **`docs/architecture-agents.md`** — یک بند کوتاه (§۱۱.۷): مدل‌های `api="transcriptions"` از همان `router.generate` می‌گذرند؛ روتر برای آن‌ها `adapter.transcribe` را صدا می‌زند و گام‌های بدون صوت یا با قالب ناسازگار را رد می‌کند؛ خروجی به‌صورت `text` ساده و `json_text` (شکل `TranscriptDoc`) برمی‌گردد و `generate_model` همان را می‌خواند.
