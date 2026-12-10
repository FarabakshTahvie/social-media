# فاز ۱۰ — Orchestrator مکالمه‌ای: می‌بیند، تصمیم می‌گیرد، ویرایش را می‌سپارد

**هدف:** کسی که با کاربر حرف می‌زند (Orchestrator) بعد از ساخت هم زنده بماند؛ وقتی می‌گویید «اسلاید ۳ عنوانش بزرگه» بداند منظور کدام اسلاید و چیست، با دیدنش تصمیم بگیرد، دستور دقیق بدهد، نتیجه را ببیند و تایید کند.
**پیش‌نیاز:** فاز ۸ (و ۹).

## طراحی
- **چشم‌ها:** `list_slides` (وضعیت زنده از فایل‌ها و آخرین رویداد رندر)، `slide_card` (متن: عنوان/متن، asset‌هایی که HTML **واقعاً** استفاده می‌کند، چیدمان، تعداد نسخه‌ها، تغییرات اخیر، مشکلات رندر)، `read_slide` (HTML)، `view_slide` (تصویر فقط یک نوبت)، `look_slide` (پاسخ متنی مدل vision)، `contact_sheet` (نمای کل). «کارت متنی»: بدون دیدن تصویر هم می‌داند چه چیزی کجاست.
- **دست‌ها:** `delegate_edit(scene, instruction)` یک **ویرایشگر** را روی اسلاید موجود اجرا می‌کند (همان ابزارهای Builder + lint + رندر، prompt ویرایشی «کوچک‌ترین تغییر»)؛ `find_image(scene, query)` همان `image_finder`. Orchestrator **هرگز فایل نمی‌نویسد**.
- **حلقه:** ببین ← دستور دقیق (کدام المان، چه تغییری، به چه مقدار، چه چیزی دست‌نخورده بماند) ← `delegate_edit` ← دوباره ببین ← حداکثر ۲ دور ← خلاصه‌ی کوتاه برای کاربر.
- **حافظه:** مکالمه فقط متن در `RunMessage` است (تصویر هرگز)؛ ابزارها و کار ویرایشگر به‌صورت رویداد در همان تایم‌لاین اجرا دیده می‌شوند. چون پیام تصویر همیشه آخرین پیام است و بعد جایگزین می‌شود، کش پرامپت خراب نمی‌شود.
- **اسلاید جدید** (مثلاً از اسکیل) که در سناریو نبوده هم شناخته می‌شود (هر `slides/main/*.html`).
- **پنل:** بخش «گفتگو با Orchestrator» در صفحه‌ی اجرا (بعد از `done`)؛ پیام کاربر فوراً ذخیره و نمایش داده می‌شود، نوبت در thread اجرا می‌شود (`Run.busy`)، پاسخ با polling می‌آید و تایم‌لاین هم زنده می‌شود. نوبتِ شکست‌خورده هم جواب (پیام خطا) می‌دهد و busy را پاک می‌کند.

## وظایف
1. مدل‌های `Run.busy` و `RunMessage` (در `models.py` فاز ۴ هست؛ migrate).
2. `prompts.ORCHESTRATOR_CHAT` و `prompts.EDITOR`.
3. `orchestrator_chat.py` (ابزارها + `run_turn`)، `runner.start_chat`.
4. نمایش چت در `run_detail.html` و endpointهای `chat` / `chat/poll`.
5. `assemble` در گراف اسلاید `scenario` را در خروجی بگذارد (Orchestrator بعد از ساخت به آن نیاز دارد).
6. تست‌ها.

## فایل‌های پیاده‌سازی

**`apps/workflows/orchestrator_chat.py`** — ابزارها، قراردادها و `run_turn`.

