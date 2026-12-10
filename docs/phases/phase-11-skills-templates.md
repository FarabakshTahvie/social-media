# فاز ۱۱ — اسکیل و قالب: ساختن از اسلاید خوب، نسخه‌دار، قابل‌ارتقا

**هدف:** وقتی اسلایدهایی خوب شدند، بشود «همان را» بعداً دوباره ساخت. دو لایه: **قالب** (HTML با slot، بازتولید قطعی وقتی ساختار ثابت است، مثل لیست شرکای همکار) و **اسکیل** (بسته‌ی کامل: قوانین، توکن‌های طراحی، قالب‌ها، داده، لوگوها، نمونه‌ی مرجع) برای ساخت اسلاید جدیدِ هم‌سبک.
**پیش‌نیاز:** فازهای ۸ تا ۱۰.

## شکل یک اسکیل
هر نسخه یک پوشه در `media/skills/<slug>/v<N>/` است با این محتوا:
- `SKILL.md` — چه موقع استفاده شود؛ چه چیزی ثابت است؛ چه چیزی متغیر؛ چه چیزی اجباری؛ حالت strict/flexible. Orchestrator همین را می‌خواند.
- `design.json` — همان DesignSpecی که اسکیل با آن ساخته شده.
- `templates/<name>.html` — قالب Django (auto-escape) با `{{ slot }}` و `{% for %}`.
- `data/<name>.json` — داده‌ی پیش‌فرض (متن‌ها، **فهرست لوگوها**). ارتقاها معمولاً همین را عوض می‌کنند، نه HTML را.
- `assets/<key>.<ext>` — لوگو/تصویر، نرمال‌شده؛ SVG پاک‌سازی‌شده.
- `examples/<name>.png` — نمونه‌ی مرجع (شکل نتیجه‌ی درست).
- `CHANGELOG.md` و `manifest.json` — تاریخچه و فهرست ماشین‌خوان (قالب‌ها با slotهایشان، assetها با مسیر/برچسب/نوع/hash، و بلوک `interview`).

نسخه‌ی تاییدشده **تغییرناپذیر** است. هر تغییر = نسخه‌ی بعدی به‌صورت **draft** که کاربر تایید می‌کند. هر اجرا می‌تواند به نسخه پین شود (`skill@2`) یا آخرین تاییدشده را دنبال کند.

## جریان ساخت (مصاحبه ← بازتولید ← تایید ← ذخیره)
1. **مصاحبه (توسط Orchestrator، در چت):** قبل از `create_skill` اجباری است. می‌گوید چه می‌بیند و می‌پرسد: چه چیزی را دوست داشتی؟ چه چیزی باید ثابت بماند؟ چه چیزی هر بار عوض می‌شود؟ عنصر اجباری (لوگو، فوتر، رنگ برند)؟ لوگو را خودت می‌فرستی یا خودش پیدا کند؟ دقیق (strict) یا الهام‌گرفته (flexible)؟ پاسخ‌ها در `SkillInterview` می‌روند و pydantic بدون `keep` یا `vary` رد می‌کند («اول از کاربر بپرس»). همین داده در `SKILL.md` می‌ماند تا ایجنت بعدی چیز مهم را از بی‌اهمیت تشخیص دهد.
2. **`skill_author` (workflow جدا، ورودی `{"request": {...}}`):** برای هر اسلاید (موازی): LLM (پروفایل `skill_author`) HTML را به قالب + داده تبدیل می‌کند؛ ما قالب را با همان داده رندر می‌کنیم و با تصویر اصلی **مقایسه‌ی پیکسلی** می‌کنیم (`image_distance` ≤ `0.02`). نشد؟ اختلاف اندازه‌گیری‌شده به LLM برمی‌گردد (حداکثر ۳ تلاش). قالبی که اسلاید را بازتولید نکند **ذخیره نمی‌شود**.
3. **تایید شما:** نمایش «اصلی» کنار «بازتولیدشده» برای هر اسلاید با فاصله‌ی عددی. رد = هیچ چیز ذخیره نمی‌شود.
4. **ذخیره:** قالب‌ها، داده، assetهای استفاده‌شده، لوگوهایی که گفتی (فایل آپلود‌شده یا asset پیدا‌شده)، `SKILL.md`، نمونه‌ها ← v1 تاییدشده.

## استفاده
`list_skills` ← `read_skill` ← `use_template(scene, skill, template, data)`: قالب + داده ← `slides/main/<scene>.html`، assetهای اسکیل در workspace اجرا ثبت می‌شوند (پس lint/رندر/ویرایش همان لوله‌ی عادی است)، سپس رندر و بررسی. Orchestrator بعدش اسلاید را می‌بیند.

