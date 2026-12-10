# فاز ۱۶ — اسکیل‌های دستی و اتصال جداگانه به هر ایجنت

**هدف:** کاربر بتواند اسکیل‌های خودش (مثل پوشه‌ی `unslop` با `SKILL.md`، `references/` و ...) را آپلود کند و برای **هر ایجنت جداگانه** تعیین کند چه اسکیلی ببیند، جدا از اسکیل‌های قالبی که `skill_author` می‌سازد.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۵.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل

- مدل `Skill` فقط «قالب اسلاید بازتولیدشده» است (`manifest` با کلیدهای `templates` و `assets`)؛ نوع و اتصال به ایجنت ندارد.
- صفحه‌ی `/panel/skills/` فقط آپلود لوگو برای اسکیل‌های از قبل ساخته‌شده دارد؛ آپلود اسکیل از بیرون ندارد.
- هیچ‌کدام از `research`، `scenario`، `build_slide`، `delegate_edit` و چت Orchestrator اسکیل متنی را نمی‌بینند و ابزاری برای خواندنش ندارند.
- کد فعلی با اسکیل غیرقالبی می‌شکند: `list_skills`، `read_skill` و `_skill_ctx` مستقیم `manifest["templates"]` را می‌خوانند، و `_persist_manifest` فایل `SKILL.md` را از روی manifest قالبی بازنویسی می‌کند.

## تصمیم‌ها

1. **دو نوع اسکیل:** `template` (فعلی؛ ساخته‌شده با `skill_author` و فقط برای `use_template` در چت Orchestrator) و `playbook` (راهنمای متنی دستی: `SKILL.md` + فایل‌های مرجع). بقیه‌ی این سند درباره‌ی `playbook` است.
2. **اتصال با `SkillBinding(skill, agent)`**، نه فیلد روی `Skill`؛ ماتریس «اسکیل × ایجنت» در UI.
3. **پیش‌فرض: هیچ اتصالی نیست.** اسکیل تازه به هیچ ایجنتی وصل نمی‌شود تا هزینه‌ی توکن غافلگیر نکند.
4. **دو حالت تحویل** (`delivery`): `index` (فقط نام و توضیح در سیستم‌پرامپت + ابزارهای خواندن) و `inline` (متن `SKILL.md` داخل پرامپت). ایجنت‌های بدون حلقه‌ی ابزار (`scenario`، `skill_author`) فقط `inline` می‌توانند.
5. **عکس لحظه‌ای (snapshot) در `Run.skills`:** در لحظه‌ی ساخت اجرا ثبت می‌شود کدام اسکیل و **کدام نسخه** به کدام ایجنت می‌رسد؛ تغییر بعدی اتصال، اجرای در حال انجام را عوض نمی‌کند و پیشوند پرامپت (کش) ثابت می‌ماند.
6. **فقط‌خواندنی و بی‌اجرا:** `scripts/` ذخیره و اجرا نمی‌شود (ایجنت‌ها shell ندارند)؛ ابزارها فقط متن می‌خوانند و فقط از اسکیل‌های snapshot همان ایجنت.
7. **نسخه‌دار و تغییرناپذیر** مثل قبل (قاعده‌ی ۱۳): آپلود هر بار نسخه‌ی draft جدید می‌سازد و با تایید کاربر فعال می‌شود.

## ایجنت‌ها

**`apps/workflows/skill_runtime.py`**

**نقش‌ها:** دیکشنری `ROLES` شش نقش را با یک `dataclass` به نام `Role` نگه می‌دارد: `research` (پژوهشگر، ابزار دارد)، `scenario` (نویسنده‌ی سناریو و DesignSpec، **بدون** ابزار)، `builder` (سازنده‌ی اسلاید)، `editor` (ویرایشگر اسلاید)، `orchestrator_chat` (تعاملی، پس می‌تواند از کاربر بپرسد) و `skill_author` (سازنده‌ی اسکیل قالبی، بدون ابزار). هر `Role` سه فیلد دارد: `label` فارسی، `tools` (حلقه‌ی ابزار دارد؟) و `interactive`. کلیدهای همین دیکشنری، مقدار مجاز ستون `SkillBinding.agent` هستند.

