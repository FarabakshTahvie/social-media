# فاز ۵ — ابزارهای وب، workflow پیدا کردن عکس، و دیدن تصویر

**هدف:** وب جستجو شود، صفحه فیلتر‌شده خوانده شود، تصویر **فقط از Firecrawl و با query** پیدا و امن دانلود شود (در یک workflow مستقل `image_finder`)، و در صورت نیاز تصویر دیده شود، بدون اینکه بایت تصویر وارد prompt یا state شود.
**پیش‌نیاز:** فاز ۴.

## طراحی
- **کلید سرویس‌ها:** `with_service_key(service, fn)`؛ روی `rate_limit/quota` کلید را cooldown می‌کند و کلید بعدی را می‌گیرد، روی `auth` غیرفعالش می‌کند، خطاهای دیگر را بالا می‌دهد. اگر هیچ کلیدی نماند `NoKeyAvailable`.
- **ابزارها** (همه متن برمی‌گردانند):
  - `web_search` (Tavily): عنوان، URL، snippet.
  - `read_page` (Firecrawl scrape → پروفایل `web_cleaner` → `PageDigest` JSON): فقط فکت‌های مرتبط با هدف؛ صفحه‌ی خام هرگز به ایجنت نمی‌رسد.
  - `image_search` (Firecrawl با `sources=['images']`): فهرست کاندیدا با id موقت (`c1`…)، اندازه و صفحه‌ی منبع؛ **بدون پیکسل**. برای HD می‌شود `imagesize:1920x1080` را به query افزود.
  - `asset_download`: کاندیدا ← دانلود امن ← `Asset` با `asset_id`.
  - `look(target, question)`: یک مدل vision (پروفایل `vision`) تصویر را می‌بیند و **متن** جواب می‌دهد؛ ارزان و بی‌اثر روی کانتکست ایجنت.
  - `view_image(target)`: پیکسل‌ها فقط برای **یک نوبت** به خود ایجنت (اگر مدلش vision دارد) داده می‌شود. این کش پرامپت را خراب نمی‌کند: تصویر همیشه **آخرین پیام** است، پس پیشوند قبل از آن در نوبت بعد هم دقیقاً یکی است؛ فقط خود پیام تصویر (که عمداً حذف می‌شود) از کش می‌افتد. هزینه‌ی واقعی = توکن تصویر (۱۰۲۴px) فقط همان یک نوبت.
- **دانلود امن (`register_image`):** فقط http/https؛ میزبان نباید به IP خصوصی/loopback/link-local resolve شود (هر ریدایرکت هم دوباره چک می‌شود)؛ سقف ۱۵MB؛ فقط content-type تصویر؛ Pillow تایید می‌کند و دوباره‌کدگذاری می‌کند (چرخش EXIF، سقف ۲۴۰۰px، JPEG یا PNG شفاف)؛ `sha256` برای حذف تکراری (همان عکس = همان `asset_id`).
- **فراداده‌ی متنی برای ایجنت‌های بدون vision:** ابعاد، aspect، رنگ غالب، روشنایی کلی و روشنایی سه‌یک بالا/پایین (`lum_top/lum_bottom`) تا Builder بدون دیدن عکس درباره‌ی کنتراست متن تصمیم بگیرد.
- **خروجی ساختاریافته:** `generate_model(profile, messages, Schema)`: schema در prompt، حذف fence، validate با pydantic، و حلقه‌ی ترمیم (خطا را به مدل برمی‌گرداند).

## workflow پیدا کردن عکس (`image_finder`)
یک ماژول **مستقل و قابل‌استفاده‌ی مجدد** (مثل ترنسکریپت): از پنل جدا اجرا می‌شود (`workflow=image_finder`) و در گراف اصلی به‌عنوان **زیرگراف** (`add_node("image_finder", image_finder.build_graph())`) استفاده می‌شود. عمداً یک **pipeline قطعی** است نه ایجنت آزاد، تا هزینه و رفتار قابل‌پیش‌بینی باشد.

ورودی: `needs = [{"key": "s1", "query": "برج میلاد تهران", "purpose": "hero|background|inline"}]` (+ `canvas`). خروجی: `assets = {key: [asset_id]}` و `find_reports`.