## ارتقا (مثلاً یک لوگوی جدید)
داده از قالب جدا است: لیست لوگوها در `data/<name>.json` و قالب روی آن حلقه می‌زند، پس «افزودن لوگو» یعنی یک asset + یک خط داده، **نه بازنویسی HTML** (تست ثابت می‌کند HTML دو نسخه بایت‌به‌بایت یکی است). مسیرها:
- **چت:** `propose_skill_upgrade(slug, note, ops)` (`add_logo_from_asset`، `append_data`، `set_data`، `remove_asset`، `edit_template`) ← draft جدید؛ با `use_template(..., version=2, preview=true)` پیش‌نمایش.
- **پنل (صفحه‌ی «اسکیل‌ها»):** آپلود لوگو (SVG/PNG/JPG، تا ۵MB) ← draft؛ دکمه‌ی تایید/رد. نسخه‌ی تاییدشده را نمی‌شود رد کرد.
- تا تایید نشود، `latest` همان نسخه‌ی قبلی است و کارهای در حال انجام عوض نمی‌شوند. ارتقای نیمه‌کاره (خطا وسط کار) هیچ پوشه‌ی ناقصی باقی نمی‌گذارد.

## لوگو و امنیت
- لوگو بهتر است آپلود خودت باشد؛ لوگوی پیداشده با Firecrawl معمولاً کیفیت پایین یا اسکرین‌شات است و باید با ذکر منبع تایید شود.
- **SVG پاک‌سازی می‌شود** (allow-list): بدون script/foreignObject/style/image/انیمیشن، بدون handlerهای `on*`، بدون هر ارجاع خارجی (فقط `#fragment`)، بدون DOCTYPE/ENTITY. المان‌های بی‌خطرِ دورپیچ (مثل `<a>`) باز می‌شوند ولی محتوایشان می‌ماند. فایل‌های اسکیل با CSP محدود و `nosniff` سرو می‌شوند.
- قالب‌ها با موتور Django (auto-escape) رندر می‌شوند؛ مقدار HTML در داده escape می‌شود.
- slug و مسیرها اعتبارسنجی می‌شوند؛ فرار از پوشه ممکن نیست.

## وظایف
1. مدل‌های `Skill` و `SkillVersion`؛ پروفایل `skill_author` در سید؛ فیلتر قالب `get`.
2. `skills.py` (ذخیره، نسخه، ارتقا، instantiate، sanitize، فاصله‌ی پیکسلی).
3. `skill_author.py` (workflow) و import آن در `graphs/__init__.py`.
4. ابزارهای Orchestrator (`list_skills`، `read_skill`، `use_template`، `create_skill`، `propose_skill_upgrade`) و بند مصاحبه در prompt.
5. صفحه‌ی «اسکیل‌ها» در پنل + نمایش تصاویر اصلی/بازتولیدشده در کارت تایید.
6. تست‌ها.

## فایل‌های پیاده‌سازی
**`apps/workflows/skill_filters.py`** — فیلتر قالب `get(mapping, key)`:
- برای `{{ assets|get:l.key }}` لازم است: کلید داخل قالب متغیر است و lookup معمول Django با کلید متغیر کار نمی‌کند.
- `mapping.get(key, "")` و در صورت `AttributeError` هم رشته‌ی خالی برمی‌گرداند؛ یعنی کلید/asset گم‌شده رندر را نمی‌شکند، فقط `src` خالی می‌ماند.

**`apps/workflows/skills.py`** — هسته‌ی ذخیره/نسخه/رندر. ثابت‌ها: `DISTANCE_OK = 0.02` (میانگین اختلاف مطلق پیکسلی در بازه‌ی ۰..۱؛ زیر آن «همان اسلاید»)، `SVG_NS`، و سه مجموعه‌ی allow-list: `SVG_TAGS` (svg, g, path, rect, circle, ellipse, line, polyline, polygon, text, tspan, defs, lineargradient, radialgradient, stop, clippath, mask, use, title, desc, symbol, pattern)، `SVG_DROP` (script, foreignobject, iframe, object, embed, style, image, animate, animatetransform, animatemotion, set, audio, video, handler, listener) و `SVG_ATTRS` (هندسه، fill/stroke و واریانت‌هایشان، transform، id، offset، stop-color، gradient/clip/mask، فونت، text-anchor، preserveaspectratio، version، xmlns، href/xlink:href، style). خطاها همه از یک استثنای `SkillError` می‌آیند.

