# فاز ۱۸ — بازیابی اجرا، پاک‌سازی، e2e و به‌روزرسانی اسناد

**هدف:** فازهای ۱۲ تا ۱۷ را قفل کن: اجرای قطع‌شده بعد از ری‌استارت قابل‌ادامه باشد، چت برای همیشه «مشغول» نماند، آپلودهای بی‌صاحب پاک شوند، یک e2e کل مسیر جدید را بسنجد، و اسناد و قوانین `CLAUDE.md` با واقعیت یکی شوند.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۷.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- اجراها در thread داخل پروسه‌ی سرور می‌روند. `make run` با `--reload` است؛ با هر ذخیره‌ی فایل thread می‌میرد و `Run.status` برای همیشه `running` می‌ماند. چک‌پوینت Postgres هست ولی هیچ راهی برای ادامه از آن نیست.
- `Run.busy` هم همین‌طور: اگر thread چت وسط کار بمیرد، `busy=True` می‌ماند و `run_chat` برای همیشه 409 می‌دهد و poller صفحه تا ابد می‌چرخد.
- آپلودها هیچ‌وقت پاک نمی‌شوند (`cleanup_runs` فقط workspace اجراها را پاک می‌کند).
- `doctor` از Chromium و آماده‌بودن کلیدها خبر نمی‌دهد.

## ۱. thread و بازیابی در `runner.py`

```python
_threads: dict[str, threading.Thread] = {}
_chat_threads: dict[str, threading.Thread] = {}


def alive(run_id) -> bool:
    t = _threads.get(str(run_id))
    return bool(t and t.is_alive())


def chat_alive(run_id) -> bool:
    t = _chat_threads.get(str(run_id))
    return bool(t and t.is_alive())


def is_orphan(run) -> bool:
    """در دیتابیس «در حال اجرا» است ولی هیچ thread زنده‌ای در این پروسه ندارد (مثلاً بعد از ری‌استارت)."""
    return run.status in (Run.Status.RUNNING, Run.Status.QUEUED) and not alive(run.id)


def heal_busy(run) -> bool:
    """اگر thread چت مرده، busy را پاک کن. True یعنی چیزی اصلاح شد."""
    if run.busy and not chat_alive(run.id):
        Run.objects.filter(pk=run.pk).update(busy=False)
        run.busy = False
        return True
    return False


def execute(run_id, resume=None, *, continue_: bool = False) -> None:
    run = Run.objects.get(pk=run_id)
    graph = registry.build(run.workflow, get_checkpointer())
    cfg = {"configurable": {"thread_id": run.thread_id, "run_id": str(run.id)}}
    if continue_ and not graph.get_state(cfg).next:
        _set(run, Run.Status.FAILED, error="چک‌پوینتی برای ادامه نیست (با حافظه‌ی موقت شروع شده یا پاک شده)",
             finished_at=timezone.now())
        emit(run.id, "error", error="no checkpoint to continue from")
        return
    _set(run, Run.Status.RUNNING)
    emit(run.id, "run", status="running", resumed=resume is not None, continued=continue_)
    try:
        inp = None if continue_ else (Command(resume=resume) if resume is not None else run.input)
        for mode, chunk in graph.stream(inp, cfg, stream_mode=["updates", "custom"]):
            ...  # بدنه‌ی قبلی بدون تغییر


def _wrap(fn, registry: dict, key: str, *a, **kw):
    try:
        fn(*a, **kw)
    finally:
        registry.pop(key, None)


def start(run_id, resume=None, continue_: bool = False) -> threading.Thread:
    t = threading.Thread(target=_wrap, args=(execute, _threads, str(run_id), run_id, resume),
                         kwargs={"continue_": continue_}, daemon=True, name=f"run-{run_id}")
    _threads[str(run_id)] = t
    t.start()
    return t


def start_chat(run_id, text: str, user_message_id=None) -> threading.Thread:
    from apps.workflows import orchestrator_chat

    t = threading.Thread(target=_wrap, args=(orchestrator_chat.run_turn, _chat_threads, str(run_id), run_id, text),
                         kwargs={"user_message_id": user_message_id}, daemon=True, name=f"chat-{run_id}")
    _chat_threads[str(run_id)] = t
    t.start()
    return t
```
در `execute` رویداد `cancelled` مثل قبل `return` می‌کند. نتیجه‌ی `is_orphan` فقط برای **همین پروسه** معتبر است (ابزار تک‌پروسه‌ای)؛ با چند worker نادرست می‌شود.

