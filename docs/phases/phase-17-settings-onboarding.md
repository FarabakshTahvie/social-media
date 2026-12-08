# فاز ۱۷ — کلیدها، مدل‌ها، مصرف و چک‌لیست راه‌اندازی

**هدف:** صفحه‌های تنظیمات از «جدول و فرم خام» به صفحه‌هایی تبدیل شوند که می‌گویند چه چیزی کم است و چه کاری بکنی؛ و صفحه‌ی اصلی بداند آماده‌ی ساخت اسلاید هست یا نه.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۴ (فاز ۱۶ برای ستون «اسکیل» در مصرف اختیاری است).
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- کاربر نمی‌داند «آماده‌ام یا نه»: اگر `seed_models` نخورده، کلید Tavily یا Firecrawl نیست، یا Chromium نصب نیست، ساخت اسلاید وسط راه و با خطایی در تایم‌لاین می‌شکند.
- صفحه‌ی `/panel/models/` ۹ فرم طولانی پشت‌سرهم است؛ نام پروفایل‌ها (`web_cleaner`, `image_query` ...) برای کاربر معنی ندارد.
- پیام تست کلید خام و انگلیسی است (`unknown RuntimeError: ...`).
- تست کلید سرویس‌ها (Tavily و Firecrawl) پیاده نشده: دکمه «تست فقط برای کلید مدل‌ها» می‌گوید، و مسیر API هم 501 بود.
- پروایدر `openai_compat` با `base_url` خالی هیچ هشداری نمی‌دهد.
- صفحه‌ی مصرف فقط تجمیع بر اساس مدل، کلید و پروفایل دارد؛ نه بر اساس ایجنت، و نه نرخ کش.

## ۱. چک‌لیست راه‌اندازی

**`apps/panel/setup.py`**

```python
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import time

from apps.llm import router
from apps.llm.models import ApiKey, Profile
from apps.services.keys import candidates

# پروفایل‌هایی که ساخت اسلاید به آن‌ها نیاز دارد
REQUIRED = {
    "search_agent": "پژوهش و خلاصه‌ی پژوهش",
    "orchestrator": "سناریو و گفتگوی Orchestrator",
    "builder": "ساخت و ویرایش اسلاید",
    "web_cleaner": "فیلتر محتوای صفحه‌های وب",
    "image_query": "گسترش جستجوی تصویر",
    "vision": "انتخاب تصویر",
}


@dataclass
class Check:
    key: str
    label: str
    ok: bool
    hint: str = ""
    link: str = ""
    blocks_run: bool = True


@lru_cache(maxsize=1)
def _chromium_ok(_bucket: int) -> bool:
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:  # noqa: BLE001
        return False


def chromium_installed() -> bool:
    return _chromium_ok(int(time.time() // 60))  # حداکثر یک بار در دقیقه


def usable_keys(profile) -> dict[str, int]:
    """slug مدل ← تعداد کلید قابل‌استفاده، برای هر گام فعال."""
    out = {}
    for step in profile.steps.select_related("model__provider").filter(model__is_active=True):
        out[step.model.slug] = len(router.usable_keys(step, profile))
    return out


def setup_status() -> list[Check]:
    checks: list[Check] = []
    if not Profile.objects.exists():
        return [
            Check(
                "seed",
                "مدل‌ها و پروفایل‌ها ساخته نشده‌اند",
                False,
                "در ترمینال: uv run python manage.py seed_models",
            )
        ]
    for slug, label in REQUIRED.items():
        p = Profile.objects.filter(slug=slug, is_active=True).first()
        ok = bool(p) and any(usable_keys(p).values())
        checks.append(
            Check(
                f"profile-{slug}",
                f"{label}: دست‌کم یک مدل با کلید فعال",
                ok,
                "کلید مدل‌های این پروفایل را اضافه کن یا گام دیگری به آن بده",
                "/panel/keys/" if p else "/panel/models/",
            )
        )
    for svc, label, needed in [
        ("tavily", "جستجوی وب (Tavily)", True),
        ("firecrawl", "تصویر و خواندن صفحه (Firecrawl)", True),
    ]:
        checks.append(
            Check(
                f"svc-{svc}",
                f"کلید {label}",
                bool(candidates(svc)),
                "بدون آن پژوهش وب و یافتن تصویر کار نمی‌کند؛ ورودی «متن یا صوت» بدون پژوهش وب می‌شود"
                if svc == "tavily"
                else "بدون آن تصویری پیدا نمی‌شود و اسلایدها بی‌عکس می‌مانند",
                "/panel/keys/",
                blocks_run=False,
            )
        )
    checks.append(
        Check(
            "chromium",
            "Chromium برای رندر اسلاید",
            chromium_installed(),
            "در ترمینال: uv run playwright install chromium",
        )
    )
    from apps.llm.models import Provider

    for pr in Provider.objects.filter(
        kind="openai_compat", is_active=True, keys__isnull=False
    ).distinct():
        if not pr.base_url:
            checks.append(
                Check(
                    f"base-{pr.slug}",
                    f"آدرس API برای {pr.name} خالی است",
                    False,
                    "در ادمین ← Provider آدرس را بگذار",
                    "/admin/llm/provider/",
                )
            )
    return checks
```
در `router.py` یک تابع عمومی بساز: `def usable_keys(step, profile): return _candidate_keys(step, profile)` (نام خصوصی دست‌نخورده می‌ماند).