- **مسیرها:** `skills_root()` = `MEDIA_ROOT/skills`؛ `version_dir(slug, n)` اول slug را با `[a-z0-9][a-z0-9_-]{0,40}` می‌سنجد و در غیر این صورت «invalid skill slug» می‌دهد. `safe_file(slug, n, rel)` مسیر را resolve می‌کند و هم `is_relative_to(base)` و هم `is_file()` را می‌خواهد؛ هر چیز دیگر «not found» — این تنها دروازه‌ی سرو فایل است.
- **`sanitize_svg`:** decode سخت utf-8؛ وجود `<!DOCTYPE`/`<!ENTITY` (case-insensitive) → رد؛ خطای parse → «invalid SVG: …»؛ ریشه باید `svg` باشد. پاک‌سازی بازگشتی: تگ‌های `SVG_DROP` با تمام محتوایشان حذف می‌شوند، تگ‌های مجاز می‌مانند، بقیه (مثل `<a>`) «باز» می‌شوند و فقط فرزندان پاک‌شده‌شان جای‌گزین می‌شود. صفت‌ها: نام پس از حذف namespace کوچک می‌شود، باید در `SVG_ATTRS` باشد و با `on` شروع نشود؛ `href`/`xlink:href` فقط با `#`؛ `style` با `url(`/`expression`/`@import`/`javascript:` و هر مقدار با `javascript:` یا `data:text/html` دور انداخته می‌شود. در پایان namespace پیش‌فرض ثبت و در صورت نبودش `xmlns` ست می‌شود — بدون آن `<img src="x.svg">` رندر نمی‌شود.
- **`prepare_asset(filename, data)`:** `.svg` → `sanitize_svg` و پسوند `svg`. بقیه: `Image.open(...).verify()` بعد `exif_transpose` (چرخش گوشی‌ها اصلاح می‌شود)، `thumbnail((2400, 2400))`؛ حالت‌های `RGBA`/`LA`/`P` → PNG بهینه، بقیه → JPEG کیفیت ۹۰ بهینه. فایل نامعتبر → «file is not a valid image». یعنی JPEG دوباره کدگذاری می‌شود ولی PNG/SVG بدون افت می‌مانند.
- **`image_distance(a, b)`:** هر دو به grayscale و اندازه‌ی `270×338` تبدیل، سپس میانگین `|x-y|` تقسیم بر `255×len`. صفر = یکسان؛ `zip(..., strict=True)` طول نابرابر را خطا می‌کند نه بی‌صدا.
- **رندر:** `_engine(templates_dir)` یک `Engine` با `autoescape=True` و `builtins=["apps.workflows.skill_filters"]` می‌سازد (همان‌جا فیلتر `get` در دسترس قالب می‌شود). `render_text(template_html, data, assets)` قالب رشته‌ای را با `{**data, "assets": assets}` رندر می‌کند و همان تابعی است که draftها را قبل از ذخیره می‌سنجد.
- **متادیتا:** `_write_json` با `indent=1` و `ensure_ascii=False` (متن فارسی خوانا می‌ماند). `_skill_md` از `manifest["interview"]` سند می‌سازد با بخش‌های «Use it when» (از `liked`)، «Fixed (never change)» (`keep`)، «Variable (fill per use)» (`vary`)، «Required elements» (`must_include`)، «Mode: …»، notes، فهرست قالب‌ها با slotها به شکل `` `key` (description) `` و فهرست assetها با label و فایل. `_persist_manifest` هم فیلد `manifest` مدل را ذخیره می‌کند، هم `manifest.json` و `SKILL.md` را روی دیسک می‌نویسد — این دو باید همیشه هم‌زمان به‌روز شوند.
- **`create_skill(...)` (اتمیک):** اگر slug وجود داشته باشد «already exists: upgrade it instead»؛ `Skill` + `SkillVersion(number=1)` می‌سازد (وضعیت پیش‌فرض draft) با changelog «v1: created from slides the user liked»، `design.json`، `templates/<name>.html`، `data/<name>.json`، کپی نمونه به `examples/<name>.png`، و assetها از مسیر `prepare_asset` با `sha256` در manifest. ورودی `templates` دیکشنری `{name: {html, data, slots, description}}` و `assets` دیکشنری `{key: {filename, bytes, label}}` است.
- **`set_status`:** روی نسخه‌ی `approved` هر تغییری را با «approved versions are immutable; create a new version» رد می‌کند؛ همین یک خط تضمین می‌کند تاییدشده هرگز بازنویسی نشود.
- **`resolve(slug, spec, allow_draft=False)`:** `None`/`""`/`"latest"` → `skill.current()` (جدیدترین approved) و اگر نبود «has no approved version yet»؛ عدد یا `"2"` یا `"v2"` → همان شماره، مشروط به approved بودن یا `allow_draft` (برای پیش‌نمایش draft)، وگرنه «does not exist or is not approved».
- **`_new_version(skill, ops, note)`:** از جدیدترین نسخه `copytree` می‌گیرد، `SkillVersion` بعدی را با همان `source_run` می‌سازد و manifest را با round-trip JSON عمیق کپی می‌کند (نسخه‌ی قبلی نباید آلوده شود). opها: `add_asset` (prepare + sha256 + ثبت در manifest)، `remove_asset` (حذف از manifest و unlink فایل)، `set_data`/`append_data` (روی `data/<template>.json`؛ append با `setdefault(...).append`)، `edit_template` (متن `old` باید **دقیقاً یک بار** بیاید وگرنه «edit_template: old text must occur exactly once»)، و هر op ناشناخته «unknown op». در پایان یک خط به `CHANGELOG.md` اضافه می‌شود.
- **`new_version`:** پوش‌کننده‌ی `_new_version` است؛ در خطا پوشه‌ی نیم‌ساخته‌ی نسخه را `rmtree` می‌کند (بخش دیتابیس با atomic برمی‌گردد)، پس ارتقای شکست‌خورده هیچ زباله‌ای جا نمی‌گذارد.
- **`_asset_brief_for`:** هر asset اسکیل را داخل workspace اجرا کپی می‌کند با شناسه‌ی `img_<۸ کاراکتر اول sha256>` (همان قرارداد نام‌گذاری بقیه‌ی پروژه)، ابعاد SVG را از regex روی `viewBox` می‌خواند و اگر نبود `512×512` می‌گذارد، mime مناسب می‌دهد و ردیف `Asset` را با `get_or_create` ثبت می‌کند: `source_url="https://skill.local/<slug>@<n>/<key>"`، `caption` = label، `found_by="skill"`. مسیر برگشتی `../../<rel>` است تا از عمق `slides/<deck>/` درست resolve شود.
- **`instantiate(run_id, root, version, template, scene_id, data=None, deck="main")`:** اگر `templates/<template>.html` نباشد خطا؛ داده‌ی پیش‌فرض را از `data/<template>.json` می‌خواند، همه‌ی assetها را ثبت می‌کند و map `key → مسیر نسبی` می‌سازد، قالب را با `{**defaults, **(data or {}), "assets": asset_map}` رندر می‌کند (داده‌ی کاربر پیش‌فرض را override می‌کند) و در `slides/<deck>/<scene>.html` می‌نویسد. خروجی: `path`، `skill` به شکل `slug@n`، `asset_ids` و `bytes`. چون assetها واقعاً در رجیستری اجرا ثبت شده‌اند، lint/رندر/ویرایش بعدی هیچ مسیر ویژه‌ای نمی‌خواهد.
- `b64(data)` فقط یک helper base64 برای تصاویر inline است.

