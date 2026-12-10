# فاز ۱۴ — استودیو و صفحه‌ی پروژه: نقطه‌ی شروع روشن

**هدف:** کاربر بداند از کجا شروع کند. `/panel/` صفحه‌ی «پروژه‌ی جدید» است؛ می‌شود موضوع، متن یا **صوت** داد و **عکس و لوگو** پیوست کرد؛ پروژه یک صفحه‌ی واقعی دارد با گالری اسلایدها، دانلود، تایید سناریوی خوانا و گفتگو با Orchestrator.
**پیش‌نیاز:** فازهای ۱۲ و ۱۳.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- شروع ساخت اسلاید پشت `/panel/runs/` و یک `textarea` جیسون خام (`{"topic": ...}`) پنهان است و کاربر باید اسم گراف‌ها را بداند.
- هیچ‌جا نمی‌شود صوت یا تصویر داد. `transcript` مسیر مطلق فایل روی سرور می‌خواهد، و گراف `slides` اصلاً ورودی صوت یا ترنسکریپت ندارد.
- `LogoInput.upload` در `skill_author` به `MEDIA_ROOT/uploads/` اشاره می‌کند ولی هیچ view‌ای آنجا فایل نمی‌نویسد.
- رد کردن سناریو فیدبک نمی‌فرستد: `run_resume` فقط `approved` را می‌فرستد ولی گراف `feedback` را می‌خواند.
- تایید سناریو یک بلوک JSON است، و خروجی نهایی (اسلایدها) در صفحه‌ی اجرا دیده یا دانلود نمی‌شود.
- `ScenarioPackage.check_assets` هیچ‌جا صدا زده نمی‌شود.

## تصمیم‌ها

1. **یک مدل `Upload`** برای همه‌ی پیوست‌ها (در `workflows`، چون `skill_author` و گراف‌ها باید ببینندش). بایت فقط روی دیسک است؛ در state، `RunEvent` و تاریخچه فقط `upload_id` و `asset_id` می‌ماند (قاعده‌ی ۴).
2. آپلود جدا از ارسال پیام یا فرم است: `POST /panel/uploads/` فایل را اعتبارسنجی می‌کند و یک «چیپ» با `<input type="hidden" name="upload">` برمی‌گرداند. همین مکانیزم در فاز ۱۵ و ۱۶ دوباره استفاده می‌شود.
3. در شروع گراف، آپلودها به `Asset` تبدیل می‌شوند (`found_by="user"`)؛ سناریو می‌تواند به آن‌ها ارجاع بدهد و Finder برای صحنه‌هایی که تصویر کاربر دارند کاری نمی‌کند.
4. ورودی `source` (صوت یا متن) یک مسیر کوتاه را باز می‌کند: ترنسکریپت ← `ResearchBrief` ← سناریو، بدون پژوهش وب.
5. بوم از پیش‌تنظیم‌ها انتخاب می‌شود، نه عدد خام.

## قرارداد ورودی `Run` برای `slides`

`Run.input`: `topic`؛ `canvas` با `width`/`height` (نبودنش ← ۱۰۸۰×۱۳۵۰ در `init`)؛ `source`؛ `refs`. `source.kind` یا `audio` است (`upload` = UUID، `language` پیش‌فرض `fa`) یا `text` (فیلد `text` به‌جای `upload`، تا ۲۰۰KB). `refs` = `{upload, role, name}` با `role` در `photo`/`logo`. نبودن `source` ← پژوهش وب.

## مدل و ذخیره‌ی آپلود

**`apps/workflows/models.py`** — `Upload` (`makemigrations workflows`): `id` UUID کلید اصلی؛ `kind` (`image`/`logo`/`audio`؛ لوگو = SVG پاک‌سازی‌شده)؛ `original_name` ۲۰۰؛ `path` ۳۰۰ **نسبت به `MEDIA_ROOT`**؛ `mime` ۶۰؛ `size_bytes`؛ `width`/`height` تهی‌پذیر؛ `sha256` ۶۴؛ `created_at`؛ `abspath()` = `MEDIA_ROOT / path`.

**`apps/workflows/uploads.py`** — `store_upload(f)`، تنها راه ورود بایت کاربر؛ `UploadError` پیام کاربرپسند دارد:

