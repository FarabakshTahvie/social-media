# فاز ۵ — ابزارهای وب، workflow پیدا کردن عکس، و دیدن تصویر

**هدف:** وب جستجو شود، صفحه فیلتر‌شده خوانده شود، تصویر **فقط از Firecrawl و با query** پیدا و امن دانلود شود (در یک workflow مستقل `image_finder`)، و در صورت نیاز تصویر دیده شود، بدون اینکه بایت تصویر وارد prompt یا state شود.
**پیش‌نیاز:** فاز ۴.

## طراحی
- **کلید سرویس‌ها:** `with_service_key(service, fn)`؛ روی `rate_limit/quota` کلید را cooldown می‌کند و کلید بعدی را می‌گیرد، روی `auth` غیرفعالش می‌کند، خطاهای دیگر را بالا می‌دهد. اگر هیچ کلیدی نماند `NoKeyAvailable`.
- **ابزارها** (همه متن برمی‌گردانند):
  - `web_search` (Tavily): عنوان، URL، snippet.
  - `read_page` (Firecrawl scrape → پروفایل `web_cleaner` → `PageDigest` JSON): فقط فکت‌های مرتبط با هدف؛ صفحه‌ی خام هرگز به ایجنت نمی‌رسد.
  - `image_search` (Firecrawl با `sources=['images']`): فهرست کاندیدا با id موقت (`c1`…)، اندازه و صفحه‌ی منبع؛ **بدون پیکسل**. برای HD می‌شود `imagesize:1920x1080` را به query افزود.
  - `asset_download`: کاندیدا ← دانلود امن ← `Asset` با `asset_id`.
  - `look(target, question)`: یک مدل vision (پروفایل `vision`) تصویر را می‌بیند و **متن** جواب می‌دهد؛ ارزان و بی‌اثر روی کانتکست ایجنت.
  - `view_image(target)`: پیکسل‌ها فقط برای **یک نوبت** به خود ایجنت (اگر مدلش vision دارد) داده می‌شود. این کش پرامپت را خراب نمی‌کند: تصویر همیشه **آخرین پیام** است، پس پیشوند قبل از آن در نوبت بعد هم دقیقاً یکی است؛ فقط خود پیام تصویر (که عمداً حذف می‌شود) از کش می‌افتد. هزینه‌ی واقعی = توکن تصویر (۱۰۲۴px) فقط همان یک نوبت.
- **دانلود امن (`register_image`):** فقط http/https؛ میزبان نباید به IP خصوصی/loopback/link-local resolve شود (هر ریدایرکت هم دوباره چک می‌شود)؛ سقف ۱۵MB؛ فقط content-type تصویر؛ Pillow تایید می‌کند و دوباره‌کدگذاری می‌کند (چرخش EXIF، سقف ۲۴۰۰px، JPEG یا PNG شفاف)؛ `sha256` برای حذف تکراری (همان عکس = همان `asset_id`).
- **فراداده‌ی متنی برای ایجنت‌های بدون vision:** ابعاد، aspect، رنگ غالب، روشنایی کلی و روشنایی سه‌یک بالا/پایین (`lum_top/lum_bottom`) تا Builder بدون دیدن عکس درباره‌ی کنتراست متن تصمیم بگیرد.
- **خروجی ساختاریافته:** `generate_model(profile, messages, Schema)`: schema در prompt، حذف fence، validate با pydantic، و حلقه‌ی ترمیم (خطا را به مدل برمی‌گرداند).

## workflow پیدا کردن عکس (`image_finder`)
یک ماژول **مستقل و قابل‌استفاده‌ی مجدد** (مثل ترنسکریپت): از پنل جدا اجرا می‌شود (`workflow=image_finder`) و در گراف اصلی به‌عنوان **زیرگراف** (`add_node("image_finder", image_finder.build_graph())`) استفاده می‌شود. عمداً یک **pipeline قطعی** است نه ایجنت آزاد، تا هزینه و رفتار قابل‌پیش‌بینی باشد.

ورودی: `needs = [{"key": "s1", "query": "برج میلاد تهران", "purpose": "hero|background|inline"}]` (+ `canvas`). خروجی: `assets = {key: [asset_id]}` و `find_reports`.

برای هر need (به‌صورت موازی با `Send`):
1. **گسترش query** (یک تماس ارزان، پروفایل `image_query`): ۲ تا ۳ query: انگلیسی (برای جستجوی تصویر معمولاً بهتر)، زبان اصلی، و یک نسخه‌ی دقیق‌تر. query اصلی شما همیشه هم جستجو می‌شود؛ اگر مدل شکست بخورد فقط همان.
2. **جستجوی Firecrawl** (`sources=['images']`) برای هر query، با چرخش کلید `ServiceKey`. خالی شدن کلیدها گزارش می‌شود، استثنا نمی‌دهد.
3. **رتبه‌بندی قطعی:** حذف تکراری و تصویر ریز (کمتر از ۶۰۰px)، سپس امتیاز بر اساس اندازه و نزدیکی aspect به هدف (`hero` 1.5، `inline` 1.3، `background` = aspect بوم). ابعاد نامشخص مجاز ولی آخر صف.
4. **دانلود امن** `K=4` تصویر برتر با `register_image` ← `asset_id` (SSRF guard، سقف حجم، Pillow، dedupe).
5. **انتخاب با vision (یک تماس):** یک contact sheet شماره‌دار از همان K تصویر ساخته می‌شود و پروفایل `vision` می‌گوید کدام بهتر است یا «هیچ‌کدام» (واترمارک، کلاژ، موضوع غلط). اگر vision در دسترس نبود، تصویر اول رتبه‌بندی انتخاب می‌شود و `verified=false` ثبت می‌شود.
6. **گزارش** هر need: `status` (`ok/none_found/download_failed/rejected`)، query ها، تعداد کاندیدا و دانلود، `asset_id` برگزیده، `alternates`، دلیل و مشکلات. در پنل کارت «image finder» + بندانگشتی‌ها (انتخاب‌شده علامت دارد) + contact sheet دیده می‌شود.

نتیجه‌ی شکست (هیچ عکسی یا رد همه) اجرا را نمی‌اندازد: صحنه بدون تصویر ساخته می‌شود و در `output.images` و تایم‌لاین هشدار می‌ماند. هزینه‌ی هر need: یک تماس متنی کوچک + یک تماس vision با یک تصویر + چند دانلود.
نکته‌ی گسترش: برای «انتخاب انسانی» می‌توان بعد از دانلود یک `interrupt` با شبکه‌ی بندانگشتی‌ها گذاشت؛ فعلاً پیاده نشده.

