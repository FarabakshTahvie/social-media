# معماری ایجنت‌ها: ساخت و ویرایش فایل، رندر، و جابه‌جایی تصویر

> **از فاز ۲۹ §۱ (نمودار)، §۸ و §۱۱.۵ منسوخ‌اند؛ §۱۱.۹ را ببین.**

> **تغییرات این نسخه (بعد از بازبینی):** Orchestrator بعد از ساخت زنده می‌ماند و اسلایدها را می‌بیند (§۸)؛ Builderها یک `DesignSpec` مشترک دارند و وضعیت `needs_attention` وجود دارد (§۲ و ۳)؛ اسکیل/قالب (§۹)؛ `effort` متن آزاد (§۶).

## ۱. اصل اول: گراف ثابت، ایجنت‌های محدود
مسیر کار را **گراف LangGraph** تعیین می‌کند (چه نودی کِی اجرا شود، چه چیزی موازی باشد، کجا برای تایید شما بایستد). ایجنت‌ها فقط **داخل یک نود** با چند ابزار محدود کار می‌کنند و بعد برمی‌گردند. دلیل: رفتار قابل‌پیش‌بینی، ازسرگیری بعد از قطع شدن (چک‌پوینت)، تایید انسانی، موازی‌سازی امن و هزینه‌ی قابل‌کنترل.

```mermaid
flowchart LR
  A[init: workspace + slide-kit] --> B[research agent]
  B --> C[orchestrator: ScenarioPackage]
  C --> D{{approval: interrupt}}
  D -- reject + feedback --> C
  D -- approve / edited --> P[prep_assets: needs]
  P --> E[[image_finder subgraph<br/>query → Firecrawl → rank → download → vision pick]]
  E --> F[dispatch]
  F -- Send per scene --> G1[builder s1]
  F -- Send per scene --> G2[builder s2]
  F -- Send per scene --> G3[builder s3]
  G1 --> H[assemble: manifest]
  G2 --> H
  G3 --> H
```

| ایجنت | پروفایل (قابل‌تنظیم در پنل) | ابزارها | اجازه‌ی نوشتن | خروجی |
| --- | --- | --- | --- | --- |
| Research | `search_agent` | `web_search`، `read_page`، `fs_list/read` | `research/`، `notes/` | یادداشت ← `ResearchBrief` |
| Orchestrator | `orchestrator` | (بدون ابزار؛ خروجی ساختاریافته) | — | `ScenarioPackage` |
| Image finder (pipeline، نه ایجنت آزاد) | `image_query` + `vision` | Firecrawl `images`، `register_image` | assets فقط با `register_image` | نگاشت `scene → [asset_id]` + گزارش |
| Builder (به‌ازای هر صحنه) | `builder` | `fs_*` با lint، `render_slide`، `contact_sheet`، `look` | `slides/`، `notes/` | `slides/main/<scene>.html` + PNG |

نکته: در **فاز ساخت** Orchestrator فقط قرارداد (`ScenarioPackage` + `DesignSpec`) تولید می‌کند تا تایید شما روی یک JSON کوچک باشد؛ **بعد از ساخت** (§۸) ابزار دارد: می‌بیند و ویرایش را می‌سپارد.

**Builder چیست و چرا چندتاست؟** یک نوع ایجنت که برای هر اسلاید یک‌بار اجرا می‌شود (موازی): کانتکست کوچک، سریع، شکست جدا. یکدستی را **`DesignSpec` مشترک** (پالت، فونت، مقیاس، چیدمان هر نقش، لوگوها، یادداشت هنری؛ تاییدشده همراه سناریو و تبدیل‌شده به `slide-kit/design.css`) تضمین می‌کند. این را روی مدل واقعی بسنج؛ جایگزین‌ها: اسلاید اول به‌عنوان مرجع، یا یک Builder برای کل دک.

## ۲. فایل‌ها چطور ساخته و ویرایش می‌شوند
ایجنت‌ها **shell ندارند** و مسیر دلخواه نمی‌نویسند. همه‌چیز از یک `Workspace` ایزوله می‌گذرد: پوشه‌ی `media/jobs/<run_id>/`.

```text
media/jobs/<run_id>/
├─ canvas.json            ابعاد بوم (مثلاً 1080x1350)
├─ slide-kit/             base.css + fonts/  (کپی از قالب؛ ایجنت فقط می‌خواند)
├─ research/  notes/      یادداشت‌ها
├─ assets/img_ab12cd34.jpg   تصاویر دانلودشده (فقط ابزار asset می‌نویسد)
├─ slides/main/s1.html …     اسلایدهای HTML (Builder می‌نویسد)
├─ renders/main/s1.png …     خروجی رندر (فقط رندرر می‌نویسد) + _sheet.jpg
└─ manifest.json
```

**ابزارهای فایل** (همان چهار ابزار برای همه، با scope متفاوت):