**`apps/workflows/skill_author.py`** — گراف ساخت اسکیل. `RENDERER = render.render_html` (تست‌ها این را با fake عوض می‌کنند) و `MAX_TRIES = 3`.

- **قرارداد prompt:** چیدمان/CSS/کلاس‌ها/ساختار باید عیناً بماند و فقط چیزهای VARIABLE عوض شوند؛ هر چیز در KEEP بایت‌به‌بایت و هر REQUIRED حاضر بماند؛ متن متغیر `{{ slot }}`، آیتم تکراری `{% for %}`، تصویر هر آیتم `{{ assets|get:item.key }}` و تصویر ثابت `{{ assets.<key> }}` فقط با کلیدهای asset فهرست‌شده؛ `data` باید مقادیر اصلی اسلاید را داشته باشد تا رندر قالب+داده همان تصویر را بسازد؛ auto-escape روشن، بدون script و تصویر hot-link. خروجی مدل: `template_html`، `data`، `slots`، `description`.
- **مدل‌های ورودی:** `Slot(key, description)` و `TemplateDraft(template_html, data, slots, description)`. `LogoInput` با `key` مطابق `^[a-z0-9_]{1,30}$` و دقیقاً یکی از `asset_id` (asset رجیستری همان اجرا، مثلاً پیدا‌شده با image_finder) یا `upload` (نام فایل داخل `MEDIA_ROOT/uploads`) — validator می‌گوید «give exactly one of asset_id / upload for a logo». `SkillInterview`: `liked` حداقل ۳ کاراکتر، `keep`/`vary`/`must_include`/`logos`، `mode` از نوع `Literal["strict","flexible"]` با پیش‌فرض `flexible`، `notes`؛ validator اگر هم `keep` و هم `vary` خالی باشند «ask the user what must stay fixed and what changes before creating a skill» می‌دهد. `AuthorInput`: `source_run_id` (UUID)، `scenes` حداقل یکی با شناسه‌ی `[a-z0-9_-]{1,24}`، `slug` با همان الگوی اسکیل، `name`، `description`، `interview`.
- **state و اتصال DB:** `State` شامل `request`، `items`، `drafts` (با `Annotated[list, operator.add]` تا خروجی نودهای موازی جمع شود) و `result`. دکوراتور `_node` قبل و بعد از هر نود `close_old_connections()` می‌زند — نودها در threadهای worker اجرا می‌شوند و اتصال کهنه باعث خطای «closed connection» می‌شود. `_src` یک `Workspace` با `SCOPES["builder"]` و `WORKSPACE_MAX_TEXT_BYTES` روی ریشه‌ی اجرای مبدأ می‌سازد.
- **`collect_items`:** برای هر scene هم `slides/main/<sid>.html` و هم `renders/main/<sid>.png` لازم است (وگرنه `ValueError` با ذکر هر دو مسیر)؛ شناسه‌های `img_\w+` را از HTML درمی‌آورد و مسیر assetهای همان run را از دیتابیس map می‌کند.
- **`verify_draft`:** رندر قالب با map `asset_id → ../../<path>` (همان عمق پوشه‌ی اصلی)، سپس `lint_slide` با assetهای مجاز و `RENDER_ALLOWED_HOSTS`/`RENDER_NETWORK`، نوشتن در `slides/_verify/<scene>.html`، رندر به `renders/_verify/<scene>.png` با ابعاد canvas، و برگرداندن `(فاصله, فهرست مشکلات)`. خطای قالب (syntax و مانند آن) استثنا را بیرون نمی‌دهد؛ فاصله‌ی `1.0` و پیام «template error: …» برمی‌گرداند تا به LLM داده شود.
- **`draft_for`:** brief را از interview می‌سازد (VARIABLE/KEEP/REQUIRED/MODE/NOTES/ASSET KEYS + HTML اسلاید) و تا ۳ بار `generate_model("skill_author", messages, TemplateDraft, run_id=..., agent=f"skill_author:{scene}")` صدا می‌زند. موفقیت = `distance <= DISTANCE_OK` **و** هیچ مشکلی از lint/رندر. بهترین تلاش (کم‌ترین فاصله) نگه داشته می‌شود؛ هر تلاش رویداد `skill_try` با `attempt`، `distance`، `ok` و پنج مشکل اول می‌فرستد. در تلاش ناموفق، پاسخ مدل + پیامی که فاصله‌ی اندازه‌گیری‌شده و آستانه را می‌گوید به messages اضافه می‌شود («Fix the template/data so it renders the ORIGINAL slide exactly. Reply with JSON only.»). `StructuredOutputError` حلقه را قطع می‌کند. `tries` تعداد تلاش‌های خرج‌شده است، نه شماره‌ی بهترین تلاش.
- **`_canvas`:** `canvas.json` ریشه‌ی اجرا، و اگر نبود `1080×1350`.
- **گراف:** `collect` → (fan با `Send("author_scene", …)` برای هر آیتم، پس موازی) → `approval` (با `destinations=("save", END)`) → `save` → END؛ با `register("skill_author")` ثبت می‌شود.
- **`approval`:** draftها را بر اساس scene مرتب می‌کند و برای هر اسلاید دو تصویر می‌فرستد: `renders/main/<scene>.png` با caption «…: original» و `renders/_verify/<scene>.png` با caption شامل فاصله. `interrupt` با `kind="approve_skill"`، `name`، `slug`، `images` و `scenes` (فقط `scene`/`ok`/`distance`/`problems`/`tries`) صدا زده می‌شود. رد → `Command(goto=END, update={"result": {"status": "rejected", "reason": ...}})`؛ تایید → `Command(goto="save")`.
- **`_logo_bytes`:** لوگوی `asset_id` را از assetهای همان اجرای مبدأ می‌خواند؛ لوگوی `upload` را از `MEDIA_ROOT/uploads` و با `is_relative_to` بررسی می‌کند (بدون آن، `../` در نام فایل به بیرون پوشه می‌رود).
- **`save`:** فقط draftهای `ok` ذخیره می‌شوند؛ اگر هیچ‌کدام نبود نتیجه `failed` با `excluded` و «no slide could be reproduced». assetهای هر اسلاید با label = شناسه‌ی asset، قالب‌ها با html/data/description/slots، نمونه‌ها = همان PNG اصلی، لوگوهای مصاحبه از `_logo_bytes`، و `design` از `slide-kit/design.json` (اگر نبود `{}`). بعد `create_skill` و **بلافاصله** `set_status(version, "approved")` — تایید کاربر در interrupt بالا گرفته شده و نسخه نباید draft بماند. رویداد `skill_saved` با slug/version/templates. خروجی: `status="saved"`، `skill`، `version: 1`، `templates` مرتب‌شده، `excluded`.