برای هر need (به‌صورت موازی با `Send`):
1. **گسترش query** (یک تماس ارزان، پروفایل `image_query`): ۲ تا ۳ query: انگلیسی (برای جستجوی تصویر معمولاً بهتر)، زبان اصلی، و یک نسخه‌ی دقیق‌تر. query اصلی شما همیشه هم جستجو می‌شود؛ اگر مدل شکست بخورد فقط همان.
2. **جستجوی Firecrawl** (`sources=['images']`) برای هر query، با چرخش کلید `ServiceKey`. خالی شدن کلیدها گزارش می‌شود، استثنا نمی‌دهد.
3. **رتبه‌بندی قطعی:** حذف تکراری و تصویر ریز (کمتر از ۶۰۰px)، سپس امتیاز بر اساس اندازه و نزدیکی aspect به هدف (`hero` 1.5، `inline` 1.3، `background` = aspect بوم). ابعاد نامشخص مجاز ولی آخر صف.
4. **دانلود امن** `K=4` تصویر برتر با `register_image` ← `asset_id` (SSRF guard، سقف حجم، Pillow، dedupe).
5. **انتخاب با vision (یک تماس):** یک contact sheet شماره‌دار از همان K تصویر ساخته می‌شود و پروفایل `vision` می‌گوید کدام بهتر است یا «هیچ‌کدام» (واترمارک، کلاژ، موضوع غلط). اگر vision در دسترس نبود، تصویر اول رتبه‌بندی انتخاب می‌شود و `verified=false` ثبت می‌شود.
6. **گزارش** هر need: `status` (`ok/none_found/download_failed/rejected`)، query ها، تعداد کاندیدا و دانلود، `asset_id` برگزیده، `alternates`، دلیل و مشکلات. در پنل کارت «image finder» + بندانگشتی‌ها (انتخاب‌شده علامت دارد) + contact sheet دیده می‌شود.

نتیجه‌ی شکست (هیچ عکسی یا رد همه) اجرا را نمی‌اندازد: صحنه بدون تصویر ساخته می‌شود و در `output.images` و تایم‌لاین هشدار می‌ماند. هزینه‌ی هر need: یک تماس متنی کوچک + یک تماس vision با یک تصویر + چند دانلود.
نکته‌ی گسترش: برای «انتخاب انسانی» می‌توان بعد از دانلود یک `interrupt` با شبکه‌ی بندانگشتی‌ها گذاشت؛ فعلاً پیاده نشده.

ابزارهای `image_search` و `asset_download` (پایین) برای ایجنت‌هایی که بخواهند آزادانه کاوش کنند هنوز هستند؛ pipeline همان توابع (`clients.firecrawl_image_search`، `register_image`) را صدا می‌زند.

## وظایف
1. `apps/services/keys.py` و `clients.py` (+ migration `services` اگر نکرده‌ای).
2. `apps/llm/structured.py`.
3. `apps/workflows/assets.py`، `tools_web.py`، `tools_media.py`، **`image_finder.py`** (+ پروفایل `image_query` در سید) و import آن در `graphs/__init__.py`.
4. ادمین/پنل کلیدها از قبل `ServiceKey` را دارد.
5. تست‌ها.

## فایل‌های پیاده‌سازی

**`apps/services/keys.py`** — چرخش کلید سرویس و سیاست جریمه‌ی هر کلید.

- `ServiceError(kind, message="", retry_after=None)` از داخل `fn` بالا می‌آید، متنش `"{kind}: {message}"` است و `kind` تعیین می‌کند چه بر سر کلید بیاید؛ `NoKeyAvailable` وقتی هیچ کلید سالمی نماند.
- `classify_http(status, body="")`: 401/403 → `auth`، 402 یا `credit`/`quota` در بدنه → `quota`، 429 → `rate_limit`، 5xx → `server`، بقیه → `bad_request`. مسیر Tavily/Firecrawl از آن رد نمی‌شود (نگاشتشان در `clients.py` است).
- `candidates(service, strategy="ordered")`: کلیدهای غیرـ`disabled` با `cooldown_until` خالی یا گذشته؛ `ordered` بر `(priority, pk)` و `smart` بر `(last_used_at or EPOCH, fail_count)`. `EPOCH` ثابت `1970-01-01 UTC` است تا کلید هرگز‌استفاده‌نشده اول صف بیاید.
- `with_service_key(service, fn, *, strategy="ordered")`: در هر خطا `last_error` (برش ۵۰۰) و `fail_count += 1`؛ `auth` → `disabled`؛ `rate_limit`/`quota` → `cooldown` با `retry_after or default` (۶۰ ثانیه و ۶ ساعت / `6*3600`)؛ بقیه‌ی kindها دوباره raise می‌شوند، پس `bad_request` کلید را نمی‌سوزاند.
- در موفقیت `last_used_at`، `calls_total += 1`، `fail_count = 0` و بازگشت از `cooldown` به `ok` — یک موفقیت سابقه‌ی خرابی را پاک می‌کند. پایان کار: `no usable {service} key (tried: 'label:kind', …)`.