| ابزار | کار |
| --- | --- |
| `fs_list(path, depth)` | درخت پوشه (فقط بخش‌های قابل‌خواندن) |
| `fs_read(path, start, end)` | متن با شماره‌ی خط، سقف ۴۰۰ خط در هر خواندن |
| `fs_write(path, content, overwrite=false)` | **فایل جدید**؛ اگر وجود داشته باشد خطا و راهنمایی |
| `fs_edit(path, old_str, new_str)` | جایگزینی **یک تکه‌ی یکتا**؛ صفر یا چند تطبیق = خطا با راهنمایی |

قوانین سخت (در `Workspace`، نه در prompt):
- مسیر فقط نسبی؛ `..`، مسیر مطلق و فرار از ریشه (از جمله با symlink، چون مسیر `resolve` می‌شود) رد می‌شوند.
- فقط پسوندهای متنی `.html .css .json .md .txt .svg`؛ سقف ۲۰۰KB؛ تصویر هرگز با `fs_write` نوشته نمی‌شود.
- scope هر ایجنت جدا؛ مثلاً Builder به `brief/` نمی‌تواند بنویسد و Research به `slides/` نمی‌تواند.
- هر Builder در مسیر صحنه‌ی خودش می‌نویسد (`slides/main/<scene>.html`)، پس موازی‌ها تداخل ندارند.

مثال یک ویرایش (آنچه مدل می‌فرستد و آنچه برمی‌گردد):
```json
{"name": "fs_edit", "arguments": {"path": "slides/main/s2.html", "old_str": "font-size: 84px", "new_str": "font-size: 64px"}}
```
```text
edited slides/main/s2.html
--- a/slides/main/s2.html
+++ b/slides/main/s2.html
@@ ... @@
-  h1 { font-size: 84px }
+  h1 { font-size: 64px }
LINT (fix before rendering):
- unknown asset '../../assets/img_zzzz.jpg'. Known: ['assets/img_ab12cd34.jpg']
```
چرا `fs_edit` به‌جای بازنویسی کل فایل: توکن کمتر، خطر کمتر برای خراب کردن بخش‌های درست، و diff دقیق در پنل.

**هر تغییر ثبت می‌شود:** یک ردیف `FileRevision` (diff + متن کامل بعد از تغییر) و یک رویداد `file` در تایم‌لاین. پس در پنل می‌بینی کدام ایجنت چه چیزی را کِی عوض کرد و می‌شود به نسخه‌ی قبل برگشت.

بعد از نوشتن یک `slides/*.html`، **lint** خودکار اجرا و نتیجه همان لحظه به مدل برمی‌گردد: CDN فقط از allow-list با https و نسخه‌ی pin‌شده، تصویر فقط محلی و ثبت‌شده، بدون iframe/object/embed، و `dir="rtl"` برای فارسی. خطای ابزار هم همیشه به‌صورت **متن** برمی‌گردد (نه استثنا) تا مدل خودش اصلاح کند.

## ۳. چرخه‌ی ساخت ← رندر ← بررسی ← اصلاح
```mermaid
sequenceDiagram
  participant B as Builder (LLM)
  participant T as Tools (Workspace + lint)
  participant R as Renderer (Chromium, offline)
  B->>T: fs_write slides/main/s1.html
  T-->>B: wrote … (+ LINT warnings, if any)
  B->>T: render_slide(path)
  T->>R: load file:// , block every other URL
  R-->>T: PNG + automatic checks
  T-->>B: "rendered … CHECK FAILED: outside canvas: h1 …"
  B->>T: fs_edit (fix)
  B->>T: render_slide(path)
  T-->>B: "all automatic checks passed"
  B-->>B: final answer (path) — stop
```
- **شبکه‌ی رندر با سیاست، نه آفلاین:** صفحه با `file://` باز می‌شود و Builder می‌تواند **فونت و کتابخانه** (Chart.js، GSAP، Google Fonts…) را از CDNهای allow-list بگیرد (`cdn.jsdelivr.net`، `cdnjs.cloudflare.com`، `fonts.googleapis.com`، `fonts.gstatic.com`؛ قابل‌تنظیم، یا حالت `open`). قیدها: فقط https، **نسخه‌ی pin‌شده** (تا رندر تکرارپذیر باشد)، آدرس خصوصی/loopback همیشه بسته (حتی با نام مجاز؛ IP resolve‌شده و ریدایرکت‌ها هم چک می‌شوند)، و **تصویر هرگز remote نیست** (فقط `assets/` از Firecrawl؛ حتی `<img>` از CDN مجاز مسدود است). هر پاسخ CDN روی دیسک کش می‌شود تا رندر سریع و بایت‌به‌بایت یکسان باشد.
- **بررسی‌های خودکار** (ارزان، بدون vision): المان بیرون از بوم، محتوای بریده‌شده، تصویر خراب، لود نشدن وزیرمتن، درخواست مسدودشده.
- **دیدن نتیجه فقط وقتی لازم است:** `render_slide(show=true)` یا `look(path, سوال)`؛ در حالت عادی Builder فقط با گزارش متنی کار می‌کند.
- **سقف و وضعیت:** «قدم» = یک تماس مدل (چند ابزار)؛ مسیر موفق ۳ تا ۵ قدم است و ۱۴ فقط سقف هزینه. هر اسلاید `ok` / `needs_attention` (رندر شده ولی هشدار، درخواست مسدود، HTML ویرایش‌شده بعد از آخرین رندر، یا توقف زودهنگام؛ در `output.attention`) / `failed` (PNG ندارد) است. بقیه‌ی اسلایدها ادامه می‌دهند. سقف ۲۰۰KB فایل فقط حفاظت است و با `WORKSPACE_MAX_TEXT_BYTES` عوض می‌شود.
- **خروجی:** `renders/main/<scene>.png` و `manifest.json` (حجم، sha256، و فهرست assetها با منبع).