### ابزارهای چت (بخشی از `orchestrator_chat.py`)
**`apps/workflows/orchestrator_chat.py`** — مدل‌های آرگومان و پنج ابزار:
- `SkillArgs(slug, version="latest")`؛ `UseTemplateArgs` اضافه دارد `scene` (با `SCENE_ID`)، `template`، `data` (پیش‌فرض `{}`؛ هرچه ندهی از پیش‌فرض اسکیل می‌آید) و `preview` (پیش‌فرض `False`؛ فقط برای نشان‌دادن draft به کاربر).
- `CreateSkillArgs(scenes, slug, name, description, interview)` — `description` صریحاً «چه موقع استفاده شود» است. `UpgradeOp` فیلدهای `op` (فقط یکی از پنج نام، با regex)، `key`، `name`، `asset_id`، `template`، `path` (پیش‌فرض `"logos"`)، `value`، `old`، `new` را دارد؛ `UpgradeArgs(slug, note, ops)` با حداقل یک op.
- `list_skills`: برای هر اسکیل `slug`، `name`، `use_when` (همان description)، `current_version` (یا `None`)، `pending_drafts` (شماره‌ی نسخه‌های draft)، قالب‌ها با نام/توضیح/کلید slotها و assetهای مرتب. خروجی JSON است و اگر هیچ اسکیلی نباشد رشته‌ی «no skills yet».
- `read_skill`: `resolve` می‌کند (پس نسخه‌ی pin‌شده هم ممکن است)، سپس `slug@n` + متن کامل `SKILL.md` + «DEFAULT DATA:» با JSON داده‌ی پیش‌فرض هر قالب. `SkillError` به «ERROR: …» تبدیل می‌شود، نه استثنا — ابزار چت نباید حلقه را بشکند.
- `use_template`: با `allow_draft=a.preview` resolve، بعد `instantiate`، بعد `render_slide` از `tools_slides` (import داخل تابع، برای پرهیز از وابستگی حلقه‌ای) و برگرداندن «wrote <path> from <skill>» + متن نتیجه‌ی رندر. یعنی اسلاید ساخته‌شده از اسکیل دقیقاً از همان دروازه‌ی بررسی بقیه اسلایدها می‌گذرد.
- `create_skill_tool`: sceneهای ناشناخته → «ERROR: unknown scenes […]»؛ slug موجود → «ERROR: skill … exists; use propose_skill_upgrade». سپس یک `Run` با `workflow="skill_author"`، `title="skill: <name>"` و `input={"request": {source_run_id, scenes, slug, name, description, interview}}` می‌سازد و `runner.start` می‌زند؛ پیام می‌گوید نتیجه در پنل (Runs) تایید می‌شود.
- `propose_skill_upgrade`: `add_logo_from_asset` را به **دو** op باز می‌کند — `add_asset` (بایت‌های asset همان اجرا) و `append_data` روی `path` (پیش‌فرض `logos`) با مقدار `{key, name}` — و اگر `key`/`template`/`asset_id` ناقص یا asset در این اجرا نباشد خطا می‌دهد. بقیه‌ی opها مستقیم map می‌شوند. خروجی «created DRAFT slug@n: note» + یادآوری اینکه تا تایید در پنل (Skills) هیچ چیز عوض نمی‌شود و برای نمایش می‌توان `use_template` با `version` و `preview=true` زد.

