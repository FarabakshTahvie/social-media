# فاز ۲۹ — Orchestrator با رشته‌ی پایدار: سازنده‌های پایدار، ایجنت تصویر، تایید به‌عنوان وضعیت

**هدف:**
- یک Orchestrator با گفتگوی واحد از اول تا آخر پروژه که در هر لحظه هر چیزی را به هر ترتیبی اجرا می‌کند.
- هر اسلاید یک سازنده‌ی پایدار با حافظه‌ی اسلاید خودش دارد (Orchestrator کد را نمی‌خواند، با سازنده حرف می‌زند).
- یک ایجنت تصویر جدا، با حافظه‌ی خودش.
- تایید سناریو وضعیت است نه دیوار.
- خطا نتیجه است نه مرگ؛ «ادامه» برای failed، cancelled و orphan کار می‌کند.

**پیش‌نیاز:** فاز ۲۸ سبز.
**وضعیت سند:** مرجع، اجرا نشده. این فاز بزرگ است؛ ترتیب اجرا (بخش ۱۲) را رعایت کن.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{agent_loop,threads,orchestrator_chat,solo,prompts,skill_runtime,tools_media,tools_inputs,tools_slides,image_finder,runner,events,contracts,qa}.py`
   - `apps/workflows/graphs/slides.py`
   - `apps/llm/seed.py`
   - `apps/panel/{views,flow,labels,setup}.py`
   - `apps/panel/templates/panel/{_strip,_approval}.html`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - تست‌ها فقط وقتی شکست خوردند.
2. **فایل تازه فقط این‌ها:** `apps/workflows/{guards,image_agent,builders,orchestrate}.py` و تست‌های بخش ۱۱.
3. **دستورهای مجاز:** `uv run python manage.py seed_models`، `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`، و یک بار `uv run python manage.py shell -c "..."` فقط برای پاک‌کردن `SkillBinding`های نقش‌های حذف‌شده (بخش ۱۰). **هیچ migration.** اگر فکر کردی لازم است، از مسیر خارج شده‌ای.
4. **دست نزن به:** `router.py`، آداپترها، `runner.py`، `render*.py`، `workspace.py`، `contracts.py`، `tools_slides.py` (به‌جز ایمپورت)، `tools_web.py`، `image_finder.py` (گراف standalone و `find_one` می‌مانند)، `skills*.py`، `skill_author.py`، `panel.js`/`panel.css`، `tree.py`، `urls.py`، `settings.py` و مدل‌ها.
5. **ممنوع:**
   - `interrupt` و `ask_user` در حالت team (پرسش = پایان نوبت با یک جمله‌ی پرسشی).
   - هر ایجنت یا ابزاری برای نوشتن فایل در دست Orchestrator (سازنده‌ها فایل می‌نویسند).
   - دادن `find_image` یا هر ابزار جستجوی تصویر به سازنده.
   - ذخیره‌ی پیکسل در thread.
   - فیلد یا migration تازه، URL تازه، JS یا CSS تازه.
   - `async`.
   - انتزاع مشترک «برای همه‌ی ایجنت‌ها».
   - تغییر رفتار حالت تک‌نفره جز مهاجرت به `AgentThread`.
6. **تست:** فقط فایل‌های بخش ۱۱ + بازنویسی تست‌های قدیمی (بخش ۱۱.۳). تستی که رفتار حذف‌شده را می‌سنجد **حذف** شود؛ تستی که رفتار باقی‌مانده را می‌سنجد **بازنویسی** شود.
7. **ابهام:** حدس نزن. با اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، `seed_models`، اسناد (بخش ۱۰) و commit با پیام `phase-29: ...`.

## تصمیم‌ها

1. **رشته‌ها:** `orchestrator`، `builder:<scene>`، `image` و (تک‌نفره) `chat` هرکدام یک `AgentThread`. ایجنت یک گفتگوی پایدار است، نه یک تابع.
2. **گراف `slides`:** `init → (solo | orchestrate) → END`. نودهای `plan`، `scenario`، `approval`، `prep_assets`، `dispatch`، `build_slide`، `visual_qa`، `review`، `assemble` و زیرگراف `image_finder` حذف می‌شوند. `delegate_edit` و ایجنت `editor` هم حذف می‌شوند.
3. **نوبت اول** در نود `orchestrate` اجرا می‌شود و نوبت‌های بعدی با `run_turn` (چت). هر دو یک رشته را ادامه می‌دهند.
4. **تایید وضعیت است:**
   - `Run.output["approval"] = {"status": "none|pending|approved|rejected", "feedback": ""}`.
   - Orchestrator با `request_approval` (`pauses=True`) کارت را می‌خواهد و نوبتش تمام می‌شود.
   - فقط view پنل `approved` می‌گذارد. ابزارهای `build_slides` و `ask_image_agent` بدون آن خطا می‌دهند.
   - ویرایش‌های کاربر در کارت ذخیره می‌شود و به‌صورت یک پیام به رشته می‌رسد: «تایید شد؛ اسلاید s4 حذف شد؛ رنگ accent از … به …». پس Orchestrator **روی طرح قبلیِ خودش** ادامه می‌دهد، نه از صفر.
   - `set_plan` تا وقتی هیچ اسلایدی ساخته نشده، تایید را ریست می‌کند. بعد از ساخت تایید می‌ماند.
5. **تصویر و سازنده (خواسته‌ی تو):**
   - سازنده جستجوی تصویر ندارد و فقط تصویرهایی را می‌شناسد که Orchestrator `asset_id` بدهد.
   - لوگوهای `design.logo_asset_ids` خودکار اضافه می‌شوند.
   - `build_slides` می‌گوید کدام اسلایدها بدون تصویر ساخته شدند.
   - سازنده اگر عکس لازم داشت `NEEDS IMAGE: …` می‌نویسد.
6. **ایجنت تصویر** (`image_agent`، پروفایل جدا، رشته‌ی `image`): ابزارهایش `search_images`، `compare_images`، `describe_asset`، `list_assets`، `view_image`، `look`. توضیحش در `Asset.alt` می‌نشیند و در brief سازنده‌ها هم می‌آید.
7. **سازنده‌ها موازی** (`ThreadPoolExecutor`، سقف ۴) و هرکدام رشته‌ی خودشان را ادامه می‌دهند. به Orchestrator فقط یک گزارش کوتاه برمی‌گردد.
8. **Orchestrator کد نمی‌خواند.** با `ask_builder` درباره‌ی اسلاید می‌پرسد و با `instruct_builder` دستور می‌دهد. هر دو همان رشته‌ی سازنده را ادامه می‌دهند.
9. **QA کور** ابزار است (`blind_qa`)؛ Orchestrator خودش تصمیم می‌گیرد کی صدا بزند و چه چیزی را اصلاح کند.
10. **لغو و ادامه:**
    - لغو نوبت‌های چت با `status=CANCELLED` و گارد قبل از هر تماس مدل کار می‌کند و `run_turn` بعدش `DONE` برمی‌گرداند.
    - «ادامه» برای failed، cancelled و orphan یک نوبت چت با پیام «ادامه بده» است. چک‌پوینت LangGraph لازم نیست.
11. **نقش‌های اسکیل:** `orchestrator_plan`، `scenario` و `editor` حذف می‌شوند. `orchestrator_chat` می‌ماند با برچسب «Orchestrator». اسکیل‌هایت را در ماتریس دوباره وصل کن (مثلاً `unslop` ← Orchestrator + سازنده).

## بخش ۱ — `apps/workflows/guards.py` (جدید)

فایل کوچک مشترک نوبت‌های طولانی: `RunCancelled` (لغو کاربر)، `guarded(generate, max_tokens=None)` که قبل از هر تماس مدل `Run.status == CANCELLED` را می‌سنجد و در صورت لزوم `max_tokens` را پیش‌فرض می‌گذارد، و `safe_error(exc)` که «Type: message» بریده‌شده را با `router.scrub` و همه‌ی کلیدهای `ApiKey`/`ServiceKey` پاک می‌کند (قاعده‌ی ۱۹).

## بخش ۲ — پرامپت‌ها: `apps/workflows/prompts.py`

**حذف شوند:** `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT`، `BRIEF`، `BRIEF_FROM_SOURCE`. `RESEARCH`، `builder_prompt`، `_network_line`، `SOLO`، `solo_prompt` می‌مانند. سه ثابت زیر را اضافه کن:

- **`ORCHESTRATOR`:** نقش Orchestrator به‌عنوان تنها ایجنت گفتگو با کاربر و یک گفتگوی واحد برای کل پروژه که هر کاری را به هر ترتیبی می‌تواند بکند (طرح دوباره، ساخت یک اسلاید، افزودن اسلاید، دیدن، پرسش از سازنده، اصلاح)؛ معرفی تیم (سازنده‌ی هر اسلاید که فقط اسلاید خودش را می‌شناسد و کد را می‌نویسد، ایجنت تصویر با حافظه‌ی جستجوهایش، و `blind_qa` که فقط قرارداد طراحی و رندرها را می‌بیند و ممکن است اشتباه کند)؛ بخش «سازنده‌ها چه چیزی از تصویر می‌دانند» (سازنده جستجوی تصویر ندارد و فقط `asset_id`های داده‌شده را می‌شناسد، لوگوهای قرارداد خودکارند، باید در `note` جای هر تصویر گفته شود، `NEEDS IMAGE` یعنی عکس را بگیر و با `instruct_builder` بده، و فهرست اسلایدهای بدون تصویر را بررسی کن)؛ ترتیب کار برای دک تازه (ورودی‌ها منبع حقیقت با `read_document`/`transcribe_audio`، `web_research` فقط در نبود ورودی و حداکثر ۳ بار، `set_plan` با ۵ تا ۱۰ صحنه و یک قرارداد طراحی کامل، `request_approval` و توقف، بعد `ask_image_agent` و `build_slides` و بازبینی و `blind_qa`)؛ رفتار با پاسخ و تغییرهای کاربر (ویرایش‌های کارت از قبل در طرح ذخیره شده‌اند، فقط خواسته‌ی او عوض شود، تغییر اسلاید با دیدن و بعد `instruct_builder` به زبان چیزهای دیدنی، افزودن/حذف اسلاید با `set_plan` کامل و ساخت فقط اسلایدهای تازه، و ادامه‌ی ساخت اسلایدهای شکست‌خورده)؛ بخش «تصویر حافظه نیست» (نوشتن آنچه دیده می‌شود قبل از هر ابزار، یک `look_slide` برای پیدا کردن چیزی بین چند اسلاید، توقف و پرسش بعد از ۳ تماس بازرسی، و تکرار نکردن ابزاری که «system fault»/«switched off» داده)؛ و بخش اسکیل‌ها و پیوست‌ها (قالب‌های ذخیره‌شده، مصاحبه‌ی اجباری قبل از `create_skill`، `propose_skill_upgrade` که DRAFT می‌سازد، اسکیل راهنما با `skill_list`/`skill_read`/`skill_view_image`، شکل رسیدن پیوست‌ها، و پاسخ دو تا چهار جمله‌ای به زبان کاربر).
- **`BUILDER_THREAD`:** قاعده‌های رشته‌ی سازنده که جای قاعده‌ی پاسخ نهایی را می‌گیرند: یک گفتگو برای کل پروژه و مالکیت یک اسلاید؛ شناختن فقط تصویرهای `ASSETS`/`NEW ASSETS` و نداشتن جستجوی تصویر؛ نوشتن `NEEDS IMAGE: <چه چیزی و کجا>` به‌جای ساختن نام فایل؛ سه نوع پیام (BUILD، INSTRUCTION، QUESTION) و دست‌نزدن به اسلاید دیگر؛ و شکل پاسخ نهایی (حداکثر ۵ خط: چه ساخته/عوض شد، سبز بودن چک‌ها، `asset_id`های استفاده‌شده، کارهای ناتمام، خط‌های `NEEDS IMAGE`، و برای QUESTION پاسخ به زبان چیزهای دیدنی).
- **`IMAGE_AGENT`:** نقش ایجنت تصویر با یک گفتگوی پایدار برای کل پروژه (یادش می‌ماند چه جستجوهایی کرده و چه تصویرهایی را رد کرده)؛ ابزارهایش `search_images` (بدون پیکسل)، `compare_images` (یک شیت شماره‌دار)، `view_image`/`look`، `describe_asset` و `list_assets`؛ روش کار (جستجوی انگلیسی و بعد زبان کاربر، رد کردن واترمارک/کلاژ/اسکرین‌شات/متن روی تصویر/موضوع اشتباه، و توصیف برنده‌ها)؛ و شکل پاسخ (حداکثر ۸ خط: `asset_id` انتخابی و جایگزین‌ها، محتوای تصویر، محل فضای خالی، نسبت ابعاد و روشنایی `lum_top`/`lum_bottom`، و نقش مناسب؛ هرگز `asset_id` نسازد).

## بخش ۳ — `apps/workflows/image_agent.py` (جدید)

ماژول ایجنت تصویر: ثابت‌های `PROFILE="image_agent"`، `AGENT="image"`، `THREAD="image"`، `MAX_STEPS=14` و متن `FINALIZE` برای جمع‌بندی بدون ابزار. مدل‌های آرگومان: `SearchArgs` (`query`، `purpose` از `hero/background/inline`، `count` بین ۱ و ۶)، `CompareArgs` (`asset_ids` بین ۲ و ۶) و `DescribeArgs` (`asset_id` و `note` حداکثر ۳۰۰ نویسه). توابع: `search_images` که بوم را از `Run.output["scenario"]["canvas"]` می‌خواند، با `image_finder.gather`/`rank` کاندیدها را می‌آورد و تا `count` تصویر سالم با `register_image` ثبت می‌کند (`AssetError` را در `problems` می‌گذارد، تکراری را رد می‌کند و رویداد `asset` می‌فرستد) و در نبود نتیجه پیام «no usable image» با چند مشکل می‌دهد؛ `compare_images` که assetهای ناشناخته و SVG را رد می‌کند و با `image_finder.numbered_sheet` یک شیت شماره‌دار در `renders/finder/compare.jpg` می‌سازد و راهنمای شماره‌ها را برمی‌گرداند؛ `describe_asset` که `alt` همان asset را با یادداشت به‌روز می‌کند؛ فهرست `TOOLS` (شامل `LIST_ASSETS_TOOL`، `VIEW_TOOL` و `LOOK_TOOL`)؛ و `run_image_agent(run_id, request, generate=None)` که یک `Ctx` با scope Orchestrator می‌سازد و `run_agent` را روی رشته‌ی `image` با `guarded`، `finalize` و پنجره‌ی تصویر سازنده اجرا می‌کند و گزارش متنی (یا «(the image agent gave no report)») برمی‌گرداند.

## بخش ۴ — `apps/workflows/builders.py` (جدید، کامل)

ماژول سازنده‌ها: هر اسلاید یک رشته‌ی پایدار (`builder:<scene>`) و سازنده هیچ جستجوی تصویری ندارد و فقط `asset_id`های داده‌شده به‌علاوه‌ی لوگوهای قرارداد را می‌شناسد. ثابت‌ها: `PROFILE="builder"`، `MAX_STEPS=14`، `MAX_PARALLEL=4`، الگوی `NEEDS`، مجموعه‌ی `WRITERS` و متن `QUESTION_REFUSAL`. مدل‌های آرگومان: `BuildItem` (`scene`، `assets`، `note`) و `BuildSlidesArgs` (`scenes` بین ۱ و ۱۲ و `reference`). توابع: `plan_of` (طرح ذخیره‌شده به `ScenarioPackage`)، `thread_key(scene)` = `builder:<scene>`، `has_thread`، `_briefs` (brief دارایی‌ها و فهرست ناشناخته‌ها)، `build_task` (تسک ساخت: `RE-BUILD` در تلاش دوباره، مسیر HTML، بوم و کلاس layout، JSON صحنه و طرح، `ASSETS` یا «بدون عکس»، `PLACEMENT NOTE` و `REFERENCE`)، `_readonly`/`base_tools` (همان ToolSpecها با ابزارهای نویسنده خنثی‌شده تا کش پیشوندی نشکند)، `run_builder` (Ctx با scope builder و `run_agent` روی همان رشته با `guarded` و پنجره‌ی تصویر سازنده)، `_report` (وضعیت زنده از `scene_state`، `problems`، `used` از `IMG_REF`، `given`، `needs_image` و `said`)، `build_one`، `_safe` (بستن اتصال‌های کهنه در تردهای کارگر و برگرداندن خطا به‌شکل نتیجه با `retry=True`)، `build_many` (موازی با `ThreadPoolExecutor`)؛ `_line` و `format_reports` (گزارش کوتاه هر اسلاید به‌علاوه‌ی هشدار «BUILT WITHOUT ANY IMAGE FROM YOU»، «THE PLAN LISTS IMAGES YOU DID NOT HAND OVER» و «NEEDS IMAGE (the builders asked)»)؛ `instruct` (دستور به همان رشته؛ اگر حافظه‌ای نیست اول خواندن فایل و فرستادن صحنه و طرح)؛ و `ask` (پرسش با ابزارهای نویسنده خنثی و خطا برای اسلایدی که سازنده ندارد).

## بخش ۵ — `apps/workflows/orchestrate.py` (جدید)

### افزودنی‌های `prompts.ORCHESTRATOR`

دو جمله را به همان ثابتی که در بخش ۲ ساختی اضافه کن:

- بعد از خط `3. request_approval, then stop...`:
  `Approval is a click on the card, nothing else. If the user writes 'ok' in chat while the card is pending, tell them to press the button on the card (or to say what to change).`
- در بخش `SKILLS AND ATTACHMENTS`:
  `list_assets shows every image of the project (the user's uploads and found photos) with size, brightness and the notes the image agent wrote.`

### کد

ماژول تیم: یک Orchestrator با یک گفتگوی پایدار؛ سازنده‌ها (یک رشته برای هر اسلاید) و ایجنت تصویر (یک رشته برای هر پروژه) هم پایدارند. ثابت‌ها: `AGENT`/`THREAD`/`PROFILE` = `orchestrator`، `MAX_STEPS=60`، `MAX_TOKENS=16000`، متن‌های `NO_REPLY` و `RESUMED`، و `RESEARCH_TOOL` که از `INPUT_TOOLS` برداشته می‌شود. توابع تایید: `approval(run_id)` (خواندن `Run.output["approval"]` با پیش‌فرض `none`) و `set_approval`؛ `apply_plan` (طرح ویرایش‌شده‌ی کاربر را validate و در `Run.output`، `canvas.json` و `slide-kit/design.*` ذخیره می‌کند)؛ `plan_diff` (فهرست فارسی تغییرها: اسلاید حذف/اضافه‌شده، عنوان و متن عوض‌شده، رنگ‌های پالت، بوم)؛ `approval_message` و `rejection_message` (پیام کوتاهی که به رشته می‌رود و می‌گوید هرچه نگفتم عیناً بماند)؛ `_approved` (متن خطا برای هر یک از سه وضعیت `none`/`pending`/`rejected`) و `_gated` (پیچیدن ابزارهای هزینه‌دار با همان گارد). مدل‌های آرگومان: `ApprovalArgs`، `AskImageArgs`، `AskBuilderArgs` و `InstructArgs`. ابزارها: `set_plan` (روی `solo.set_plan` و ریست تایید تا وقتی هیچ اسلایدی ساخته نشده)، `request_approval` (`pauses=True`؛ بدون طرح خطا)، `ask_image_agent`، `build_slides` (اعتبارسنجی شناسه‌ها و تکراری‌نبودن، بعد `builders.build_many` و `format_reports`)، `instruct_builder`، `ask_builder`، `blind_qa` (یافته‌های خودکار `scene_state` به‌علاوه‌ی گزارش `qa.QAReport` از پروفایل `vision`، رویداد `qa`، و یادآوری اینکه بازبین موضوع را ندیده و ممکن است اشتباه کند)، و فهرست `tools()` شامل `LIST_ASSETS_TOOL`، `RESEARCH_TOOL` و `CHAT_TOOLS` (که `use_template` در آن گیت‌شده است). نوبت‌ها: `snapshot` (روی `solo.sync_output`)، `_run` (Ctx با renderer/generate/skills/inputs/canvas_fixed و `run_agent` روی رشته‌ی `orchestrator` با `guarded(..., MAX_TOKENS)`، `finalize` و پنجره‌ی تصویر Orchestrator)، `build` (نود گراف؛ در اجرای دوباره بعد از ری‌استارت تسک `RESUMED` می‌شود، خطا به پیام فارسی تبدیل می‌شود و `RunMessage` فقط یک‌بار ساخته می‌شود) و `turn` (نوبت‌های بعدی با همان رشته و نگه‌داشتن بوم ثابت تا وقتی طرحی نیست).

## بخش ۶ — `apps/workflows/orchestrator_chat.py`

۱) **حذف کن:** کلاس `EditArgs`، تابع `delegate_edit` و `ToolSpec` با نام `delegate_edit` از `CHAT_TOOLS`. تابع `read_slide` همان‌طور می‌ماند و به هیچ ایجنتی داده نمی‌شود.