**نمایش‌ها:**
- `run_detail`، `_events_ctx` و `run_chat_poll`: در ابتدا `runner.heal_busy(run)`.
- `run_chat`: بعد از `heal_busy`، فقط اگر هنوز `busy` است 409.
- `_events_ctx`: `orphan = runner.is_orphan(run)`؛ اگر `orphan` است `polling=False` (poller متوقف می‌شود، نه چرخش بی‌پایان).
- صفحه‌ی پروژه: اگر `orphan`، یک بنر بالای صفحه: «اجرا با ری‌استارت سرور قطع شد» با دو دکمه: «ادامه از آخرین مرحله» (`POST /panel/runs/<id>/continue/` ← `runner.start(run.id, continue_=True)`) و «پایان با خطا» (وضعیت `failed` با پیام).
- فهرست پروژه‌ها: `chip` «قطع شد» برای orphan (`status_fa` از قبل «interrupted» را دارد؛ فقط نمایش است، در DB تغییر نمی‌کند).

**`Makefile`**

```makefile
run-stable: ; uv run uvicorn config.asgi:application --port 8000   # بدون --reload: برای اجرای طولانی
```
و در `CLAUDE.md`: «برای اجرای واقعی `make run-stable`؛ `make run` با reload thread اجراها را می‌کُشد.»

## ۲. پاک‌سازی آپلودها

**`apps/workflows/management/commands/cleanup_uploads.py`**

```python
import json
import re
from datetime import timedelta

from django.core.management import BaseCommand
from django.utils import timezone

from apps.panel.models import ChatMessage
from apps.workflows.models import Run, RunMessage, Upload

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Command(BaseCommand):
    help = "Delete uploads older than N days that no run, message or skill request references."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=14)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, days, dry_run, **opts):
        used: set[str] = set()
        for r in Run.objects.values_list("input", flat=True):
            used |= set(UUID.findall(json.dumps(r)))
        for a in RunMessage.objects.values_list("attachments", flat=True):
            used |= set(map(str, a or []))
        for a in ChatMessage.objects.values_list("attachments", flat=True):
            used |= set(map(str, a or []))
        cutoff = timezone.now() - timedelta(days=days)
        freed = 0
        for u in Upload.objects.filter(created_at__lt=cutoff):
            if str(u.pk) in used:
                continue
            freed += u.size_bytes
            self.stdout.write(f"{'would delete' if dry_run else 'deleting'} {u.path}")
            if not dry_run:
                u.abspath().unlink(missing_ok=True)
                u.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"{freed / 1_048_576:.1f} MB {'reclaimable' if dry_run else 'freed'}"
            )
        )
```
اجراهایی که `cleanup_runs` workspaceشان را پاک کرده هنوز `Run.input` دارند؛ آپلودشان نگه داشته می‌شود تا ادامه‌ی احتمالی از چک‌پوینت نشکند. اگر می‌خواهی آن‌ها هم پاک شوند، `--include-finished` اضافه کن.

## ۳. `doctor`

در `core/management/commands/doctor.py` بعد از چک‌های فعلی (import لایه‌ای داخل `handle` تا `core` به `panel` وابسته نشود):