## ۴. جابه‌جایی تصویر و workflow پیدا کردن عکس
**اصل:** تصویر در سیستم فقط یک **شناسه‌ی متنی + فراداده** است. بایت روی دیسک می‌ماند؛ متادیتا در دیتابیس؛ بین ایجنت‌ها فقط `asset_id` رد و بدل می‌شود. هیچ‌وقت base64 در state گراف، رویدادها یا تاریخچه‌ی پیام‌ها نمی‌ماند.

**پیدا کردن عکس یک workflow مستقل است** (`image_finder`: هم از پنل جدا اجرا می‌شود، هم زیرگراف گراف اصلی). فقط Firecrawl، و یک pipeline قطعی:

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant G as Graph state
  participant F as image_finder (per need, parallel)
  participant L as LLM (image_query)
  participant FC as Firecrawl
  participant REG as Asset registry (DB + disk)
  participant V as Vision model
  participant B as Builder
  O->>G: ScenarioPackage {scenes, asset_needs:[{scene:s1, query:"برج میلاد تهران", purpose:hero}]}
  G->>F: needs (text only) via prep_assets
  F->>L: expand: 2-3 queries (EN + original + specific)
  F->>FC: image search for every query (key rotation)
  FC-->>F: candidates (url, size, source page) — no pixels
  F->>F: rank: drop tiny/duplicates, fit aspect to purpose
  F->>REG: download top 4 [SSRF guard, size cap, Pillow, dedupe]
  REG-->>F: asset_ids + metadata (aspect, luminance, dominant color)
  F->>V: ONE numbered contact sheet "which fits best / none?"
  V-->>F: {best: 2, reason}
  F->>G: {"s1": ["img_ab12cd34"]} + report (queries, counts, verified)
  G->>B: scene s1 + asset briefs (text metadata)
  B->>B: writes <img src="../../assets/img_ab12cd34.jpg"> (lint verifies it is registered)