- نام `Path(f.name).name` بریده به ۱۲۰ (فالبک `file`)؛ شاخه با پسوند lowercase و **به ترتیب** صوت (`FORMATS`) ← `.svg` ← تصویر ← خطای «پسوند … پشتیبانی نمی‌شود». سقف: صوت `MAX_INLINE_BYTES` («بیش از ۱۸ مگابایت»)، SVG ۵MB، تصویر ۱۵MB؛ `IMAGE_EXT` = png/jpg/jpeg/webp/gif.
- SVG از `sanitize_svg` (`SkillError`/`UnicodeDecodeError` ← «SVG معتبر نیست: …»)؛ تصویر از `process_image` (بازکدگذاری + چرخش EXIF؛ `AssetError` عیناً).
- مسیر `uploads/<YYYYMM>/<uuid><ext>`؛ `sha256`/`size_bytes` روی بایت **ذخیره‌شده** (بازکدگذاری اندازه را عوض می‌کند)؛ `mime` از `guess_type` با فالبک `application/octet-stream`.

**`apps/workflows/assets.py`** — `register_upload(run_id, root, upload, *, caption="")`: لوگو ← `ext="svg"`، `image/svg+xml`، `meta={}`، ابعاد ۵۱۲×۵۱۲ مگر regex روی `viewBox` مقدار واقعی بدهد؛ تصویر ← `process_image` دوباره و `mime` png/jpeg. `asset_id = img_<۸ کاراکتر اول sha256>` و ردیف موجود با همان `run_id`+`asset_id` برگردانده می‌شود. فایل در `assets/<asset_id>.<ext>`؛ ردیف با `source_url=https://upload.local/<upload.id>`، `found_by="user"`، `caption` (فالبک `original_name`)؛ `import re` لازم.

`skill_author._logo_bytes`: `upload` حالا UUID است ← `Upload.objects.get(pk=logo["upload"]).abspath().read_bytes()`.

## تغییر گراف `slides`

**`graphs/slides.py`** — `State` + `source` (`{"kind","path"|"text","language"}`)، `transcript`، `user_assets` (`{asset_id, role, name, aspect}`، فقط متن)، `refs`.

- `init`: `rid`/`root`/بوم (پیش‌فرض ۱۰۸۰×۱۳۵۰) + `init_workspace`؛ هر `ref` ← `register_upload` و کارت `{asset_id, role (photo), name (فالبک original_name), aspect=round(w/h,3)}`؛ فقط `audio` مسیر مطلق را در state می‌گذارد.
- `route_input`: با `source` ← `from_source`، وگرنه `research`؛ `add_conditional_edges("init", …)` و یال `from_source → scenario`.
- `from_source`: صوت ← `transcribe_audio(Path(path), run_id=rid, language_hint=language)`، متن ← `normalize_text(text, language)`؛ سپس `search_agent`/`agent="source"` یک `ResearchBrief` از `doc.text[:60_000]`؛ خروجی `{"brief","transcript"}`. پرامپت `BRIEF_FROM_SOURCE`: فقط محتوای منبع، بدون واقعیت بیرونی، نام/عدد/نقل‌قول عیناً، به زبان ترنسکریپت.
- `scenario`: بوم + `USER ASSETS` (JSON؛ ارجاع در `scenes[].asset_ids`، لوگو در `design.logo_asset_ids`) + `BRIEF`؛ بعد `asset_ids` و `logo_asset_ids` به شناسه‌های شناخته‌شده فیلتر می‌شوند. در `prompts.SCENARIO` «Never reference asset_ids yet» ← «Only reference asset_ids from the USER ASSETS list; never invent ids.»
- `prep_assets`: صحنه‌های دارای `asset_ids` در `needs` نمی‌آیند. `fan_out`: `asset_ids` سناریو + Finder، حذف تکراری با حفظ ترتیب (`dict.fromkeys`).

## فرم پروژه‌ی جدید

`GET /panel/` (نام `panel-home`، `page="home"`) و `POST /panel/new/`.

**بخش‌ها:** ۱) منبع (تب): موضوع (۳ خط، پیش‌فرض)، متن/ترنسکریپت، فایل صوتی (`mp3/wav/m4a/aac/ogg/flac` تا ۱۸MB). ۲) ابعاد: `4:5` (پیش‌فرض)، `1:1`، `9:16`، `16:9`. ۳) تصاویر و لوگو: dropzone چندفایلی؛ چیپ با پیش‌نمایش، نام قابل‌ویرایش و انتخاب «لوگو / عکس». ۴) اسکیل‌ها (فاز ۱۶؛ پنهان). ۵) سقف هزینه: بدون سقف، ۳۰۰ هزار، ۱ میلیون، ۳ میلیون. ۶) «شروع ساخت» + خلاصه‌ی «پژوهش وب ← سناریو ← **تایید شما** ← تصاویر ← اسلایدها». ۷) پروژه‌های اخیر (عنوان، وضعیت، زمان، تعداد اسلاید، هزینه). ۸) چک‌لیست راه‌اندازی فاز ۱۷.