**`apps/services/clients.py`** — پوشش نازک Tavily و Firecrawl؛ چرخش کلید اینجا نیست.

- `_firecrawl_error`/`_tavily_error` هر exception را با پیام بریده‌شده به ۳۰۰ کاراکتر نگاشت می‌کنند. Firecrawl: `RateLimitError`→`rate_limit`، `PaymentRequiredError`→`quota`، `UnauthorizedError`→`auth`، `InternalServerError`/`RequestTimeoutError`→`server`، بقیه→`bad_request`. Tavily: `UsageLimitExceededError`→`quota`، `InvalidAPIKeyError`/`ForbiddenError`/`MissingAPIKeyError`→`auth`، `TimeoutError`→`server`، بقیه→`bad_request`.
- `_guard(fn, mapper)` استثنای `ServiceError` را دست‌نخورده رد می‌کند و بقیه را می‌پیچد؛ بدون آن خطای غیرمنتظره‌ی SDK به `bad_request` تبدیل نمی‌شد و کلید نمی‌چرخید.
- `ImageCandidate` (dataclass): `title`، `image_url`، `width`، `height`، `page_url`؛ `width/height` می‌توانند `None` باشند — همان حالت «ابعاد نامشخص» در رتبه‌بندی.
- `tavily_search(query, *, max_results=5, depth="basic", topic="general")` → dictهای `title`/`url`/`snippet` (از `content`)/`score` با `url` تنها فیلد اجباری. `firecrawl_web_search(query, *, limit=5)` همان شکل سه‌فیلدی را از `r.web` می‌سازد (`snippet` از `description`)؛ مسیر جایگزین است و ابزار `web_search` ایجنت روی Tavily است.
- `firecrawl_image_search(query, *, limit=8)` با `sources=["images"]` و فقط آیتم‌های دارای `image_url`؛ خودش چیزی به query اضافه نمی‌کند، `imagesize:1920x1080` را فراخوان می‌گذارد.
- `firecrawl_scrape_markdown(url, *, only_main_content=True)` با `formats=["markdown"]` و `doc.markdown or ""`؛ صفحه‌ی خالی رشته‌ی خالی است، نه استثنا.

**`apps/llm/structured.py`** — خروجی ساختاریافته‌ی قابل‌حمل روی همه‌ی providerها.

- `extract_json(text)` اول `FENCE` (regex که fence سه‌بک‌تیک ابتدا/انتها با `json` اختیاری را می‌گیرد، case-insensitive) را می‌برد؛ اگر `json.loads` شکست خورد بازه‌ی اولین `{` تا آخرین `}` را امتحان می‌کند تا نثر دور آبجکت تحمل شود؛ اگر `{` نبود یا `end <= start` خطای اصلی بالا می‌رود.
- `generate_model(profile, messages, schema, *, retries=2, generate=None, **kw)` یک پیام `user` با `schema.model_json_schema()` و دستور «Reply with ONLY one JSON object matching this JSON Schema, no prose:» می‌افزاید و هر پاسخ را با `extract_json` + `schema.model_validate` می‌سنجد.
- در خطا، پاسخ خام به‌عنوان پیام `assistant` و یک پیام `user` با «That was invalid: {err[:600]} / Fix it and reply with ONLY the corrected JSON.» اضافه می‌شود. بودجه‌ی تلاش `retries + 1` (پیش‌فرض ۳ تماس) و در پایان `StructuredOutputError` با آخرین متن (۳۰۰ کاراکتر).
- `generate` پیش‌فرض `router.generate` است و در تست‌ها با `generate=` یا `ctx.extra["generate"]` جایگزین می‌شود؛ `run_id`/`agent` از `**kw` می‌رسد و در `LLMCall` ثبت می‌شود. عمداً از حالت JSON اختصاصی providerها استفاده نمی‌کند تا روی Gemini، DeepSeek و Claude یکسان کار کند.

**`apps/workflows/assets.py`** — دانلود امن و رجیستری تصویر؛ ایجنت‌ها `asset_id` دست‌به‌دست می‌دهند، هرگز بایت یا base64.