ابزارهای `image_search` و `asset_download` (پایین) برای ایجنت‌هایی که بخواهند آزادانه کاوش کنند هنوز هستند؛ pipeline همان توابع (`clients.firecrawl_image_search`، `register_image`) را صدا می‌زند.

## وظایف
1. `apps/services/keys.py` و `clients.py` (+ migration `services` اگر نکرده‌ای).
2. `apps/llm/structured.py`.
3. `apps/workflows/assets.py`، `tools_web.py`، `tools_media.py`، **`image_finder.py`** (+ پروفایل `image_query` در سید) و import آن در `graphs/__init__.py`.
4. ادمین/پنل کلیدها از قبل `ServiceKey` را دارد.
5. تست‌ها.

## کد مرجع
**`apps/services/keys.py`**

```python
from datetime import UTC, datetime, timedelta

from django.db.models import Q
from django.utils import timezone

from apps.services.models import ServiceKey

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


class ServiceError(Exception):
    """Raise from inside fn(); kind decides what happens to the key."""

    def __init__(self, kind: str, message: str = "", retry_after: float | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.message, self.retry_after = kind, message, retry_after


class NoKeyAvailable(Exception):
    pass


def classify_http(status: int, body: str = "") -> str:
    low = body.lower()
    if status in (401, 403):
        return "auth"
    if status == 402 or "credit" in low or "quota" in low:
        return "quota"
    if status == 429:
        return "rate_limit"
    if status >= 500:
        return "server"
    return "bad_request"


def candidates(service: str, strategy: str = "ordered") -> list[ServiceKey]:
    now = timezone.now()
    qs = (
        ServiceKey.objects.filter(service=service)
        .exclude(status=ServiceKey.Status.DISABLED)
        .filter(Q(cooldown_until__isnull=True) | Q(cooldown_until__lte=now))
    )
    keys = list(qs)
    if strategy == "smart":
        keys.sort(key=lambda k: (k.last_used_at or EPOCH, k.fail_count))
    else:
        keys.sort(key=lambda k: (k.priority, k.pk))
    return keys


def with_service_key(service: str, fn, *, strategy: str = "ordered"):
    """fn(secret) -> result. Rotates keys on rate_limit/quota/auth; re-raises other errors."""
    tried = []
    for key in candidates(service, strategy):
        try:
            result = fn(key.secret)
        except ServiceError as err:
            key.last_error = f"{err.kind}: {err.message}"[:500]
            key.fail_count += 1
            if err.kind == "auth":
                key.status = ServiceKey.Status.DISABLED
            elif err.kind in ("rate_limit", "quota"):
                default = 60 if err.kind == "rate_limit" else 6 * 3600
                key.status = ServiceKey.Status.COOLDOWN
                key.cooldown_until = timezone.now() + timedelta(seconds=err.retry_after or default)
            else:
                key.save()
                raise
            key.save()
            tried.append(f"{key.label}:{err.kind}")
            continue
        key.last_used_at = timezone.now()
        key.calls_total += 1
        key.fail_count = 0
        if key.status == ServiceKey.Status.COOLDOWN:
            key.status = ServiceKey.Status.OK
        key.save()
        return result
    raise NoKeyAvailable(f"no usable {service} key (tried: {tried or 'none'})")
```

**`apps/services/clients.py`**

```python
"""Thin wrappers around Tavily and Firecrawl. Key rotation lives in with_service_key()."""

from dataclasses import dataclass

from firecrawl import Firecrawl
from firecrawl.v2.utils import error_handler as fe
from tavily import TavilyClient
from tavily import errors as te

from apps.services.keys import ServiceError, with_service_key


def _firecrawl_error(exc: Exception) -> ServiceError:
    msg = str(exc)[:300]
    if isinstance(exc, fe.RateLimitError):
        return ServiceError("rate_limit", msg)
    if isinstance(exc, fe.PaymentRequiredError):
        return ServiceError("quota", msg)
    if isinstance(exc, fe.UnauthorizedError):
        return ServiceError("auth", msg)
    if isinstance(exc, (fe.InternalServerError, fe.RequestTimeoutError)):
        return ServiceError("server", msg)
    return ServiceError("bad_request", msg)


def _tavily_error(exc: Exception) -> ServiceError:
    msg = str(exc)[:300]
    if isinstance(exc, te.UsageLimitExceededError):
        return ServiceError("quota", msg)
    if isinstance(exc, (te.InvalidAPIKeyError, te.ForbiddenError, te.MissingAPIKeyError)):
        return ServiceError("auth", msg)
    if isinstance(exc, te.TimeoutError):
        return ServiceError("server", msg)
    return ServiceError("bad_request", msg)


def _guard(fn, mapper):
    def wrapped(secret):
        try:
            return fn(secret)
        except ServiceError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise mapper(exc) from exc

    return wrapped


@dataclass
class ImageCandidate:
    title: str
    image_url: str
    width: int | None
    height: int | None
    page_url: str


def tavily_search(
    query: str, *, max_results: int = 5, depth: str = "basic", topic: str = "general"
) -> list[dict]:
    def call(secret):
        r = TavilyClient(api_key=secret).search(
            query, max_results=max_results, search_depth=depth, topic=topic
        )
        return [
            {
                "title": x.get("title", ""),
                "url": x["url"],
                "snippet": x.get("content", ""),
                "score": x.get("score"),
            }
            for x in r.get("results", [])
        ]

    return with_service_key("tavily", _guard(call, _tavily_error))


def firecrawl_web_search(query: str, *, limit: int = 5) -> list[dict]:
    def call(secret):
        r = Firecrawl(api_key=secret).search(query, limit=limit)
        return [
            {
                "title": getattr(x, "title", "") or "",
                "url": x.url,
                "snippet": getattr(x, "description", "") or "",
            }
            for x in (r.web or [])
        ]

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))


def firecrawl_image_search(query: str, *, limit: int = 8) -> list[ImageCandidate]:
    """Images come ONLY from Firecrawl (sources=['images']). Add 'imagesize:1920x1080' for HD."""

    def call(secret):
        r = Firecrawl(api_key=secret).search(query, sources=["images"], limit=limit)
        return [
            ImageCandidate(x.title or "", x.image_url, x.image_width, x.image_height, x.url or "")
            for x in (r.images or [])
            if x.image_url
        ]

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))


def firecrawl_scrape_markdown(url: str, *, only_main_content: bool = True) -> str:
    def call(secret):
        doc = Firecrawl(api_key=secret).scrape(
            url, formats=["markdown"], only_main_content=only_main_content
        )
        return doc.markdown or ""

    return with_service_key("firecrawl", _guard(call, _firecrawl_error))
```

**`apps/llm/structured.py`**