۲) `find_image` و `FindArgs` می‌مانند، چون تک‌نفره به آن‌ها نیاز دارد. `ToolSpec` آن را از `CHAT_TOOLS` بردار و جدا و درست قبل از `CHAT_TOOLS` با نام `FIND_IMAGE_TOOL` تعریف کن (توضیح: «Find a new photo for a scene (Firecrawl); returns an asset_id.»).

۳) در `scene_state`، بلافاصله بعد از خط `root = ctx.workspace.root` اضافه کن: اگر نه HTML و نه PNG وجود دارد، جفت `("pending", ["not built yet"])` برگردد. اسلایدی که هنوز ساخته نشده دیگر «failed» نیست و Orchestrator درست می‌بیند چه چیزی مانده.

۴) `run_turn` را کامل با این جایگزین کن (هر دو حالت از رشته‌ی پایدار استفاده می‌کنند و تاریخچه‌ی `RunMessage` دیگر به مدل نمی‌رود): renderer پیش‌فرض از گراف؛ پیام کاربر اگر `user_message_id` داده شده از همان ردیف وگرنه تازه ساخته می‌شود؛ `task_text` از `_format_user_message`؛ `busy=True` و `step(...)` با برچسب «گفتگو با ایجنت Chat» یا «گفتگو با Orchestrator»؛ سپس `solo.chat_turn` یا `orchestrate.turn`؛ `RunCancelled` ← «کار متوقف شد.» و هر استثنای دیگر ← «خطا در این نوبت: …» با `safe_error`؛ در `finally` `busy=False` و برگرداندن `CANCELLED` به `DONE`؛ و در پایان یک `RunMessage` با نقش `assistant`.

