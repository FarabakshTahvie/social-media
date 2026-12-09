# فاز ۱۹ — رفع باگ‌های اجرا، `base_url` برای همه‌ی سرویس‌ها و مدیریت CDN

**هدف:** اجرای واقعی دیگر وسط کار نمی‌میرد (رندر، دانلود تصویر)، همه‌ی سرویس‌های خارجی (Gemini، Tavily، Firecrawl) از طریق gateway جدا قابل‌تنظیم‌اند، و CDNهای مجاز رندر از پنل مدیریت می‌شوند.
**پیش‌نیاز:** فازهای ۰ تا ۱۸.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. جاهایی که «ابهام» نوشته شده را با تست یا بررسی کوچک خودت قطعی کن و در `STATUS.md` بنویس چه تصمیمی گرفتی.

## قواعد کار (برای Claude Code)

1. فقط فایل‌هایی را بخوان که در همین سند نام برده شده‌اند: `apps/workflows/render.py`، `render_policy.py`، `image_finder.py`، `assets.py`، `tools_slides.py`، `prompts.py`، `skill_author.py` (فقط تابع `verify_draft`)، `apps/services/{models,clients,keytest,keys}.py`، `apps/llm/adapters/gemini.py`، `apps/llm/seed.py`، `apps/llm/management/commands/seed_models.py`، `apps/panel/{views,urls,setup}.py`، قالب‌های `keys.html`، `_provider_card.html`، `_nav.html`، `config/settings.py`. چیز دیگری را برای «فهمیدن» نگرد.
2. دستورهای مجاز: `uv run python manage.py makemigrations workflows services` ، `migrate`، `make lint`، `make test`، `uv run python manage.py doctor`، و فقط یک بررسی امضا برای تایید نام پارامتر SDKها (بخش ۳). دستور دیگری اجرا نکن.
3. اگر تست قدیمی با منطق جدید تداخل داشت، **بازنویسی‌اش کن، حذفش نکن**.
4. تست جدید فقط همان‌هایی که در بخش «تست‌ها» آمده. تست اضافه ننویس.
5. پایان کار: `make lint && make test && uv run python manage.py doctor`، سپس `STATUS.md`، قانون ۱۰ در `CLAUDE.md` و ردیف فاز ۱۹ در `docs/README.md` را به‌روز کن و commit با پیام `phase-19: ...`.

## ریشه‌ی خطاهای دیده‌شده

| نشانه | علت واقعی | بخش |
| --- | --- | --- |
| `SynchronousOnlyOperation` بعد از `render_slide` | `sync_playwright().start()` روی ترد سازنده یک event loop برای همان ترد باز نگه می‌دارد؛ اولین `RunEvent.objects.create(...)` بعد از رندر (در `emit`) توسط جنگو رد می‌شود. علاوه بر آن چند Builder موازی یک `_browser` مشترک را از تردهای مختلف صدا می‌زنند (قفل جلوی `greenlet.error` را نمی‌گیرد) | ۱ |
| `ConnectError: [SSL: UNEXPECTED_EOF...]` کل اجرا را `failed` کرد | `fetch_image_bytes` فقط `AssetError` تولید می‌کند و استثنای `httpx` (قطع اتصال، SSL، timeout) از `register_image` و `find_one` بیرون می‌زند؛ در حالی‌که قرارداد `find_one` «هیچ‌وقت استثنا نمی‌دهد» است. فیلترشکن فقط محرک بود، باگ در کد ماست | ۲ |
| `download_failed` با ۳۲ کاندیدا و ۰ دانلود | `rank(..., limit=4)` فقط ۴ کاندیدای اول را نگه می‌دارد؛ هر ۴ تا لینک crawler اینستاگرام/فیس‌بوک (`text/html`) بودند | ۲ |
| `firecrawl:rate_limit` | چند `image_finder` موازی با هر کدام تا ۴ کوئری پشت‌سرهم؛ کلید تکی به cooldown ۶۰ ثانیه می‌رود و بقیه‌ی کوئری‌ها «no usable key» می‌گیرند | ۲ |

---

## ۱. Playwright روی یک ترد اختصاصی (`apps/workflows/render.py`)