**نمایش:** در `/panel/` (فاز ۱۴) بالای فرم یک کارت «آماده‌ی ساخت؟» اگر مورد ناقصی باشد (بسته به `blocks_run` قرمز یا زرد)؛ وقتی همه‌چیز سبز است فقط یک خط کوچک «همه‌چیز آماده است» و باز نمی‌شود. دکمه‌ی «شروع ساخت» فقط وقتی یک مورد `blocks_run=True` ناقص است غیرفعال می‌شود و دلیلش کنارش نوشته می‌شود؛ مورد `blocks_run=False` فقط هشدار است. `doctor` (فاز ۱۸) همین `setup_status` را در ترمینال هم چاپ می‌کند.

## ۲. صفحه‌ی کلیدها

- گروه‌بندی بر اساس provider: کارت هر provider با نام، نوع، `base_url` قابل‌ویرایش درجا (برای `openai_compat` خالی بودنش یک هشدار)، و جدول کلیدهایش.
- ستون کلید: برچسب، `AIza…23` (`mono`)، `chip` وضعیت (آماده، در انتظار، غیرفعال) با زمان پایان cooldown، آخرین استفاده (نسبی)، آخرین خطا (کوتاه، با tooltip).
- افزودن کلید داخل همان کارت؛ بعد از ذخیره گزینه‌ی «همین حالا تست کن».
- **پیام تست فارسی:**

```python
KEY_ERRORS = {
    "auth": "کلید نامعتبر یا بدون دسترسی",
    "rate_limit": "محدودیت سرعت؛ چند ثانیه بعد دوباره تلاش کن",
    "quota": "سهمیه یا اعتبار تمام شده",
    "network": "اتصال به سرویس برقرار نشد (شبکه یا آدرس را بررسی کن)",
    "timeout": "پاسخ نیامد (timeout)",
    "bad_request": "درخواست رد شد؛ model_id یا base_url را بررسی کن",
    "content_filter": "فیلتر محتوا پاسخ را مسدود کرد",
    "overloaded": "سرویس شلوغ است؛ بعداً دوباره",
}
```
هر نتیجه: خط فارسی + `<details>` با پیام خام (که از `scrub` فاز ۱۲ گذشته).

### تست کلید سرویس‌ها

**`apps/services/keytest.py`**

```python
from firecrawl import Firecrawl
from tavily import TavilyClient

from apps.services.clients import _firecrawl_error, _tavily_error
from apps.services.keys import ServiceError


def test_service_key(key) -> dict:
    """یک تماس واقعی و ارزان با همین کلید. هزینه: ۱ اعتبار."""
    try:
        if key.service == "tavily":
            TavilyClient(api_key=key.secret).search("ping", max_results=1)
        else:
            Firecrawl(api_key=key.secret).search("ping", limit=1)
    except ServiceError as e:
        return {"ok": False, "kind": e.kind, "error": e.message[:300]}
    except Exception as exc:  # noqa: BLE001
        e = (_tavily_error if key.service == "tavily" else _firecrawl_error)(exc)
        return {"ok": False, "kind": e.kind, "error": e.message.replace(key.secret, "***")[:300]}
    return {"ok": True, "model": key.service, "tokens": 1}
```
در `key_action` برای `kind == "service"` این را صدا بزن (دکمه `hx-confirm="این تست یک اعتبار مصرف می‌کند"`). در `api.py` متد `test` برای `ServiceKeyViewSet` واقعی شود (به‌جای حذف فاز ۱۲)، و خروجی `{"ok", "kind", "error"}` را بدهد.

## ۳. صفحه‌ی مدل‌ها و پروفایل‌ها

**`apps/panel/labels.py`**