```python
from apps.panel.setup import setup_status

for c in setup_status():
    ok = c.ok
    label = f"setup: {c.label}"
    if ok:
        self.stdout.write(self.style.SUCCESS(f"OK    {label}"))
    elif c.blocks_run:
        self.stdout.write(self.style.ERROR(f"FAIL  {label} — {c.hint}"))
        results.append(False)
    else:
        self.stdout.write(self.style.WARNING(f"WARN  {label} — {c.hint}"))
```
اگر دیتابیس هنوز migrate نشده یا خالی است، `setup_status` اول «seed» را می‌گوید؛ این برای `doctor` روی پروژه‌ی تازه عمداً FAIL است.

## ۴. تست‌ها

**`tests/test_recovery.py`**

```python
def test_orphan_is_detected_and_polling_stops(c): ...  # Run(status=running) بدون thread
def test_continue_resumes_from_checkpoint_and_finishes(c, postgres_or_sqlite_saver): ...
def test_continue_without_checkpoint_fails_cleanly(c): ...
def test_stuck_busy_is_healed_and_chat_works_again(c): ...  # busy=True بدون thread
def test_live_chat_thread_still_returns_409(c, monkeypatch): ...  # chat_alive=True
def test_cleanup_uploads_keeps_referenced_and_recent_files(settings, tmp_path): ...
def test_doctor_reports_setup_checks(capsys): ...
```
برای `continue` با `InMemorySaver` یک گراف دو مرحله‌ای کوچک بساز، مرحله‌ی دوم را اول با استثنا بشکن، بعد درست کن و `continue_=True` بزن.

**`tests/test_e2e_studio.py`** (یک مسیر کامل؛ با ابزارهای `test_e2e_slides.py`)

```python
def test_text_source_with_logo_and_playbook_skill_end_to_end(c, fake_llm, fake_renderer, tmp_media):
    # ۱) آپلود لوگوی SVG و یک playbook zip (ingest + approve + اتصال به scenario با delivery=inline)
    # ۲) POST /panel/new/ با mode=text، ref=<logo>، skill=<slug>
    # ۳) تا interrupt: سیستم‌پرامپت سناریو متن اسکیل را دارد؛ «research» هرگز صدا نخورده؛ USER ASSETS شامل لوگو
    # ۴) تایید با ویرایش فرم (حذف یک صحنه، تغییر پالت) → اجرا done؛ گالری و zip فقط PNGهای main
    # ۵) در HTML اسلایدها src لوگو از assets/ است و lint پاک
    # ۶) چت پروژه: پیوست عکس → Asset(found_by="user")، history فقط متن، مودال کش بعد از قدیمی‌کردن آخرین LLMCall
    # ۷) کلید «secret» در هیچ LLMCall.request/response، RunEvent، ChatMessage و پاسخ HTTP نیست
```

## ۵. چک‌لیست QA رابط (دستی)

- [ ] هر دکمه‌ی فقط‌آیکونی `aria-label` دارد؛ فوکوس صفحه‌کلید دیده می‌شود (حلقه‌ی accent)؛ `Esc` مودال و lightbox را می‌بندد.
- [ ] Enter ارسال و Shift+Enter خط تازه در همه‌ی جعبه‌های چت.
- [ ] عرض ۳۶۰px: سایدبار drawer، جدول‌ها اسکرول افقی داخل کارت، هیچ متنی زیر ۱۱px.
- [ ] RTL: عددها `num` و LTR، کد LTR، پیکان «ادامه» رو به چپ، سایدبار راست.
- [ ] `prefers-reduced-motion`: تپش وضعیت خاموش است.
- [ ] تم روشن و تیره: کنتراست متن دوم و سوم، حباب چت، کد highlight‌شده، toast.
- [ ] هیچ ایموجی در UI (تست guard فاز ۱۳ سبز).
- [ ] صفحه‌ی هر پروژه‌ی `waiting_input` فقط کارت تایید را نشان می‌دهد و poller متوقف است.