## بخش ۷ — تک‌نفره روی رشته‌ی پایدار و گراف تازه

### `apps/workflows/solo.py`

۱) کلاس `RunCancelled` و تابع `_guarded` حذف شوند و importها به این شکل درآیند: `orchestrator_chat as oc`، `prompts`/`runner`/`skill_runtime`/`threads`، `IMAGES_SOLO`/`AgentResult`/`Ctx`/`ToolOutput`/`ToolSpec`/`run_agent` از `agent_loop`، و `RunCancelled`/`guarded` از `guards`.

۲) بعد از `SOLO_AGENT = "chat"` اضافه کن: `SOLO_THREAD = "chat"`.

۳) در `FROM_CHAT` مقدار `"find_image"` را حذف کن و در `solo_tools()` بعد از ابزارهای `CHAT_TOOLS` که در `FROM_CHAT` هستند، `oc.FIND_IMAGE_TOOL` را اضافه کن.

۴) سه تابع `_run`، `build` و `chat_turn` را با این‌ها جایگزین کن (`_snapshot` و `sync_output` دست نخورند): `_run` همان Ctx قبلی است ولی `run_agent` روی `thread=SOLO_THREAD` با `guarded(generate or router.generate, MAX_TOKENS)`، `finalize=oc.FINALIZE_CHAT` و `images=IMAGES_SOLO` اجرا می‌شود؛ `build` اگر رشته از قبل هست تسک «RESUMED after an interruption…» می‌گیرد، `RunCancelled` را به `{"result": {}}` تبدیل می‌کند و پیام پایانی را یک‌بار به‌عنوان `RunMessage` ذخیره می‌کند؛ `chat_turn(run, task, *, renderer, generate=None)` نوبت‌های بعدی را روی همان رشته ادامه می‌دهد و در `finally` `sync_output` می‌زند.