**دو پرامپت مقدمه:** `PREAMBLE` برای ایجنت‌های خودکار و `PREAMBLE_INTERACTIVE` برای نقش تعاملی. هر دو به مدل می‌گویند این اسکیل‌ها راهنمای خودِ صاحب پروژه‌اند و باید رعایت شوند، ولی ایجنت نمی‌تواند اسکریپت اجرا کند یا اسکرین‌شات بگیرد؛ در نسخه‌ی خودکار اضافه می‌شود که «هرجا اسکیل گفت از کاربر بپرس، خودت تصمیم بگیر، فرض را در یک خط بنویس و ادامه بده» و گام‌های نیازمند ابزارِ ناموجود نادیده گرفته می‌شوند. `INLINE_MAX = 16_000` نویسه سقف متن درون‌خطی هر اسکیل است.

**`snapshot(selected=None)`** — عکس لحظه‌ای اتصال‌ها برای یک اجرا:
- از `SkillBinding` فقط ردیف‌هایی را می‌گیرد که `enabled=True`، اسکیلشان `is_enabled=True` و `kind="playbook"` است (با `select_related("skill")`)، مرتب بر `order` و سپس `id`.
- اگر `selected` داده شده باشد، فقط اسلاگ‌های همان فهرست را نگه می‌دارد؛ `None` یعنی همه‌ی اتصال‌های فعال.
- نسخه را با `skills.resolve(slug, pinned_version or "latest")` حل می‌کند؛ اگر `SkillError` بدهد (هنوز نسخه‌ی تاییدشده ندارد) آن اتصال **بی‌صدا رد** می‌شود.
- خروجی: لیستی از دیکشنری‌های `{slug, version, agent, delivery}` — همین ساختار در `Run.skills` ذخیره می‌شود.

**`Bundle`** — سه فیلد دارد: `system` (متنی که به سیستم‌پرامپت اضافه می‌شود)، `tools` (ابزارهای `skill_*` اگر نقش ابزار داشته باشد) و `allowed` (نگاشت `slug → version` که در `Ctx.extra["skills"]` می‌نشیند و مرز دسترسی ابزارهاست).

**`for_run(run_id, role)`** — بسته‌ی یک ایجنت در یک اجرا:
- `Run.skills` را می‌خواند و فقط آیتم‌هایی را برمی‌دارد که `agent == role`؛ اگر خالی بود `Bundle()` خالی برمی‌گرداند (یعنی هیچ هزینه‌ی توکنی).
- با مقدمه‌ی مناسب نقش شروع می‌کند، سپس برای هر اسکیل نسخه‌ی snapshot را resolve می‌کند، `version_dir` را می‌سازد و `slug → number` را در `allowed` ثبت می‌کند.
- اگر `delivery == "inline"` بود **یا** نقش ابزار نداشت، متن `SKILL.md` (حداکثر `INLINE_MAX` نویسه) را زیر تیتر `## Skill: <نام> (<slug>)` به پرامپت می‌چسباند؛ وگرنه فقط یک خط فهرست `- <slug>: <description>` اضافه می‌کند و در انتها بخش «Skills you can read on demand (skill_list, skill_read)» را می‌سازد.
- خروجی: `Bundle(system, SKILL_TOOLS if role.tools else [], allowed)`؛ `system` با یک `\n\n` ابتدایی برمی‌گردد تا مستقیم به پرامپت پایه بچسبد.