اصل: **Chromium و Playwright فقط روی یک ترد اختصاصی زندگی می‌کنند و آن ترد هرگز ORM جنگو را صدا نمی‌زند.** تردهای Builder فقط کار را به صف می‌دهند و منتظر نتیجه می‌مانند. همه‌ی خواندن‌های دیتابیس (سیاست شبکه، کش) **قبل از** فرستادن کار و در ترد فراخواننده انجام می‌شود.

کل فایل را با این ساختار بازنویس (متن `CHECK_JS` و `RenderReport` بدون تغییر بماند):

```python
"""HTML slide -> PNG. Chromium lives on ONE dedicated thread (never touches the ORM)."""

import hashlib
import queue
import threading
from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path

from django.conf import settings
from playwright.sync_api import sync_playwright

from apps.workflows.render_policy import RequestCache, decide

# CHECK_JS و RenderReport همان قبلی‌اند (بدون تغییر)


class BrowserWorker:
    """Runs callables fn(browser) one at a time on a dedicated daemon thread."""

    def __init__(self, launch=None):
        self._launch = launch or self._default_launch
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self._guard = threading.Lock()

    @staticmethod
    def _default_launch():
        pw = sync_playwright().start()
        return pw, pw.chromium.launch()

    def _ensure(self):
        with self._guard:
            if not (self._thread and self._thread.is_alive()):
                self._thread = threading.Thread(
                    target=self._loop, name="render-worker", daemon=True
                )
                self._thread.start()

    def _loop(self):
        pw = browser = None
        while True:
            fn, fut = self._q.get()
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                if browser is None or not browser.is_connected():
                    if pw is not None:
                        try:
                            pw.stop()
                        except Exception:  # noqa: BLE001
                            pass
                    pw, browser = self._launch()
                fut.set_result(fn(browser))
            except BaseException as exc:  # noqa: BLE001  (the worker must survive any job)
                fut.set_exception(exc)

    def run(self, fn, timeout: float = 180):
        self._ensure()
        fut: Future = Future()
        self._q.put((fn, fut))
        return fut.result(timeout=timeout)


_worker = BrowserWorker()


def render_html(
    workspace_root,
    html_rel,
    out_rel,
    *,
    width,
    height,
    scale=1.0,
    mode=None,
    allowed_hosts=None,
    cache=None,
) -> RenderReport:
    from apps.workflows.render_config import get_policy  # بخش ۴؛ ORM فقط اینجا و در ترد فراخواننده

    root = Path(workspace_root).resolve()
    html_path = (root / html_rel).resolve()
    if mode is None or allowed_hosts is None:
        p_mode, p_hosts = get_policy()
        mode = mode or p_mode
        allowed_hosts = allowed_hosts if allowed_hosts is not None else p_hosts
    cache = cache or RequestCache(settings.RENDER_CACHE_DIR)
    blocked: list[str] = []

    def job(browser):
        # ⚠ اینجا هیچ فراخوانی ORM/جنگو ممنوع است.
        def guard(
            route,
        ): ...  # بدنه‌ی guard قبلی عیناً (decide، cache، route.fetch، بازبینی ریدایرکت)

        ctx = browser.new_context(
            viewport={"width": width, "height": height},
            device_scale_factor=scale,
            java_script_enabled=True,
        )
        try:
            ctx.route("**/*", guard)
            page = ctx.new_page()
            page.goto(html_path.as_uri(), wait_until="load")
            try:
                page.wait_for_load_state("networkidle", timeout=8_000)
            except Exception:  # noqa: BLE001
                pass
            page.evaluate("document.fonts.ready")
            issues = page.evaluate(CHECK_JS)
            out = root / out_rel
            out.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(
                path=str(out), type="png", clip={"x": 0, "y": 0, "width": width, "height": height}
            )
        finally:
            ctx.close()
        data = out.read_bytes()
        return RenderReport(
            out_rel,
            int(width * scale),
            int(height * scale),
            len(data),
            hashlib.sha256(data).hexdigest(),
            issues,
            blocked,
        )

    return _worker.run(job)
```

`_lock`، `_pw`، `_browser`، `_get_browser` حذف می‌شوند. فقط `setup.py:_chromium_ok` (با `with sync_playwright()`) دست‌نخورده بماند.