### `apps/workflows/graphs/slides.py` (جایگزین کامل)

گراف اصلی فقط `init → (orchestrate | solo) → END` است. `State` کلیدهای `agent_mode`، `topic`، `canvas`، `canvas_mode`، `refs`، `files`، `inputs`، `user_assets` و `result` را دارد. `node` همان دکوراتور بستن اتصال‌های کهنه است و `_run_id` شناسه را از config می‌گیرد. `init` بوم را تعیین می‌کند (`auto` یا ثابت)، `init_workspace` را صدا می‌زند، `step` می‌فرستد، `refs` را با `register_upload` به `user_assets` تبدیل می‌کند، فایل‌های سند را با `documents.extract_text` در `research/inputs/<id>.txt` می‌نویسد (خطای استخراج در `error` همان ورودی می‌نشیند) و پیام کاربرِ بلندتر از ۴۰۰۰ بایت را هم به‌عنوان یک ورودی `message` ذخیره می‌کند. `plan_task(state)` متن تسک می‌سازد (پیام کاربر، فهرست ورودی‌ها با اندازه و خطای خواندن، تصویرها/لوگوها به JSON، و حالت بوم). `route_agents` بین `solo` و `orchestrate` تصمیم می‌گیرد؛ `_fixed_canvas` و `_input_kinds` کمک‌کارند؛ `solo_build` و `orchestrate_build` همان `build` ماژول‌ها را با `RENDERER` صدا می‌زنند؛ و `build(checkpointer)` با `@register("slides")` نودها و یال‌ها را می‌بندد.

### `apps/workflows/prompts.py`

این ثابت‌ها را حذف کن: `PLAN`، `SCENARIO`، `REVIEW`، `EDITOR`، `ORCHESTRATOR_CHAT`، `BRIEF`، `BRIEF_FROM_SOURCE`. بقیه می‌مانند.

## بخش ۸ — پروفایل، نقش اسکیل، برچسب‌ها، چک‌لیست

