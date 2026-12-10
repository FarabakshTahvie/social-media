# فاز ۴ — اجرای LangGraph، رویدادها و تایم‌لاین زنده

**هدف:** یک «اجرا» (Run) با گراف LangGraph شروع شود، در پس‌زمینه برود، هر قدمش در پنل زنده دیده شود (تماس مدل، کلید، توکن، ابزار، فایل)، و بتواند روی `interrupt()` بایستد تا شما تایید کنید.
**پیش‌نیاز:** فازهای ۱ تا ۳. مدل‌های `workflows` در این فاز migrate می‌شوند.

## طراحی
- `Run`: وضعیت `queued/running/waiting_input/done/failed/cancelled`، ورودی، خروجی، خطا، سقف توکن. `thread_id` گراف = `str(run.id)`.
- `RunEvent`: خط زمانی append-only؛ پنل با `id > آخرین` می‌خواند. انواع: `run`, `node_end`, `custom`, `llm`, `tool_call`, `tool_result`, `file`, `render`, `asset`, `page`, `interrupt`, `error`. رویداد `llm` با `llm_call_id` به ردیف `LLMCall` (توکن و کلید) وصل است.
- `FileRevision`: هر نوشتن/ویرایش فایل با diff و متن کامل (برای نمایش و بازگشت).
- `Asset`: تصاویر (فاز ۵).
- **اجرا در thread**: `runner.start()`؛ چون state در `PostgresSaver` است، بعد از ری‌استارت هم با همان `thread_id` ادامه‌پذیر است.
- **تایید انسانی**: نود `approval` با `interrupt(payload)` می‌ایستد؛ پنل فرم تایید/رد (و ویرایش JSON سناریو) نشان می‌دهد؛ `Command(resume=...)` ادامه می‌دهد.
- **polling خودجایگزین**: به‌جای SSE، یک `div#slot` با `hx-trigger="every 1s" hx-swap="outerHTML"` هر بار رویدادهای جدید + poller بعدی را می‌گیرد؛ وقتی اجرا تمام یا متوقف شد، poller دیگر برنمی‌گردد. همزمان وضعیت و کارت مصرف با `hx-swap-oob` تازه می‌شوند.
- **نرم‌افزار گراف‌ها** با `registry.register("slug")`؛ `demo` همه‌ی الگوها را تمرین می‌کند (interrupt، resume، `Send` fan-out، reducer، رویداد custom).

## وظایف
1. مدل‌های `apps/workflows/models.py` (در این فاز `Asset` هم هست) و migrate.
2. `events.py`، `registry.py`، گراف `demo`، `runner.py`.
3. `apps/panel/api_runs.py` (DRF + سرو فایل‌های اجرا با همان قوانین Workspace) و مسیرهای `runs/…`.
4. قالب‌های اجراها: فهرست + شروع، جزئیات، تکه‌ی رویدادها، رویداد تکی (کارت‌های مخصوص هر نوع).
5. تست‌ها.

## فایل‌های پیاده‌سازی
**`apps/workflows/models.py`** — شش مدل: `Run`، `RunEvent`، `FileRevision`، `Asset`، `RunMessage`، `Skill`/`SkillVersion`.
- `Run`: کلید UUID، `workflow` (۶۰ کاراکتر = slug)، `title`، `status` (پیش‌فرض `queued`)، `input`/`output` JSON، `error`، `token_budget` (خالی = بی‌نهایت)، `busy` (نوبت گفتگوی Orchestrator در جریان)، `created_at`، `finished_at`؛ ترتیب `-created_at`. پراپرتی `thread_id` فقط `str(self.id)` است — تنها منبع شناسه‌ی چک‌پوینت؛ عوض‌کردنش اجراهای قبلی را یتیم می‌کند.
- `RunEvent`: `run` (FK، `related_name="events"`)، `type` (۳۰ کاراکتر، **بدون** `choices` تا نوع جدید migration نخواهد)، `agent`، `node`، `payload` JSON، `llm_call_id` (عدد و نه FK — تا `apps.llm` وابستگی سخت نگیرد)، `created_at`؛ ترتیب `id` + ایندکس `("run", "id")` برای کوئری `id > after`.
- `FileRevision`: `path`، `agent`، `before_sha` (خالی برای فایل جدید)، `after_sha`، `content` (متن کامل **بعد** از تغییر؛ هم بازگشت هم diff)، `diff`.
- `Asset`: `asset_id` (`img_ab12cd34`)، `path` نسبت به ریشه‌ی workspace، `sha256`، `mime`، ابعاد، `size_bytes`، `source_url`، `page_url`، `query`، `caption`، `alt`، `meta` JSON (رنگ غالب، luminance…)، `found_by`؛ یکتایی `uniq_run_asset` روی `(run, asset_id)`. `brief()` فقط متن می‌دهد: `asset_id`، `path`، `width`، `height`، `aspect` (۳ رقم)، `caption`، `alt`، `page_url` و کلیدهای `meta` با `**`. بایت تصویر هرگز در state نمی‌رود.
- `RunMessage`: گفتگوی متن‌ی user/assistant درباره‌ی اجرای تمام‌شده؛ تصویر در آن زندگی نمی‌کند.
- `Skill` (slug یکتا، `name`، `description` = «کِی استفاده شود» که Orchestrator می‌خواند) و `SkillVersion` (`draft/approved/rejected`، `number`، `changelog`، `manifest`، `source_run`)؛ `Skill.current()` آخرین نسخه‌ی `approved` با بزرگ‌ترین `number`؛ یکتایی `uniq_skill_version` روی `(skill, number)`.