```python
PROFILE_LABELS = {
    "chat": ("گفتگوی آزمایشگاه", "برای آزمودن مدل و کلید"),
    "transcript": ("تبدیل صوت به متن", "فقط مدل‌هایی که صوت را می‌فهمند (Gemini)"),
    "web_cleaner": ("فیلتر صفحه‌های وب", "ارزان و سریع؛ خلاصه‌ی مرتبط از صفحه"),
    "search_agent": ("پژوهشگر", "جستجو، خواندن صفحه‌ها و ساخت خلاصه‌ی پژوهش"),
    "orchestrator": ("Orchestrator", "نوشتن سناریو و گفتگوی پس از ساخت؛ مدل قوی‌تر"),
    "builder": ("سازنده و ویرایشگر اسلاید", "کد HTML و رفع خطای رندر؛ بیشترین مصرف توکن"),
    "skill_author": ("سازنده‌ی اسکیل", "تبدیل اسلاید خوب به قالب"),
    "image_query": ("گسترش جستجوی تصویر", "یک تماس کوچک برای هر تصویر"),
    "vision": ("انتخاب و بررسی تصویر", "باید vision داشته باشد"),
}
PROFILE_ORDER = [
    "orchestrator",
    "builder",
    "search_agent",
    "vision",
    "image_query",
    "web_cleaner",
    "transcript",
    "skill_author",
    "chat",
]
```
چیدمان:
- ترتیب `PROFILE_ORDER`؛ هر پروفایل یک **آکاردئون** (`collapse`)؛ سرتیتر: نام فارسی، `slug` (mono)، زنجیره‌ی مدل‌ها به‌صورت `Gemini 3.5 Flash-Lite ← DeepSeek V4.1 Flash` و `chip` آمادگی (چند گام کلید دارند).
- داخل آکاردئون: کارت هر گام مثل قبل، ولی فیلدهای کم‌کاربرد (`on_error`، `timeout`، `max_retries_same`) پشت «تنظیمات پیشرفته» (`<details>`).
- `effort`: کنار فیلد یک راهنمای یک‌خطی («خالی = پیش‌فرض مدل») و همان هشدارهای فعلی.
- بالا: خط راهنما + فیلتر «فقط ناآماده‌ها».
- جدول «همه‌ی مدل‌ها» پایین صفحه، جمع‌شده.

## ۴. صفحه‌ی مصرف

`summarize` را گسترش بده:

```python
"by_agent": rows("agent"),
"cache_rate": round(total["cached"] / total["input"], 3) if total["input"] else 0,
```
نمایش: چهار کارت عدد (`num`): فراخوانی، توکن ورودی/خروجی، **نرخ کش** و هزینه؛ سه جدول قبلی + جدول «هر ایجنت»؛ فیلتر بازه (۱، ۷، ۳۰ روز)؛ نام اجرا در ستون به لینک پروژه تبدیل شود (از `LLMCall.run_id` به `Run.title`، و برای گفتگوی آزمایشگاه `ChatThread.title`). ستون `agent` فرمت `builder:s2` را به «سازنده · s2» نمایش بده. روی صفحه‌ی هر پروژه (فاز ۱۴) همین کارت‌ها با `run_id` همان پروژه فیلتر می‌شود.

## تست‌ها

**`tests/test_settings_pages.py`** (طرح)

```python
def test_setup_status_flags_missing_seed_keys_and_base_url(): ...
def test_setup_ready_when_all_required_profiles_have_a_usable_key(): ...
def test_service_keys_do_not_block_but_warn(): ...
def test_run_button_is_disabled_only_for_blocking_checks(c): ...
def test_key_test_result_is_persian_and_scrubbed(
    c, monkeypatch
): ...  # error kind → KEY_ERRORS، بدون رشته‌ی کلید
def test_service_key_test_maps_errors_and_never_leaks_the_secret(monkeypatch): ...
def test_models_page_orders_profiles_and_shows_chain(c): ...
def test_usage_by_agent_and_cache_rate(c): ...
def test_api_service_key_test_route_exists(): ...  # دیگر 404/501 نیست
```

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** دیتابیس تازه (بدون seed) ← صفحه‌ی اصلی دقیقاً می‌گوید چه کنی؛ بعد از `seed_models` و ثبت کلیدها همه سبز می‌شود و دکمه‌ی ساخت فعال.
- [ ] **روی ماشین خودت:** تست کلید Gemini، DeepSeek، Claude، Tavily و Firecrawl هر کدام پیام فارسی و درست می‌دهند؛ کلید غلط عمداً «کلید نامعتبر».
- [ ] **روی ماشین خودت:** `base_url` خالی برای Claude/DeepSeek هشدار می‌دهد.
- [ ] صفحه‌ی مدل‌ها با ترتیب فارسی و آکاردئون خوانا است؛ صفحه‌ی مصرف نرخ کش را نشان می‌دهد.

## دام‌ها
- `chromium_installed` با راه‌اندازی درایور Playwright کار می‌کند و ~۱ ثانیه طول می‌کشد؛ نتیجه یک دقیقه کش می‌شود. اگر صفحه‌ی اصلی را کند کرد، فقط هنگام `hx-trigger="load"` یک تکه‌ی جدا بساز.
- تست کلید Firecrawl اعتبار مصرف می‌کند؛ حتماً تاییدیه بخواه و خودکار صدا نزن.
- `usable_keys` ممکن است برای پروفایل‌هایی که `StepKey` صریح دارند کلیدهای cooldown را کنار بگذارد؛ این همان رفتار `generate` است و باید در چک‌لیست هم همان را ببینی.