**`apps/llm/seed.py`** — در `PROFILES` بعد از `builder` پروفایل تازه‌ی `image_agent` اضافه شود: نام «Image agent»، استراتژی `smart` و زنجیره‌ی `gemini-3-5-flash-lite` و `claude-haiku-5-5`.

**`apps/workflows/skill_runtime.py`** — `ROLES` این‌طور شود: نقش‌های `orchestrator_plan`، `scenario` و `editor` حذف می‌شوند و کلید `orchestrator_chat` می‌ماند تا اتصال‌های قبلی کار کنند. نقش‌های باقی‌مانده: `research` («پژوهشگر»، ابزاردار)، `builder` («سازنده‌ی اسلاید»، ابزاردار)، `orchestrator_chat` («Orchestrator»، ابزاردار و `interactive=True`)، `solo` («ایجنت Chat (تک‌نفره)»، ابزاردار) و `skill_author` («سازنده‌ی اسکیل قالبی»، بدون ابزار).

**`apps/panel/labels.py`:**

- در `PROFILE_LABELS`:
  - `"orchestrator": ("Orchestrator", "برنامه‌ریزی، گفتگو و هماهنگی همه‌ی ایجنت‌ها؛ مدل قوی"),`
  - `"image_agent": ("ایجنت تصویر", "جستجو، مقایسه و توصیف عکس برای اسلایدها؛ مدل ارزان با ابزار و vision"),`
- در `PROFILE_ORDER` بعد از `"builder"` مقدار `"image_agent"` را بگذار.
- در `AGENT_LABELS`: `"image": "ایجنت تصویر",`
- در `TOOL_FA` این ده برچسب اضافه شود: `request_approval` «درخواست تایید سناریو»، `ask_image_agent` «درخواست از ایجنت تصویر»، `build_slides` «ساخت اسلایدها»، `instruct_builder` «دستور به سازنده»، `ask_builder` «پرسش از سازنده»، `blind_qa` «بازبینی کور یکدستی»، `search_images` «جستجوی تصویر»، `compare_images` «مقایسه‌ی تصویرها»، `describe_asset` «ثبت توضیح تصویر» و `list_assets` «فهرست تصویرها».

**`apps/panel/setup.py`** — در `REQUIRED` اضافه کن: `"image_agent": "ایجنت تصویر (جستجو و توصیف عکس)",`

## بخش ۹ — پنل: تایید به‌عنوان وضعیت، لغو و ادامه

### `apps/panel/flow.py` — شاخه‌ی `DONE` در `composer_state`

کادر پیام برای هر پروژه‌ی slides بعد از اتمام نوبت باز است، حتی اگر Orchestrator فقط پرسشی پرسیده باشد: در `DONE` اگر `run.workflow == "slides"` بود `"idle"` وگرنه `"closed"`.

### `apps/panel/templates/panel/_strip.html`

در دو شاخه‌ی `failed` و `cancelled`، قبل از دکمه‌ی «پروژه‌ی جدید» یک دکمه‌ی «ادامه» (`btn btn-sm btn-primary` با آیکون `rotate-ccw`) اضافه شود که با `hx-post` به `panel-run-continue` می‌رود، `hx-swap="none"` دارد و خودش را غیرفعال می‌کند؛ فقط برای `run.workflow == "slides"`.

### `apps/panel/views.py`

۱) در بلوک `from apps.workflows import (...)` مقدارهای `orchestrate` و `threads` را اضافه کن.

۲) `_approval_ctx` را کامل با این جایگزین کن. برای پروژه‌ی slides کارت از وضعیت `Run.output["approval"]` می‌آید (اگر `pending` نبود یا طرحی نبود `{}`)، یک کپی از طرح ساخته و به هر صحنه کلید `need` از `asset_needs` می‌دهد، کلید بوم فعلی را از `CANVAS_PRESETS` پیدا می‌کند و `approval`/`interrupt_kind="approve_scenario"`/`interrupt_images=[]`/`scenario`/`canvas_presets`/`canvas_key`/`interrupt_json` را برمی‌گرداند. برای بقیه‌ی workflowها فقط `approve_skill` هنوز از interrupt می‌آید: اگر وضعیت `WAITING` نبود `{}`، وگرنه آخرین رویداد `interrupt` خوانده و همان کلیدهای قبلی با `scenario=None` برگردانده می‌شوند.

۳) در `_workspace_ctx` دو تغییر بده:
- دو خط `if approval_ctx.get("interrupt_kind") == "ask_user": state = "idle"` را حذف کن.
- `cancellable` این‌طور شود: `(run.status in (QUEUED, RUNNING) or run.busy) and not orphan`.

۴) `run_resume` را کامل با این دو تابع جایگزین کن. `_answer_approval(request, run)` اول مطمئن می‌شود کارت واقعاً `pending` است و `run.busy` نیست (وگرنه ۴۰۹ با toast «سناریویی منتظر تایید نیست»)؛ در حالت `approve` طرح را از `scenario` خام یا `scenario_from_form` می‌سازد و با `ScenarioPackage.model_validate` اعتبارسنجی می‌کند (خطا ← ۴۰۹ با `HX-Reswap: none`)، بعد `orchestrate.approval_message`، `apply_plan` و `set_approval(..., "approved")` را می‌زند؛ در حالت رد، بازخورد (پیش‌فرض «کوتاه‌تر و دقیق‌تر بازنویسی کن») با `rejection_message` به متن تبدیل و `set_approval(..., "rejected", feedback)` ثبت می‌شود؛ در پایان یک `RunMessage` کاربر ساخته می‌شود، `busy=True` **قبل از** `runner.start_chat` ست می‌شود و پاسخ `_flow_response` است. `run_resume` برای پروژه‌ی slides همین را صدا می‌زند و برای بقیه همان مسیر interrupt قبلی را نگه می‌دارد (۴۰۹ اگر `WAITING` نبود، بعد `RUNNING` و `runner.start(resume=...)`).

۵) `run_cancel` و `run_continue` را کامل با این‌ها جایگزین کن. `run_cancel` اگر `run.busy` یا وضعیت `QUEUED`/`RUNNING`/`WAITING` بود وضعیت را `CANCELLED` می‌کند (گارد جلوی تماس بعدی مدل را می‌گیرد) و ۲۰۴ می‌دهد. `run_continue` اول `heal_busy` می‌زند؛ برای پروژه‌ی slides با وضعیت `FAILED`/`CANCELLED` اگر رشته‌ی مربوطه (`SOLO_THREAD` یا `orchestrate.THREAD`) وجود نداشت ۴۰۹ با «چیزی برای ادامه نیست؛ پروژه‌ی جدید بساز» می‌دهد، وگرنه وضعیت را `DONE` و `error` را خالی می‌کند، پیام «ادامه بده» می‌سازد، `busy=True` و `start_chat` می‌زند؛ برای orphan همان `runner.start(continue_=True)` قبلی را صدا می‌زند و در غیر این صورت ۴۰۹ «این اجرا نیاز به ادامه ندارد».