- ثابت‌ها: `DECK = "main"`؛ `SCENE_ID` = الگوی `^[a-z0-9_-]{1,24}$` (توضیح «scene id such as s2»)؛ `IMG_REF` = `img_[0-9a-f]{8}|img_\w+`.
- آرگومان ابزارها: `SceneArgs` (فقط `scene`)، `LookArgs` (+`question`)، `EditArgs` (+`instruction` با توضیح «Precise: element, change, new value, what must stay»)، `FindArgs` (+`query`، `purpose` با الگوی `hero|background|inline` و پیش‌فرض `hero`)، `NoArgs` خالی. pydantic همان‌جا شناسه‌های بد مثل `../etc` یا `S 1` را رد می‌کند.
- `_paths(scene)` همیشه جفت `slides/main/<scene>.html` و `renders/main/<scene>.png` می‌دهد؛ مسیر جای دیگری ساخته نمی‌شود.
- `_scenes(run)` صحنه‌های پلن را از `run.output["scenario"]["scenes"]` (کلید `id`) می‌خواند و هر `slides/main/*.html` خارج از پلن را با `role="extra"`، `title=""`، `text=""` اضافه می‌کند — پس اسلاید ساخته‌شده از اسکیل هم دیده می‌شود. `_require` برای صحنه‌ی ناموجود `WorkspaceError` با پیام «unknown scene ... Scenes: [...]» می‌دهد.
- `scene_state` وضعیت را **زنده** از فایل + آخرین `RunEvent` نوع `render` با `payload__path` همان png (مرتب `-id`) می‌سازد، نه از گزارش ذخیره‌شده: از payload فقط `issues` و `blocked` را برمی‌دارد، `RenderReport` با ابعاد/حجم صفر و `stopped="final"` می‌سازد، png را فقط اگر فایل باشد پاس می‌دهد و جفت `(status, problems)` از `slide_status` برمی‌گرداند.
- `list_slides` هر صحنه را یک‌خطی می‌نویسد: `<sid> [<role>] status=<status> title=<title یا ۴۰ کاراکتر اول text>` و در صورت مشکل `problems=...`؛ فهرست خالی → «no slides».
- `slide_card` واقعیت‌ها را **متن** می‌کند: شناسه‌های تصویر را با `IMG_REF` از خود HTML درمی‌آورد (نه پلن)، assetها را با `Asset.brief()` و `asset_id__in`، و `FileRevision`های همان مسیر را نزولی می‌شمارد. فیلدها: `scene`، `role`، `title`، `text`، `planned_layout` (از `layout_hint`)، `status`، `problems`، `files` (`html`، `render` یا `null`)، `html_lines` (خطوط + ۱، صفر برای فایل خالی)، `assets_used`، `revisions`، `recent_changes` (سه ردیف آخر: `by` = نام agent، `diff` تا ۴۰۰ کاراکتر)؛ JSON با `ensure_ascii=False`، `indent=1`.
- `read_slide` بعد از `_require` همان HTML. `view_slide` بی‌png → «ERROR: ... has no render yet»، وگرنه تصویر با برچسب «shown for this turn only». `look_slide` به `tools_media.look` با `target` = png و همان سوال. `deck_sheet` هم `contact_sheet` با `SheetArgs(deck="main")`.
- `find_image` بوم را از `scenario.canvas` و `image_finder.find_one` را با `Need(key=scene, query, purpose)` صدا می‌زند؛ خروجی JSON: `report` و `asset` (brief یا `null`).
- `delegate_edit` یک `Ctx` تازه با نام agent `editor:<scene>` و scope `SCOPES["builder"]` می‌سازد (نه scope خود Orchestrator) و `run_agent` را با `profile="builder"`، `system=prompts.EDITOR`، `tools=[*SLIDE_TOOLS, LOOK_TOOL]`، `max_steps=12` اجرا می‌کند؛ تسک: مسیر HTML، JSON صحنه، JSON `design` از `scenario.design`، `instruction`. بعد `slide_status` با `stopped=res.stopped` و `last_render` از `editor.extra["renders"][html_rel]`؛ JSON خروجی: `scene`، `status`، `problems`، `editor_said` (۴۰۰ کاراکتر)، `steps`. نکته: خود Orchestrator چیزی نمی‌نویسد؛ تغییر فایل و `FileRevision` به نام `editor:<scene>` ثبت می‌شود.
- آرگومان‌های اسکیل: `SkillArgs` (`slug` با `^[a-z0-9][a-z0-9_-]{0,40}$`، `version` پیش‌فرض `latest` = جدیدترین approved یا عدد برای pin)؛ `UseTemplateArgs` (+`scene`، `template`، `data` dict خالی، `preview` پیش‌فرض `False` برای دیدن DRAFT)؛ `CreateSkillArgs` (`scenes` حداقل ۱، `slug`، `name`، `description` = «WHEN to use»، `interview` از `SkillInterview`)؛ `UpgradeOp` (`op` با الگوی `add_logo_from_asset|append_data|set_data|remove_asset|edit_template`، `key`، `name`، `asset_id`، `template`، `path` پیش‌فرض `logos`، `value`، `old`، `new`)؛ `UpgradeArgs` (`slug`، `note` یک‌خطی changelog، `ops` حداقل ۱).
- `list_skills` برای هر `Skill`: `slug`، `name`، `use_when` (از `description`)، `current_version` (`current()` یا `null`)، `pending_drafts` (شماره‌ی نسخه‌های `draft`)، `templates` (نام/توضیح/کلیدهای `slots`)، `assets` مرتب؛ خالی → «no skills yet».
- `read_skill` با `skills.resolve(slug, version)` (`SkillError` → «ERROR: ...») و `SKILL.md` + داده‌ی پیش‌فرض هر تمپلیت (`data/<name>.json`) زیر سرصفحه‌ی `slug@N` و `DEFAULT DATA:`.
- `use_template` با `allow_draft=preview` resolve می‌کند، `skills.instantiate(run_id, root, v, template, scene, data)` را صدا می‌زند و **بعد** `render_slide` را روی `out["path"]`؛ خروجی «wrote <path> from <skill>» + گزارش رندر. یعنی تمپلیت از همان چرخه‌ی رندر/چک عادی رد می‌شود.
- `create_skill_tool` صحنه‌های ناشناخته («ERROR: unknown scenes [...]») و slug تکراری («exists; use propose_skill_upgrade») را رد می‌کند، بعد `Run` با `workflow="skill_author"`، `title="skill: <name>"`، `input={"request": {...}}` (`source_run_id`، `scenes`، `slug`، `name`، `description`، `interview.model_dump()`) می‌سازد و `runner.start(job.id)` را می‌زند. پیام: نویسنده هر اسلاید را از تمپلیت بازمی‌سازد و با اصل مقایسه می‌کند، تایید در پنل (Runs).
- `propose_skill_upgrade`: `add_logo_from_asset` نیاز به `key`، `template` و `asset_id` از همین run دارد و به دو op باز می‌شود — `add_asset` (`filename=asset.path`، `bytes` خوانده‌شده از فایل، `label=name or key`) و `append_data` (`value={"key","name"}`). `append_data`/`set_data` مستقیم، `remove_asset` فقط `key`، بقیه `edit_template` با `old`/`new`. `skills.new_version(skill, ops, note)` یک **DRAFT** می‌سازد که تا تایید در پنل (Skills) چیزی را عوض نمی‌کند؛ برای نمایش اولیه `use_template` با همان `version` و `preview=true`.
- `CHAT_TOOLS` هشت `ToolSpec`: `list_slides`، `slide_card`، `read_slide`، `view_slide`، `look_slide`، `contact_sheet`، `find_image` (عکس با Firecrawl، خروجی `asset_id`)، `delegate_edit` — هر کدام با توضیح یک‌خطی.
- `run_turn(run_id, user_text, *, renderer=None, generate=None, user_message_id=None)`: بی‌renderer از `slides_graph.RENDERER`. تاریخچه = پیام‌های run؛ با `user_message_id` فقط `id__lt` آن (پنل پیام کاربر را **قبلاً** ذخیره کرده)، وگرنه خودش پیام کاربر را می‌سازد. `busy=True` با `update`، `run_agent` با `profile="orchestrator"`، `system=ORCHESTRATOR_CHAT`، `max_steps=16`؛ پاسخ `res.text` یا «(stopped: ...)». هر استثنا → «خطا در این نوبت: <Type>: <۳۰۰ کاراکتر>» تا UI معلق نماند؛ `finally` همیشه `busy=False` و در پایان `RunMessage` با نقش `assistant`.