```python
"""Portable structured output: prompt for JSON, strip fences, validate, repair-retry.

Works on every provider (Gemini, DeepSeek, Claude via OpenAI SDK) because it does not rely on
provider-specific JSON modes.
"""

import json
import re

from pydantic import BaseModel, ValidationError

from apps.llm import router

FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


class StructuredOutputError(Exception):
    pass


def extract_json(text: str):
    text = FENCE.sub("", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")  # tolerate prose around the object
        if start == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def generate_model[T: BaseModel](
    profile: str, messages: list[dict], schema: type[T], *, retries: int = 2, generate=None, **kw
) -> T:
    generate = generate or router.generate
    spec = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    msgs = [
        *messages,
        {
            "role": "user",
            "content": f"Reply with ONLY one JSON object matching this JSON Schema, no prose:\n{spec}",
        },
    ]
    last = ""
    for _ in range(retries + 1):
        res = generate(profile, msgs, **kw)
        last = res.text
        try:
            return schema.model_validate(extract_json(res.text))
        except (json.JSONDecodeError, ValidationError) as exc:
            msgs = [
                *msgs,
                {"role": "assistant", "content": res.text},
                {
                    "role": "user",
                    "content": f"That was invalid: {str(exc)[:600]}\n"
                    "Fix it and reply with ONLY the corrected JSON.",
                },
            ]
    raise StructuredOutputError(f"no valid JSON after {retries + 1} tries; last: {last[:300]}")
```

**`apps/workflows/assets.py`**

```python
"""Image download + registry. Agents pass `asset_id`s around, never bytes or base64."""

import hashlib
import io
import ipaddress
import socket
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image, ImageOps, ImageStat

from apps.workflows.models import Asset

MAX_BYTES = 15 * 1024 * 1024
MAX_SIDE = 2400
ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class AssetError(Exception):
    """Message is shown to the model."""


def check_public_url(url: str, *, allow_private: bool = False) -> None:
    """SSRF guard: http(s) only, and the host must not resolve to a private address."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise AssetError("only http(s) image URLs are allowed")
    if allow_private:
        return
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise AssetError(f"cannot resolve host {u.hostname}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise AssetError("URL points to a non-public address")


def fetch_image_bytes(url: str, *, allow_private: bool = False) -> bytes:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; slidegen/1.0)", "Accept": "image/*"}
    with httpx.Client(timeout=20, follow_redirects=False, headers=headers) as client:
        for _ in range(4):  # follow up to 3 redirects, re-validating every hop
            check_public_url(url, allow_private=allow_private)
            with client.stream("GET", url) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code != 200:
                    raise AssetError(f"download failed: HTTP {r.status_code}")
                ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
                if ctype not in ALLOWED_MIME:
                    raise AssetError(f"not an image (content-type {ctype or 'unknown'})")
                buf = io.BytesIO()
                for chunk in r.iter_bytes():
                    buf.write(chunk)
                    if buf.tell() > MAX_BYTES:
                        raise AssetError("image too large")
                return buf.getvalue()
    raise AssetError("too many redirects")


def process_image(raw: bytes) -> tuple[bytes, str, int, int, dict]:
    """Verify, normalise orientation, cap size, re-encode. Returns bytes, ext, w, h, meta."""
    try:
        Image.open(io.BytesIO(raw)).verify()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
    except Exception as exc:  # noqa: BLE001
        raise AssetError("file is not a valid image") from exc
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    has_alpha = im.mode in ("RGBA", "LA", "P") and "transparency" in im.info or im.mode == "RGBA"
    out = io.BytesIO()
    if has_alpha:
        im.convert("RGBA").save(out, "PNG", optimize=True)
        ext = "png"
    else:
        im = im.convert("RGB")
        im.save(out, "JPEG", quality=88, optimize=True)
        ext = "jpg"
    rgb = im.convert("RGB")
    r, g, b = rgb.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    gray = rgb.convert("L")
    w, h = rgb.size
    third = max(h // 3, 1)
    meta = {
        "dominant_hex": f"#{r:02x}{g:02x}{b:02x}",
        "luminance": round(ImageStat.Stat(gray).mean[0] / 255, 3),
        "lum_top": round(ImageStat.Stat(gray.crop((0, 0, w, third))).mean[0] / 255, 3),
        "lum_bottom": round(ImageStat.Stat(gray.crop((0, h - third, w, h))).mean[0] / 255, 3),
    }
    return out.getvalue(), ext, w, h, meta


def register_image(
    run_id,
    root: Path,
    url: str,
    *,
    page_url: str = "",
    query: str = "",
    caption: str = "",
    alt: str = "",
    found_by: str = "",
    allow_private: bool = False,
) -> Asset:
    raw = fetch_image_bytes(url, allow_private=allow_private)
    data, ext, w, h, meta = process_image(raw)
    digest = hashlib.sha256(data).hexdigest()
    asset_id = f"img_{digest[:8]}"
    existing = Asset.objects.filter(run_id=run_id, asset_id=asset_id).first()
    if existing:
        return existing  # same picture found twice -> same id
    rel = f"assets/{asset_id}.{ext}"
    target = Path(root) / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return Asset.objects.create(
        run_id=run_id,
        asset_id=asset_id,
        path=rel,
        sha256=digest,
        mime="image/png" if ext == "png" else "image/jpeg",
        width=w,
        height=h,
        size_bytes=len(data),
        source_url=url,
        page_url=page_url,
        query=query,
        caption=caption,
        alt=alt,
        meta=meta,
        found_by=found_by,
    )


def image_data_url(path: Path, max_side: int = 1024) -> str:
    """Downscaled JPEG data URL for sending an image to a vision model (not for storage)."""
    import base64

    im = Image.open(path).convert("RGB")
    im.thumbnail((max_side, max_side))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
```

**`apps/workflows/tools_web.py`**