۶) در `run_chat`:
- بلوک `if run.status == Run.Status.WAITING:` را (از `ev = ...` تا `return _flow_response(...)`) کامل حذف کن.
- خط `st = chat.cache_state(...)` را این‌طور کن: `st = chat.cache_state(run.pk, agent=solo.SOLO_AGENT if run.is_solo else orchestrate.AGENT)`

`make lint` importهای بلااستفاده (`emit` و مشابه) را پاک می‌کند. `_approval.html`، `run_detail.html` و URLها تغییری نمی‌کنند.

## بخش ۱۰ — اسناد و پاک‌سازی داده

### تبدیل اتصال‌های قدیمی اسکیل

اتصال نقش‌های حذف‌شده را به نقش‌های تازه منتقل کن (`unslop` ← Orchestrator و سازنده)، بدون پاک‌کردن: اول `seed_models` اجرا شود، بعد با یک `shell -c` یک‌خطی روی `SkillBinding` نقش‌های `orchestrator_plan` و `scenario` به `orchestrator_chat` و `editor` به `builder` منتقل شوند؛ اگر اتصال مقصد از قبل هست ردیف قدیمی حذف شود، وگرنه `agent` همان ردیف به‌روز شود.

سپس در `/panel/keys/` برای ارائه‌دهنده‌ی پروفایل `image_agent` (Gemini و Claude) کلید فعال باشد.

### `CLAUDE.md`

این قوانین را بازنویسی یا اضافه کن:

- **۵ (تصویر)**: «تصویر فقط از Firecrawl و فقط از مسیر `image_finder` (`gather`، `rank`، `register_image`) می‌آید: ابزارهای `search_images` ایجنت تصویر (حالت چند نفره) و `find_image` (تک‌نفره). سازنده هیچ ابزار جستجوی تصویر ندارد.»
- **۱۱**: «Orchestrator فایل نمی‌نویسد و کد نمی‌خواند. چشم‌هایش: `list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet`، `list_assets`، `view_image`، `look`. دست‌هایش: `build_slides`، `instruct_builder`، `ask_builder`، `ask_image_agent`، `blind_qa`، `set_plan`، `request_approval`. با سازنده‌ی همان اسلاید حرف می‌زند و دستورش به زبان چیزهای دیدنی است (المان به زبان ساده، مشکل، مقدار هدف، چه چیزی دست‌نخورده بماند). `delegate_edit` و ایجنت `editor` وجود ندارند. تصمیم درباره‌ی یک اسلاید بدون دیدنش ممنوع است.»
- **۱۲**: به انتها اضافه کن: «هر سازنده رشته‌ی پایدار خودش را دارد و فقط اسلاید خودش را به خاطر می‌آورد.»
- **۲۱**: «پژوهش وب فقط با تصمیم Orchestrator و حداکثر ۳ بار در هر نوبت.»
- **۲۲**: «`blind_qa` ابزار Orchestrator است و فقط `DesignSpec` و عکس رندر را می‌بیند؛ اصلاح فقط از راه `instruct_builder`.»
- **۲۶** را با این عوض کن: «پرسش از کاربر = پایان نوبت با یک جمله‌ی پرسشی؛ `ask_user` و `interrupt` در slides وجود ندارند. تایید سناریو وضعیت است (`Run.output["approval"]` با `none/pending/approved/rejected`)؛ فقط view پنل `approved` می‌گذارد و ابزارهای هزینه‌دار (`build_slides`، `ask_image_agent`، `instruct_builder`، `use_template`) بدون آن خطا می‌دهند. `request_approval` ابزار `pauses` است.»
- **۳۰**: به انتها اضافه کن: «حالت چند نفره: گراف `init → orchestrate → END`. حالت تک‌نفره بدون تغییر ولی روی رشته‌ی پایدار.»
- **۳۱ (تازه)**: «ایجنت = رشته‌ی پایدار (`AgentThread`): `orchestrator`، `builder:<scene>`، `image` و `chat` فقط با `run_agent(thread=...)` کار می‌کنند. ایجنت یک‌بارمصرف جدید ساخته نمی‌شود.»
- **۳۲ (تازه)**: «سازنده هیچ تصویری نمی‌شناسد مگر Orchestrator `asset_id` بدهد (لوگوهای `DesignSpec` خودکارند). `build_slides` اسلایدهای بدون تصویر را گزارش می‌کند و سازنده نیاز را با `NEEDS IMAGE:` می‌نویسد.»
- **۳۳ (تازه)**: «خطا نتیجه است: خطای یک سازنده گزارش `NOT BUILT` به Orchestrator می‌دهد؛ خطای نوبت پیام دستیار می‌شود؛ «ادامه» برای failed، cancelled و orphan یک نوبت چت است.»

در بخش «ساختار» فایل‌های `orchestrate.py`، `builders.py`، `image_agent.py`، `threads.py` و `guards.py` را اضافه کن.

### بقیه‌ی اسناد

- **`STATUS.md`**: ردیف ۲۹ با وضعیت ⚠ و موارد «روی ماشین خودت» از بخش ۱۲.
- **`docs/README.md`**: ردیف ۲۹ با عنوان «Orchestrator با رشته‌ی پایدار».
- **`docs/architecture-agents.md`**: بالای §۱ بنویس «از فاز ۲۹ §۱ (نمودار)، §۸ و §۱۱.۵ منسوخ‌اند؛ §۱۱.۹ را ببین». بعد بخش تازه‌ی «۱۱.۹ تیم با رشته‌ی پایدار (فاز ۲۹)» اضافه شود: گراف slides فقط `init → orchestrate → END` است؛ Orchestrator یک گفتگوی واحد از اول تا آخر پروژه دارد (`AgentThread`) و خودش برنامه می‌نویسد (`set_plan`)، تایید می‌خواهد (`request_approval`؛ وضعیت در `Run.output["approval"]`)، از ایجنت تصویر عکس می‌گیرد (`ask_image_agent`)، سازنده‌ها را موازی اجرا می‌کند (`build_slides`) و با سازنده‌ی همان اسلاید حرف می‌زند (`ask_builder`، `instruct_builder`)؛ هر سازنده رشته‌ی پایدار اسلاید خودش را دارد و جستجوی تصویر ندارد و فقط `asset_id`هایی را می‌شناسد که Orchestrator بدهد؛ ویرایش‌های کاربر در کارت تایید در طرح ذخیره و به‌صورت یک پیام به همان رشته داده می‌شود، پس Orchestrator روی طرح قبلی خودش ادامه می‌دهد.

## بخش ۱۱ — تست‌ها