## ۶. به‌روزرسانی اسناد

### `docs/README.md`
ردیف‌های جدول فازها:

| فاز | عنوان | خروجی اصلی | سند |
| --- | --- | --- | --- |
| ۱۲ | رفع باگ‌های فوری | Gemini، httpx2، رنگ متن، لینک، 409، scrub، کلید چسبنده در DB | [phase-12](phases/phase-12-hotfixes.md) |
| ۱۳ | سیستم طراحی و پوسته | تم روشن/تیره، Lucide، سایدبار، toast | [phase-13](phases/phase-13-design-system.md) |
| ۱۴ | استودیو و صفحه‌ی پروژه | شروع روشن، آپلود صوت/عکس، گالری، دانلود، تایید ساختاریافته | [phase-14](phases/phase-14-studio-project.md) |
| ۱۵ | آزمایشگاه مدل‌ها | تاریخچه، پیوست، هشدار انقضای کش | [phase-15](phases/phase-15-lab-chat.md) |
| ۱۶ | اسکیل‌های دستی | آپلود `SKILL.md`، اتصال به هر ایجنت، snapshot | [phase-16](phases/phase-16-skills-agents.md) |
| ۱۷ | کلیدها، مدل‌ها و مصرف | چک‌لیست راه‌اندازی، تست کلید سرویس‌ها | [phase-17](phases/phase-17-settings-onboarding.md) |
| ۱۸ | بازیابی و اسناد | ادامه از چک‌پوینت، پاک‌سازی، e2e | [phase-18](phases/phase-18-hardening-docs.md) |

بخش «تصمیم‌های گرفته‌شده» اضافه شود: *«گفتگوی آزمایشگاه و پروژه، تاریخچه‌ی append-only دارند و هنگام ادامه‌ی گفتگوی قدیمی مودال هشدار هزینه می‌آید. اسکیل راهنما (`playbook`) جدا از قالب است، به هر ایجنت جداگانه وصل می‌شود و در لحظه‌ی ساخت اجرا snapshot می‌شود. آپلود کاربر فقط از `store_upload` وارد می‌شود.»*

### `STATUS.md`
در جدول فازها هفت ردیف تازه با وضعیت ☐ اضافه کن؛ **«سشن بعدی از اینجا شروع کند»** را عوض کن: «فازهای ۰ تا ۱۱ تمام‌اند. فاز ۱۲ را شروع کن و به ترتیب پیش برو؛ بعد از فاز ۱۲ باید تست رگرسیون Gemini قرمز-سپس-سبز شده باشد.» موارد «روی ماشین خودت» هر فاز را به فهرست باز اضافه کن.

### `CLAUDE.md`
در «ساختار»: `apps/panel/` شامل مدل‌های گفتگو، `static/panel/` و `setup.py`؛ `apps/workflows/` شامل `uploads.py` و `skill_runtime.py`. در «قوانین سخت»:

16. **اسکیل راهنما** فقط با ابزارهای `skill_*` خوانده می‌شود: فقط‌خواندنی، فقط از snapshot همان `Run.skills` و همان ایجنت؛ هیچ فایلی از `scripts/` اجرا یا خوانده نمی‌شود.
17. **آپلود کاربر** فقط از `store_upload` وارد می‌شود (اعتبارسنجی و بازکدگذاری). بایت آپلود در state گراف، `RunEvent`، `RunMessage` و تاریخچه نمی‌ماند؛ فقط `upload_id` و `asset_id`.
18. **UI:** بدون ایموجی؛ آیکون فقط با `{% icon %}`؛ رنگ فقط از توکن‌های `panel.css`؛ هر CDN pin‌شده. تست guard فاز ۱۳ سبز بماند.
19. **هر پیام خطایی** که ذخیره یا نمایش داده می‌شود از `scrub` می‌گذرد.
20. **ادامه‌ی گفتگوی قدیمی** (آخرین تماس موفق قدیمی‌تر از `Provider.cache_ttl_seconds` و حجم ≥ `CACHE_WARN_MIN_TOKENS`) فقط با تایید کاربر در مودال؛ تاریخچه‌ی گفتگو append-only است و وسطش چیزی عوض نمی‌شود.