```python
"""Research/asset tools. Everything an agent gets back is short text; bytes never enter prompts."""

import json

from pydantic import BaseModel, Field

from apps.llm.structured import generate_model
from apps.services import clients
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import AssetError, register_image
from apps.workflows.events import emit


class SearchArgs(BaseModel):
    query: str
    max_results: int = Field(5, ge=1, le=10)


class ReadPageArgs(BaseModel):
    url: str
    goal: str = Field(description="What you need from this page; used to filter the content")


class ImageSearchArgs(BaseModel):
    query: str = Field(description='Concrete visual subject, e.g. "Tehran Milad Tower at night"')
    limit: int = Field(8, ge=3, le=12)


class AssetDownloadArgs(BaseModel):
    candidate_id: str = Field(description="id from image_search, like c3")
    caption: str = ""
    alt: str = ""


class PageDigest(BaseModel):
    relevant: bool
    summary: str
    facts: list[str] = []


def web_search(ctx: Ctx, a: SearchArgs):
    hits = clients.tavily_search(a.query, max_results=a.max_results)
    return ToolOutput(
        "\n".join(f"- {h['title']} | {h['url']}\n  {h['snippet'][:300]}" for h in hits)
        or "no results"
    )


def read_page(ctx: Ctx, a: ReadPageArgs):
    md = clients.firecrawl_scrape_markdown(a.url)
    if not md.strip():
        return ToolOutput("ERROR: page is empty or could not be read")
    digest = generate_model(
        "web_cleaner",
        [
            {
                "role": "system",
                "content": "You filter web pages. Keep only what serves the goal. "
                "Facts must be copied or tightly paraphrased, never invented.",
            },
            {"role": "user", "content": f"GOAL: {a.goal}\n\nPAGE (markdown):\n{md[:60_000]}"},
        ],
        PageDigest,
        run_id=ctx.run_id,
        agent=ctx.agent,
    )
    emit(ctx.run_id, "page", agent=ctx.agent, url=a.url, chars=len(md), relevant=digest.relevant)
    return ToolOutput(json.dumps(digest.model_dump(), ensure_ascii=False))


def image_search(ctx: Ctx, a: ImageSearchArgs):
    cands = clients.firecrawl_image_search(a.query, limit=a.limit)
    store = ctx.extra.setdefault("candidates", {})
    lines = []
    for c in cands:
        cid = f"c{len(store) + 1}"
        store[cid] = {**c.__dict__, "query": a.query}
        lines.append(f"{cid}: {c.title[:80]!r} {c.width}x{c.height} from {c.page_url[:80]}")
    return ToolOutput("\n".join(lines) or "no images found; try a different query")


def asset_download(ctx: Ctx, a: AssetDownloadArgs):
    cand = ctx.extra.get("candidates", {}).get(a.candidate_id)
    if not cand:
        return ToolOutput(f"ERROR: unknown candidate {a.candidate_id}. Call image_search first.")
    try:
        asset = register_image(
            ctx.run_id,
            ctx.workspace.root,
            cand["image_url"],
            page_url=cand["page_url"],
            query=cand["query"],
            caption=a.caption or cand["title"],
            alt=a.alt,
            found_by=ctx.agent,
        )
    except AssetError as exc:
        return ToolOutput(f"ERROR: {exc}. Pick another candidate.")
    emit(ctx.run_id, "asset", agent=ctx.agent, **asset.brief())
    return ToolOutput(json.dumps(asset.brief(), ensure_ascii=False))


WEB_TOOLS = [
    ToolSpec(
        "web_search",
        "Search the web (Tavily). Returns titles, URLs, snippets.",
        SearchArgs,
        web_search,
    ),
    ToolSpec(
        "read_page",
        "Read one URL; returns a goal-filtered digest, not the raw page.",
        ReadPageArgs,
        read_page,
    ),
]
IMAGE_TOOLS = [
    ToolSpec(
        "image_search",
        "Find candidate images via Firecrawl. Returns ids, NOT pixels.",
        ImageSearchArgs,
        image_search,
    ),
    ToolSpec(
        "asset_download",
        "Download a candidate into the job; returns its asset_id and "
        "metadata (size, aspect, dominant color, brightness).",
        AssetDownloadArgs,
        asset_download,
    ),
]
```

**`apps/workflows/tools_media.py`**

```python
"""Seeing images: `look` (text answer from a vision model) and `view_image` (pixels, one turn)."""

from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError


class LookArgs(BaseModel):
    target: str = Field(description="asset_id (img_xxxx) or a render path (renders/...png)")
    question: str = Field(description="What you want to know about the image")


class ViewArgs(BaseModel):
    target: str


def resolve_image(ctx: Ctx, target: str):
    if target.startswith("img_"):
        asset = Asset.objects.filter(run_id=ctx.run_id, asset_id=target).first()
        if not asset:
            raise WorkspaceError(f"unknown asset {target}")
        return ctx.workspace.root / asset.path
    if not target.startswith(("renders/", "assets/")):
        raise WorkspaceError("target must be an asset_id or a path under renders/ or assets/")
    path = (ctx.workspace.root / target).resolve()
    if not path.is_relative_to(ctx.workspace.root) or not path.is_file():
        raise WorkspaceError(f"not found: {target}")
    return path


def look(ctx: Ctx, a: LookArgs):
    img = resolve_image(ctx, a.target)
    generate = ctx.extra.get("generate", router.generate)
    res = generate(
        "vision",
        [
            {"role": "system", "content": "Answer about the image briefly and concretely."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": a.question},
                    {"type": "image_url", "image_url": {"url": image_data_url(img)}},
                ],
            },
        ],
        run_id=ctx.run_id,
        agent=f"{ctx.agent}:look",
    )
    return ToolOutput(res.text)


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look", "Ask a vision model a question about an image. Cheap, text only.", LookArgs, look
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays in context for ONE turn.",
    ViewArgs,
    view_image,
)
```

### workflow پیدا کردن عکس
**`apps/workflows/image_finder.py`**