- ثابت‌ها: `MAX_BYTES = 15 * 1024 * 1024`، `MAX_SIDE = 2400`، `ALLOWED_MIME` = jpeg/png/webp/gif، و `AssetError` که پیامش مستقیم به مدل نشان داده می‌شود.
- `check_public_url(url, *, allow_private=False)`: فقط http/https با hostname؛ با `getaddrinfo` روی پورت (یا ۴۴۳) resolve و آدرس‌های `is_private`/`is_loopback`/`is_link_local`/`is_reserved`/`is_multicast`/`is_unspecified` را رد می‌کند؛ خطای DNS پیام `cannot resolve host …`. `allow_private=True` بعد از چک scheme برمی‌گردد و فقط برای تست است.
- `fetch_image_bytes` با UA `Mozilla/5.0 (compatible; slidegen/1.0)`، `Accept: image/*` و timeout ۲۰ ثانیه، با `follow_redirects=False`: ریدایرکت‌ها را دستی دنبال می‌کند (حداکثر ۳ تا، حلقه‌ی ۴ دوره) و **هر hop را دوباره با `check_public_url` می‌سنجد** — وگرنه یک ریدایرکت به `127.0.0.1` کل گارد SSRF را دور می‌زد.
- content-type قبل از خواندن بدنه با split روی `;` نرمال می‌شود و اگر در `ALLOWED_MIME` نبود متوقف می‌شود؛ حجم chunk به chunk شمرده می‌شود و به‌محض عبور از ۱۵MB می‌شکند، نه بعد از دانلود کامل. پایان حلقه: `too many redirects`.
- `process_image(raw)` → `(bytes, ext, w, h, meta)`: اول `verify()` و بعد `ImageOps.exif_transpose` (چرخش EXIF؛ دو بار `open` لازم است چون `verify()` تصویر را غیرقابل‌استفاده می‌کند)؛ فایل نامعتبر → `file is not a valid image`. `thumbnail((2400, 2400))` فقط کوچک می‌کند؛ آلفا/شفافیت → PNG و بقیه → JPEG کیفیت ۸۸ (`ext` = `png`/`jpg`، mime از همان).
- `meta`: `dominant_hex` (resize به ۱×۱ با `Image.Resampling.BOX`)، `luminance` (میانگین خاکستری کل تصویر)، `lum_top`/`lum_bottom` روی یک‌سوم بالا/پایین با `third = max(h // 3, 1)`؛ همه در ۰..۱ با سه رقم اعشار.
- `register_image(run_id, root, url, *, page_url="", query="", caption="", alt="", found_by="", allow_private=False)` هش `sha256` را روی بایت‌های **بعد از پردازش** می‌گیرد و `asset_id = f"img_{digest[:8]}"` می‌سازد؛ ردیف موجود همان `run_id`+`asset_id` برگردانده می‌شود و فایل دوباره نوشته نمی‌شود (همان عکس از دو URL = یک asset). مسیر نسبی `assets/{asset_id}.{ext}` زیر `root` با ساخت پوشه.
- فیلدهای `Asset`: `path`، `sha256`، `mime`، `width`، `height`، `size_bytes`، `source_url`، `page_url`، `query`، `caption`، `alt`، `meta`، `found_by`. `image_data_url(path, max_side=1024)` تصویر را downscale و JPEG کیفیت ۸۰ می‌کند و data URL می‌دهد — فقط برای فرستادن به مدل، هرگز برای ذخیره.

**`apps/workflows/tools_web.py`** — ابزارهای تحقیق و asset؛ هر چیزی که به ایجنت برمی‌گردد متن کوتاه است.