**ابهام:** اگر `route.fetch` داخل handler روی تردِ worker مشکل پیدا کرد، همان‌جا بررسی و رفع کن؛ قاعده‌ی «ORM نه» ثابت می‌ماند.

## ۲. دانلود و جستجوی تصویر (`assets.py`، `image_finder.py`، `services/clients.py`)

### `assets.py:fetch_image_bytes`
کل بدنه‌ی `with httpx.Client(...)` را داخل `try` بگذار:

```python
    try:
        with httpx.Client(timeout=20, follow_redirects=False, headers=headers) as client:
            ...  # همان حلقه‌ی فعلی
    except (httpx.HTTPError, OSError) as exc:
        raise AssetError(f"network error: {type(exc).__name__}") from exc
```
(`AssetError` از `check_public_url` همان‌طور بیرون می‌رود.)

### `image_finder.py`

```python
from urllib.parse import urlparse

POOL = 16  # چند کاندیدای رتبه‌بندی‌شده برای دانلود در نظر گرفته می‌شود
BLOCKED_SUFFIXES = (
    "lookaside.instagram.com",
    "lookaside.fbsbx.com",
    "alamy.com",
    "alamyimages.com",
    "shutterstock.com",
    "gettyimages.com",
    "istockphoto.com",
    "dreamstime.com",
    "123rf.com",
    "depositphotos.com",
    "adobestock.com",
    "stock.adobe.com",
)


def blocked(c) -> bool:
    for u in (c.image_url, c.page_url):
        host = (urlparse(u or "").hostname or "").lower()
        if any(host == s or host.endswith("." + s) for s in BLOCKED_SUFFIXES):
            return True
    return False
```

- در `rank(...)` داخل حلقه، کاندیدای `blocked(c)` را رد کن (پارامتر `limit` سر جایش بماند تا تست‌های فعلی نشکنند).
- در `find_one`: `ranked = rank(cands, need.purpose, canvas, POOL)` و حلقه‌ی دانلود **تا رسیدن به `max_candidates` تصویر سالم** ادامه یابد (نه فقط K تلاش اول):

```python
    assets = []
    for c in ranked:
        if len(assets) >= max_candidates:
            break
        try:
            a = register_image(...)  # همان آرگومان‌های فعلی
        except AssetError as exc:
            report["problems"].append(f"{c.image_url[:80]}: {exc}")
            continue
        if a.asset_id not in [x.asset_id for x in assets]:
            assets.append(a)
```
- در نود `_find_one` یک `try/except Exception` بگذار تا هر خطای پیش‌بینی‌نشده فقط گزارش شود:

```python
try:
    report = find_one(...)
except Exception as exc:  # noqa: BLE001
    report = {
        "key": need.key,
        "status": "error",
        "asset_id": None,
        "alternates": [],
        "verified": False,
        "reason": "",
        "queries": [],
        "candidates": 0,
        "downloaded": 0,
        "problems": [router.scrub(f"{type(exc).__name__}: {exc}"[:200])],
    }
```
  (`status="error"` را به `SLIDE`/`status_fa` لازم نیست اضافه کنی؛ `_event.html` مقدار ناشناخته را خام نشان می‌دهد.)

### `services/clients.py` — فاصله‌ی حداقلی بین تماس‌های Firecrawl

```python
import threading
import time

_FC_LOCK = threading.Lock()
_FC_LAST = 0.0
FIRECRAWL_MIN_GAP_S = 0.6


def _firecrawl_throttle():
    global _FC_LAST
    with _FC_LOCK:
        wait = _FC_LAST + FIRECRAWL_MIN_GAP_S - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _FC_LAST = time.monotonic()
```
اول بدنه‌ی `call(secret)` هر سه تابع Firecrawl (`web_search`، `image_search`، `scrape`) صدا زده شود.
در `services/keys.py:with_service_key` پیش‌فرض cooldown برای `rate_limit` از `60` به `15` ثانیه کم شود (کلید تکی نباید یک دقیقه کل کوئری‌ها را ببندد).