**`apps/workflows/events.py`** — `emit(run_id, type, *, agent="", node="", llm_call_id=None, **payload)` یک `RunEvent` می‌سازد و برمی‌گرداند؛ بقیه‌ی کلیدواژه‌ها مستقیم در `payload` می‌نشینند، پس فراخواننده JSON دستی نمی‌سازد.

**`apps/workflows/registry.py`** — نگاشت slug به تابعی که `checkpointer` می‌گیرد و گراف کامپایل‌شده می‌دهد. `WORKFLOWS: dict[str, Callable]` سراسری و دکوراتور `register(slug)`. `build(slug, checkpointer)` ماژول `apps.workflows.graphs` را **lazy** import می‌کند (همین import دکوراتورها را اجرا و گراف‌ها را ثبت می‌کند)؛ slug ناشناخته → `KeyError` با پیام `unknown workflow '<slug>'; known: [...]`.

**`apps/workflows/graphs/demo.py`** — گرافی که کل رانتایم را ورزش می‌دهد.
- `State` (`TypedDict(total=False)`): `topic`، `scenario`، `reports` با reducer `operator.add` (شاخه‌های موازی append می‌کنند)، `result`.
- `plan` با `get_stream_writer()` پیام `{"msg": "planning"}` می‌فرستد (در پنل رویداد `custom` می‌شود) و سناریوی `s1..s3` می‌سازد. `approval` با `interrupt({"kind": "approve_scenario", "scenario": ...})` می‌ایستد: تایید → `Command(goto="dispatch", update=...)`، رد → `Command(goto="plan")`.
- `dispatch` بدنه‌ی خالی دارد و فقط نقطه‌ی اتصال یال شرطی است؛ `fan_out` برای هر صحنه `Send("build_slide", {"scene": s})` می‌سازد؛ `build_slide` گزارش `{"file": "slides/<id>.html"}` را به `reports` می‌دهد و `assemble` فایل‌ها را مرتب در `result` می‌گذارد.
- یال‌ها: `START→plan→approval`، یال شرطی `dispatch/fan_out → build_slide`، سپس `build_slide→assemble→END`؛ کامپایل با `checkpointer`. `graphs/__init__.py` در این فاز فقط `demo` را import می‌کند.

**`apps/workflows/runner.py`** — اجرای گراف در thread پس‌زمینه؛ هر قدم یک `RunEvent`.
- `workspace_root(run_id)` = `MEDIA_ROOT/jobs/<run_id>`.
- `get_checkpointer()` یک نمونه‌ی مشترک per-process با `threading.Lock`: `memory` → `InMemorySaver`، وگرنه `PostgresSaver` روی `ConnectionPool` با `max_size=10`، `autocommit=True`، `prepare_threshold=0`، `row_factory=dict_row` و سپس `setup()` (idempotent). importهای postgres داخل همان شاخه‌اند تا تست حافظه‌ای به psycopg نیاز نداشته باشد.
- `_set()` عمداً با `filter(pk=...).update(...)` می‌نویسد نه `save()` — تا فیلدهای کهنه‌ی آبجکت حافظه روی ردیف بازنویسی نشوند.
- `execute(run_id, resume=None)`: گراف را با `registry.build` **بیرون** از `try` می‌سازد تا slug ناشناخته `KeyError` واقعی به لایه‌ی API بدهد نه اجرای `failed` خاموش. `cfg` شامل `configurable.thread_id` و `configurable.run_id`؛ وضعیت `running`؛ رویداد `run` با `resumed`. ورودی = `Command(resume=resume)` یا `run.input`.
- حلقه روی `graph.stream(..., stream_mode=["updates", "custom"])`: قبل از هر chunk وضعیت `cancelled` چک می‌شود (لغو cooperative)؛ chunk `custom` رویداد `custom` می‌شود (اگر dict نبود در `{"value": ...}`)؛ کلید `__interrupt__` رویداد `interrupt` با `[i.value ...]`، وضعیت `waiting_input` و بازگشت؛ بقیه رویداد `node_end` با `node` و `keys=sorted(...)`.
- پایان: `graph.get_state(cfg).values`، `result` در `output`، وضعیت `done` + `finished_at`، رویداد `run` با `status="done"`. استثنا: `failed` و `error` به شکل `"<Type>: <msg>"` **بریده تا ۲۰۰۰ کاراکتر** (هم فیلد هم رویداد `error`).
- `start()` thread دیمن `run-<id>`؛ `start_chat()` همان برای `orchestrator_chat.run_turn` با نام `chat-<id>` (import داخل تابع، برای پرهیز از حلقه).