### پنل
**`apps/panel/views.py`** — چهار ویو، همه با `@staff`:
- `skills_page`: قالب `panel/skills.html` با `page="skills"` و `items` از `_skill_ctx` هر اسکیل.
- `skill_version_action(request, slug, number, action)` (`@require_POST`): action فقط `approved` یا `rejected` وگرنه `Http404`؛ `set_status` صدا زده می‌شود و `SkillError` (مثلاً تلاش برای رد کردن نسخه‌ی تاییدشده) به‌صورت `error` در همان پارشال `panel/_skill.html` رندر می‌شود — پاسخ HTMX است، پس صفحه رفرش نمی‌شود.
- `skill_logo_upload(request, slug)` (`@require_POST`): فایل + `key` مطابق `^[a-z0-9_]{1,30}$` + `name` اجباری‌اند («file, a key like acme_corp (a-z 0-9 _) and a name are required»)، حجم بیش از `5_000_000` بایت رد می‌شود («logo is larger than 5 MB»). یک `add_asset` و اگر `template` انتخاب شده باشد یک `append_data` روی `logos` می‌سازد و `new_version` با note «logo added in the panel: <name>» صدا می‌زند — یعنی آپلود پنل هم فقط draft می‌سازد.
- `skill_file(request, slug, number, path)`: از `skills.safe_file` (وگرنه ۴۰۴) و `FileResponse` با mime از `mimetypes.guess_type`؛ هدرهای `X-Content-Type-Options: nosniff` و `Content-Security-Policy: default-src 'none'; style-src 'unsafe-inline'; sandbox` — بدون sandbox، باز کردن مستقیم یک SVG آلوده در تب می‌تواند اسکریپت اجرا کند.

**`apps/panel/templates/panel/skills.html`** — از `panel/base.html` ارث می‌برد، عنوان «اسکیل‌ها»، یک alert توضیحی (اسکیل = قالب + سبک ساخته‌شده از اسلایدهای خوب؛ نسخه‌ی تاییدشده تغییر نمی‌کند و هر تغییر پیش‌نویس است) و حلقه‌ای که `panel/_skill.html` را با `sk`/`versions`/`templates`/`error=""` include می‌کند؛ حالت خالی: «هنوز اسکیلی نیست.»

**`apps/panel/templates/panel/_skill.html`** — کارت هر اسکیل با `id="skill-<slug>"` (هدف HTMX):
- سرصفحه: نام، badge با slug (کلاس `ltr`)، description، و در صورت وجود `error` یک alert قرمز.
- برای هر نسخه: شماره، badge وضعیت (approved→`badge-success`، draft→`badge-warning`، بقیه→`badge-error`)، changelog، و فقط برای draft دکمه‌های «تایید»/«رد» با `hx-post` به `panel-skill-action` و `hx-target="#skill-<slug>"` + `hx-swap="outerHTML"`.
- تصاویر: نمونه‌ی هر قالب (`h-40`) و هر asset (`h-12`، پس‌زمینه‌ی سفید) از `panel-skill-file` — همان مسیر امن سرو.
- فرم آپلود لوگو: `hx-post` به `panel-skill-logo` با `hx-encoding="multipart/form-data"` و `hx-disabled-elt="find button"`، فایل با `accept=".svg,.png,.jpg,.jpeg,.webp"`، key با placeholder `acme_corp`، نام شرکت، و select قالب با گزینه‌ی خالی «(فقط فایل)» (لوگو بدون افزودن به داده‌ی هیچ قالبی).