**ابهام:** اگر در اجرای واقعی باز هم `rate_limit` دیدی، یک بار انتظار-و-تکرار (حداکثر ۲۰ ثانیه، فقط وقتی کلید دیگری نمانده) به `with_service_key` اضافه کن.

## ۳. `base_url` برای Gemini، Tavily و Firecrawl

### Gemini
- `seed.py`: برای provider با slug `gemini` مقدار `base_url="https://generativelanguage.googleapis.com"` بگذار (provider‌ها هیچ‌وقت بازنویسی نمی‌شوند؛ دیتابیس موجود خودش خالی می‌ماند و خالی یعنی پیش‌فرض SDK).
- `adapters/gemini.py`: متد `client` امضای `client(self, provider, api_key, timeout)` بگیرد و `chat` آن را با `provider` صدا بزند:

```python
    def client(self, provider, api_key: str, timeout: float) -> genai.Client:
        base = (provider.base_url or "").strip().rstrip("/") or None
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(base_url=base, timeout=int(timeout * 1000)),
        )
```
  (در `keytest` فاز ۲/۳ هم `router.ADAPTERS[...].chat` صدا می‌خورد و تغییری لازم نیست.)
- `_provider_card.html`: شرط `{% if g.provider.kind == "openai_compat" %}` دور فرم ویرایش `base_url` را بردار تا برای Gemini هم نمایش داده شود. `missing_base_url` و چک `setup.py` برای Gemini **بی‌تغییر** (خالی برای Gemini خطا نیست).

### Tavily و Firecrawl
**ابهام (اول تایید کن):** نام پارامتر آدرس در نسخه‌ی نصب‌شده را فقط با این دو دستور بسنج و همان را به کار ببر:
`uv run python -c "import inspect,tavily;print(inspect.signature(tavily.TavilyClient.__init__))"` و
`uv run python -c "import inspect,firecrawl;print(inspect.signature(firecrawl.Firecrawl.__init__))"`
(انتظار: `api_base_url` برای Tavily و `api_url` برای Firecrawl.)

مدل جدید در `apps/services/models.py` (+ `makemigrations services`):

```python
class ServiceConfig(models.Model):
    slug = models.CharField(max_length=20, unique=True)  # tavily | firecrawl
    name = models.CharField(max_length=100)
    base_url = models.URLField(blank=True, help_text="خالی = آدرس پیش‌فرض SDK")

    def __str__(self):
        return self.name
```

`apps/services/seed.py` (جدید):

```python
SERVICES = [
    dict(slug="tavily", name="Tavily", base_url="https://api.tavily.com"),
    dict(slug="firecrawl", name="Firecrawl", base_url="https://api.firecrawl.dev"),
]
```

`apps/services/config.py` (جدید):

```python
from apps.services.models import ServiceConfig


def base_url(slug: str) -> str | None:
    v = ServiceConfig.objects.filter(slug=slug).values_list("base_url", flat=True).first()
    return (v or "").strip().rstrip("/") or None
```

استفاده (در `clients.py` و `keytest.py`، هر جا کلاینت ساخته می‌شود):

```python
TavilyClient(api_key=secret, api_base_url=config.base_url("tavily"))
Firecrawl(api_key=secret, api_url=config.base_url("firecrawl"))
```

`seed_models` (idempotent): بعد از providerها برای هر مورد `SERVICES` یک `ServiceConfig.objects.get_or_create(slug=..., defaults=...)` (هرگز بازنویسی نکند). admin: `ServiceConfig` را در `apps/services/admin.py` ثبت کن.

پنل: ویوی جدید در `views.py` و مسیر `keys/service/<slug:slug>/base-url/` (قبل از مسیر `keys/<str:kind>/create/` در `urls.py`، نام `panel-service-url`):