### ۱۱.۱ افزودن به `tests/agent_fakes.py`

کمکی‌های مشترک: ثابت `HTML` (یک اسلاید فارسی با هر دو CSS)، `fake_renderer` که PNG کوچک با `Image.new` می‌سازد و `RenderReport` با `issues=[]` برمی‌گرداند، کلاس `ByAgent` که هر ایجنت `Script` خودش را با نام دقیق agent صدا می‌زند و برای پروفایل `vision` متن ثابت می‌دهد، `make_deck(n, logos, approval)` که یک `Run` تمام‌شده با طرح ذخیره‌شده، workspace و فایل‌های طراحی می‌سازد، و `make_asset(run, asset_id, color, alt, found_by)` که فایل تصویر و ردیف `Asset` با `meta` روشنایی می‌سازد.

اگر `from tests.agent_fakes import ...` خطا داد، یک `tests/__init__.py` خالی بساز.

### ۱۱.۲ فایل‌های تازه

**`tests/test_builders.py`** — هر صحنه رشته‌ی خودش و فقط دارایی‌هایی که به آن داده شده را می‌گیرد (و `BUILT WITHOUT ANY IMAGE FROM YOU` برای اسلاید بی‌تصویر)؛ تصویری که در طرح هست ولی داده نشده هشدار `THE PLAN LISTS IMAGES YOU DID NOT HAND OVER` می‌دهد؛ لوگوهای طراحی خودکارند و `asset_id` ناشناخته به سازنده نمی‌رسد؛ `NEEDS IMAGE` سازنده در گزارش Orchestrator دیده می‌شود؛ خطای یک سازنده بقیه را نمی‌کشد و تلاش دوباره با `RE-BUILD` شروع می‌شود؛ پرسش (`ask`) فایل را عوض نمی‌کند و همان فهرست ابزار را نگه می‌دارد؛ و `instruct` برای اسلاید بدون رشته اول می‌گوید فایل را بخواند.

**`tests/test_image_agent.py`** — `search_images` فقط `asset_id` و واقعیت‌ها برمی‌گرداند (بدون پیکسل)؛ ایجنت تصویر درخواست‌های قبلی را به خاطر دارد و یادداشت `describe_asset` در `Asset.alt` می‌نشیند.

(در `fake_register` خط `run = type(...)` اضافه است و بی‌اثر؛ `make_asset` همان `Run` را می‌گیرد.)

**`tests/test_orchestrate.py`** — ابزارهای هزینه‌دار تا تایید کاربر خطا می‌دهند (سه وضعیت)؛ `request_approval` بدون طرح خطا و با طرح `pending` می‌شود؛ تغییر طرح فقط تا وقتی چیزی ساخته نشده تایید را ریست می‌کند؛ ویرایش‌های کارت به پیام کوتاه تبدیل و در `design.css` اعمال می‌شوند؛ `blind_qa` یافته‌ها را برمی‌گرداند و رویداد `qa` می‌فرستد؛ لغو وسط نوبت چت جلوی تماس بعدی را می‌گیرد و چت را باز می‌کند؛ و اجرای کامل تیم (طرح، کارت، تایید، ساخت در همان گفتگو) با یک رشته‌ی مشترک برای Orchestrator و رشته‌ی جدا برای هر سازنده.

**`tests/test_approval_state.py`** (لایه‌ی پنل) — طرح `pending` کارت را نشان می‌دهد و کادر پیام باز می‌ماند؛ تایید با ویرایش، طرح را ذخیره و `design.css` را بازنویسی می‌کند و پیام کاربر را به Orchestrator می‌فرستد؛ رد فقط بازخورد را می‌فرستد و طرح می‌ماند؛ پاسخ بدون کارت `pending` یا با طرح خراب ۴۰۹ می‌گیرد؛ «ادامه» پروژه‌ی failed/cancelled را به یک نوبت چت تبدیل می‌کند؛ و لغو فقط وقتی پروژه مشغول است اثر می‌گذارد.

### ۱۱.۳ تست‌های قدیمی

| فایل | کار |
| --- | --- |
| `test_e2e_slides.py`، `test_e2e_studio.py`، `test_plan_inputs.py`، `test_qa_loop.py`، `test_run_chat_ask_user.py` | **حذف** (رفتارشان حذف شد؛ جایگزین: `test_orchestrate.py` و `test_approval_state.py`) |
| `test_orchestrator_chat.py` | تست‌های `delegate_edit` و `find_image` در چت را حذف کن؛ تست‌های کارت‌ها، `list_slides`، `slide_card`، اعتبارسنجی شناسه، `view_slide`/`look_slide` و `test_failed_turn_still_answers_and_clears_busy` بمانند (برای تست خطا مدل را با `monkeypatch` روی `orchestrate.turn` بشکن) |
| `test_orchestrator_boundary.py` | **بازنویسی** (پایین) |
| `test_chat_turn_guards.py` | `test_a_chat_turn_that_runs_out_of_steps...`: با `monkeypatch.setattr(orchestrate, "MAX_STEPS", 3)` و انتظار ۴ تماس (۳ قدم و یک `finalize`)؛ در تست پرامپت `ORCHESTRATOR_CHAT` ← `ORCHESTRATOR` و `"NOT memory"` ← `"NOT MEMORY"` |
| `test_chat_inputs.py`، `test_studio.py`، `test_workspace_page.py` | هرجا به `ORCHESTRATOR_CHAT`، `ask_user`، interrupt سناریو یا `WAITING` برای تایید اشاره دارد به وضعیت `approval` بازنویسی شود |
| `test_playbook_skills.py` | تست «inline برای نقش بدون ابزار» با `skill_author` و تست «index» با `builder`؛ تست‌های `scenario`/`editor` حذف |
| `test_settings_pages.py` | شمارش `REQUIRED` با `image_agent` |
| `test_solo_mode.py` | بخش پایین |

**`tests/test_orchestrator_boundary.py` (جایگزین کامل):** سه تست بدون دیتابیس — ابزارهای Orchestrator شامل چشم‌ها و دست‌ها (`list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet`، `list_assets`، `set_plan`، `request_approval`، `build_slides`، `instruct_builder`، `ask_builder`، `ask_image_agent`، `blind_qa`) هستند و هیچ ابزار کد (`read_slide`، `fs_*`، `render_slide`، `delegate_edit`) یا جستجوی تصویر/وب (`find_image`، `search_images`، `web_search`، `read_page`، `asset_download`، `image_search`) و نه `ask_user` ندارند؛ `builders.base_tools()` هم هیچ ابزار جستجوی تصویر ندارد؛ و پرامپت‌های `ORCHESTRATOR` و `BUILDER_THREAD` عبارت‌های مرزی را دارند (`WHAT BUILDERS KNOW ABOUT IMAGES`، `NO image search`، `NEEDS IMAGE`، `never read or write code`، `Approval is a click`) و `read_slide` در پرامپت نیست.