**`apps/workflows/prompts.py`** — پرامپت‌های سیستمی، کوتاه و ابزارمحور.

- `RESEARCH`: با `web_search` و `read_page` (با goal مشخص) منبع جمع کند، هیچ واقعیت/URL نسازد، حداکثر ۶ فراخوانی ابزار، خروجی یادداشت با نقاط کلیدی، واقعیت‌های دارای URL و سوالات باز.
- `BRIEF`: فقط واقعیت‌های دارای URL یا «دانش عمومی»، به زبان موضوع.
- `SCENARIO`: زبان پیش‌فرض `fa`، ۵ تا ۱۰ صحنه، اولی hook و آخری call to action، متن هر صحنه حداکثر ~۳۵ کلمه، `asset_needs` فقط برای صحنه‌های عکس‌دار با query بصری مشخص، **هرگز** ارجاع به `asset_id`. فیلد `design` قرارداد بصری واحد کل دک است (پالت `#rrggbb`، فونت، type scale، فاصله، layout هر role، یادداشت art-direction) چون هر اسلاید موازی با builder جدا ساخته می‌شود.
- `builder_prompt()` از `settings.RENDER_NETWORK`: `offline` → فقط فایل محلی (`slide-kit/base.css`، `assets/`)؛ `allowlist` → فهرست `RENDER_ALLOWED_HOSTS`؛ بقیه → «any public https host»؛ در حالت شبکه نسخه‌ی دقیق pin (نه latest)، اسکریپت‌ها deterministic و انیمیشن خاموش. دستورها: اول `slide-kit/base.css` و `slide-kit/design.json` را بخوان، هر دو CSS را **به همین ترتیب** لینک کن (`base.css` بعد `design.css`)، فقط متغیرهای طراحی (`var(--bg)`، `var(--accent)`) و کلاس layout صحنه، بی هیچ رنگ/فونت تازه؛ لوگوهای `design.logo_asset_ids` با کلاس `logo`؛ `<html lang="fa" dir="rtl">`؛ عکس فقط محلی `../../assets/img_xxxx.jpg` (hot-link ممنوع؛ رندرر بلاک می‌کند)؛ از `aspect`، `luminance`، `lum_top`/`lum_bottom` برای `object-fit` و کنتراست متن. چرخه: `fs_write` → `render_slide` → رفع هر خط `CHECK FAILED`/`LINT` با `fs_edit` (بازنویسی کل فایل برای اصلاح کوچک ممنوع) → رندر دوباره؛ `look()` فقط برای قضاوت بصری واقعی؛ پایان با یک خط مسیر اسلاید.
- `ORCHESTRATOR_CHAT`: تنها agentی که کاربر با او حرف می‌زند و هرگز فایل را خودش عوض نمی‌کند. قبل از پاسخ/تغییر **باید** ببیند (`slide_card`، `read_slide`، `view_slide`/`look_slide`)؛ `list_slides` وضعیت همه و `contact_sheet` کل دک. تغییر: (۱) صحنه را از حرف کاربر تشخیص بده و اگر مبهم بود بپرس؛ (۲) `delegate_edit` با دستور دقیق (کدام المان، چه تغییری، به چه مقدار، چه چیزی دست‌نخورده)؛ (۳) نتیجه را ببین و تایید/اصلاح کن (حداکثر ۲ دور)؛ (۴) در یک-دو جمله بگو چه عوض شد. عکس جدید: اول `find_image` بعد `delegate_edit` برای گذاشتن `asset_id`. اسکیل: قبل از ساخت چیزی شبیه کار ذخیره‌شده `list_skills`، بعد `read_skill` و ساخت با `use_template`. برای ذخیره به‌عنوان استایل/تمپلیت **اول مصاحبه** (پنج پرسش: چه چیزی را دقیقاً دوست داشت، چه باید عیناً بماند، هر بار چه عوض می‌شود، عناصر لازم مثل لوگو/فوتر/رنگ برند و آپلود لوگو توسط کاربر یا جست‌وجوی خودش، و متن دقیق یا الهام آزاد) و پاسخ‌ها در `interview`؛ `create_skill` قبل از پاسخ ممنوع. تغییر بعدی اسکیل با `propose_skill_upgrade` که DRAFT می‌سازد. پاسخ به زبان کاربر.
- `EDITOR`: فقط یک اسلاید موجود را دقیقاً طبق دستور عوض کند؛ اول `fs_read`، کوچک‌ترین تغییر با `fs_edit` (نه بازنویسی کل فایل)، حفظ طراحی مشترک (متغیرهای CSS، فونت، layout) و هر چیز ذکرشده، عکس فقط شناسه‌های موجود، بعد `render_slide`، رفع خطاهای چک/لینت، رندر دوباره، پایان با یک خط درباره‌ی تغییر و سبز بودن چک‌ها.