```python
"""Image finder workflow (standalone + reusable): query -> Firecrawl image search -> rank ->
safe download -> vision pick. Images come ONLY from Firecrawl.

Deterministic pipeline (not a free-roaming agent), so cost and behaviour are predictable:
  1. expand   one cheap LLM call turns the need into 2-3 search queries (EN + original language)
  2. search   Firecrawl image search for every query (key rotation via ServiceKey)
  3. rank     drop tiny/duplicate images, prefer size and an aspect ratio that fits the purpose
  4. download top-K through register_image (SSRF guard, size cap, Pillow, dedupe) -> asset_id
  5. choose   ONE vision call looks at a numbered contact sheet of the K images and picks the best
              (or rejects all). If vision is unavailable we fall back to the top-ranked image.
Used standalone (workflow 'image_finder') or as a subgraph node of any bigger graph.
"""

import math
import operator
from functools import wraps
from pathlib import Path
from typing import Annotated, Literal, TypedDict

from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send
from PIL import Image, ImageDraw
from pydantic import BaseModel, Field

from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError, generate_model
from apps.services import clients
from apps.services.keys import NoKeyAvailable, ServiceError
from apps.workflows import runner
from apps.workflows.assets import AssetError, image_data_url, register_image
from apps.workflows.events import emit
from apps.workflows.registry import register

MIN_SIDE = 600  # px; smaller images look bad on a 1080-wide slide
TARGET_ASPECT = {"hero": 1.5, "inline": 1.3}
EXPAND = (
    "You write web image-search queries. Given a visual need, return 2-3 queries: the first "
    "in English (most reliable for image search), the second in the need's own language, "
    "the third more specific (place, object, angle). Short, concrete, no quotes."
)
PICK = (
    "You choose a photo for a slide. The image is a contact sheet of numbered candidates. "
    "Pick the number that best matches the need: correct subject, sharp, no watermark, no text "
    "overlay, no collage/screenshot. best=0 if none is acceptable."
)


class Need(BaseModel):
    key: str  # usually the scene id
    query: str
    purpose: Literal["hero", "background", "inline"] = "hero"


class QueryPlan(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=4)


class Pick(BaseModel):
    best: int = Field(ge=0, description="1-based index on the sheet, 0 = none acceptable")
    reason: str = ""


# ------------------------------------------------------------------ pure helpers
def target_aspect(purpose: str, canvas: dict | None) -> float:
    if purpose == "background" and canvas and canvas.get("height"):
        return canvas["width"] / canvas["height"]
    return TARGET_ASPECT.get(purpose, 1.5)


def score(c, purpose: str, canvas: dict | None) -> float | None:
    """None = reject. Higher is better. Unknown dimensions are allowed but ranked low."""
    if not c.width or not c.height:
        return -0.5
    if min(c.width, c.height) < MIN_SIDE:
        return None
    aspect = c.width / c.height
    return min(c.width, 2400) / 2400 - 0.6 * abs(math.log(aspect / target_aspect(purpose, canvas)))


def rank(cands: list, purpose: str, canvas: dict | None, limit: int = 4) -> list:
    seen, scored = set(), []
    for c in cands:
        if c.image_url in seen:
            continue
        seen.add(c.image_url)
        s = score(c, purpose, canvas)
        if s is not None:
            scored.append((s, c))
    scored.sort(key=lambda t: -t[0])  # stable: equal scores keep search order
    return [c for _, c in scored[:limit]]


def numbered_sheet(paths: list[Path], out: Path, cell: int = 420) -> Path:
    """Contact sheet with a big number on each thumbnail, for ONE vision call."""
    cols = min(3, len(paths))
    rows = -(-len(paths) // cols)
    sheet = Image.new("RGB", (cols * (cell + 10) + 10, rows * (cell + 10) + 10), "#1a1a1a")
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell, cell))
        x, y = 10 + (i % cols) * (cell + 10), 10 + (i // cols) * (cell + 10)
        sheet.paste(im, (x, y))
        draw.rectangle((x, y, x + 56, y + 56), fill="#000000")
        draw.text((x + 8, y + 4), str(i + 1), fill="#ffffff", font_size=44)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=85)
    return out


# ------------------------------------------------------------------ pipeline steps
def expand_queries(need: Need, run_id) -> list[str]:
    try:
        plan = generate_model(
            "image_query",
            [
                {"role": "system", "content": EXPAND},
                {"role": "user", "content": f"Need ({need.purpose}): {need.query}"},
            ],
            QueryPlan,
            run_id=run_id,
            agent=f"image_finder:{need.key}",
        )
        qs = [q.strip() for q in plan.queries if q.strip()]
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        qs = []
    return list(dict.fromkeys([need.query, *qs]))[:4]  # the original wording is always tried


def gather(queries: list[str], per_query: int = 8) -> tuple[list, list[str]]:
    found, errors = [], []
    for q in queries:
        try:
            found += clients.firecrawl_image_search(q, limit=per_query)
        except (NoKeyAvailable, ServiceError) as exc:
            errors.append(f"{q!r}: {exc}"[:200])
    return found, errors


def choose(
    need: Need, assets: list, root: Path, run_id, verify: bool
) -> tuple[object | None, bool, str]:
    """-> (asset or None, verified, reason)."""
    if not verify:
        return assets[0], False, "vision check disabled"
    sheet = numbered_sheet(
        [root / a.path for a in assets], root / "renders" / "finder" / f"{need.key}.jpg"
    )
    emit(run_id, "render", agent="image_finder", path=sheet.relative_to(root).as_posix(), issues=[])
    try:
        pick = generate_model(
            "vision",
            [
                {"role": "system", "content": PICK},
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Need ({need.purpose}): {need.query}\nCandidates: 1..{len(assets)}",
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": image_data_url(sheet, max_side=1400)},
                        },
                    ],
                },
            ],
            Pick,
            run_id=run_id,
            agent=f"image_finder:{need.key}",
        )
    except (AllAttemptsFailed, LLMError, StructuredOutputError):
        return assets[0], False, "vision unavailable: used the top-ranked image"
    if pick.best == 0 or pick.best > len(assets):
        return None, True, f"vision rejected all candidates: {pick.reason}"
    return assets[pick.best - 1], True, pick.reason


def find_one(
    need: Need,
    *,
    run_id,
    root: Path,
    canvas: dict | None = None,
    max_candidates: int = 4,
    verify: bool = True,
) -> dict:
    report = {
        "key": need.key,
        "status": "ok",
        "asset_id": None,
        "alternates": [],
        "verified": False,
        "reason": "",
        "queries": [],
        "candidates": 0,
        "downloaded": 0,
        "problems": [],
    }
    report["queries"] = expand_queries(need, run_id)
    cands, errors = gather(report["queries"])
    report["candidates"], report["problems"] = len(cands), errors
    ranked = rank(cands, need.purpose, canvas, max_candidates)
    if not ranked:
        report["status"] = "none_found"
        return report

    assets = []
    for c in ranked:
        try:
            a = register_image(
                run_id,
                root,
                c.image_url,
                page_url=c.page_url,
                query=need.query,
                caption=c.title,
                found_by=f"image_finder:{need.key}",
            )
        except AssetError as exc:
            report["problems"].append(f"{c.image_url[:80]}: {exc}")
            continue
        if a.asset_id not in [x.asset_id for x in assets]:
            assets.append(a)
    report["downloaded"] = len(assets)
    if not assets:
        report["status"] = "download_failed"
        return report

    best, report["verified"], report["reason"] = choose(need, assets, root, run_id, verify)
    for a in assets:
        emit(
            run_id,
            "asset",
            agent="image_finder",
            chosen=bool(best and a.pk == best.pk),
            **a.brief(),
        )
    if best is None:
        report["status"] = "rejected"
        return report
    report["asset_id"] = best.asset_id
    report["alternates"] = [a.asset_id for a in assets if a.pk != best.pk]
    return report


# ------------------------------------------------------------------ graph (subgraph-friendly)
def merge_asset_maps(a: dict, b: dict) -> dict:
    """key -> [asset_id]; parallel finders append, nothing is overwritten."""
    out = {k: list(v) for k, v in (a or {}).items()}
    for k, v in (b or {}).items():
        out[k] = out.get(k, []) + [x for x in v if x not in out.get(k, [])]
    return out


class FState(TypedDict, total=False):
    needs: list[dict]  # [{key, query, purpose}]
    canvas: dict
    assets: Annotated[dict, merge_asset_maps]  # key -> [asset_id]
    find_reports: Annotated[list[dict], operator.add]
    result: dict  # only set when the graph runs standalone


def _node(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _fan(state: FState):
    needs = state.get("needs") or []
    if not needs:
        return END
    return [Send("find_one", {"need": n, "canvas": state.get("canvas") or {}}) for n in needs]


@_node
def _find_one(payload: dict, config):
    run_id = config["configurable"]["run_id"]
    report = find_one(
        Need.model_validate(payload["need"]),
        run_id=run_id,
        root=runner.workspace_root(run_id),
        canvas=payload["canvas"],
    )
    emit(run_id, "find", agent="image_finder", **report)
    return {
        "assets": {report["key"]: [report["asset_id"]] if report["asset_id"] else []},
        "find_reports": [report],
    }


def _finish(state: FState):
    return {"result": {"assets": state.get("assets", {}), "reports": state.get("find_reports", [])}}


def build_graph(checkpointer=None, standalone: bool = False):
    g = StateGraph(FState)
    g.add_node("find_one", _find_one)
    g.add_conditional_edges(START, _fan, ["find_one", END])
    if standalone:
        g.add_node("finish", _finish)
        g.add_edge("find_one", "finish")
        g.add_edge("finish", END)
    else:  # as a subgraph the parent owns `result`
        g.add_edge("find_one", END)
    return g.compile(checkpointer=checkpointer)


register("image_finder")(lambda checkpointer: build_graph(checkpointer, standalone=True))
```