- آرگومان‌ها: `SearchArgs(query, max_results=5)` با بازه‌ی ۱..۱۰، `ReadPageArgs(url, goal)`، `ImageSearchArgs(query, limit=8)` با بازه‌ی ۳..۱۲، `AssetDownloadArgs(candidate_id, caption="", alt="")`، و `PageDigest(relevant, summary, facts=[])`.
- `web_search` هر hit را در خط `- {title} | {url}` و خط بعد snippet بریده‌شده به ۳۰۰ کاراکتر می‌نویسد؛ بدون نتیجه `no results`.
- `read_page` اول اسکرپ می‌کند؛ متن خالی → `ERROR: page is empty or could not be read`. بعد `generate_model("web_cleaner", …, PageDigest)` با system prompt «فقط چیزی که به goal خدمت می‌کند نگه دار؛ فکت‌ها کپی یا بازنویسی نزدیک باشند، هرگز ساختگی»؛ صفحه در ورودی به ۶۰٬۰۰۰ کاراکتر بریده می‌شود. رویداد `page` با `url`، `chars` (طول متن کامل، نه بریده‌شده) و `relevant` ثبت می‌شود و خروجی JSON با `ensure_ascii=False` است.
- `image_search` کاندیداها را در `ctx.extra["candidates"]` می‌گذارد و id می‌دهد `c1`, `c2`, … بر اساس شماره‌ی فعلی همان dict، پس شماره‌گذاری در طول اجرا ادامه می‌یابد و ریست نمی‌شود. هر خط `c{n}: 'title' WxH from page_url` با برش ۸۰ کاراکتری؛ خالی → `no images found; try a different query`.
- `asset_download` id ناشناس را با `ERROR: unknown candidate {id}. Call image_search first.` رد می‌کند و `AssetError` را به `ERROR: {exc}. Pick another candidate.` تبدیل می‌کند تا مدل کاندیدای دیگری بردارد و اجرا نشکند. موفقیت: رویداد `asset` با `**asset.brief()` و همان brief به‌صورت JSON؛ `caption` پیش‌فرض عنوان کاندیدا است.
- `WEB_TOOLS` = `web_search` + `read_page` و `IMAGE_TOOLS` = `image_search` + `asset_download`؛ متن توضیح ابزارها خودش قرارداد را به مدل می‌گوید («Returns ids, NOT pixels»).

**`apps/workflows/tools_media.py`** — دیدن تصویر: `look` (جواب متنی از مدل vision) و `view_image` (پیکسل، یک نوبت).

- `LookArgs(target, question)` و `ViewArgs(target)`؛ `target` یا `asset_id` (`img_xxxx`) است یا مسیری در `renders/`/`assets/`.
- `resolve_image(ctx, target)` با پیشوند `img_` ردیف `Asset` همان run را می‌گیرد و اگر نبود `WorkspaceError(unknown asset …)` می‌دهد؛ در غیر این صورت فقط مسیرهای زیر `renders/` یا `assets/` مجازند و با `resolve()` + `is_relative_to(root)` + `is_file()` بررسی می‌شوند — همین `../../etc/passwd` را می‌بندد.
- `look` پروفایل `vision` را با پیام user شامل متن سوال و یک `image_url` از `image_data_url(img)` صدا می‌زند و `agent` را با پسوند `:look` در `LLMCall` ثبت می‌کند؛ `generate` از `ctx.extra["generate"]` قابل‌جایگزینی است.
- `view_image` کاری جز `ToolOutput("showing …", [path])` نمی‌کند؛ همان لیست `images` است که agent_loop فقط یک نوبت در پیام بعدی می‌گذارد. این تابع هیچ تماس مدلی نمی‌زند.

### workflow پیدا کردن عکس
**`apps/workflows/image_finder.py`** — pipeline قطعی: گسترش query → جستجوی Firecrawl → رتبه‌بندی → دانلود امن → انتخاب با vision.

- ثابت‌ها: `MIN_SIDE = 600` (زیر آن روی اسلاید 1080 خیلی ریز است)، `TARGET_ASPECT = {"hero": 1.5, "inline": 1.3}`، و دو prompt: `EXPAND` (۲ تا ۳ query: انگلیسی، زبان اصلی، دقیق‌تر) و `PICK` (بهترین شماره‌ی sheet؛ معیار: موضوع درست، شارپ، بدون واترمارک/متن/کلاژ/اسکرین‌شات).
- مدل‌ها: `Need(key, query, purpose)` با `purpose` از نوع `Literal["hero","background","inline"]` و پیش‌فرض `hero`؛ `QueryPlan` با `queries` بین ۱ و ۴؛ `Pick(best, reason="")` که `best` یک-based روی sheet است و ۰ یعنی «هیچ‌کدام».
- `target_aspect(purpose, canvas)`: برای `background` با canvas، aspect خود بوم (`width/height`)؛ بقیه از `TARGET_ASPECT` با پیش‌فرض `1.5`.
- `score(c, purpose, canvas)`: `None` یعنی رد؛ ابعاد نامشخص `-0.5` (مجاز، ته صف)؛ `min(width, height) < 600` رد؛ وگرنه `min(width, 2400)/2400 - 0.6*abs(log(aspect/target))`. جریمه لگاریتمی و متقارن است، پس عکس خیلی عمودی و خیلی پهن یک‌سان جریمه می‌شوند.
- `rank(cands, purpose, canvas, limit=4)` روی `image_url` حذف تکراری می‌کند (اولین برنده)، امتیاز می‌دهد و نزولی مرتب می‌کند؛ sort پایدار است، پس امتیاز مساوی ترتیب جستجو را نگه می‌دارد و خروجی قطعی می‌ماند.
- `numbered_sheet(paths, out, cell=420)`: حداکثر ۳ ستون، حاشیه ۱۰px، پس‌زمینه `#1a1a1a`، روی هر سلول مربع سیاه ۵۶px با شماره‌ی سفید ۴۴px. شماره‌ها از ۱ شروع می‌شوند — همان ایندکسی که `Pick.best` انتظار دارد.