**سه ابزار (فقط برای نقش‌های ابزاردار):**
- `skill_list` — ورودی `slug`؛ فهرست فایل‌های همان نسخه را از `manifest["files"]` با حجم و برچسب `image` برمی‌گرداند.
- `skill_read` — ورودی `slug`، `path` (پیش‌فرض `SKILL.md`) و بازه‌ی خط `start`/`end`. فقط پسوندهای `TEXT_EXT` را می‌خواند (وگرنه «not a text file; use skill_view_image for images»)، سقف `MAX_FILE` را چک می‌کند، خطوط را با شماره‌ی چهاررقمی برمی‌گرداند، حداکثر ۴۰۰ خط در هر تماس، و اگر ادامه داشت پیام «… N more lines; call skill_read with start=…» می‌گذارد.
- `skill_view_image` — تصویر را فقط برای همان یک تماس به مدل می‌دهد (`ToolOutput` با فهرست مسیرها) و پسوند را با `IMG_EXT` می‌سنجد.
- هر سه از `_allowed(ctx, slug)` رد می‌شوند: اگر اسلاگ در `Ctx.extra["skills"]` نباشد، `WorkspaceError` با پیام «skill … is not available to you. Available: […]» می‌دهد — این همان چیزی است که دسترسی هر ایجنت را به اسکیل‌های خودش محدود می‌کند. `skill_read` مسیر را از `skills.safe_file` می‌گیرد تا traversal بسته باشد.

**`SKILL_TOOLS`:** سه `ToolSpec` با نام‌ها و توضیح‌های `skill_list` («List the files of one of your skills.»)، `skill_read` («Read a text file … Read-only.») و `skill_view_image` («… only if your model has vision; one turn only.»).

## مدل‌ها

**`apps/workflows/models.py`** (`makemigrations workflows`؛ اسکیل‌های موجود `kind="template"` می‌مانند)

**`Skill`** سه فیلد تازه می‌گیرد: `kind` (`TextChoices` با `template` و `playbook`، پیش‌فرض `template` تا اسکیل‌های موجود دست‌نخورده بمانند)، `source` (`generated` | `uploaded`، پیش‌فرض `generated`) و `is_enabled` (پیش‌فرض `True`).

**`SkillBinding`** — مدل تازه‌ی اتصال:
- `skill` (FK با `related_name="bindings"` و `CASCADE`)، `agent` (رشته، یکی از کلیدهای `ROLES`)، `delivery` (`index` | `inline`، پیش‌فرض `index`)، `enabled` (پیش‌فرض `True`)، `pinned_version` (عدد صحیح، خالی = آخرین نسخه‌ی تاییدشده) و `order` (پیش‌فرض ۰).
- قید یکتایی `uniq_skill_agent` روی `(skill, agent)` — هر اسکیل به هر ایجنت فقط یک اتصال.

**`Run.skills`:** یک `JSONField` با پیش‌فرض لیست خالی که snapshot اتصال‌ها را در لحظه‌ی ساخت اجرا نگه می‌دارد.

مهاجرت: `makemigrations workflows`؛ اسکیل‌های موجود با `kind="template"` می‌مانند.

## ورود اسکیل (آپلود)

`pyyaml` را مستقیم اضافه کن (`uv add pyyaml`؛ الان فقط وابستگی غیرمستقیم است).

**`apps/workflows/skills.py`** (اضافه)

**ثابت‌ها:** `MAX_FILES = 200`، `MAX_TOTAL = 10 MB`، `MAX_FILE = 1 MB`. `TEXT_EXT` = `.md .txt .json .yaml .yml .css .html .csv .svg`؛ `IMG_EXT` = `.png .jpg .jpeg .webp`. `SKIP_DIRS` = `scripts`, `node_modules`, `.git`, `__pycache__` (ذخیره نمی‌شوند). `SLUG` یک regex سخت‌گیرانه است (`[a-z0-9][a-z0-9_-]{0,40}`) و `FRONT` front-matter بالای فایل را می‌گیرد.