### پنل

**`apps/panel/views.py`** — دو ویو.

- `run_chat` (`@staff`، `@require_POST`): متن strip؛ خالی → `204`؛ اگر `run.busy` یا وضعیت `!= DONE` → `409` با «اجرا هنوز مشغول است.». پیام کاربر را می‌سازد، **قبل از** thread `busy=True` را ست می‌کند (ضد سابمیت دوباره) و `runner.start_chat(run.id, text, user_message_id=msg.pk)`؛ پاسخ رندر `panel/_chat_post.html` با `run`، `m`، `event_after=_last_event_id(run)`.
- `run_chat_poll`: `after` از query، پیام‌های `id__gt`، `last` = آخرین id جدید یا `after`، `pending` = `run.busy` یا آخرین پیام جدید هنوز `user`؛ رندر `panel/_chat_poll.html`.

**قالب‌ها:** `_chat_msg.html` حباب daisyUI — کاربر `chat-end` با `whitespace-pre-wrap`، دستیار `chat-start` با `bg-base-200`، `max-w-full`، بدنه‌ی `markdown-body` با `data-md`. `_chat_post.html` پیام تازه + `#chat-slot` که هر ۱ ثانیه با `after=m.id` poll می‌کند + `#slot` با `hx-swap-oob="true"` که پولر تایم‌لاین (`panel-run-events` با `after=event_after`) را دوباره راه می‌اندازد تا کار Orchestrator و ویرایشگر زنده دیده شود. `_chat_poll.html` پیام‌های جدید را حلقه می‌زند و اگر `pending` بود `#chat-slot` با `after` فعلی، وگرنه `#chat-slot` خالی — پولر می‌ایستد.