گام‌ها:
- `expand_queries(need, run_id)` با `generate_model("image_query", …)`؛ هر خطای `AllAttemptsFailed`/`LLMError`/`StructuredOutputError` فقط گسترش را خالی می‌گذارد. خروجی همیشه `[need.query, *expanded]` با حذف تکراری و سقف ۴ — **query اصلی هرگز حذف نمی‌شود**.
- `gather(queries, per_query=8)` برای هر query یک `firecrawl_image_search` می‌زند و `NoKeyAvailable`/`ServiceError` را در `errors` (برش ۲۰۰) جمع می‌کند و ادامه می‌دهد؛ خالی شدن کلیدها اجرا را نمی‌اندازد.
- `choose(need, assets, root, run_id, verify)` سه‌گانه‌ی `(asset|None, verified, reason)` می‌دهد. `verify=False` → تصویر اول با دلیل `vision check disabled`. وگرنه sheet در `renders/finder/{key}.jpg` ساخته و رویداد `render` با `issues=[]` ثبت می‌شود، سپس یک `generate_model("vision", …)` با متن `Need (purpose): query` و `Candidates: 1..N` و یک `image_url` از همان sheet با `max_side=1400`.
- شکست LLM در `choose` → تصویر اول، `verified=False`، `vision unavailable: used the top-ranked image`. `best == 0` یا `best > len(assets)` → `(None, True, reason)` یعنی رد همه؛ وگرنه `assets[best - 1]`.
- `find_one(need, *, run_id, root, canvas=None, max_candidates=4, verify=True)` گزارش را با کلیدهای ثابت `key`، `status`، `asset_id`، `alternates`، `verified`، `reason`، `queries`، `candidates`، `downloaded`، `problems` می‌سازد و ترتیب expand → gather → rank → دانلود → choose را می‌رود.
- دانلود هر کاندید با `register_image` (خطا فقط به `problems`) و asset تکراری بر اساس `asset_id` دوباره اضافه نمی‌شود؛ بی‌کاندیدا → `none_found`، صفر asset → `download_failed`، رد vision → `rejected`.
- `query` روی `Asset` همان query اصلی need است (نه گسترش‌یافته) و `found_by = f"image_finder:{key}"`. بعد از choose رویداد `asset` برای همه با `chosen` (تنها برگزیده `True`) زده می‌شود؛ `alternates` بقیه‌ی `asset_id`ها.
- **`find_one` هیچ‌وقت استثنا نمی‌دهد**؛ هر خرابی در `status`/`problems`/`reason` گزارش می‌شود — همین یک نیاز بی‌عکس را از خواباندن کل گراف بازمی‌دارد.

گراف:
- `merge_asset_maps(a, b)` لیست‌ها را برای هر key الحاق و تکرار را حذف می‌کند؛ reducer روی `assets` است تا دو finder موازی همدیگر را overwrite نکنند.
- `FState` (TypedDict، `total=False`): `needs`، `canvas`، `assets: Annotated[dict, merge_asset_maps]`، `find_reports: Annotated[list[dict], operator.add]`، و `result` که فقط در اجرای standalone ست می‌شود.
- دکوراتور `_node` قبل و بعد از هر نود `close_old_connections()` صدا می‌زند؛ نودهای `Send` در thread جدا اجرا می‌شوند و باید اتصال دیتابیس را برگردانند.
- `_fan` با `needs` خالی مستقیم `END` می‌دهد؛ وگرنه برای هر need یک `Send("find_one", {"need": n, "canvas": …})` — یعنی موازی.
- `_find_one(payload, config)` شناسه‌ی اجرا را از `config["configurable"]["run_id"]` و root را از `runner.workspace_root(run_id)` می‌گیرد، رویداد `find` را با کلیدهای گزارش می‌زند و `{"assets": {key: [id] or []}, "find_reports": [report]}` برمی‌گرداند؛ `_finish` فقط `result = {"assets": …, "reports": …}` را می‌سازد.
- `build_graph(checkpointer=None, standalone=False)`: در standalone نود `finish` اضافه می‌شود (`find_one` → `finish` → `END`)، وگرنه `find_one` مستقیم به `END` می‌رود چون `result` مال گراف والد است. ثبت: `register("image_finder")(lambda cp: build_graph(cp, standalone=True))` برای اجرا با `workflow=image_finder`؛ در گراف اصلی همان `build_graph()` بدون standalone نود می‌شود.

