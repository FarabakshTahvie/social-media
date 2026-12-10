# فاز ۷ — پژوهش، سناریو و تایید انسانی

**هدف:** از یک موضوع به یک `ScenarioPackage` معتبر برسیم و قبل از هر کار پرهزینه (تصویر و ساخت اسلاید) **شما تایید یا ویرایش کنید**.
**پیش‌نیاز:** فازهای ۴ تا ۶.

## قراردادهای بین ایجنت‌ها
همه‌ی ارتباط‌ها JSON کوچک و تایپ‌شده با pydantic هستند. تصویر فقط به‌شکل `asset_id`.

| قرارداد | تولید می‌کند | مصرف می‌کند |
| --- | --- | --- |
| `ResearchBrief` | ایجنت پژوهش (+ ساختاردهی) | Orchestrator |
| `ScenarioPackage` (کانواس، صحنه‌ها، `asset_needs`) | Orchestrator | تایید انسانی، Assets agent، Builderها |
| نگاشت `scene_id → [asset_id]` | زیرگراف `image_finder` (فاز ۵) | گراف (به صحنه‌ها وصل می‌کند) |

**`DesignSpec` (جدید):** `ScenarioPackage.design` یک قرارداد طراحی برای کل دک است (پالت `#rrggbb`، فونت‌ها، مقیاس تایپ، فاصله‌ها، چیدمان هر نقش صحنه از بین `hero-top/text-center/split/full-bleed/quote/cta`، `logo_asset_ids`، یادداشت هنری). چون هر اسلاید را یک Builder جدا می‌سازد، این تنها چیزی است که دک را یکدست نگه می‌دارد؛ همراه سناریو **تایید می‌شود** و بعد از تایید به `slide-kit/design.css` تبدیل می‌شود.

`ScenarioPackage` تضمین می‌کند: شناسه‌ی صحنه یکتا و با الگوی `^[a-z0-9_-]{1,24}$`، ۱ تا ۱۲ صحنه، هر `asset_need` به صحنه‌ی موجود اشاره کند؛ و `check_assets()` ارجاع به asset ناموجود را گزارش می‌دهد.

## ایجنت‌ها و پروفایل‌ها
- **Research agent** (`search_agent`): ابزارهای `web_search`، `read_page` و خواندن فایل. حداکثر ۶ تماس ابزار؛ خروجی: یادداشت متنی. سپس `generate_model` آن را به `ResearchBrief` تبدیل می‌کند.
- **Orchestrator** (`orchestrator`): `generate_model` با `ScenarioPackage`؛ در بازنویسی، فیدبک شما به prompt اضافه می‌شود.
- **نود `approval`**: `interrupt({"kind": "approve_scenario", "scenario": …})`.
  - رد ← `goto="scenario"` با فیدبک؛
  - تایید ← ادامه؛
  - تایید با **سناریوی ویرایش‌شده** ← دوباره با pydantic validate می‌شود؛ اگر نامعتبر بود به Orchestrator برمی‌گردد با پیام خطا (نمی‌گذاریم ورودی دستی خراب وارد ساخت شود).
- هیچ دانلود تصویر یا ساخت اسلایدی قبل از تایید رخ نمی‌دهد (تست e2e این را چک می‌کند). بعد از تایید، نود `prep_assets` فقط `asset_needs` را به ورودی `image_finder` تبدیل می‌کند (بدون LLM).

## وظایف
1. `contracts.py` و `prompts.py`.
2. نودهای `research`، `scenario`، `approval` در `graphs/slides.py` (فاز ۸ بقیه‌ی گراف را کامل می‌کند).
3. پنل: کارت تایید از قبل در `_events.html` هست؛ بررسی کن JSON سناریو ویرایش و ارسال شود.
4. تست قراردادها.

## فایل‌های پیاده‌سازی
**`apps/workflows/contracts.py`** — قراردادهای pydantic.
- `ResearchBrief` (`topic`، `key_points` حداقل ۱، `facts` = `Fact(text, source_url)`، `sources`، `open_questions`)؛ `Canvas` ۱۰۸۰×۱۳۵۰، هر بعد ۳۲۰..۴۰۰۰.
- `DesignSpec`: پالت `bg #0f172a`، `fg #f8fafc`، `muted #94a3b8`، `accent #38bdf8`، `accent_2 #a78bfa`؛ فونت `Vazirmatn`؛ `font_h1=84` (۴۰..۱۶۰)، `font_h2=56` (۲۸..۱۲۰)، `font_body_size=40` (۲۴..۷۲)، `safe=72`، `gap=32`، `radius=28`؛ `layouts` (پیش‌فرض `DEFAULT_LAYOUTS`: `hook→hero-top`، `body→text-center`، `data→split`، `quote→quote`، `cta→cta`)، `logo_asset_ids`، `notes`. پالت باید `^#[0-9a-fA-F]{6}$` و چیدمان در `LAYOUTS` باشد؛ `layout_for()` نبودِ نقش را به `text-center` می‌برد.
- `SceneSpec` (`id` = `^[a-z0-9_-]{1,24}$`، `role` پیش‌فرض `body`، `text`، `asset_ids`، `layout_hint`)؛ `AssetNeed` (`scene_id`، `query`، `purpose` = `hero/background/inline`، پیش‌فرض `hero`).
- `ScenarioPackage` (`title`، `language="fa"`، `canvas`، `design`، `scenes` ۱..۱۲، `asset_needs`)؛ شناسه‌ی تکراری و صحنه‌ی ناموجود خطا می‌دهند؛ `check_assets()` خطای `"<scene>: unknown asset <id>"` می‌دهد.