**`run_new`** (`@staff` + `@require_POST`): `CANVAS` (`4:5→(1080,1350)`، `1:1`، `9:16`، `16:9`؛ کلید ناشناخته ← `4:5`) و `BUDGETS` (`""→None`، `300k`، `1m`، `3m`).

- `mode` پیش‌فرض `topic`؛ موضوع خالی ← «موضوع را بنویس»؛ متن > ۲۰۰٬۰۰۰ بایت ← «متن بیشتر از ۲۰۰ کیلوبایت است…» با `kind="text"`/`language="fa"`؛ صوت باید `Upload` موجود با `kind="audio"` باشد وگرنه «فایل صوتی را آپلود کن». `refs` از `getlist("ref")`، فقط uuidهای موجود با `kind` در `image`/`logo`؛ `role` از `role-<uuid>` (پیش‌فرض `photo`)، `name` از `name-<uuid>`.
- خطا ← `panel/_new_form_error.html` با `HX-Retarget: #new-error` و `HX-Reswap: innerHTML` تا فرم حفظ شود. موفقیت ← `Run(workflow="slides", title=(topic یا نوع منبع یا «پروژه»)[:60], input, token_budget, skills)`، `runner.start`، پاسخ ۲۰۴ با `HX-Redirect` به `panel-run`. `HAS_SKILLS`/`skills=` فاز ۱۶ است؛ حذف بماند.

**آپلود:** `POST /panel/uploads/` (`file`) ← `store_upload` ← چیپ `_upload_chip.html`؛ خطا با `toast(..., "error")` و ۴۲۲ (htmx swap نمی‌کند). `GET /panel/uploads/<uuid>/` فقط staff، با `X-Content-Type-Options: nosniff` و CSP `default-src 'none'; style-src 'unsafe-inline'; sandbox` مثل `skill_file`.

## صفحه‌ی پروژه (`run_detail`)

**چیدمان:** هدر (عنوان/وضعیت/لغو/دانلود)، نوار تله‌متری، stepper؛ دو ستون: چپ ۷/۱۲ گالری یا کارت تایید، راست ۵/۱۲ چت Orchestrator (چسبیده)؛ پایین «جزئیات اجرا» در `<details>` (باز در حین اجرا). موبایل: زیر هم، چت بعد از گالری. تله‌متری: فراخوانی · توکن ورودی · توکن خروجی · کش‌شده (٪ ورودی) · هزینه‌ی تخمینی؛ `num mono`.

**مراحل:** هفت مرحله؛ `run_stage`: `done`←۶، `waiting_input`←۳، وگرنه `node` آخرین `node_end` (نزولی بر `id`) در `ACTIVE_AFTER`: `None→0`، `init→1`، `research`/`from_source→2`، `scenario→3`، `approval`/`prep_assets→4`، `image_finder`/`dispatch`/`build_slide→5`، `assemble→6` (تقریبی؛ `approve_skill` در نگاشت نیست).

**گالری** `GET /panel/runs/<id>/gallery/`: شبکه ۲–۴ ستونی به نسبت بوم؛ کارت = `renders/main/<scene>.png?v=<mtime>` + شناسه + عنوان (`run.output.scenario`، فالبک ۴۰ کاراکتر متن) + `chip` از `scene_state(ctx, sid)` با `Ctx(run.id, "panel", Workspace(root, SCOPES["orchestrator"]), {})` + هشدار در tooltip؛ کلیک ← lightbox `<dialog>`. پولینگ هر ۳ ثانیه (poller فاز ۴) وقتی وضعیت `queued`/`running`/`waiting_input` یا `run.busy`؛ صحنه‌ی بی‌رندر ← اسکلت «در صف».

**دانلود** `?scenes=s1,s2`: `renders/main/*.png` (با `scenes` فقط همان‌ها، خالی ← ۴۰۴)، zip با `ZIP_STORED` (PNG از قبل فشرده است) + `manifest.json`، نام `slides-<۸ کاراکتر uuid>.zip`؛ تطبیق فقط با `stem` موجود، پس مسیر دلخواه خوانده نمی‌شود.

## کارت تایید سناریو

`_events_ctx` با `interrupt_kind == "approve_scenario"` دیکشنری `scenario` را هم به قالب می‌دهد. کارت: بالا عنوان/زبان/بوم؛ قرارداد طراحی با پنج مربع رنگ + `input[type=color]` (`pal-bg`، `pal-fg`…)، فونت، یادداشت هنری و نمونه‌ی زنده؛ هر صحنه کارت با نقش، `title-<id>`، `text-<id>`، query تصویر و `del-<id>`؛ پایین `feedback`، «تایید و ادامه»/«رد و بازنویسی» و JSON کامل در `<details>` (فیلد `scenario`).