**`read_package(filename, data) -> dict[str, bytes]`** — ورودی zip یا یک `SKILL.md` تکی:
- فایل غیر-zip فقط اگر `.md` باشد و از `MAX_FILE` بزرگ‌تر نباشد پذیرفته می‌شود (وگرنه `SkillError` با پیام فارسی)؛ در این حالت یک دیکشنری تک‌کلیدی `SKILL.md` برمی‌گردد.
- zip خراب → `SkillError("فایل zip خراب است")`. تعداد فایل‌های غیرپوشه بیش از `MAX_FILES` → خطا.
- **ضد zip-slip:** مسیر مطلق یا دارای `..` → خطا؛ ورودی‌های `__MACOSX` بی‌صدا رد می‌شوند.
- حجم هر فایل با خواندن واقعی `MAX_FILE + 1` بایت سنجیده می‌شود (نه عدد اعلام‌شده در هدر zip)؛ فایل بزرگ‌تر از سقف **رد** می‌شود، ولی مجموع بیش از `MAX_TOTAL` کل بسته را با خطا رد می‌کند.
- اگر همه‌ی فایل‌ها زیر یک پوشه‌ی بالایی باشند و `SKILL.md` داخل همان باشد، آن پوشه از مسیرها حذف می‌شود (بسته‌های zip معمولِ GitHub).

**`parse_skill_md(raw)`** — front-matter را با `yaml.safe_load` می‌خواند و سخت‌گیری می‌کند: نبود `---` → خطا؛ نبود `name` یا `description` → خطا؛ `name` باید با regex `SLUG` بخواند (حروف کوچک انگلیسی، عدد، `-`، `_`، حداکثر ۴۱ نویسه)؛ `description` بیش از ۱۰۲۴ نویسه → خطا. خروجی: `(meta, body)`.

**`ingest_playbook(filename, data)`** — کل مسیر در یک `transaction.atomic`:
1. `read_package`، و الزام وجود `SKILL.md` در ریشه.
2. `parse_skill_md`؛ اسلاگ از `name` می‌آید.
3. اگر اسکیلی با همان اسلاگ هست و `kind != "playbook"` است، خطای «اسکیل قالبی با نام … وجود دارد؛ نام دیگری بگذار» (تصادم نام با قالب ممنوع). اگر نبود، `Skill` با `kind="playbook"` و `source="uploaded"` ساخته می‌شود؛ اگر بود فقط `description` به‌روز می‌شود.
4. شماره‌ی نسخه = بزرگ‌ترین `number` موجود + ۱؛ پوشه‌ی `version_dir(slug, n)`.
5. هر فایل به ترتیب مسیر: اگر اولین بخش مسیرش در `SKIP_DIRS` بود → در `skipped` با دلیل «اجرا نمی‌شود»؛ متن باید UTF-8 باشد (وگرنه skipped)؛ `.svg` قبل از ذخیره از `sanitize_svg` می‌گذرد؛ پسوند ناشناخته → skipped با «نوع پشتیبانی‌نشده». فایل‌های متنی و تصویری نوشته می‌شوند و برای هرکدام `{path, bytes, sha256, text}` در `kept` ثبت می‌شود.
6. `manifest` با کلیدهای `kind`, `frontmatter`, `files`, `skipped`, `license` و `approx_tokens` (تخمین خشن `len(body) // 3`) ساخته می‌شود؛ `SkillVersion` با `changelog` فارسی («vN: آپلود دستی (K فایل)») ثبت و `manifest.json` در پوشه‌ی نسخه نوشته می‌شود.
7. خروجی: `(version, manifest)`؛ نسخه در وضعیت draft است و تا تایید کاربر به هیچ اجرایی نمی‌رسد.