```python
@staff
@require_POST
def service_base_url(request, slug):
    cfg = get_object_or_404(ServiceConfig, slug=slug)
    url = request.POST.get("base_url", "").strip()
    if url and not re.fullmatch(r"https?://[^\s]+", url):
        return toast(HttpResponse(status=422), "آدرس باید با http:// یا https:// شروع شود", "error")
    cfg.base_url = url
    cfg.save(update_fields=["base_url"])
    return toast(HttpResponse(status=204), "آدرس سرویس ذخیره شد", "success")
```
`_service_groups()` هر گروه را با `config` (از `ServiceConfig`) برگرداند و در `keys.html` کنار عنوان هر سرویس یک فرم کوچک `hx-post` با `hx-swap="none"` و ورودی `base_url` (کلاس `ltr`) بگذار؛ متن راهنما: «برای Firecrawl ترجیحاً آدرس ریشه‌ی ساب‌دامین بگذار (مثلاً `https://fc.gw.example`)، چون مسیر پیشوندی ممکن است توسط SDK حذف شود».

**نکته‌ی ثابت:** دانلود نهایی تصویرها (`assets.py`) و CDNهای فرانت پنل از مسیر این gateway‌ها نمی‌گذرند؛ فقط درخواست‌های SDK.

## ۴. CDN و حالت شبکه‌ی رندر از دیتابیس

مدل‌ها در `apps/workflows/models.py` (+ `makemigrations workflows`):

```python
class RenderCDN(models.Model):
    host = models.CharField(max_length=253, unique=True)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["host"]


class RenderSettings(models.Model):  # singleton: pk=1
    MODES = [("offline", "آفلاین"), ("allowlist", "فقط CDNهای مجاز"), ("open", "هر میزبان عمومی")]
    mode = models.CharField(max_length=10, choices=MODES, default="allowlist")
```

`apps/workflows/render_config.py` (جدید):

```python
import re

from django.conf import settings

from apps.workflows.models import RenderCDN, RenderSettings

HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


def clean_host(raw: str) -> str:
    """'https://CDN.Example.com/x' -> 'cdn.example.com'; ValueError for junk/IP/localhost."""
    h = (raw or "").strip().lower()
    h = re.sub(r"^[a-z]+://", "", h).split("/")[0].split(":")[0]
    if not HOST_RE.match(h):
        raise ValueError("نام دامنه معتبر نیست (مثلاً cdn.example.com)")
    return h


def get_policy() -> tuple[str, tuple[str, ...]]:
    """(mode, active hosts). جدول‌های خالی -> مقدار settings (برای تست‌ها و پروژه‌ی تازه)."""
    st = RenderSettings.objects.filter(pk=1).first()
    mode = st.mode if st else settings.RENDER_NETWORK
    if RenderCDN.objects.exists():
        hosts = tuple(RenderCDN.objects.filter(is_active=True).values_list("host", flat=True))
    else:
        hosts = tuple(settings.RENDER_ALLOWED_HOSTS)
    return mode, hosts
```

جایگزینی خواندن مستقیم `settings.RENDER_NETWORK` / `settings.RENDER_ALLOWED_HOSTS` با `get_policy()` در: `prompts.builder_prompt`، `tools_slides._lint_path`، `render.render_html` (بخش ۱) و `skill_author.verify_draft`. مقدارهای `.env` از این پس فقط پیش‌فرض اولین seed هستند. `seed_models` (idempotent): `RenderSettings.get_or_create(pk=1, defaults={"mode": settings.RENDER_NETWORK})` و برای هر میزبان `settings.RENDER_ALLOWED_HOSTS` یک `RenderCDN.get_or_create`.

صفحه‌ی پنل `/panel/network/` (نام `panel-network`، `page="network"`، آیتم منو «شبکه و CDN» با آیکون `globe` زیر «تنظیمات» در `_nav.html`). یک قالب کامل `network.html` + تکه‌ی `_network.html` (`id="network-card"`)؛ همه‌ی کنش‌ها یک endpoint:

```python
@staff
def network(request):
    return render(request, "panel/network.html", _network_ctx())


@staff
@require_POST
def network_action(request, action):
    p, error = request.POST, ""
    if action == "mode" and p.get("mode") in dict(RenderSettings.MODES):
        RenderSettings.objects.update_or_create(pk=1, defaults={"mode": p["mode"]})
    elif action == "add":
        try:
            RenderCDN.objects.get_or_create(
                host=render_config.clean_host(p.get("host", "")),
                defaults={"note": p.get("note", "")[:200]},
            )
        except ValueError as exc:
            error = str(exc)
    elif action == "toggle":
        c = get_object_or_404(RenderCDN, pk=p.get("id"))
        c.is_active = not c.is_active
        c.save(update_fields=["is_active"])
    elif action == "delete":
        get_object_or_404(RenderCDN, pk=p.get("id")).delete()
    elif action == "clear_cache":
        shutil.rmtree(settings.RENDER_CACHE_DIR, ignore_errors=True)
    else:
        raise Http404
    return render(request, "panel/_network.html", _network_ctx(error=error))
```
مسیرها: `network/` و `network/<str:action>/`. محتوای صفحه: انتخاب حالت شبکه (با هشدار قرمز کوتاه برای `open`: «هر میزبان عمومی از رندر قابل‌دسترس می‌شود؛ تصویر همچنان فقط محلی است»)، جدول CDNها (دامنه `ltr mono`، یادداشت، سوییچ فعال، حذف با `hx-confirm`)، فرم افزودن، و دکمه‌ی «پاک‌کردن کش CDN». آدرس خصوصی/loopback همچنان در `render_policy.decide` همیشه بسته است؛ این صفحه آن را دور نمی‌زند.

## تست‌ها (فقط این چهار)

1. **`tests/test_render_worker.py`** — `BrowserWorker(launch=lambda: (None, FakeBrowser()))` (با `is_connected() -> True`): سه کار پشت‌سرهم همگی روی ترد با نام `render-worker` اجرا می‌شوند (نه ترد فراخواننده)؛ استثنای داخل کار به فراخواننده می‌رسد؛ و کار بعدی بعد از آن استثنا هنوز اجرا می‌شود.
2. **`tests/test_image_finder.py` (افزودن)** — کاندیداهای جعلی: ۳ تا از `lookaside.instagram.com`/`alamy.com` و ۶ تای سالم؛ `rank` هیچ‌کدام از مسدودها را برنمی‌گرداند؛ در `find_one` با `register_image` جعلی که برای یکی `AssetError` می‌دهد، تعداد دانلود **۴** است (نه کمتر)؛ و `fetch_image_bytes("http://127.0.0.1:1/x.png", allow_private=True)` به‌جای `httpx.ConnectError` یک `AssetError` می‌دهد.
3. **`tests/test_base_urls.py`** — یک سرور `http.server` محلی که مسیر درخواست‌ها را ثبت می‌کند (پاسخ ۵۰۰ ساده کافی است). `ServiceConfig(tavily).base_url`، `ServiceConfig(firecrawl)` و `Provider(gemini).base_url` را روی `http://127.0.0.1:<port>/gw/<name>` بگذار و `test_service_key` / `GeminiAdapter().chat` را صدا بزن؛ اولین مسیر ثبت‌شده باید با `/gw/<name>` شروع شود. اگر یکی از SDKها پیشوند را می‌اندازد، همان یک مورد را `xfail(reason=...)` کن و متن راهنمای بخش ۳ را درباره‌ی آن نگه دار (hack نزن).
4. **`tests/test_network_settings.py`** — `clean_host` ورودی‌های `https://CDN.Example.com/x` ← `cdn.example.com` را می‌پذیرد و `127.0.0.1`، `localhost`، `a b` و `*.x.com` را رد می‌کند؛ `get_policy()` بدون ردیف از settings می‌خواند و با ردیف از دیتابیس؛ پست `add`/`toggle`/`delete` و `mode` از ویوی `network_action` اثر می‌گذارد.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز.
- [ ] **روی ماشین خودت:** یک اجرای کامل با ≥۴ اسلاید؛ هیچ `SynchronousOnlyOperation` یا `greenlet.error` نیست، و قطع کردن عمدی فیلترشکن وسط `image_finder` فقط یک `problems` در گزارش می‌گذارد و اجرا ادامه می‌یابد.
- [ ] **روی ماشین خودت:** بعد از `migrate` و `seed_models`، صفحه‌ی کلیدها `base_url` سه سرویس را نشان می‌دهد و `/panel/network/` چهار CDN پیش‌فرض را.
- [ ] `CLAUDE.md` قانون ۱۰: «CDN و حالت شبکه فقط از `render_config.get_policy()`» و قانون ۱: «Chromium فقط روی ترد `render-worker` و بدون ORM».