### تست

**`tests/test_orchestrator_chat.py`** — `pytest.mark.django_db`، هدر `HX = {"HTTP_HX_REQUEST": "true"}`. fixture `deck`: run `done` با دو صحنه (`s1`/hook/«برج میلاد»/«نماد تهران»، `s2`/body/«ارتفاع»/«۴۳۵ متر»، بوم ۱۰۸۰×۱۳۵۰، `design.name="calm"`)، `init_workspace` مثل اجرای واقعی، `s1` با `<img src="../../assets/img_cafe0001.jpg">`، برای `s2` رویداد رندر با `issues=["outside canvas: h1"]`، pngهای ۱۳۵×۱۶۹، `Asset` `img_cafe0001` (۱۶۰۰×۱۲۰۰، `luminance=0.4`)، `FileRevision` با `agent="builder:s1"`، و mtime هر png با `os.utime` از html تازه‌تر تا «تازه رندرشده» حساب شود.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_cards_tell_the_orchestrator_what_a_slide_is_about_without_seeing_it` | `list_slides` شامل `s1 [hook] status=ok`، `s2 [body] status=needs_attention` و «outside canvas»؛ کارت `s1`: عنوان، `status=ok`، `revisions==1`، `assets_used[0]` = `img_cafe0001` با `luminance=0.4`، `recent_changes[0].by="builder:s1"`؛ کارت `s2`: `assets_used=[]` و همان مشکل؛ `read_slide` شامل `font-size:84px`؛ `view_slide` تصویر `s2.png`. |
| `test_scene_ids_are_validated_and_unknown_scenes_rejected` | `../etc` و `S 1` → `ValidationError`؛ صحنه‌ی ناموجود `s9` در `slide_card` → `WorkspaceError` با «unknown scene». |
| `test_stale_html_is_reported_live` | html ویرایش‌شده بعد از رندر، در `list_slides` عبارت «edited after the last render» می‌دهد (وضعیت از فایل زنده است، نه گزارش ذخیره‌شده). |
| `test_a_user_request_becomes_look_then_precise_delegation_then_verification` | با `FakeLLM` (اورکستراتور: `list_slides`+`slide_card`+`view_slide` → `delegate_edit` ۸۴→۶۴ → `view_slide` → پاسخ؛ ویرایشگر: `fs_edit` → `render_slide` → «checks pass»): پاسخ شامل «کوچک شد»، `view_slide` در سه `tool_call` اول، `orch_images == [0,1,0,1]` (تصویر یک نوبت)، فایل واقعاً `font-size:64px`، دقیقاً یک `FileRevision` با `agent="editor:s2"`، خط دوم `list_slides` با `status=ok`، نقش پیام‌ها `[user, assistant]`، `busy=False`، پرامپت سیستم شامل «MUST look» و «precise»، و نوبت بعد تاریخچه‌ی متنی قبلی را می‌گیرد. |
| `test_failed_turn_still_answers_and_clears_busy` | `generate` که `RuntimeError("provider exploded")` می‌دهد: پاسخ شامل «خطا» و متن استثنا، `busy=False`، تعداد پیام‌ها ۲. |
| `test_panel_chat_flow` | صفحه‌ی اجرا «گفتگو با Orchestrator» و `hx-post` دارد؛ POST چت ۲۰۰ با متن کاربر؛ خروجی `#chat-slot` و `hx-swap-oob` (پولر چت + تایم‌لاین)؛ poll بعد از id اول شامل «کوچک شد» و **بدون** `hx-trigger` (پولر می‌ایستد)؛ فقط یک پیام کاربر (بدون حباب تکراری)؛ چت روی run با وضعیت `running` → `409`. |

