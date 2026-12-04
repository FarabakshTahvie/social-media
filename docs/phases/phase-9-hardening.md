# فاز ۹ — QA و سخت‌سازی

**هدف:** اجراها قابل‌کنترل (بودجه، لغو)، قابل‌پاکسازی و قابل‌اتکا باشند؛ هیچ کلیدی نشت نکند؛ و یک مسیر QA بصری به گراف اضافه شود.
**پیش‌نیاز:** فاز ۸.

## وظایف
### ۹.۱ سقف توکن هر اجرا (پیاده‌شده و تست‌شده)
`Run.token_budget` را از پنل می‌گذاری. `generate()` **قبل از هر تماس** مجموع توکن ورودی+خروجی+reasoning همان Run را می‌سنجد و `BudgetExceeded` می‌دهد. این خطا عمداً `LLMError` نیست تا هیچ fallbackی آن را مخفی نکند؛ runner آن را به‌صورت اجرای `failed` با پیام «token budget exhausted: X of Y» ثبت می‌کند. (چون بودجه قبل از تماس چک می‌شود، آخرین تماس ممکن است کمی از سقف بگذرد.)

### ۹.۲ لغو اجرا
runner بین chunkها وضعیت `cancelled` را چک می‌کند و می‌ایستد (لغو cooperative است؛ تماس مدلِ در حال انجام تمام می‌شود). دکمه‌ی «لغو» در صفحه‌ی اجرا هست.

### ۹.۳ پاکسازی فایل‌ها (پیاده‌شده و تست‌شده)
`uv run python manage.py cleanup_runs --days 30 [--dry-run]` فقط پوشه‌ی workspace اجراهای تمام‌شده‌ی قدیمی را پاک می‌کند؛ ردیف‌های Run و رویدادها می‌مانند.

### ۹.۴ ممیزی نشت کلید
تست `test_secret_never_lands_in_logs` ثابت می‌کند متن کلید در `LLMCall` و `RunEvent` نیست. هر قابلیت جدیدی که چیزی ذخیره می‌کند باید همین ممیزی را داشته باشد. قاعده‌ی دستی: پیام خطای SDKها را قبل از ذخیره بریده و بازبینی کن؛ بعضی SDKها URL یا header را در پیام می‌آورند.

### ۹.۵ QA بصری (اختیاری، پیشنهادی)
بعد از `assemble`، نود `qa`:
1. `contact_sheet('main')` را بساز؛
2. با پروفایل `vision` (یا `orchestrator` اگر vision دارد) بپرس: «کدام اسلایدها مشکل خوانایی/هم‌پوشانی/ناهماهنگی دارند؟ JSON `{"redo": ["s2"], "why": {...}}`»؛
3. فقط برای آن صحنه‌ها دوباره `Send('build_slide', …)` بزن؛ حداکثر ۱ دور.
تصویر sheet فقط برای همان یک تماس vision به مدل می‌رود و در state فقط فهرست `redo` می‌ماند.

### ۹.۶ پایش
- صفحه‌ی «مصرف» را روزانه ببین؛ کلیدهایی که زیاد `cooldown/disabled` می‌شوند یا مدل‌هایی که زیاد `fail` دارند را در پروفایل پایین بیاور.
- برای هر ورک‌فلو، میانگین توکن/اجرا و نرخ `failed` را در `Run` + `LLMCall` بشمار.

### ۹.۷ پشتیبان
`pg_dump` دوره‌ای + نسخه‌ی امن `FIELD_ENCRYPTION_KEY`. بدون کلید، کلیدهای API ذخیره‌شده خوانا نیستند.

## کد مرجع
**`apps/llm/router.py`** (بخشی از فایل)

```python
def enforce_budget(run_id) -> None:
    """Stop BEFORE a call when the run already spent its token budget (input+output+reasoning)."""
    from apps.workflows.models import Run  # lazy: llm must not hard-depend on workflows

    budget = Run.objects.filter(pk=run_id).values_list("token_budget", flat=True).first()
    if not budget:
        return
    used = (
        LLMCall.objects.filter(run_id=run_id).aggregate(
            t=Sum("input_tokens") + Sum("output_tokens") + Sum("reasoning_tokens")
        )["t"]
        or 0
    )
    if used >= budget:
        raise BudgetExceeded(f"token budget exhausted: {used} of {budget}")
```

**`apps/workflows/management/commands/cleanup_runs.py`**