### تست‌ها
**`tests/test_service_keys.py`**

```python
import pytest

from apps.services.keys import NoKeyAvailable, ServiceError, with_service_key
from apps.services.models import ServiceKey

pytestmark = pytest.mark.django_db


def test_rotation_and_cooldown():
    ServiceKey.objects.create(service="firecrawl", label="a", secret="sa", priority=1)
    ServiceKey.objects.create(service="firecrawl", label="b", secret="sb", priority=2)
    used = []

    def fn(secret):
        used.append(secret)
        if secret == "sa":
            raise ServiceError("quota", "credits exhausted")
        return "ok"

    assert with_service_key("firecrawl", fn) == "ok"
    assert used == ["sa", "sb"]
    assert ServiceKey.objects.get(label="a").status == "cooldown"
    used.clear()
    assert with_service_key("firecrawl", fn) == "ok"
    assert used == ["sb"]  # a is cooling down


def test_no_key_and_bad_request_passthrough():
    with pytest.raises(NoKeyAvailable):
        with_service_key("tavily", lambda s: 1)
    ServiceKey.objects.create(service="tavily", label="t", secret="st")
    with pytest.raises(ServiceError):
        with_service_key(
            "tavily", lambda s: (_ for _ in ()).throw(ServiceError("bad_request", "x"))
        )
```

**`tests/test_assets.py`**

```python
import functools
import http.server
import io
import threading

import pytest
from PIL import Image

from apps.workflows.assets import AssetError, check_public_url, register_image
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db


@pytest.fixture
def server(tmp_path):
    im = Image.new("RGB", (3000, 1500), (200, 30, 30))
    im.save(tmp_path / "big.png")
    (tmp_path / "fake.jpg").write_bytes(b"not an image")
    buf = io.BytesIO()
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(buf, "PNG")
    (tmp_path / "alpha.png").write_bytes(buf.getvalue())
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(tmp_path))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_register_downloads_resizes_and_dedupes(server, tmp_path):
    run = Run.objects.create(workflow="t")
    a = register_image(
        run.id,
        tmp_path / "job",
        f"{server}/big.png",
        query="q",
        found_by="assets",
        allow_private=True,
    )
    assert a.asset_id.startswith("img_") and a.width == 2400 and a.height == 1200
    assert (tmp_path / "job" / a.path).exists() and a.path.endswith(".jpg")
    assert a.meta["dominant_hex"].startswith("#c") and 0 < a.meta["luminance"] < 1
    assert a.brief()["aspect"] == 2.0
    b = register_image(run.id, tmp_path / "job", f"{server}/big.png", allow_private=True)
    assert b.pk == a.pk  # same image -> same asset id


def test_alpha_png_kept_as_png(server, tmp_path):
    run = Run.objects.create(workflow="t")
    a = register_image(run.id, tmp_path / "j", f"{server}/alpha.png", allow_private=True)
    assert a.path.endswith(".png")


def test_rejects_non_images_and_private_hosts(server, tmp_path):
    run = Run.objects.create(workflow="t")
    with pytest.raises(AssetError):
        register_image(run.id, tmp_path / "j", f"{server}/fake.jpg", allow_private=True)
    with pytest.raises(AssetError, match="non-public"):
        register_image(run.id, tmp_path / "j", f"{server}/big.png")  # loopback blocked by default
    for bad in ["file:///etc/passwd", "ftp://x/y.png", "http://169.254.169.254/latest/meta-data"]:
        with pytest.raises(AssetError):
            check_public_url(bad)
```

**`tests/test_web_tools.py`**