`scenario_from_form`: کپی عمیق (`json` round-trip)، حذف `del-<id>`، جایگزینی `title-`/`text-`، محدود کردن `asset_needs` به صحنه‌های باقی‌مانده، پالت فقط با `pal-<key>`.

`run_resume`: approve ← `{"approved": True}`؛ `scenario` خام اگر آمده پارس، وگرنه `scenario_from_form`؛ **قبل از ادامه** `ScenarioPackage.model_validate` و خطا ← ۴۰۹ + toast «سناریو نامعتبر است: …» (۲۰۰ کاراکتر)؛ سناریو فقط اگر `edited != original`. reject ← `{"approved": False, "feedback": …}` با فالبک «کوتاه‌تر و دقیق‌تر بازنویسی کن». `original` از `payload[0]["scenario"]` آخرین `interrupt`. ۴۰۹ با `HX-Reswap: none`.

## وظایف
1. مدل `Upload`، `uploads.py`، `register_upload`، migrate.
2. تغییرات گراف و پرامپت‌ها (بخش بالا).
3. `studio` (`/panel/`)، `run_new`، آپلود و سرو آپلود، چیپ.
4. بازنویسی `run_detail.html` و قالب‌های `_gallery`، `_approval`، `_stepper`، `_telemetry`.
5. `run_gallery`، `run_download`، `run_resume` جدید.
6. `runs.html`: فقط فهرست (بدون فرم جیسون)، با جست‌وجو و فیلتر وضعیت؛ ایجاد فقط از `/panel/`. گراف‌های `demo`, `transcript`, `image_finder` از UI حذف می‌شوند (مسیر API می‌ماند).
7. تست‌ها.

## تست‌ها

**`tests/test_studio.py`** (طرح؛ fixtureهای `c`، FakeLLM و `fake_renderer` مثل `test_e2e_slides.py`)

- `test_new_run_from_topic_builds_input_and_redirects` — `Run.input` با `canvas`/`topic` و `HX-Redirect` به اجرا.
- `test_audio_upload_then_run_uses_transcript_path` — آپلود ۲۰۰ با `name="upload"`؛ با `transcribe_audio` جعلی، `research` صدا نمی‌خورد و `brief` از ترنسکریپت می‌آید.
- `test_upload_rejects_fake_image_and_bad_extension` — ۴۲۲ + toast، بدون فایل روی دیسک.
- `test_user_logo_is_referenced_not_searched` — صحنه با `asset` کاربر هیچ `need`ی برای Finder ندارد.
- `test_unknown_asset_ids_from_the_model_are_dropped` — شناسه‌ی اختراعی از صحنه‌ها و `logo_asset_ids` حذف می‌شود.
- `test_reject_sends_feedback_to_scenario` — `feedback` در resume و پرامپت سناریو.
- `test_scenario_form_edit_is_merged_and_validated` — حذف صحنه/تغییر پالت merge؛ hex نامعتبر ← ۴۰۹ و توقف.
- `test_gallery_and_zip_download_only_contain_renders` — `?scenes=../../etc/passwd` فقط نام‌های موجود.
- `test_stage_mapping` — `run_stage` برای ترکیب وضعیت و آخرین نود.

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** از `/panel/` یک موضوع می‌دهی، تا تایید جلو می‌روی، سناریو را به‌صورت کارت می‌بینی، یک صحنه را حذف و یک رنگ را عوض می‌کنی و ادامه می‌دهی.
- [ ] **روی ماشین خودت:** رد با فیدبک «کوتاه‌تر» سناریوی تازه می‌سازد.
- [ ] **روی ماشین خودت:** یک mp3 کوتاه فارسی آپلود می‌کنی؛ بدون پژوهش وب سناریو ساخته می‌شود.
- [ ] **روی ماشین خودت:** یک لوگوی SVG آپلود می‌کنی و در اسلایدها کنار هم جای می‌گیرد.
- [ ] بعد از پایان، گالری، دانلود zip و چت کنار هم‌اند.

## دام‌ها
- `transcribe_audio` از `Path` مطلق می‌خواند؛ فقط در `init` ساخته شود و در `Run.input` ذخیره نشود (فقط `upload` id).
- ورودی `refs` در checkpoint می‌ماند. اگر `Upload` پاک شود، resume می‌شکند؛ `cleanup_uploads` فاز ۱۸ فقط آپلودهای بدون ارجاع را پاک می‌کند.
- `process_image` عکس را تا ۲۴۰۰px کوچک می‌کند، پس لوگوی PNG بزرگ‌تر کوچک می‌شود؛ SVG بدون افت می‌ماند.
- پاسخ‌های 4xx فقط با تنظیم فاز ۱۲ swap می‌شوند؛ توست خطا هر دو حالت را پوشش می‌دهد.