## معیار پذیرش
- [ ] تست بالا سبز: Orchestrator **قبل** از تصمیم می‌بیند و **بعد** از ویرایش دوباره می‌بیند؛ تصویر فقط یک نوبت (`[0,1,0,1]`)؛ فایل را ویرایشگر عوض می‌کند، نه Orchestrator؛ مکالمه ذخیره می‌شود؛ نوبت خراب busy را پاک می‌کند.
- [ ] **روی ماشین خودت:** بعد از یک ساخت واقعی بگو «عنوان اسلاید ۲ بزرگه»؛ Orchestrator اسلاید را ببیند، یک دستور دقیق بدهد، و نتیجه را تایید کند.
- [ ] **روی ماشین خودت:** مدل Orchestrator واقعاً vision دارد (Sonnet/Gemini Flash پیش‌فرض‌اند)؛ اگر نداشت `look_slide` جایگزین است.

## دام‌ها
- `view_slide` فقط وقتی معنا دارد که مدل vision داشته باشد؛ در غیر این‌صورت از `look_slide` و `slide_card` استفاده می‌کند.
- ویرایش‌های موازیِ همان اسلاید (دو پیام پشت‌سرهم) را `Run.busy` رد می‌کند.
- مکالمه‌ی طولانی: فقط متن بین نوبت‌ها می‌ماند؛ اگر زیاد شد، خلاصه‌سازی تاریخچه لازم می‌شود (پیاده نشده).