```python
import shutil
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.workflows.models import Run
from apps.workflows.runner import workspace_root


class Command(BaseCommand):
    help = "Delete workspace files (not DB rows) of finished runs older than N days."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, days, dry_run, **opts):
        cutoff = timezone.now() - timedelta(days=days)
        runs = Run.objects.filter(created_at__lt=cutoff, status__in=["done", "failed", "cancelled"])
        freed = 0
        for run in runs:
            root = workspace_root(run.id)
            if not root.exists():
                continue
            freed += sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
            self.stdout.write(f"{'would delete' if dry_run else 'deleting'} {root}")
            if not dry_run:
                shutil.rmtree(root)
        self.stdout.write(
            self.style.SUCCESS(
                f"{freed / 1_048_576:.1f} MB {'reclaimable' if dry_run else 'freed'}"
            )
        )
```

### تست‌ها
**`tests/test_hardening.py`**

```python
import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.llm import router
from apps.llm.errors import BudgetExceeded
from apps.llm.models import ApiKey, LLMCall, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows import runner
from apps.workflows.models import Run, RunEvent

pytestmark = pytest.mark.django_db


class Fake:
    def chat(self, **kw):
        return ChatResult(text="ok", usage=Usage(input_tokens=60, output_tokens=40))


@pytest.fixture
def setup(monkeypatch):
    call_command("seed_models")
    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"), label="g1", secret="AIzaTOPSECRET0001"
    )


def test_token_budget_stops_the_run_before_the_next_call(setup):
    run = Run.objects.create(workflow="t", token_budget=150)
    msgs = [{"role": "user", "content": "hi"}]
    router.generate("chat", msgs, run_id=run.id)  # 100 used
    router.generate("chat", msgs, run_id=run.id)  # 200 used (the budget is checked before a call)
    with pytest.raises(BudgetExceeded, match="200 of 150"):
        router.generate("chat", msgs, run_id=run.id)
    assert LLMCall.objects.count() == 2  # the third call never reached the provider


def test_no_budget_means_unlimited(setup):
    run = Run.objects.create(workflow="t")
    for _ in range(3):
        router.generate("chat", [{"role": "user", "content": "hi"}], run_id=run.id)


def test_secret_never_lands_in_logs(setup):
    router.generate("chat", [{"role": "user", "content": "hi"}], agent="x")
    blob = json.dumps(list(LLMCall.objects.values()), default=str)
    blob += json.dumps(list(RunEvent.objects.values()), default=str)
    assert "TOPSECRET" not in blob


def test_cleanup_deletes_only_old_finished_workspaces(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    old = Run.objects.create(workflow="t", status="done")
    new = Run.objects.create(workflow="t", status="done")
    live = Run.objects.create(workflow="t", status="running")
    Run.objects.filter(pk__in=[old.pk, live.pk]).update(
        created_at=timezone.now() - timedelta(days=40)
    )
    for r in (old, new, live):
        (runner.workspace_root(r.id) / "assets").mkdir(parents=True)
        (runner.workspace_root(r.id) / "assets" / "a.jpg").write_bytes(b"x" * 10)
    call_command("cleanup_runs", "--days", "30", "--dry-run")
    assert runner.workspace_root(old.id).exists()
    call_command("cleanup_runs", "--days", "30")
    assert not runner.workspace_root(old.id).exists()
    assert runner.workspace_root(new.id).exists() and runner.workspace_root(live.id).exists()
    assert Run.objects.count() == 3  # rows (and their events) are kept
```

## معیار پذیرش
- [ ] `test_hardening.py` و کل مجموعه‌ی تست سبز روی Postgres.
- [ ] **روی ماشین خودت:** یک اجرای کامل با سقف توکن کوچک، وسط کار با پیام مشخص `failed` شود؛ سپس با سقف مناسب کامل شود.
- [ ] `cleanup_runs --dry-run` فقط فایل‌های اجراهای قدیمیِ تمام‌شده را فهرست کند.
- [ ] بازبینی دستی: `grep -ri "AIza\|sk-" media/ ` و دامپ دیتابیس هیچ کلید خامی ندارند.

## چک‌لیست نهایی پروژه
- [ ] هیچ تماس مستقیم به SDK مدل‌ها خارج از آداپترها و `keytest`.
- [ ] هیچ `|safe` روی داده‌ی مدل در قالب‌ها.
- [ ] همه‌ی CDNها pin‌شده و بدون `@latest`.
- [ ] `make lint && make test && manage.py doctor` سبز.