**اشکال‌زدایی:** شرط `__MACOSX` را ساده‌تر کن — اول `..`/مسیر مطلق را رد کن، بعد `__MACOSX` را بی‌صدا نادیده بگیر؛ طرح بالا فقط ایده است.
اشکال‌زدایی را روی `read_package` بکن: شرط `__MACOSX` را ساده‌تر کن (اول `..`/مطلق را رد کن، بعد `__MACOSX` را بی‌صدا نادیده بگیر)؛ کد بالا فقط ایده است.

**سازگاری با کد موجود** (حتماً):
- `_skill_ctx`: `cur.manifest.get("templates", [])`.
- `orchestrator_chat.list_skills`: فقط `kind="template"`؛ `v.manifest.get("templates", [])`، `v.manifest.get("assets", {})`.
- `read_skill` و `use_template`: اگر `skill.kind != "template"` خطای متنی («این اسکیل راهنماست؛ از skill_read استفاده کن»).
- `new_version` و `_new_version` (ارتقای قالب): برای `playbook` `SkillError("اسکیل راهنما را دوباره آپلود کن")`.
- `_persist_manifest` هرگز برای playbook صدا زده نشود (`SKILL.md` را بازنویسی می‌کند).

## اتصال به ایجنت‌ها

الگوی ثابت در هر نقطه‌ای که ایجنتی ساخته می‌شود (یعنی `Ctx.extra["skills"]` + `system` + `tools`): `bundle = skill_runtime.for_run(rid, "<role>")`، بعد `system` پایه + `bundle.system`، `tools` پایه + `bundle.tools`، و `skills=bundle.allowed` به `Ctx` (که در `Ctx.extra["skills"]` می‌نشیند). نقطه‌های اتصال:

- **`graphs/slides.py` / research:** `_ctx(config, "research", "research", skills=bundle.allowed)`، `profile="search_agent"`، `system=prompts.RESEARCH + bundle.system`، `tools=[*WEB_TOOLS, *FS_TOOLS[:2], *bundle.tools]`، `max_steps=12`.
- **scenario:** بدون حلقه‌ی ابزار؛ فقط یک پیام `system` با `prompts.SCENARIO + bundle.system` (پس اسکیل باید `inline` باشد).
- **build_slide:** `_ctx(config, f"builder:{scene['id']}", "builder", renderer=RENDERER, skills=bundle.allowed)`، `system = prompts.builder_prompt() + bundle.system`، `tools = [*SLIDE_TOOLS, LOOK_TOOL, *bundle.tools]`.
- **`orchestrator_chat.delegate_edit`:** همان الگو برای نقش `editor`؛ `Ctx` با `{"renderer": …, "generate": …, "skills": bundle.allowed}`.
- **`orchestrator_chat.run_turn`:** `for_run(run_id, "orchestrator_chat")`؛ `system=prompts.ORCHESTRATOR_CHAT + bundle.system` و `tools=[*CHAT_TOOLS, *bundle.tools]`.
- **`skill_author.draft_for`:** بسته‌ی نقش `skill_author` به پیام سیستم؛ و `create_skill_tool` برای اجرای `skill_author` باید همان `skills=` اجرای والد را کپی کند.
- **`run_new` (فاز ۱۴):** `skills=skill_runtime.snapshot(request.POST.getlist("skill") or None)` — یعنی انتخاب کاربر در فرم، ورودی snapshot است.
- `orchestrator_chat.delegate_edit`: همان برای نقش `editor`؛ `editor = Ctx(..., {"renderer": ..., "generate": ..., "skills": bundle.allowed})`.
- `orchestrator_chat.run_turn`: `for_run(run_id, "orchestrator_chat")` به `system=prompts.ORCHESTRATOR_CHAT + bundle.system` و `tools=[*CHAT_TOOLS, *bundle.tools]` و `ctx.extra["skills"]`.
- `skill_author.draft_for`: `for_run(run_id, "skill_author")` به پیام سیستم؛ `create_skill_tool` برای اجرای `skill_author` همان `skills=` اجرای والد را کپی کند.
- `run_new` (فاز ۱۴): `skills=skill_runtime.snapshot(request.POST.getlist("skill") or None)`.