**`apps/workflows/prompts.py`** — پرامپت‌ها + تابع `builder_prompt()`.
- `RESEARCH`: منبع‌یابی با `web_search`/`read_page`، هرگز URL ساختگی، حداکثر ۶ تماس ابزار، خروجی یادداشت. `BRIEF`: تبدیل یادداشت به `ResearchBrief`، فقط واقعیت منبع‌دار. `SCENARIO`: زبان `fa`، ۵ تا ۱۰ صحنه، اولی hook و آخری CTA، حدود ۳۵ کلمه در هر صحنه، `asset_needs` فقط برای صحنه‌های عکس‌دار، هرگز `asset_ids`، و `design` کامل.
- `builder_prompt()` از `settings.RENDER_NETWORK` شاخه می‌گیرد: `offline` فقط فایل محلی، `allowlist` فهرست `RENDER_ALLOWED_HOSTS`، وگرنه هر هاست https؛ در حالت شبکه نسخه‌ی pin‌شده. دستور: یک اسلاید = یک HTML؛ لینک `base.css` سپس `design.css`؛ فقط رنگ/فونت/چیدمان design و کلاس `logo` برای لوگو؛ `<html lang="fa" dir="rtl">`؛ عکس فقط `../../assets/img_xxxx.jpg` بدون hot-link؛ از `aspect`/`luminance`/`lum_top`/`lum_bottom` برای `object-fit` و کنتراست؛ چرخه `fs_write` → `render_slide` → `fs_edit` برای هر `CHECK FAILED`/`LINT` → رندر دوباره.
- `ORCHESTRATOR_CHAT`: تنها ایجنت گفتگو، بدون ویرایش مستقیم — اول `slide_card`/`read_slide`/`view_slide`، بعد `delegate_edit` با دستور دقیق، حداکثر ۲ دور بازبینی، `find_image` برای عکس تازه، `list_skills`/`use_template`، مصاحبه قبل از `create_skill`، `propose_skill_upgrade` برای DRAFT. `EDITOR`: کوچک‌ترین `fs_edit` روی یک اسلاید، حفظ design، رندر و رفع خطاها.

**`apps/workflows/graphs/slides.py`** — نودهای `research`/`scenario`/`approval`.
- `State`: `topic`، `canvas`، `brief`، `scenario`، `feedback`، `needs` (`[{key, query, purpose}]`)، `assets` با reducer `image_finder.merge_asset_maps`، `find_reports`/`reports` با `operator.add`، `result`. دکوراتور `node` قبل و بعد `close_old_connections()` می‌زند.
- `research`: `run_agent` با پروفایل `search_agent`، ابزارهای `WEB_TOOLS` + `FS_TOOLS[:2]`، `max_steps=12`؛ سپس `generate_model` با `BRIEF` → `ResearchBrief` در `brief`.
- `scenario`: `feedback` (اگر بود) به‌شکل `REVISION REQUEST FROM THE USER: ...` به پیام می‌چسبد؛ `generate_model("orchestrator", ...)` با کانواس و `json.dumps(brief, ensure_ascii=False)` → `ScenarioPackage`؛ سپس `feedback` خالی می‌شود.
- `approval`: رد → `scenario` با فیدبک (پیش‌فرض `Please rewrite.`)؛ تایید با ویرایش دستی → `ScenarioPackage.model_validate` و در خطا `scenario` با `Your edit was invalid: <msg>` (بریده تا ۳۰۰)؛ وگرنه `prep_assets`.

### تست
**`tests/test_contracts.py`** — بدون دیتابیس.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_scenario_contract_rules` | `check_assets({"img_1"})` خالی و `check_assets(set())` برابر `["s1: unknown asset img_1"]`؛ شناسه‌ی تکراری، صحنه‌ی ناموجود `zzz` و `SceneSpec(id="Bad ID")` هر سه `ValidationError`. |
| `test_design_spec_is_validated_and_shared` | `layout_for("hook") == "hero-top"` و `layout_for("unknown-role") == "text-center"`؛ پالت `blue`، `layouts={"hook": "parallax"}` و `font_h1=400` رد می‌شوند؛ `design={"name": "calm"}` جزئی پذیرفته می‌شود. |

## معیار پذیرش
- [ ] `test_contracts.py` سبز.
- [ ] **روی ماشین خودت** (با مدل و کلید واقعی): یک موضوع بده؛ اجرا روی «منتظر تایید» بایستد و سناریو ۵ تا ۱۰ صحنه‌ی فارسی داشته باشد.
- [ ] رد با فیدبک «کوتاه‌تر» یک سناریوی جدید می‌سازد و دوباره می‌ایستد.
- [ ] ویرایش دستی که id تکراری دارد با پیام مشخص به Orchestrator برمی‌گردد.

## دام‌ها
- مدل‌های ارزان گاهی JSON را ناقص می‌دهند؛ `generate_model` دو بار ترمیم می‌کند. اگر باز هم شکست خورد، کیفیت prompt یا انتخاب مدل در پروفایل را عوض کن (نه منطق را).
- `interrupt()` نود را از اول دوباره اجرا می‌کند؛ نود `approval` عمداً هیچ کار جانبی ندارد.