### تست‌ها
**`tests/test_skills.py`** — همه با `pytest.mark.django_db`. fixture `skill` روی `MEDIA_ROOT` موقت اسکیل `partners` می‌سازد (قالب `partners` با `{{ title }}` و حلقه‌ی `logos` روی `assets|get:l.key`، assetهای `acme` (SVG) و `beta` (PNG آلفا)، interview با `mode="strict"`). دو SVG ثابت: `GOOD_SVG` و `EVIL_SVG` (شامل script، foreignObject، `onload`/`onclick`، `<a href>` خارجی، `<use xlink:href>` خارجی و `style="fill:url(...)"`).

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_svg_sanitizer_removes_scripts_handlers_and_external_refs` | خروجی هیچ‌کدام از `script`/`foreignObject`/`onload`/`onclick`/`evil.example`/`alert`/`<a ` را ندارد ولی `<rect>`، `<circle>` و `fill="blue"` می‌مانند (یعنی `<a>` باز شده، خود لوگو نه)؛ نتیجه XML معتبر است؛ SVG بدون namespace دقیقاً یک `xmlns` می‌گیرد؛ DOCTYPE/ENTITY و `<html/>` هر دو `SkillError` می‌دهند. |
| `test_prepare_asset_normalises_rasters_and_refuses_junk` | PNG آلفا → `png`؛ فایل با نام `.jpeg` → `jpg`؛ بایت‌های غیرتصویری → `SkillError`. |
| `test_image_distance` | دو تصویر یکسان فاصله‌ی ۰؛ `#222` در برابر `#ddd` بیشتر از `0.5` و قطعاً بالای `DISTANCE_OK`. |
| `test_create_skill_writes_the_whole_package_as_a_draft` | همه‌ی فایل‌های بسته (SKILL.md، design.json، manifest.json، CHANGELOG.md، templates/data/assets) ساخته می‌شوند؛ `SKILL.md` شامل «Fixed (never change)»، «- logo sizes»، «`title` (slide title)» و «Mode: strict» است؛ وضعیت draft است و `resolve` با «no approved version» می‌شکند؛ بعد از تایید `resolve` و `resolve("v1")` هر دو نسخه‌ی ۱ می‌دهند؛ ساخت دوباره‌ی همان slug «already exists» و `set_status` روی approved «immutable». |
| `test_instantiate_registers_assets_so_the_normal_pipeline_works` | خروجی `slides/main/s4.html` با دو لوگو و دو `asset_id`؛ assetها در رجیستری اجرا هستند و `lint_slide(html, ids)` فهرست خالی می‌دهد؛ `data={"title": "<b>x</b>"}` به‌صورت `&lt;b&gt;x&lt;/b&gt;` رندر می‌شود (auto-escape). |
| `test_upgrade_adding_a_logo_changes_data_not_html_and_needs_approval` | v2 با وضعیت draft و `gamma` در manifest؛ HTML نسخه‌ی ۱ و ۲ بایت‌به‌بایت یکی؛ changelog هر دو خط `v1:` و `v2:` را دارد؛ `latest` هنوز ۱ است و `resolve(2)` «not approved» می‌دهد؛ سه `instantiate` به‌ترتیب ۲، ۳ و ۲ لوگو می‌دهند (پین‌شده به v1 همان v1 می‌ماند). |
| `test_upgrade_ops_validate` | `edit_template` با متن ناموجود «exactly once»؛ op ناشناخته «unknown op»؛ SVG نامعتبر در `add_asset` رد می‌شود؛ `remove_asset` هم ردیف manifest و هم فایل روی دیسک را می‌برد؛ `edit_template` واقعاً اعمال می‌شود. |
| `test_slug_and_path_safety` | `version_dir("../etc", 1)` و `safe_file(..., "../../../../etc/passwd")` هر دو `SkillError`؛ `safe_file(..., "SKILL.md")` کار می‌کند. |