## تست‌ها

**`tests/test_service_keys.py`** (با `pytestmark = pytest.mark.django_db`)

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_rotation_and_cooldown` | دو کلید `firecrawl` با priority ۱ و ۲؛ کلید اول `quota` می‌دهد → کلید دوم جواب می‌دهد، `used == ["sa", "sb"]` و `a` می‌شود `cooldown`؛ تماس دوم فقط `sb` را می‌بیند. |
| `test_no_key_and_bad_request_passthrough` | بدون کلید `NoKeyAvailable`؛ `bad_request` به بیرون می‌رسد و بلعیده نمی‌شود. |

**`tests/test_assets.py`** — fixture `server` یک HTTP سرور محلی روی `127.0.0.1` با سه فایل: `big.png` (۳۰۰۰×۱۵۰۰ قرمز)، `fake.jpg` (بایت غیرتصویر) و `alpha.png` (۱۰×۱۰ RGBA شفاف).

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_register_downloads_resizes_and_dedupes` | ۳۰۰۰×۱۵۰۰ → ۲۴۰۰×۱۲۰۰ با پسوند `.jpg`؛ `dominant_hex` با `#c`، `0 < luminance < 1`، `brief()["aspect"] == 2.0`؛ دانلود دوباره‌ی همان URL همان `pk` را می‌دهد. |
| `test_alpha_png_kept_as_png` | PNG شفاف `.png` می‌ماند و JPEG نمی‌شود (وگرنه شفافیت سیاه می‌شد). |
| `test_rejects_non_images_and_private_hosts` | `fake.jpg` رد؛ loopback بدون `allow_private` پیام «non-public»؛ `file:///etc/passwd`، `ftp://x/y.png` و `http://169.254.169.254/latest/meta-data` هر سه رد. |