## رابط (`/panel/skills/`)

سه تب:
1. **کتابخانه:** کارت هر اسکیل (نام، توضیح، نوع: «قالب» یا «راهنما»، منبع، `chip` وضعیت نسخه‌ها، تعداد فایل و `~N توکن`). نسخه‌ها مثل قبل: draft با «تایید» و «رد»؛ draft و ردشده «حذف». برای راهنما: «درخت فایل» (لینک `panel-skill-file`؛ `.md` در modal با `data-md` رندر می‌شود) و هشدارهای `skipped` (مثلاً «`scripts/` اجرا نمی‌شود»). کارت‌های قالبی همان رفتار قبلی را دارند.
2. **اتصال به ایجنت‌ها:** جدول: ردیف = اسکیل راهنما، ستون = نقش‌های `ROLES` با برچسب فارسی. هر سلول: سوییچ + منوی «فقط فهرست / متن کامل» (برای نقش‌های بدون ابزار فقط «متن کامل» و بدون انتخاب). تغییر سلول با `hx-post` ذخیره می‌شود. زیر هر سلول `~N توکن` اضافه به پرامپت آن ایجنت؛ اگر `inline` و `approx_tokens > 4000` یک هشدار.
3. **آپلود:** dropzone برای `.zip` یا `SKILL.md`؛ بعد از ارسال، کارت draft نمایش داده می‌شود؛ تا تایید نشده هیچ اجرایی از آن استفاده نمی‌کند.

مسیرها:

| مسیر | کار |
| --- | --- |
| `POST /panel/skills/upload/` | `ingest_playbook` ← کارت draft؛ خطا با toast |
| `GET /panel/skills/matrix/` | تکه‌ی ماتریس |
| `POST /panel/skills/<slug>/bind/` | `agent`، `delivery`، `enabled` ← سلول |
| `POST /panel/skills/<slug>/v<n>/delete/` | فقط draft و ردشده (در `skill_version_action`) |

(مسیر `skills/upload/` و `skills/matrix/` را **قبل** از الگوهای `<slug:slug>` بگذار.) در فرم «پروژه‌ی جدید» فاز ۱۴ چک‌لیست «اسکیل‌های این اجرا» از اتصال‌های فعال پر می‌شود (همه تیک‌خورده).

## تست‌ها