**`apps/panel/api_runs.py`** — API اجراها و سرو فایل.
- `RunSerializer`: `id, workflow, title, status, input, output, error, token_budget, created_at, finished_at`؛ `status/output/error/created_at/finished_at` read-only تا کلاینت وضعیت را جعل نکند.
- `RunViewSet` روی `Run.objects.all()` با `http_method_names = ["get", "post", "head", "options"]` (بدون PUT/PATCH/DELETE)؛ `perform_create` بعد از `save()` بلافاصله `runner.start(run.id)` می‌زند.
- `events` (GET): `?after=<id>` (پیش‌فرض ۰)، حداکثر ۵۰۰ رویداد؛ `LLMCall`ها با `select_related("model", "key")` یک‌جا خوانده و زیر کلید `llm` می‌چسبند: `id, model, key, attempt, in, out, reasoning, cached, latency_ms, cost_usd` (float). پاسخ `{"status": ..., "events": [...]}` است تا پنل کوئری دوم نزند.
- `resume` (POST): وضعیت غیر از `waiting_input` → `409` با پیام `run is <status>, not waiting_input`؛ وگرنه `runner.start(..., resume=request.data.get("value", {}))`. `cancel` (POST): همه به‌جز `done`/`failed` → `cancelled` (idempotent).
- `files` (GET): برای هر مسیر فقط آخرین `FileRevision` + تعداد `revisions`، `agent`، `content`. `assets` (GET): `brief()` + `url` به شکل `/panel/media/<run_id>/<path>`.
- ویوی `media(request, run_id, path)`: `Workspace(workspace_root(run_id), SCOPES["orchestrator"])` و `ws.resolve(path)`؛ هر `WorkspaceError` یا نبودِ فایل → `404`؛ وگرنه `FileResponse` با `mimetypes.guess_type` (پیش‌فرض `application/octet-stream`). قوانین مسیر **همان** قوانین Workspace ایجنت است، پس پنل هم بیرون از workspace اجرا نمی‌خواند.

### قالب‌ها
**`runs.html`** — فرم «اجرای جدید» (`hx-post` به `panel-run-create`، هدف `#run-msg`) با `select` workflow، `title`، `token_budget` (`type=number`) و `textarea` برای `input` با پیش‌فرض `{"topic": "نمونه"}`؛ جدول اجراها با عنوان (لینک؛ در نبود عنوان `pk` تا ۴۰ کاراکتر)، `workflow`، وضعیت (badge) و زمان `m/d H:i`.

**`run_detail.html`** — سرصفحه با `#run-status` و دکمه‌ی «لغو» (`hx-confirm`، `hx-swap="none"`)، کارت `#run-usage` (تعداد تماس، توکن ورودی/خروجی، reasoning و cached، هزینه با ۴ رقم اعشار)، هشدار خطا اگر `run.error` پر است، و `#timeline` با یک `div#slot` (`hx-get="...events?after=0"`، `hx-trigger="load"`). کارت گفتگو با Orchestrator: `hx-post` به `panel-run-chat`، هدف `#chat-slot`، پاک‌کردن `textarea` بعد از موفقیت؛ بدون `can_chat` پیام «گفتگو بعد از پایان موفق ساخت فعال می‌شود».