**`tests/test_web_tools.py`** — `fake_gen(*outputs)` یک `generate` می‌سازد که پاسخ‌های آماده را به ترتیب به‌صورت `ChatResult(text=…)` می‌دهد.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_extract_json_and_repair_loop` | fence و نثر دور آبجکت هر دو استخراج می‌شوند؛ پاسخ اول نامعتبر و دوم معتبر → `PageDigest` با `facts == []`؛ با `retries=1` و دو پاسخ بد `StructuredOutputError`. |
| `test_firecrawl_image_search_rotates_keys` | `PaymentRequiredError` روی کلید اول → کلید دوم، `ImageCandidate` با عرض ۱۹۲۰، کلید اول `cooldown`؛ با همه‌ی کلیدها `disabled` → `NoKeyAvailable`. |
| `test_image_search_then_download_returns_ids_not_bytes` | خروجی `image_search` با `c1:` شروع می‌شود، URL دارد و `out.images` خالی است؛ `c9` خطای `ERROR`؛ با `register_image` جایگزین، brief شامل `asset_id`، `aspect == 1.778` و `luminance == 0.4`. |
| `test_look_and_view` | `look` پروفایل `vision` را صدا می‌زند و پیام دوم `image_url` با `data:image/jpeg` دارد؛ `view_image` مسیر را در `images` می‌گذارد؛ `resolve_image("../../etc/passwd")` → `WorkspaceError`. |

**`tests/test_image_finder.py`** — fixture `Env` سه چیز را با `monkeypatch` جایگزین می‌کند: `apps.llm.router.generate`، `clients.firecrawl_image_search` و `f.register_image`. تماس‌های LLM را به‌صورت `(profile, n_images)` ثبت می‌کند (تعداد `image_url` پیام‌ها) و بر اساس وجود `QueryPlan` در متن آخرین پیام، plan یا pick ثابت را برمی‌گرداند.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_rank_filters_small_dedupes_and_prefers_fit` | دو تصویر اول `ok-43` و `ok-wide` (نزدیک‌ترین به ۱.۵)؛ `tiny` (۳۰۰×۲۰۰) حذف؛ تکراری یک‌بار؛ نامشخص/پانوراما در انتها؛ برای `background` با بوم پرتره، تصویر پرتره اول. |
| `test_numbered_sheet` | sheet ساخته می‌شود و عرضش از یک سلول بیشتر است. |
| `test_merge_asset_maps_appends_without_duplicates` | `{"s1":["a"]}` + `{"s1":["a","b"],"s2":[]}` → `{"s1":["a","b"],"s2":[]}`. |
| `test_happy_path_one_text_call_one_vision_call_with_one_sheet` | `status=ok`، `verified`، ۲ دانلود و ۱ alternate؛ اولین جستجو خود query فارسی است و نسخه‌ی انگلیسی هم در `search_calls`؛ `llm_calls == [("image_query", 0), ("vision", 1)]` یعنی پیکسل دقیقاً یک‌بار به مدل می‌رسد؛ فایل `renders/finder/s1.jpg` ساخته می‌شود. |
| `test_vision_picks_second_and_can_reject_all` | با `best=2` همان `asset_id` بین دو اجرا تکرار می‌شود (id پایدار)؛ با `best=0` → `status="rejected"`، `asset_id is None` و دلیل در متن. |
| `test_degrades_gracefully` | خطای `image_query` → فقط query اصلی جستجو می‌شود و `status=ok`؛ خطای vision → `verified=False` با «vision unavailable»؛ یک URL بد → `downloaded=1` و پیام در `problems`؛ هر دو بد → `download_failed`؛ بی‌کاندیدا → `none_found`. |
| `test_search_key_exhaustion_is_reported_not_raised` | `NoKeyAvailable` در جستجو `status="none_found"` می‌دهد و متن خطا در `problems[0]` می‌ماند. |
| `test_standalone_workflow_parallel_needs` | با `transaction=True`، checkpointer `memory` و `MEDIA_ROOT` موقت: دو need موازی هر دو در `output.assets` با یک id و `output.reports` هر دو key؛ `needs: []` هم `done` می‌شود (fan-out خالی به `END`). |

## معیار پذیرش
- [ ] سه فایل تست سبز (از جمله SSRF: `file://`، `ftp://`، `169.254.169.254`، و loopback رد می‌شوند).
- [ ] `test_image_finder.py` سبز: رتبه‌بندی، تحمل شکست (LLM، vision، دانلود، نبودن کلید)، و اینکه پیکسل **فقط یک‌بار** (contact sheet در تماس vision) به مدل می‌رسد.
- [ ] **روی ماشین خودت:** `workflow=image_finder` را با `{"needs":[{"key":"t","query":"برج میلاد تهران","purpose":"hero"}]}` از پنل اجرا کن؛ کاندیداها، sheet و انتخاب مدل در تایم‌لاین دیده شود.
- [ ] **روی ماشین خودت:** با کلید واقعی Firecrawl، `image_search('Milad Tower Tehran')` کاندیدا برگرداند و `asset_download` فایل را در `media/jobs/<run>/assets/` بسازد. شکل پاسخ `search(..., sources=['images'])` در SDK 4.59 با mock تست شده، نه با سرویس واقعی.
- [ ] **روی ماشین خودت:** `read_page` روی یک مقاله‌ی واقعی digest درست بدهد و `web_cleaner` (با زنجیره‌ی Gemini → DeepSeek) کار کند.
- [ ] در پنل، رویداد `asset` تصویر بندانگشتی و فراداده را نشان می‌دهد.

## دام‌ها
- Firecrawl SDK خطاها را با کلاس‌هایی مثل `RateLimitError` و `PaymentRequiredError` می‌دهد؛ نگاشت آن‌ها در `clients.py` است.
- بررسی DNS قبل از اتصال همچنان تا حدی TOCTOU (DNS rebinding) دارد؛ برای استفاده‌ی عمومی باید اتصال به IP resolve‌شده pin شود. برای ابزار شخصی کافی است.
- تصاویر وب حق مالکیت دارند: `source_url` و `page_url` در `Asset` و `manifest.json` ذخیره می‌شوند تا ارجاع بدهی.