**`tests/test_skill_author.py`** — با `pytest.mark.django_db(transaction=True)` (نودها در thread جدا اجرا می‌شوند). fixture `source` اجرای مبدأ را می‌سازد: `MEDIA_ROOT` موقت، checkpointer حافظه، `init_workspace` با `1080×1350`، `write_design` با پالت کامل، asset `img_cafe0001`، و برای `s1`/`s2` هم HTML و هم رندر. `fake_renderer` رنگ تصویر را از sha256 خود HTML می‌سازد (HTML یکسان ⇒ تصویر یکسان)، و `FakeLLM` روی `apps.llm.router.generate` می‌نشیند: پروفایل باید `skill_author` و `tools=None` باشد؛ برای `:s1` تلاش اول `BAD_TEMPLATE` و تلاش دوم `GOOD_TEMPLATE`، برای `:s2` همیشه `BAD_TEMPLATE`.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_interview_must_be_done_before_a_skill_is_made` | `SkillInterview(liked=...)` بدون keep/vary با «ask the user» رد می‌شود و با `keep=["layout"]` قبول؛ `LogoInput` بدون منبع «exactly one»؛ کلید بدشکل رد؛ `AuthorInput` با scene `../x` رد. |
| `test_reproduce_verify_approve_save_then_use` | اجرا در `waiting_input` می‌ایستد و interrupt با `kind="approve_skill"` دارد؛ `s1` با `ok` و `tries == 2` (بعد از گزارش اختلاف اصلاح شد) و `s2` با `tries == MAX_TRIES` و `ok=False`؛ چهار تصویر (اصلی/بازتولید برای دو اسلاید) و `images[1]` همان `renders/_verify/s1.png`؛ رویدادهای `skill_try` برای `s1` دقیقاً `[False, True]`؛ prompt دوم `s1` شامل «difference» و عدد است؛ قبل از تایید هیچ `Skill`ی وجود ندارد؛ بعد از `resume({"approved": True})` وضعیت `done` و خروجی دقیقاً `{status: saved, skill: partners, version: 1, templates: ["s1"], excluded: ["s2"]}`؛ `examples/s1.png` و بخش‌های `SKILL.md` (شامل «logo size» و `mode=strict`) موجود؛ و `instantiate` در اجرای دیگر با عنوان جدید همان اسلاید را بدون هیچ `{{` باقی‌مانده بازتولید می‌کند. |
| `test_rejection_saves_nothing_and_logos_are_bundled` | رد کردن → `done` با `status="rejected"` و صفر `Skill`؛ در اجرای دوم با تایید، assetهای `acme` (آپلود کاربر)، `found` و `img_cafe0001` همه در manifest هستند و `acme` با `kind="png"` و `label="Acme"` — یعنی لوگوهای کاربر با اسکیل سفر می‌کنند. |

**`tests/test_chat_skills.py`** — با `pytest.mark.django_db`؛ fixture `env` یک اجرای `done` با canvas در `output`، workspace آماده، اسکیل `partners` **تاییدشده** و یک `Ctx` با scope `orchestrator` و `{"renderer": renderer}` می‌سازد.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_list_and_read_skill` | `list_skills` ردیفی با `slug="partners"`، `use_when` شروع‌شده با «Use for a slide»، slotهای `["title","logos"]` و assetهای `["acme"]` می‌دهد؛ `read_skill` متن `partners@1` + «Fixed (never change)» + «DEFAULT DATA» + «Acme» دارد؛ slug ناشناخته و نسخه‌ی ۷ خروجی «ERROR» می‌دهند. |
| `test_use_template_builds_renders_and_the_new_slide_is_visible_to_the_orchestrator` | خروجی «wrote slides/main/s9.html from partners@1» و «all automatic checks passed»؛ `renders/main/s9.png` ساخته می‌شود؛ `list_slides` آن را «s9 [extra]» نشان می‌دهد (خارج از سناریو ولی شناخته‌شده)؛ `slide_card` مقدار `assets_used[0].caption == "Acme"` و `status == "ok"` دارد؛ قالب ناموجود «ERROR». |
| `test_creating_a_skill_requires_the_interview` | بدون interview یا با interview بدون keep/vary، ساخت مدل آرگومان رد می‌شود؛ ساخت موفق یک `Run` با `workflow="skill_author"` می‌سازد و `runner.start` با همان id صدا زده می‌شود؛ `request` شامل `source_run_id`، `scenes` و `keep` درست است؛ scene ناشناخته «ERROR: unknown scenes» و slug موجود «ERROR: skill 'partners' exists». |
| `test_upgrade_adds_a_logo_as_a_draft_and_can_be_previewed_before_approval` | `add_logo_from_asset` با asset همان اجرا «created DRAFT partners@2» می‌دهد ولی `resolve` هنوز ۱ است؛ `version="2"` بدون `preview` خطا و با `preview=True` رندر `partners@2` با دو لوگو؛ `asset_id` ناموجود و slug ناشناخته هر دو «ERROR». |

تست‌های پنل اسکیل (تایید/رد، آپلود لوگو، هدرهای `skill_file`) در `test_panel_htmx.py` هستند.

## معیار پذیرش
- [ ] سه فایل تست بالا و تست‌های پنل اسکیل در `test_panel_htmx.py` سبز.
- [ ] **روی ماشین خودت (Chromium + مدل واقعی):** از یک اسلاید خوب اسکیل بساز؛ «اصلی» و «بازتولیدشده» در صفحه‌ی تایید نزدیک باشند (فاصله ≤ ۰٫۰۲)؛ بعد با `use_template` یک اسلاید جدید با متن دیگر بساز و ظاهرش هم‌سبک باشد. آستانه‌ی ۰٫۰۲ را روی نمونه‌های واقعی خودت تنظیم کن.
- [ ] **روی ماشین خودت:** یک لوگوی جدید از پنل اضافه کن؛ draft ساخته شود، پیش‌نمایش درست باشد، بعد از تایید `latest` عوض شود و پروژه‌ی پین‌شده به v1 همان بماند.

## دام‌ها
- مقایسه‌ی پیکسلی به رندر قطعی نیاز دارد (CDN با نسخه‌ی pin‌شده + کش، وزیرمتن محلی)؛ وگرنه فاصله‌ی کاذب می‌دهد.
- اسلایدی که به محتوای خاص چسبیده باشد قالب خوبی نمی‌شود؛ مصاحبه (متغیر/ثابت) برای همین است. قالب‌های بیش‌ازحد مشابه انتخاب را سخت می‌کنند: `description` هر اسکیل را دقیق بنویس («چه موقع استفاده شود»).
- عکس JPEG داخل اسکیل دوباره‌کدگذاری می‌شود (کیفیت ۹۰)؛ لوگوی PNG بدون افت می‌ماند و SVG فقط پاک‌سازی می‌شود.
- مصاحبه یک رفتار prompt است، ولی **ساخت بدون مصاحبه را اعتبارسنجی pydantic رد می‌کند.**