**`_events.html`** — تکه‌ی هر poll: رویدادها، سپس badge وضعیت و کارت آمار با `hx-swap-oob="true"` (تازه‌سازی بیرون از `#slot`). اگر `polling`: `div#slot` تازه با `hx-trigger="every 1s"` و `?after={{ after }}`. اگر `interrupt`: کارت زرد تایید با تصاویر (اگر بود)، JSON سناریو در `pre`، `input hidden` با `after`، و فقط برای `kind == "approve_scenario"` یک `textarea` برای سناریوی ویرایش‌شده (خالی = همان بالا)؛ دو دکمه `name="decision"` با `approve`/`reject` به `panel-run-resume`. وگرنه `div#slot` خالی و تایم‌لاین می‌ایستد.

**`_event.html`** — یک رویداد → یک کارت (`{% load panel_extras %}` برای فیلتر `pretty`).
- `llm`: badge ایجنت، مدل، برچسب کلید، attempt، effort، in/out/reasoning/cached، latency، دکمه‌ی «جزئیات» به `panel-call`؛ متن پاسخ در `div[data-md]`. `tool_call`/`tool_result`: `details/collapse` با JSON آرگومان یا متن نتیجه؛ نتیجه‌ی ناموفق `border-error` و ✗.
- `file`: مسیر، `kind`، بایت، diff. `render`: تصویر از `/panel/media/<run>/<path>` + `issues`. `asset`: تصویر کوچک، `asset_id`، ابعاد، luminance، رنگ غالب، caption، لینک `page_url`، برچسب «انتخاب‌شده» اگر `chosen`. `find`: `key`، `status`، «vision ✓»، کوئری‌ها، `candidates → downloaded → asset_id`، `reason`، `problems`.
- `error`/`interrupt` هشدار ساده؛ هر نوع ناشناخته یک خط `• type node status msg` — نوع جدید بدون تغییر قالب هم دیده می‌شود.

### تست
**`tests/test_runner.py`** — همه `pytest.mark.django_db`. fixture خودکار `memory_checkpointer`: `LANGGRAPH_CHECKPOINTER="memory"`، `MEDIA_ROOT` روی `tmp_path`، `runner._checkpointer = None`، و `runner.start` جایگزین با `runner.execute` تا اجرا inline و تست قطعی باشد.

| تست | چه چیزی را اثبات می‌کند |
| --- | --- |
| `test_pause_resume_finish` | `demo` روی `waiting_input` می‌ایستد، `interrupt` و `custom` در رویدادها هست، و `resume={"approved": True}` اجرا را `done` می‌کند با `output == {"slides": ["slides/s1.html", "slides/s2.html", "slides/s3.html"]}`. |
| `test_unknown_workflow_fails_cleanly` | `workflow="nope"` یک `KeyError` می‌دهد (چون `build` بیرون از `try` است) نه اجرای `failed` خاموش. |
| `test_runs_api_flow` | `POST /panel/api/runs/` با کاربر staff → `201`؛ `events/` وضعیت `waiting_input`؛ `resume/` با `{"approved": True}` → `200`؛ `events/?after=<last>` وضعیت `done` و همه‌ی `id`ها بزرگ‌تر از `last`؛ resume دوم `409`؛ `GET /panel/media/<id>/../../etc/passwd` → `404`. |

## معیار پذیرش
- [ ] `test_runner.py` و تست `runs` در `test_panel_htmx.py` سبز.
- [ ] اجرای `demo` از پنل: تایم‌لاین زنده پر می‌شود، روی تایید می‌ایستد، با «تایید» تمام می‌شود، و poller بعد از پایان قطع می‌شود.
- [ ] **روی ماشین خودت (Postgres):** وسط اجرا سرور را بکش و دوباره بالا بیاور؛ run در `waiting_input` با `resume` ادامه پیدا کند (چک‌پوینت‌ها واقعاً در Postgres‌اند).
- [ ] `GET /panel/media/<run>/../../etc/passwd` برابر 404 است.

## دام‌ها
- `PostgresSaver` فقط با کانکشن `autocommit=True` و `row_factory=dict_row` درست `setup()` می‌شود (در `runner.get_checkpointer` رعایت شده).
- گره‌های موازی (`Send`) در threadهای جدا اجرا می‌شوند؛ هر گره باید `close_old_connections()` بزند وگرنه کانکشن Postgres نشت می‌کند (دکوراتور `node` در فاز ۷). تست‌های موازی باید `django_db(transaction=True)` باشند. روی SQLite، نوشتن هم‌زمان threadها با cache مشترک در حافظه «table is locked» می‌دهد (تست‌ها ناپایدار می‌شوند)؛ تنظیمات فاز ۰ برای SQLite فایل + WAL + busy-timeout می‌گذارد. روی Postgres این مشکل نیست.
- `interrupt()` گره را از اول اجرا می‌کند؛ پس قبل از `interrupt` هیچ کار پرهزینه یا غیرتکراری نکن.