```

**چه چیزی کجاست:**

| داده | کجا | چه کسی می‌بیند |
| --- | --- | --- |
| بایت تصویر | دیسک `assets/img_*.jpg` | رندرر، پنل (`/panel/media/…`) |
| فراداده (ابعاد، aspect، رنگ غالب، روشنایی، کپشن، `source_url`، `page_url`) | جدول `Asset` | همه‌ی ایجنت‌ها به‌صورت متن |
| `asset_id` | state گراف، prompt، `ScenarioPackage` | همه |
| پیکسل | **فقط** درون یک تماس vision (contact sheet) یا یک نوبت `view_image` | مدل vision آن لحظه |

تست e2e دقیقاً همین را ثابت می‌کند: در کل یک اجرای کامل، تنها تماسی که تصویر داشت همان تماس vision با **یک** contact sheet بود.

**قضاوت محتوایی روی تصویر، از ارزان به گران:**
1. **فقط متادیتا:** `aspect` برای `object-fit`، `luminance` و `lum_top/lum_bottom` برای رنگ متن و scrim (پیش‌فرض Builder).
2. **انتخاب با vision در خود finder** (یک تماس به‌ازای هر need).
3. **`look(target, سوال)`:** مدل vision تصویر را می‌بیند و **جواب متنی** می‌دهد؛ کانتکست ایجنت اصلی دست نمی‌خورد.
4. **`view_image(target)`:** پیکسل فقط برای **یک نوبت** به خود ایجنت (اگر مدلش vision دارد).
5. **`contact_sheet(deck)`:** نمای کلی همه‌ی اسلایدها برای QA (فاز ۹).

**محافظ‌ها:** گراف فقط `asset_id`هایی را نگه می‌دارد که در registry هستند؛ `ScenarioPackage.check_assets` ارجاع نامعتبر را گزارش می‌دهد؛ lint هر `<img>` با asset ثبت‌نشده را رد می‌کند؛ شکست finder (هیچ عکسی، رد همه، نبودن کلید، قطع شدن vision) اجرا را نمی‌اندازد و در گزارش می‌ماند.

**ایمنی دانلود:** فقط http/https، میزبان خصوصی/loopback/link-local ممنوع (ریدایرکت‌ها هم چک می‌شوند)، سقف ۱۵MB، فقط content-type تصویر، تایید و بازکدگذاری با Pillow، حذف تکراری با sha256. منبع هر تصویر در `manifest.json` می‌ماند تا ارجاع و حق نشر را رعایت کنی.

### هزینه و کش وقتی `view_image` صدا زده می‌شود
شاید فکر کنی «تصویر را بعد از یک نوبت حذف کردن، کش پرامپت را خراب می‌کند». کش providerها **پیشوندی** است (فقط ابتدای پرامپت که بایت‌به‌بایت با تماس قبل یکی باشد ارزان حساب می‌شود). در حلقه‌ی ایجنت پیام تصویر همیشه **آخرین پیام** است:
- نوبت N+1: `[پیشوند P، …، پیام‌تصویر]` (تصویر برای مدل دیده می‌شود).
- نوبت N+2: `[پیشوند P، …، «[تصویر حذف شد]»، پاسخ N+1، …]`.

پیشوند P در هر دو نوبت یکی است و کش می‌خورد؛ تنها بخشی که از کش می‌افتد خود پیام تصویر است، که عمداً حذف شده و هرگز قابل‌استفاده‌ی مجدد نبود. بعد از آن، متن جایگزین ثابت است و کش از نو عادی کار می‌کند. پس **هزینه‌ی اضافه‌ی کش صفر است**؛ هزینه‌ی واقعی فقط توکن تصویر (حداکثر ۱۰۲۴px) در همان یک نوبت است. نگه‌داشتن تصویر در تاریخچه بدتر بود: در هر نوبت دوباره (با قیمت کش‌شده) حساب می‌شد و کانتکست را پر می‌کرد.
قاعده‌ی مهم: چیزی را **وسط** تاریخچه عوض نکن؛ این تنها چیزی است که کش را واقعاً می‌شکند.

دو چیز که کش را **واقعاً** خراب می‌کنند و در طراحی لحاظ شده‌اند:
1. **چرخش کلید وسط حلقه:** کش به حساب/کلید وابسته است. کلید `smart` برای هر `(run, agent, step)` **چسبنده** است و فقط روی خطا عوض می‌شود.
2. **fallback به provider دیگر:** ناگزیر است؛ فقط روی خطا اتفاق می‌افتد.
اثر را همیشه در ستون `cached_tokens` (پنل) ببین؛ تکیه‌ی من روی منطق پیشوندی است و با providerهای واقعی اندازه‌گیری نشده، و Claude از طریق endpoint سازگار با OpenAI ممکن است اصلاً کش نداشته باشد.

**چرا Orchestrator خودش تصویر نمی‌بیند؟** برنامه‌ریزی روی متن است؛ دیدن همه‌ی تصاویر هزینه و کانتکست را بالا می‌برد. اگر خواستی، `look/view_image` را به ابزارهایش اضافه کن؛ مرز امنیتی تغییر نمی‌کند.

## ۵. ارتباط ایجنت‌ها با هم: state، reducer، fan-out
- **state گراف فقط JSON کوچک** است: متن، قراردادها، `asset_id`ها، گزارش‌ها. محتوای بزرگ روی دیسک/DB است.
- **reducer** برای نتایج موازی: `reports` با `operator.add` و `assets` با `merge_dicts` جمع می‌شوند؛ هیچ شاخه‌ای دیگری را بازنویسی نمی‌کند.
- **fan-out:** `dispatch` برای هر صحنه یک `Send("build_slide", payload)` می‌زند؛ هر Builder فقط صحنه‌ی خودش و `asset brief`های خودش را می‌گیرد. خرابی یکی بقیه را نمی‌اندازد.
- **تایید انسانی:** `interrupt` اجرا را در چک‌پوینت نگه می‌دارد؛ پنل payload را نشان می‌دهد و `Command(resume=…)` ادامه می‌دهد. تا تایید نشود، هیچ دانلود تصویر یا ساخت اسلایدی شروع نمی‌شود.

## ۶. هر نوبت مدل از Gateway می‌گذرد
حلقه‌ی ایجنت (`run_agent`) برای هر نوبت `router.generate` را صدا می‌زند؛ پس چرخش کلید (با کلید چسبنده برای حفظ کش)، fallback مدل و ثبت توکن در **هر قدم ابزار** هم فعال است. اگر وسط یک حلقه مدل عوض شود (مثلاً DeepSeek ← Gemini)، تاریخچه‌ی OpenAI-style حفظ می‌شود و داده‌ی مخصوص provider در `provider_data` می‌ماند: امضای فکر Gemini عیناً برگردانده می‌شود، برای تاریخچه‌ی بیگانه امضای ساختگیِ مستندات گذاشته می‌شود، و `reasoning_content` فقط برای DeepSeek ارسال می‌شود. ابزارها با JSON Schema (از pydantic) به همه‌ی providerها یکسان داده می‌شوند.

**`effort` (میزان reasoning):** متن آزاد روی هر گام (`xhigh`، `max`، هر مقدار آینده)؛ نگاشت به پارامتر هر provider داده است (`LLMModel.effort_template` با `{effort}`، `effort_overrides`، پیشنهاد UI). خالی = پیش‌فرض مدل. در سید خالی است تا چیزی نشکند.

## ۷. آنچه در پنل می‌بینی
هر نوبت مدل (مدل، کلید، شماره‌ی تلاش، توکن ورودی/خروجی/reasoning/cache، تاخیر، هزینه‌ی تخمینی، request و response کامل)، هر فراخوانی ابزار با آرگومان و نتیجه، هر diff فایل، هر رندر با تصویر و هشدارها، هر asset با بندانگشتی و فراداده، و نقطه‌ی توقف تایید. این‌ها از اتحاد `RunEvent` + `LLMCall` + `FileRevision` ساخته می‌شود.

## ۸. Orchestrator بعد از ساخت: می‌بیند و ویرایش را می‌سپارد
کاربر فقط با Orchestrator حرف می‌زند، پس باید بداند «اسلاید ۳» چیست. چشم‌هایش: `list_slides` (وضعیت زنده)، **`slide_card`** (متن: عنوان/متن، assetهایی که HTML واقعاً دارد، چیدمان، نسخه‌ها، تغییرات اخیر، مشکلات رندر)، `view_slide` (تصویر فقط یک نوبت)، `look_slide`، `contact_sheet`. Orchestrator کد اسلاید را نمی‌خواند؛ دستورش به ویرایشگر به زبان چیزهای دیدنی است و ویرایشگر خودش فایل را می‌خواند. دست‌هایش: `delegate_edit(scene, دستور دقیق)` که یک **ویرایشگر** (ابزارهای Builder + lint + رندر) را روی فایل موجود اجرا می‌کند، و `find_image`. خودش فایل نمی‌نویسد. حلقه: ببین ← دستور دقیق ← `delegate_edit` ← دوباره ببین ← حداکثر ۲ دور ← خلاصه. مکالمه فقط متن است (`RunMessage`)؛ کار ابزارها در تایم‌لاین زنده می‌آید. (جزئیات: فاز ۱۰.)

پیکسل فقط یک نوبت به Orchestrator می‌رسد؛ حافظه‌ی او متن است: `view_slide` همراه تصویر یک توضیح متنی vision هم می‌دهد، `look_slide` چند اسلاید را در یک تماس می‌پرسد و نوبت تصویر با قاعده‌ی «اول بنویس بعد عمل کن» شروع می‌شود. ابزاری که دوبار پشت‌سرهم خرابی سیستمی بدهد تا پایان همان نوبت خاموش می‌شود و هر نوبت چت در پایان یک جمع‌بندی برای کاربر می‌نویسد.

## ۹. اسکیل/قالب: «همان را دوباره بساز»
از اسلایدهای خوب یک **اسکیل نسخه‌دار** ساخته می‌شود: `SKILL.md` (چه موقع، ثابت، متغیر، اجباری)، `design.json`، قالب‌های Django، **داده‌ی جدا** (متن‌ها و فهرست لوگوها)، assetها، نمونه‌ی مرجع، CHANGELOG. جریان: **مصاحبه‌ی اجباری** ← LLM اسلاید را به قالب+داده تبدیل می‌کند ← **بازتولید و مقایسه‌ی پیکسلی** با اصل (≤ ۰٫۰۲، تا ۳ تلاش با بازخورد عددی؛ نشد ذخیره نمی‌شود) ← تایید شما با نمایش اصل/بازتولید ← v1. **ارتقا** (مثلاً یک لوگو): فقط داده + asset عوض می‌شود، HTML بایت‌به‌بایت همان؛ نسخه‌ی draft جدید، پیش‌نمایش، تایید شما؛ تاییدشده‌ها تغییرناپذیر و قابل پین (`skill@2`). SVG لوگو با allow-list پاک‌سازی می‌شود. (جزئیات: فاز ۱۱.)

## ۱۰. امنیت در یک نگاه
مسیر فقط در Workspace و با scope؛ بدون shell؛ رندر با سیاست شبکه (CDN allow-list با نسخه‌ی pin‌شده، تصویر فقط محلی، آدرس خصوصی همیشه بسته، ریدایرکت بازبینی‌شده)؛ دانلود با SSRF guard؛ کلیدها رمزنگاری‌شده و هرگز در لاگ؛ متن مدل در پنل فقط escape‌شده و با DOMPurify.

## ۱۱. ورودی کاربر (`Upload` ← `Asset`) و جریان Orchestrator اول
آپلودهای کاربر (تصویر، لوگو SVG پاک‌سازی‌شده، صوت و سند `txt/md/pdf/docx`) فقط از `store_upload` وارد می‌شوند؛ تصاویر/لوگوها با `register_upload` به `Asset(found_by="user")` می‌روند و متن اسناد استخراج‌شده در `research/inputs/<id>.txt` ذخیره می‌شود. در گراف اصلی، پس از `init` نود `plan` (پروفایل `orchestrator`) اجرا می‌شود که اسناد را با `read_document` تکه‌تکه می‌خواند، صوت را با `transcribe_audio` به متن تبدیل می‌کند و در صورت نیاز پژوهش وب را با `web_research` (حداکثر ۳ بار) به `search_agent` می‌سپارد؛ سپس `scenario` قرارداد `ScenarioPackage` (و در حالت `canvas_mode="auto"` ابعاد بوم هم‌تراز با `snap_canvas`) را می‌نویسد (فاز ۲۰).

## ۱۱.۵ بازبینی بصری کور (`visual_qa`) و حلقه‌ی اصلاح (`review`)
پس از ساخت همه‌ی اسلایدها (وقتی `QA_ENABLED=True`)، نود کور `visual_qa` (پروفایل `vision`، عامل `qa`) بدون دریافت متن یا موضوع اسلایدها و فقط با `DesignSpec`، ابعاد بوم و جفت‌های برچسب‌دار `(scene_id + layout, PNG)` گزارش `QAReport` می‌سازد و همراه خطاهای خودکار `scene_state` بررسی می‌کند. در صورت وجود `blocker`، نود `review` (عامل `orchestrator:review`) با ابزارهای خواندن/دیدن و `delegate_edit` اسلایدهای مشکل‌دار را از طریق ویرایشگر اصلاح می‌کند (حداکثر `QA_MAX_ROUNDS` دور). در `assemble`، گزارش کوتاه فارسی (`final_report`) ساخته و یک بار به‌عنوان `RunMessage(role="assistant")` ثبت می‌شود (فاز ۲۱).

## ۱۱.۶ روند کار، تزریق `why` و فضای کار پروژه
تمام ابزارهای ایجنت‌ها فیلد `why` را به‌صورت متمرکز از طریق `ToolSpec.schema()` دریافت می‌کنند و `run_agent` قبل از اعتبارسنجی مدل آرگومان‌ها آن را جدا کرده و در رویداد `tool_call` ثبت می‌کند؛ همچنین در صورت اتمام گام‌ها (`max_steps`) نوبت جمع‌بندی `finalize` با تاریخچه‌ی تخت‌شده بدون ابزار اجرا می‌شود تا سناریوی بدون منبع تولید نشود. رابط کاربری پروژه سه‌ستونه است و روند کار را از ماژول `apps.panel.flow` و درخت فایل را از `apps.panel.tree` با یک پولر سبک واحد (`/flow/`) می‌خواند. تماس‌های Firecrawl نیز مستقیماً از طریق کلاینت REST پیاده‌سازی شده تا پیشوند مسیر در gateway حفظ شود (فاز ۲۲).

## ۱۱.۷ رونویسی با API اختصاصی (Whisper و مشابه)
مدل‌های `LLMModel.api="transcriptions"` هم از همان `router.generate` می‌گذرند: روتر برای آن‌ها به‌جای `adapter.chat` متد `adapter.transcribe` را صدا می‌زند (آپلود multipart به `{base_url}/audio/transcriptions`) و گامی که نمی‌تواند سرویس بدهد (بدون بخش صوتی، قالب `aac`، آداپتر بدون `transcribe`) را **رد** می‌کند نه خطا، تا fallback به مدل چندرسانه‌ای نمیرد. خروجی هم `text` ساده است (آزمایشگاه) و هم `json_text` به شکل `TranscriptDoc` که `generate_model` ترجیح می‌دهد (فاز ۲۳).

## ۱۲. اسکیل راهنما (`playbook`)
`Skill.kind` دو نوع `template` و `playbook` دارد؛ اتصال به هر ایجنت با `SkillBinding` تنظیم می‌شود و هنگام شروع پروژه در `Run.skills` snapshot می‌شود. `skill_runtime.for_run` بسته به ابزاردار بودن نقش (`research`، `builder`، `editor`، `orchestrator_chat`) اسکیل را به‌صورت `index` (با ابزارهای فقط‌خواندنی `skill_list`، `skill_read`، `skill_view_image`) یا برای نقش‌های بدون ابزار (`scenario`، `skill_author`) به‌صورت `inline` تحویل می‌دهد؛ پوشه‌ی `scripts/` هرگز اجرا یا خوانده نمی‌شود (فاز ۱۶).

## ۱۳. گفتگوی آزمایشگاه و کش
`ChatThread` با `run_id=thread.id` تماس‌های `LLMCall` را ثبت می‌کند تا کلید چسبنده (`smart`) در تمام نوبت‌ها حفظ شود و تاریخچه‌ی گفتگو append-only بماند. `cache_state` سن آخرین تماس موفق را با `Provider.cache_ttl_seconds` می‌سنجد و در صورت انقضای احتمالی کش برای کانتکست بزرگ‌تر از `CACHE_WARN_MIN_TOKENS` مودال هشدار هزینه نمایش می‌دهد (فاز ۱۵).

## ۱۱.۸ حالت تک‌نفره (`solo`)
با `Run.input["agent_mode"]="solo"` گراف بعد از `init` به نود `solo` می‌رود و ایجنت `chat` (پروفایل `chat_agent`) با ابزارهای فایل، رندر، وب، تصویر و دیدن به‌علاوه‌ی `set_plan` کل دک را می‌سازد. تایید انسانی، ساب‌ایجنت و QA کور ندارد. نوبت‌های بعدی از همان `run_turn` می‌آیند و ایجنت خودش ویرایش می‌کند (فاز ۲۷).

## ۱۱.۹ تیم با رشته‌ی پایدار (فاز ۲۹)
گراف slides فقط `init → orchestrate → END` است. Orchestrator یک گفتگوی واحد از اول تا آخر پروژه دارد (`AgentThread`) و خودش برنامه می‌نویسد (`set_plan`)، تایید می‌خواهد (`request_approval`؛ وضعیت در `Run.output["approval"]`)، از ایجنت تصویر عکس می‌گیرد (`ask_image_agent`)، سازنده‌ها را موازی اجرا می‌کند (`build_slides`) و با سازنده‌ی همان اسلاید حرف می‌زند (`ask_builder`، `instruct_builder`). هر سازنده رشته‌ی پایدار اسلاید خودش را دارد و جستجوی تصویر ندارد: فقط `asset_id`هایی را می‌شناسد که Orchestrator بدهد. ویرایش‌های کاربر در کارت تایید در طرح ذخیره و به‌صورت یک پیام به همان رشته داده می‌شود، پس Orchestrator روی طرح قبلی خودش ادامه می‌دهد.

## ۱۱.۱۰ حالت سازنده‌ی واحد (فاز ۳۱)
در `team` هر اسلاید رشته‌ی سازنده‌ی خودش را دارد و فقط `DesignSpec` را با اسلایدهای دیگر شریک است؛ پس جزئیات ریز از اسلایدی به اسلاید دیگر فرق می‌کند. در `one_builder` Orchestrator و ایجنت تصویر همان‌اند ولی یک سازنده با رشته‌ی `builder:deck` اسلایدها را به ترتیب می‌سازد و هرکدام را با حافظه‌ی همه‌ی قبلی‌ها. هزینه‌اش زمان (ترتیبی) و رشد کانتکست سازنده است؛ ویرایش‌ها هم از حافظه‌ی کل دک بهره می‌برند.

## ۱۱.۱۱ بینایی چندتصویری (فاز ۳۲)
`look` و `look_slide` چند تصویر را با یک سوال به مدل بینایی می‌دهند. برای اینکه مدل عکس‌ها را قاطی نکند، شناسه‌ی هر تصویر هم در متن پیش از آن، هم روی خود تصویر (نوار تیره‌ی اضافه‌شده در بالا) آمده است؛ جواب JSON روی مجموعه‌ی بسته‌ی شناسه‌هاست و در کد اعتبارسنجی می‌شود و متن نهایی را کد می‌سازد. `mode="each"` برای «کدام‌ها X دارند»، `mode="compare"` برای «چه چیزی فرق دارد». پیکسل فقط درون همان تماس است و حافظه‌ی ایجنت همان متن برگشتی است.

## ۱۱.۱۲ مقاله‌نویس (فاز ۳۳)
Orchestrator با `ask_writer` اتچمنت‌ها و اسلایدها را به مقاله‌نویس می‌دهد. مقاله‌نویس رشته‌ی پایدار خودش (`writer`)، پژوهشگر (`writer-search`) و ایجنت تصویر (`writer-image`) خودش را دارد و در `article/*.md` می‌نویسد (با `with_article_lint` روی نوشتن و ویرایش). گزارشش همراه با کد مقاله (`articles.report_block`) به Orchestrator برمی‌گردد و Orchestrator در صورت بریده‌شدن گزارش از `read_article` استفاده می‌کند. پنل گروه «مقاله» را در درخت چپ زیر اسلایدها نشان می‌دهد و در مرورگر با marked و DOMPurify (`ARTICLE_OPTS` + `localizeMedia`) رندر می‌کند. ویدیوهای کاربر با `vid_<sha8>` ثبت و بدون نمایش به هیچ مدل بینایی مستقیماً به‌صورت `<video controls>` با پشتیبانی HTTP Range در مقاله پخش می‌شوند.

## ۱۱.۱۳ انتشار در تلگرام (فاز ۳۴)
`publish_telegram` ابزار Orchestrator است و `pauses`: فقط یک `SocialPost(pending)` با فهرست مرتب اسلایدها (شناسه‌ی اسلاید + sha256 رندر) و کپشن می‌سازد و نوبت را تمام می‌کند. پنل کارت پیش‌نمایش را زیر روند کار (ستون وسط) نشان می‌دهد؛ «تایید و انتشار» `publish.claim` (اتمی) و `publish.send` را اجرا می‌کند: PNGها دوباره خوانده و با sha256 پیش‌نمایش مقایسه می‌شوند و یک پیام Rich (کاروسل `tg-slideshow` + کپشن) با `sendRichMessage` به کانال می‌رود. شکست ارسال پست را `pending` نگه می‌دارد. نتیجه‌ی تایید یا رد به‌صورت یک پیام به رشته‌ی Orchestrator می‌رسد. توکن بات فقط در `SocialAccount` (رمزنگاری‌شده) است؛ URL درخواست توکن دارد و هرگز لاگ یا ذخیره نمی‌شود.

## ۱۱.۱۴ مشتری‌یاب (فاز ۳۵)
گراف `leads` یک pipeline شش‌نودی است: `init → plan → collect → process → enrich → finalize`. `plan` با `lead_planner` کوئری‌ها را می‌نویسد (اعتبارسنجی cooldown/تکراری/سقف در کد و fallback قطعی از `topics × dims`)؛ `collect` آدرس‌های بذر و نتیجه‌های جستجو را در `SourcePage` صف می‌کند؛ `process` با `ThreadPoolExecutor` صفحه‌ها را از `fetcher.fetch` (httpx سپس Firecrawl) می‌گیرد و در thread اصلی `apply` می‌کند. لایه‌های dedupe به ترتیب ارزان به گران‌اند: `url_key` + TTL ← `content_hash` ← `simhash` ← `lead_extractor` ← داور `lead_judge` فقط برای نام‌های بین ۸۰ و ۹۲. `resolve.LeadIndex` ادغام را با شناسه‌ها (تلفن/ایمیل/سایت/شبکه که کد از صفحه استخراج کرده) و سپس نام انجام می‌دهد؛ هر مقدار `Evidence` دارد و merge فقط fill-if-empty است. `enrich` برای leadهای بالای آستانه و بی‌تماس یک جستجوی متمرکز (`focus_lead`) می‌زند. `finalize` پوشش سلول‌ها را ثبت و خلاصه‌ی فارسی را در `Run.output` می‌گذارد.
مرز اجرا: `workflow="leads"` فقط با Celery (`leads.tick` هر دقیقه + `leads.execute` روی صف `leads`) اجرا می‌شود؛ `runner.claim_for_worker` شروع را اتمی می‌کند، `runner.heartbeat` هر ۱۵ ثانیه `Run.heartbeat_at` را می‌نویسد و `runner.is_orphan` برای leads فقط از heartbeat تصمیم می‌گیرد. اسلایدها و چت همچنان thread در پروسه‌ی وب‌اند. پنل در `/panel/leads/` کمپین‌ها، جدول leadها (htmx)، مودال جزئیات با شواهد و خروجی CSV می‌دهد.

## ۱۴. محدودیت‌ها و ریسک‌های شناخته‌شده
- **رندر Chromium** در محیط آزمایش من اجرا نشد؛ منطق اطرافش (سیاست شبکه و کش CDN، lint، ابزارها، گراف، e2e با رندرر جعلی) تست شده است؛ فقط اتصال Playwright تست نشده. روی ماشین خودت باید یک بار اجرایش کنی (معیار پذیرش فاز ۸).
- Chromium یک نمونه‌ی مشترک و رندرها پشت‌سرهم‌اند؛ برای حجم بالا pool لازم است.
- با باز بودن CDN، اولین رندر هر URL جدید به شبکه وابسته است؛ کش دیسکی و نسخه‌ی pin‌شده بعدش تکرارپذیری می‌دهد. اسکریپت inline مدل در مرورگر بدون کوکی و با شبکه‌ی محدود اجرا می‌شود؛ خطر باقی‌مانده فقط GET به CDNهای مجاز است.
- کیفیت انتخاب تصویر به Firecrawl و مدل vision وابسته است؛ کیفیت query فارسی را روی موضوع‌های واقعی خودت بسنج.
- بررسی SSRF قبل از اتصال DNS را چک می‌کند و در برابر DNS rebinding کامل نیست؛ برای ابزار شخصی کافی، برای سرویس عمومی نه.
- ورودی صوت inline حدود ۱۸MB است؛ بیشتر از آن نیاز به تکه‌کردن یا Files API دارد.
- کیفیت طراحی اسلاید به مدل Builder و prompt وابسته است؛ بررسی‌های خودکار عیب‌های فنی را می‌گیرند، نه زیبایی را. QA بصری (فاز ۹) کمک می‌کند ولی داوری نهایی با شماست.
- حق نشر تصاویر وب با شماست؛ منبع هر تصویر ثبت می‌شود.