**`tests/test_solo_mode.py`:**
- خط `assert run.output["request"].startswith("USER MESSAGE: x")` را حذف کن.
- تست `test_a_later_message_goes_to_the_same_agent_with_history_and_plan` را این‌طور بازنویس: پیام‌های ارسالی به مدل با `system` شروع و به `user` تمام می‌شوند، پیام دوم همان تسک اول (`USER MESSAGE: x`) است، نتیجه‌ی ابزارهای ساخت اول در تاریخچه هست، و پیام آخر همان درخواست تازه است بدون `CURRENT PLAN` (چون طرح از قبل در رشته مانده).

## بخش ۱۲ — ترتیب اجرا، معیار پذیرش، دام‌ها

### ترتیب اجرا

1. بخش‌های ۱ تا ۴ (`guards.py`، پرامپت‌ها، `image_agent.py`، `builders.py`)، سپس `tests/test_builders.py` و `tests/test_image_agent.py`.
2. بخش ۵ (`orchestrate.py` و افزودنی پرامپت) و بخش ۶ (`orchestrator_chat.py`)، سپس بخش ۷ (`solo.py`، گراف، حذف ثابت‌های `prompts`).
3. بخش ۸ (seed، نقش‌ها، برچسب‌ها، setup) و بخش ۹ (`flow.py`، `_strip.html`، `views.py`).
4. `tests/test_orchestrate.py`، `tests/test_approval_state.py` و بازنویسی تست‌های قدیمی (۱۱.۳).
5. اسناد و تبدیل اتصال‌های اسکیل (بخش ۱۰). بعد تست‌های تازه و `test_solo_mode.py` با هم، سپس `make lint && make test && seed_models && doctor` و commit با پیام `phase-29: one persistent Orchestrator, persistent builders, image agent, approval as state`.

### معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت، رفتار مشکل قبلی:** پروژه‌ی چند نفره بساز. در کارت تایید فقط یک متن را عوض کن و تایید بزن. Orchestrator نباید پالت یا تعداد اسلایدها را عوض کند و باید فقط همان متن را اعمال شده ببیند. همین را با «رد + بازخورد کوتاه» هم امتحان کن: هرچه نگفتی باید عیناً بماند.
- [ ] **روی ماشین خودت، تصویر:** در روند کار `ask_image_agent` و بعد `build_slides` با `assets` پر دیده شود. اگر `assets` را خالی بدهد، خروجی `BUILT WITHOUT ANY IMAGE FROM YOU` را نشان بدهد. اگر سازنده `NEEDS IMAGE` نوشت، Orchestrator باید عکس بگیرد و با `instruct_builder` بدهد.
- [ ] **روی ماشین خودت، گفتگو با سازنده:** بعد از ساخت بنویس «عنوان اسلاید ۲ بزرگه». باید `slide_card`، `view_slide` و بعد `ask_builder` یا `instruct_builder` ببینی، بدون `read_slide`. سازنده در پاسخ باید از کار قبلی خودش حرف بزند.
- [ ] **روی ماشین خودت، خطا:** وسط ساخت شبکه را قطع کن. پروژه نباید `failed` شود. اسلایدهای خراب `NOT BUILT` باشند، پیام فارسی بیاید و «ادامه» بقیه را بسازد. همین را با «لغو» و بعد «ادامه» امتحان کن.
- [ ] **روی ماشین خودت، مقایسه‌ی منصفانه:** همان موضوع و پیوست‌ها را در حالت تک‌نفره و چند نفره بساز. هزینه (با `price_cached_per_m` فاز ۲۸)، `cached_tokens`، زمان و کیفیت را در `STATUS.md` ثبت کن. سهم Orchestrator را از جدول «هر ایجنت» جدا بخوان.
- [ ] **روی ماشین خودت، DeepSeek:** در آزمایشگاه به پروفایل `orchestrator` با DeepSeek یک عکس بده. اگر نمی‌بیند، Orchestrator باید فقط با `look_slide` و یادداشت vision کار کند و `view_slide` را به او نده. (در اجرای تک‌نفره‌ات هیچ `view_*` ندیدم.)
- [ ] `CLAUDE.md`، `STATUS.md`، `docs/README.md` و `architecture-agents.md` طبق بخش ۱۰ به‌روزند.

### دام‌ها

- Orchestrator حالا هزینه‌ی غالب است و کانتکستش از اول تا آخر پروژه رشد می‌کند. گزارش سازنده‌ها عمداً کوتاه است (حداکثر ۵۰۰ نویسه برای هر اسلاید)؛ آن را بلند نکن و HTML هرگز وارد کانتکست Orchestrator نمی‌شود.
- پنج سازنده‌ی موازی همه به یک Chromium می‌رسند و رندرها پشت‌سرهم می‌شوند. این عمدی است و زمان ساخت را زیاد نمی‌کند، چون بیشتر زمان مدل است.
- `ask_builder` با ابزارهای نوشتن غیرفعال همان ToolSpecها را دارد تا کش پیشوندی سازنده نشکند. لیست ابزار سازنده را بین نوبت‌ها عوض نکن.
- اسلاید ساخته‌شده از `use_template` رشته‌ی سازنده ندارد. `instruct_builder` برای آن به سازنده می‌گوید فایل را اول بخواند، و `ask_builder` خطای روشن می‌دهد.
- بعد از ری‌استارت، `orchestrate` دوباره از ابتدای نودش اجرا می‌شود ولی چون رشته هست، پیام «RESUMED» می‌گیرد و کار انجام‌شده تکرار نمی‌شود.
- لغو، تماس مدل در حال اجرا و ابزار در حال اجرا را نمی‌کُشد و فقط جلوی تماس بعدی را می‌گیرد.

### ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا schema تودرتوی `build_slides` (`BuildItem`) و `set_plan` را Gemini از طریق gateway می‌پذیرد؟ اگر `bad_request` داد، فقط `pattern` را از `SceneId` بردار.
2. آیا `max_tokens=16000` برای Orchestrator پذیرفته می‌شود؟ اگر نه، فقط `MAX_TOKENS` را در `orchestrate.py` کم کن.
3. آیا مدل Orchestrator واقعاً در هر `build_slides` به هر اسلاید `assets` می‌دهد؟ اگر هشدار «BUILT WITHOUT ANY IMAGE» زیاد دیدی، متن همان بخش پرامپت را قوی‌تر کن، نه کد را.
4. آیا سازنده‌ها `NEEDS IMAGE:` را وقتی لازم است می‌نویسند؟ اگر هیچ‌وقت ننوشتند، قاعده‌ی `BUILDER_THREAD` را دقیق‌تر کن.