```python
import json
from types import SimpleNamespace

import pytest
from PIL import Image

from apps.llm.structured import StructuredOutputError, extract_json, generate_model
from apps.llm.types import ChatResult
from apps.services import clients
from apps.services.keys import NoKeyAvailable
from apps.services.models import ServiceKey
from apps.workflows import tools_media, tools_web
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


def fake_gen(*outputs):
    seq = list(outputs)
    return lambda profile, messages, **kw: ChatResult(text=seq.pop(0))


def test_extract_json_and_repair_loop():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": 2} hope it helps') == {"a": 2}
    out = generate_model(
        "x",
        [{"role": "user", "content": "hi"}],
        tools_web.PageDigest,
        generate=fake_gen("not json", '{"relevant": true, "summary": "s"}'),
    )
    assert out.relevant and out.facts == []
    with pytest.raises(StructuredOutputError):
        generate_model("x", [], tools_web.PageDigest, retries=1, generate=fake_gen("no", "no"))


def test_firecrawl_image_search_rotates_keys(monkeypatch):
    ServiceKey.objects.create(service="firecrawl", label="a", secret="sa", priority=1)
    ServiceKey.objects.create(service="firecrawl", label="b", secret="sb", priority=2)
    from firecrawl.v2.utils import error_handler as fe

    class FakeFC:
        def __init__(self, api_key):
            self.key = api_key

        def search(self, query, sources=None, limit=None):
            if self.key == "sa":
                raise fe.PaymentRequiredError("no credits", 402)
            img = SimpleNamespace(
                title="Tower",
                image_url="http://i/x.jpg",
                image_width=1920,
                image_height=1080,
                url="http://page",
            )
            return SimpleNamespace(images=[img], web=None)

    monkeypatch.setattr(clients, "Firecrawl", FakeFC)
    c = clients.firecrawl_image_search("milad tower", limit=3)
    assert c[0].image_url == "http://i/x.jpg" and c[0].width == 1920
    assert ServiceKey.objects.get(label="a").status == "cooldown"
    ServiceKey.objects.update(status="disabled")
    with pytest.raises(NoKeyAvailable):
        clients.firecrawl_image_search("x")


def make_ctx(tmp_path):
    run = Run.objects.create(workflow="t")
    return Ctx(run.id, "assets", Workspace(tmp_path / "job", SCOPES["assets"]))


def test_image_search_then_download_returns_ids_not_bytes(monkeypatch, tmp_path):
    ctx = make_ctx(tmp_path)
    cand = clients.ImageCandidate("Tower", "http://i/x.jpg", 1920, 1080, "http://page")
    monkeypatch.setattr(clients, "firecrawl_image_search", lambda q, limit: [cand])
    out = tools_web.image_search(ctx, tools_web.ImageSearchArgs(query="tower"))
    assert out.text.startswith("c1:") and "http" in out.text and not out.images
    bad = tools_web.asset_download(ctx, tools_web.AssetDownloadArgs(candidate_id="c9"))
    assert bad.text.startswith("ERROR")

    def fake_register(run_id, root, url, **kw):
        return Asset.objects.create(
            run_id=run_id,
            asset_id="img_deadbeef",
            path="assets/img_deadbeef.jpg",
            sha256="x",
            mime="image/jpeg",
            width=1920,
            height=1080,
            size_bytes=1,
            source_url=url,
            meta={"luminance": 0.4},
        )

    monkeypatch.setattr(tools_web, "register_image", fake_register)
    out = tools_web.asset_download(ctx, tools_web.AssetDownloadArgs(candidate_id="c1", alt="tower"))
    brief = json.loads(out.text)
    assert (
        brief["asset_id"] == "img_deadbeef"
        and brief["aspect"] == 1.778
        and brief["luminance"] == 0.4
    )


def test_look_and_view(tmp_path):
    ctx = make_ctx(tmp_path)
    p = ctx.workspace.root / "assets" / "img_1.jpg"
    p.parent.mkdir(parents=True)
    Image.new("RGB", (64, 64), "blue").save(p)
    Asset.objects.create(
        run_id=ctx.run_id,
        asset_id="img_1",
        path="assets/img_1.jpg",
        sha256="s",
        mime="image/jpeg",
        width=64,
        height=64,
        size_bytes=1,
        source_url="http://x",
    )
    seen = {}

    def gen(profile, messages, **kw):
        seen["profile"], seen["messages"] = profile, messages
        return ChatResult(text="a blue square")

    ctx.extra["generate"] = gen
    out = tools_media.look(ctx, tools_media.LookArgs(target="img_1", question="what color?"))
    assert out.text == "a blue square" and seen["profile"] == "vision"
    assert seen["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg")
    assert tools_media.view_image(ctx, tools_media.ViewArgs(target="img_1")).images == [p]
    with pytest.raises(WorkspaceError):
        tools_media.resolve_image(ctx, "../../etc/passwd")
```

**`tests/test_image_finder.py`**