در «دام‌های شناخته‌شده»: *`make run` با reload thread اجراها را می‌کُشد؛ برای اجرای واقعی `make run-stable`. `ستون LLMCall.run_id` برای شناسه‌ی گفتگوی آزمایشگاه هم به کار می‌رود. `cache_ttl_seconds` عدد تقریبی است؛ با `cached_tokens` واقعی تنظیمش کن. مقدار `lucide` و متغیرهای daisyUI را بعد از هر ارتقا در مرورگر وارسی کن.*

### `docs/architecture-agents.md`
سه بخش تازه (خلاصه‌ی دو سه خطی هر کدام، با ارجاع به فاز):
- **§۱۱ ورودی کاربر:** `Upload` ← `register_upload` ← `Asset(found_by="user")`؛ ورودی `source` و مسیر `from_source`؛ `user_assets` به سناریو.
- **§۱۲ اسکیل راهنما:** `Skill.kind`، `SkillBinding`، `Run.skills`، `skill_runtime.for_run` و ابزارهای `skill_*`؛ دو حالت تحویل (`index` و `inline`) و دلیل (نقش‌های بدون ابزار).
- **§۱۳ گفتگوی آزمایشگاه و کش:** `ChatThread` با `run_id=thread.id` برای کلید چسبنده؛ تاریخچه‌ی append-only؛ منطق `cache_state` و مودال.

## ترتیب اجرا برای Claude Code

۱) فاز ۱۲ و commit `phase-12: hotfixes` (با تست رگرسیون قرمز-سپس-سبز). ۲) فاز ۱۳. ۳) فاز ۱۴ (مدل `Upload` و migration). ۴) فاز ۱۵ (دو migration: `llm` و `panel`). ۵) فاز ۱۶ (migration `workflows`، `uv add pyyaml`). ۶) فاز ۱۷. ۷) فاز ۱۸. بعد از هر فاز `make lint && make test && uv run python manage.py doctor` و به‌روزرسانی `STATUS.md`. جایی که سند «روی ماشین خودت» دارد، منتظر تایید من بمان؛ حدس نزن.

## معیار پذیرش
- [ ] `test_recovery.py` و `test_e2e_studio.py` و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** وسط یک اجرا سرور را بکش و بالا بیاور؛ بنر می‌آید و «ادامه از آخرین مرحله» اجرا را کامل می‌کند.
- [ ] **روی ماشین خودت:** چت پروژه را وسط جواب‌دادن قطع کن؛ بعد از ری‌استارت دوباره می‌شود پیام داد.
- [ ] `cleanup_uploads --dry-run` فقط آپلودهای بی‌ارجاع و قدیمی را فهرست می‌کند.
- [ ] `doctor` روی پروژه‌ی تازه می‌گوید چه چیزی کم است.
- [ ] `README.md`، `STATUS.md`، `CLAUDE.md` و `architecture-agents.md` با واقعیت یکی‌اند.

## دام‌ها
- `graph.stream(None, cfg)` فقط از **آخرین چک‌پوینت ذخیره‌شده** ادامه می‌دهد؛ کاری که وسط یک نود (مثلاً وسط تماس مدل) قطع شده از ابتدای همان نود تکرار می‌شود، پس هزینه‌ی آن نود دوباره حساب می‌شود.
- با `LANGGRAPH_CHECKPOINTER=memory` ادامه ممکن نیست؛ پیام روشن همین است.
- `_threads` فقط در حافظه است؛ اگر روزی با چند worker اجرا کردی، `is_orphan` را باید از ستون قفل/heartbeat در DB بخوانی.