**`tests/test_playbook_skills.py`** — یک کمکی `make_zip(files)` با `zipfile` و این تست‌ها:

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_unslop_like_package_is_ingested_as_draft_and_scripts_are_skipped` | بسته‌ی `SKILL.md` + `references/tokens.md` + `references/refs/a.webp` + `scripts/story.mjs`: سه فایل اول در `kept`، `scripts/story.mjs` در `skipped`، وضعیت نسخه `draft`. |
| `test_zip_slip_and_absolute_paths_are_rejected` | مسیر `..`/مطلق در zip با خطا رد می‌شود. |
| `test_missing_or_bad_frontmatter_is_rejected_with_a_clear_message` | front-matter ناقص یا بد پیام روشن می‌دهد. |
| `test_top_level_folder_is_stripped` | پوشه‌ی بالایی بسته حذف می‌شود. |
| `test_new_upload_of_same_slug_makes_next_draft_and_does_not_touch_approved` | آپلود دوباره نسخه‌ی draft بعدی را می‌سازد و نسخه‌ی تاییدشده دست‌نخورده می‌ماند. |
| `test_template_skill_name_collision_is_rejected` | نام تکراری با اسکیل قالبی رد می‌شود. |
| `test_existing_chat_tools_do_not_crash_with_a_playbook_present` | `list_skills` و `_skill_ctx` با وجود اسکیل غیرقالبی نمی‌شکنند. |
| `test_snapshot_only_contains_enabled_bindings_with_an_approved_version` | snapshot فقط اتصال‌های فعال با نسخه‌ی تاییدشده را می‌گیرد. |
| `test_default_is_no_binding` | اسکیل تازه به هیچ ایجنتی وصل نیست. |
| `test_bundle_inline_for_no_tool_role_and_index_for_tool_role` | نقش بدون ابزار `inline` می‌گیرد، نقش ابزاردار `index` + ابزارها. |
| `test_bundle_is_frozen_by_run_snapshot_even_if_binding_changes_later` | تغییر اتصال بعد از ساخت اجرا، آن اجرا را عوض نمی‌کند. |
| `test_skill_tools_only_see_the_agents_own_skills_and_block_traversal` | `../../etc/passwd` و اسکیل ایجنت دیگر رد می‌شود. |
| `test_skill_read_is_text_only_and_line_numbered` | فقط متن خوانده می‌شود و خطوط شماره دارند. |
| `test_scenario_system_prompt_contains_inline_skill_text` | پیام‌های ضبط‌شده‌ی `FakeLLM` متن اسکیل را در سیستم‌پرامپت سناریو نشان می‌دهند. |
| `test_builder_gets_skill_tools_and_can_read_a_reference` | builder ابزار `skill_*` دارد و می‌تواند یک فایل مرجع را بخواند. |
| `test_matrix_toggle_and_delivery_persist` | تغییر سوییچ و حالت تحویل در ماتریس ذخیره می‌شود. |
| `test_upload_view_returns_draft_card_and_toast_on_error` | ویو آپلود کارت draft برمی‌گرداند و خطا را با toast نشان می‌دهد. |

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز؛ تست‌های قدیمی `test_skills.py` و `test_chat_skills.py` دست‌نخورده سبزند.
- [ ] **روی ماشین خودت:** `unslop.zip` را آپلود می‌کنی؛ کارت draft با `SKILL.md`، `references/` و هشدار «`scripts/` اجرا نمی‌شود» می‌آید. تایید می‌کنی.
- [ ] **روی ماشین خودت:** `unslop` را به `scenario` (متن کامل) و `builder` و `editor` (فهرست) وصل می‌کنی؛ در تایم‌لاین `builder` دیده می‌شود که `skill_read` را صدا می‌زند.
- [ ] **روی ماشین خودت:** اتصال را وسط یک اجرا عوض می‌کنی؛ همان اجرا بی‌تغییر ادامه می‌دهد و اجرای بعدی اتصال تازه را می‌گیرد.

## دام‌ها
- `unslop` برای ایجنتی تعاملی نوشته شده («بعد از Direction بایست و بپرس»، «اسکرین‌شات بگیر»). `PREAMBLE` برای ایجنت‌های خودکار این را خنثی می‌کند؛ باز هم کیفیت را روی خروجی واقعی بسنج و اسکیل را فقط به نقش‌هایی وصل کن که سودش را می‌برند.
- متن کامل بزرگ پرامپت را کش‌پذیر ولی گران می‌کند. `INLINE_MAX` ۱۶ هزار نویسه است؛ بیشتر را ببُر و در UI هشدار بده.
- اسکیل راهنما تصویر را فقط با `skill_view_image` می‌بیند و فقط اگر مدل ایجنت vision داشته باشد (سازنده‌ی پیش‌فرض Haiku/DeepSeek است؛ DeepSeek خطا می‌دهد).
- نام ابزارها `skill_*` با `list_skills/read_skill` (قالبی) فرق دارد؛ در پرامپت‌ها هر دو را شفاف توضیح بده تا مدل قاطی نکند.
- قاعده‌ی تازه‌ی `CLAUDE.md` (فاز ۱۸): اسکیل راهنما فقط با ابزارهای `skill_*`، فقط‌خواندنی، فقط از snapshot همان اجرا خوانده می‌شود.