```python
import json

import pytest
from PIL import Image

from apps.llm.errors import LLMError
from apps.llm.types import ChatResult
from apps.services import clients
from apps.services.keys import NoKeyAvailable
from apps.workflows import image_finder as f
from apps.workflows import runner
from apps.workflows.assets import AssetError
from apps.workflows.models import Asset, Run

C = clients.ImageCandidate


def test_rank_filters_small_dedupes_and_prefers_fit():
    cands = [
        C("tiny", "u1", 300, 200, "p"),
        C("ok-wide", "u2", 1600, 900, "p"),
        C("ok-43", "u3", 1600, 1200, "p"),
        C("dup", "u3", 1600, 1200, "p"),
        C("unknown", "u4", None, None, "p"),
        C("panorama", "u5", 3000, 700, "p"),
    ]
    out = f.rank(cands, "hero", None, limit=4)
    assert [c.title for c in out][:2] == ["ok-43", "ok-wide"]  # closest to 1.5:1 first
    assert "tiny" not in [c.title for c in out] and [c.title for c in out].count("dup") == 0
    assert out[-1].title in ("unknown", "panorama")  # allowed, but last
    portrait = f.rank(
        [C("land", "a", 1600, 900, "p"), C("port", "b", 1080, 1350, "p")],
        "background",
        {"width": 1080, "height": 1350},
    )
    assert portrait[0].title == "port"  # backgrounds follow the canvas aspect


def test_numbered_sheet(tmp_path):
    paths = []
    for i, color in enumerate(["red", "green", "blue"]):
        p = tmp_path / f"{i}.jpg"
        Image.new("RGB", (800, 600), color).save(p)
        paths.append(p)
    out = f.numbered_sheet(paths, tmp_path / "r" / "sheet.jpg")
    assert out.exists() and Image.open(out).width > 800


def test_merge_asset_maps_appends_without_duplicates():
    assert f.merge_asset_maps({"s1": ["a"]}, {"s1": ["a", "b"], "s2": []}) == {
        "s1": ["a", "b"],
        "s2": [],
    }


# ---------------------------------------------------------------- fakes
class Env:
    def __init__(self, monkeypatch, tmp_path):
        self.root = tmp_path / "job"
        self.llm_calls, self.search_calls = [], []
        self.plan = {"queries": ["Milad Tower Tehran", "برج میلاد"]}
        self.pick = {"best": 1, "reason": "clear"}
        self.llm_error = None
        self.cands = [
            C("a", "http://i/a.jpg", 1600, 1200, "http://p/a"),
            C("b", "http://i/b.jpg", 1800, 1000, "http://p/b"),
        ]
        self.bad_urls = set()
        monkeypatch.setattr("apps.llm.router.generate", self.generate)
        monkeypatch.setattr(clients, "firecrawl_image_search", self.search)
        monkeypatch.setattr(f, "register_image", self.register)

    def generate(self, profile, messages, **kw):
        last = messages[-1]["content"]
        n_img = sum(
            1
            for m in messages
            if isinstance(m["content"], list)
            for p in m["content"]
            if p["type"] == "image_url"
        )
        self.llm_calls.append((profile, n_img))
        if self.llm_error and profile == self.llm_error[0]:
            raise self.llm_error[1]
        body = self.plan if "QueryPlan" in last else self.pick
        return ChatResult(text=json.dumps(body))

    def search(self, q, limit=8):
        self.search_calls.append(q)
        return list(self.cands)

    def register(self, run_id, root, url, **kw):
        if url in self.bad_urls:
            raise AssetError("not an image")
        name = "img_" + url.rsplit("/", 1)[1].split(".")[0] * 4
        (root / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 120), "#445566").save(root / "assets" / f"{name}.jpg")
        a, _ = Asset.objects.get_or_create(
            run_id=run_id,
            asset_id=name,
            defaults=dict(
                path=f"assets/{name}.jpg",
                sha256=name,
                mime="image/jpeg",
                width=1600,
                height=1200,
                size_bytes=1,
                source_url=url,
                page_url=kw.get("page_url", ""),
                meta={"luminance": 0.4},
            ),
        )
        return a


@pytest.fixture
def env(monkeypatch, tmp_path):
    return Env(monkeypatch, tmp_path)


def need(**kw):
    return f.Need(key="s1", query="برج میلاد تهران", purpose="hero", **kw)


@pytest.mark.django_db
def test_happy_path_one_text_call_one_vision_call_with_one_sheet(env):
    run = Run.objects.create(workflow="t")
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["status"] == "ok" and rep["verified"] and rep["asset_id"].startswith("img_")
    assert len(rep["alternates"]) == 1 and rep["downloaded"] == 2
    # original wording is searched too (FA + EN + the expanded ones)
    assert env.search_calls[0] == "برج میلاد تهران" and "Milad Tower Tehran" in env.search_calls
    # pixels reach a model exactly once: ONE numbered sheet inside the vision call, nowhere else
    assert env.llm_calls == [("image_query", 0), ("vision", 1)]
    assert (env.root / "renders" / "finder" / "s1.jpg").exists()


@pytest.mark.django_db
def test_vision_picks_second_and_can_reject_all(env):
    run = Run.objects.create(workflow="t")
    env.pick = {"best": 2, "reason": "sharper"}
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    first = f.find_one(
        need(), run_id=run.id, root=env.root
    )  # same run, same images: ids are stable
    assert rep["asset_id"] == first["asset_id"] and rep["alternates"] != [rep["asset_id"]]
    env.pick = {"best": 0, "reason": "watermarks"}
    rej = f.find_one(need(), run_id=run.id, root=env.root)
    assert rej["status"] == "rejected" and rej["asset_id"] is None and "watermarks" in rej["reason"]


@pytest.mark.django_db
def test_degrades_gracefully(env):
    run = Run.objects.create(workflow="t")
    env.llm_error = ("image_query", LLMError("overloaded", "x", status=503))
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert (
        rep["queries"] == ["برج میلاد تهران"] and rep["status"] == "ok"
    )  # still searches the original query
    env.llm_error = ("vision", LLMError("overloaded", "x", status=503))
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert (
        rep["status"] == "ok" and rep["verified"] is False and "vision unavailable" in rep["reason"]
    )
    env.bad_urls = {"http://i/a.jpg"}
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["downloaded"] == 1 and any("not an image" in p for p in rep["problems"])
    env.bad_urls = {"http://i/a.jpg", "http://i/b.jpg"}
    assert f.find_one(need(), run_id=run.id, root=env.root)["status"] == "download_failed"
    env.cands = []
    assert f.find_one(need(), run_id=run.id, root=env.root)["status"] == "none_found"


@pytest.mark.django_db
def test_search_key_exhaustion_is_reported_not_raised(env, monkeypatch):
    run = Run.objects.create(workflow="t")

    def boom(q, limit=8):
        raise NoKeyAvailable("no usable firecrawl key (tried: a:quota)")

    monkeypatch.setattr(clients, "firecrawl_image_search", boom)
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["status"] == "none_found" and "no usable firecrawl key" in rep["problems"][0]


@pytest.mark.django_db(transaction=True)
def test_standalone_workflow_parallel_needs(env, settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    run = Run.objects.create(
        workflow="image_finder",
        input={
            "needs": [
                {"key": "s1", "query": "tower", "purpose": "hero"},
                {"key": "s2", "query": "bridge", "purpose": "inline"},
            ]
        },
    )
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert set(run.output["assets"]) == {"s1", "s2"} and all(
        len(v) == 1 for v in run.output["assets"].values()
    )
    assert {r["key"] for r in run.output["reports"]} == {"s1", "s2"}
    empty = Run.objects.create(workflow="image_finder", input={"needs": []})
    runner.execute(empty.id)
    empty.refresh_from_db()
    assert empty.status == "done", empty.error
```

## معیار پذیرش
- [ ] سه فایل تست سبز (از جمله SSRF: `file://`، `ftp://`، `169.254.169.254`، و loopback رد می‌شوند).
- [ ] `test_image_finder.py` سبز: رتبه‌بندی، تحمل شکست (LLM، vision، دانلود، نبودن کلید)، و اینکه پیکسل **فقط یک‌بار** (contact sheet در تماس vision) به مدل می‌رسد.
- [ ] **روی ماشین خودت:** `workflow=image_finder` را با `{"needs":[{"key":"t","query":"برج میلاد تهران","purpose":"hero"}]}` از پنل اجرا کن؛ کاندیداها، sheet و انتخاب مدل در تایم‌لاین دیده شود.
- [ ] **روی ماشین خودت:** با کلید واقعی Firecrawl، `image_search('Milad Tower Tehran')` کاندیدا برگرداند و `asset_download` فایل را در `media/jobs/<run>/assets/` بسازد. شکل پاسخ `search(..., sources=['images'])` در SDK 4.59 با mock تست شده، نه با سرویس واقعی.
- [ ] **روی ماشین خودت:** `read_page` روی یک مقاله‌ی واقعی digest درست بدهد و `web_cleaner` (با زنجیره‌ی Gemini → DeepSeek) کار کند.
- [ ] در پنل، رویداد `asset` تصویر بندانگشتی و فراداده را نشان می‌دهد.

## دام‌ها
- Firecrawl SDK خطاها را با کلاس‌هایی مثل `RateLimitError` و `PaymentRequiredError` می‌دهد؛ نگاشت آن‌ها در `clients.py` است.
- بررسی DNS قبل از اتصال همچنان تا حدی TOCTOU (DNS rebinding) دارد؛ برای استفاده‌ی عمومی باید اتصال به IP resolve‌شده pin شود. برای ابزار شخصی کافی است.
- تصاویر وب حق مالکیت دارند: `source_url` و `page_url` در `Asset` و `manifest.json` ذخیره می‌شوند تا ارجاع بدهی.
