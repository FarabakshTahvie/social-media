# فاز ۳۲ — بینایی چندتصویری: یک سوال، چند عکس، جواب برای هر عکس با شناسه‌ی خودش (و مقایسه)

**هدف:** ایجنت‌ها بتوانند **چند عکس را با یک سوال** به مدل بینایی بدهند و جواب را **برای هر عکس جدا و با شناسه‌ی همان عکس** بگیرند، بی‌آنکه مدل بینایی عکس‌ها را قاطی کند. دو کاربرد اصلی:

- **پیدا کردن:** ایجنت تصویر چند کاندیدا دارد و می‌پرسد «کدام‌یک درخت دارد؟». جواب: `img_b: YES`، `img_a: NO`، `img_c: NO` و یک خط جمع‌بندی `YES: img_b`.
- **مقایسه:** Orchestrator می‌خواهد تفاوت دو اسلاید را بداند («ضخامت خط جداکننده، شعاع کارت‌ها»). جواب: برای هر جزئیات، مقدارش در هر اسلاید و فهرست چیزهای یکسان.

**پیش‌نیاز:** فازهای ۰ تا ۳۱ سبز (`339 passed, 1 pre-existing failed` طبق `STATUS.md`).
**وضعیت سند:** مرجع، اجرا نشده. بدون migration و بدون وابستگی تازه. اگر کد مرجع با کد واقعی نخواند، رفتار توصیف‌شده و تست‌ها معیارند.

## چرا این فاز لازم است (وضع فعلی)

| ابزار | امروز چه می‌کند | کمبود |
| --- | --- | --- |
| `look` | **یک** عکس، یک سوال، جواب متن آزاد | نمی‌شود چند کاندیدا را با یک سوال سنجید؛ برای ۴ عکس ۴ تماس لازم است و جواب‌ها قابل‌مقایسه نیستند. روی SVG لوگو با خطای PIL می‌شکند (system fault). |
| `look_slide` (Orchestrator) | تا ۸ اسلاید، یک سوال، متن آزاد با «یک خط برای هر اسلاید» | آدرس‌دهی فقط به خوش‌رفتاری مدل وابسته است؛ جوابِ ناقص یا قاطی را کسی نمی‌گیرد. مقایسه (چه چیزی فرق دارد) ندارد؛ فقط «برای هر اسلاید جدا». |
| `ask_vision` | چند عکس را با خط متنی `image: <name>` پیش از هر عکس می‌فرستد | برچسب فقط متن است؛ اگر مدل ترتیب و برچسب را قاطی کند راهی برای فهمیدن نیست. |
| `compare_images` (ایجنت تصویر) | یک شیت شماره‌دار برای **چشم خود ایجنت** | ایجنت باید خودش بیند و بقیه‌ی قضاوت با اوست؛ جواب متنی ذخیره‌شده نیست. |

## چهار لایه‌ی آدرس‌دهی (ایده‌ی اصلی این فاز)

مدل بینایی وقتی چند عکس می‌بیند، بیشتر از همه در «کدام عکس کدام بود» اشتباه می‌کند. پس به یک راه تکیه نمی‌کنیم:

1. **خط متنی پیش از هر عکس:** `image 2 of 3 - ID: img_b` (مثل قبل).
2. **شناسه روی خود پیکسل‌ها:** بالای هر عکس یک **نوار تیره** می‌چسبد که `#2  img_b` را با خط سفید دارد. نوار **بالای عکس اضافه می‌شود** و چیزی از عکس را نمی‌پوشاند. برچسب جزئی از تصویر است و حتی اگر provider پیام را بازچینی کند یا مدل متن‌ها را گم کند، همراه عکس می‌ماند. (این همان «ایده‌ی بهتر» از کد صرف است.)
3. **مجموعه‌ی بسته‌ی شناسه‌ها در پرامپت و جواب JSON:** مدل موظف است برای هر شناسه یک ردیف بدهد (`id`، `verdict`، `detail`) و فقط شناسه‌های داده‌شده مجازند.
4. **اعتبارسنجی در کد:** شناسه‌ی ناشناخته رد می‌شود و شناسه‌ی جاافتاده یک بار با پیام روشن دوباره پرسیده می‌شود (حلقه‌ی ترمیم `generate_model`). متنی که ایجنت می‌خواند را **کد از روی JSON می‌سازد** (نه مدل): ردیف هر شناسه، ترتیب ورودی، خط‌های `YES:`/`NO:`. مدل نمی‌تواند جواب یک عکس را به عکس دیگر بچسباند و ایجنت هم نمی‌تواند چیزی را اشتباه بخواند.

به‌علاوه شناسه‌ی داخل جواب با تلورانس پذیرفته می‌شود (`#2`، `2`، `image: img_b`، `IMG_B`).

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{tools_media,orchestrator_chat,prompts}.py`
   - `apps/workflows/{agent_loop,image_agent,builders}.py` (فقط خواندن، برای دیدن اینکه `LOOK_TOOL` کجا استفاده می‌شود)
   - `apps/llm/structured.py`، `apps/panel/labels.py`
   - `tests/agent_fakes.py`
   - `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`
   - از تست‌های قدیمی فقط آن‌هایی که شکست خوردند (فهرست محتمل در بخش ۷).
2. **فایل تازه فقط این‌ها:** `apps/workflows/vision_multi.py`، `tests/test_vision_multi.py`، `tests/test_look_tools.py`.
3. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`. **هیچ migration**، `uv add` یا تماس شبکه‌ای. اگر فکر کردی migration لازم است از مسیر خارج شده‌ای.
4. **دست نزن به:**
   - `router.py`، آداپترها، `seed.py` (پروفایل `vision` همان می‌ماند)
   - `ask_vision`، `describe_images` و یادداشت خودکار `view_slide` (فقط `look` و `look_slide` عوض می‌شوند)
   - `agent_loop.py`، `threads.py`، مدل‌ها، `settings.py`، گراف، `views.py`، قالب‌ها، `panel.js`/`panel.css`
   - `image_finder.py` (`choose` و `numbered_sheet`)، `image_agent.compare_images`، `view_slide`، `view_image`، `read_slide`
   - **نام ابزارها** (`look` و `look_slide` می‌مانند؛ فقط schema و توضیح عوض می‌شود).
5. **ممنوع:**
   - ابزار تازه برای ایجنت‌ها (همین دو ابزار گسترش می‌یابند).
   - ذخیره‌ی پیکسل در DB، thread، state یا رویداد (قاعده‌ی ۴). پیکسل فقط داخل همان یک تماس است.
   - هر تماس vision بیرون از `vision_multi.ask_images` و `ask_vision` که هر دو از `generate_for(ctx)` می‌گذرند (قاعده‌ی ۱ و ۲۸).
   - تکیه بر متن آزاد مدل برای «کدام عکس». آدرس همیشه از JSON اعتبارسنجی‌شده می‌آید.
   - پرسیدن دوباره‌ی مدل بیرون از حلقه‌ی ترمیم `generate_model`، یا کش‌کردن پاسخ vision.
   - crop/zoom، تفاضل پیکسلی (`ImageChops`) یا هر قابلیت تازه‌ی دیگر. این‌ها در «ایده‌های بعدی» آمده و در این فاز ساخته نمی‌شوند.
   - بالابردن سقف ۸ تصویر، `async`، ایموجی.
6. **تست:** فقط دو فایل بخش ۶ + بازنویسی تست‌های قدیمی بخش ۷. تستی که با رفتار تازه تداخل دارد **بازنویسی شود، حذف نشود**.
7. **ابهام:** حدس نزن؛ با اجرای واقعی روشنش کن و در `STATUS.md` بنویس.
8. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش ۸) و commit با پیام `phase-32: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| ابزارها | `look` (عکس‌ها با `asset_id` یا مسیر `renders/`/`assets/`) و `look_slide` (اسلایدها با شناسه‌ی صحنه) هر دو **چندتصویری** می‌شوند و پارامتر تازه‌ی `mode` می‌گیرند. |
| `mode` | `each` (پیش‌فرض): جواب برای **هر** عکس. برای سوال بله/خیر `yes/no/unclear`، برای سوال باز `n/a` و فقط متن. `compare`: دست‌کم ۲ عکس؛ چیزهای یکسان + تفاوت‌ها با مقدار در هر عکس. |
| سقف | ۸ عکس در هر تماس (`MAX_IMAGES`). بیشتر را ایجنت در چند تماس می‌پرسد. |
| اندازه | تا ۲ عکس ۱۲۸۰px، تا ۴ عکس ۱۰۲۴px، تا ۸ عکس ۷۶۸px. هرچه عکس بیشتر، ریزتر (کنترل هزینه). |
| آدرس | شناسه = **دقیقاً همان رشته‌ای که ایجنت داد** (`img_ab12cd34`، `s2`، یا مسیر). جواب هم با همان برمی‌گردد. |
| فرمت جواب مدل | JSON با `generate_model` (قاعده‌ی ۸) با schema ساخته‌شده به‌ازای هر تماس (مجموعه‌ی شناسه‌ها در validator بسته است). `retries=1`: بیشتر از ۲ تماس با عکس‌های سنگین ارزش ندارد. |
| متن خروجی | کد می‌سازد؛ ترتیب ورودی؛ در `each` خط‌های جمع‌بندی `YES:`/`NO:`/`UNCLEAR:` را **خود کد** حساب می‌کند. |
| SVG و فایل ناموجود | به مدل نمی‌رود؛ در خروجی `SKIPPED - دلیل` می‌آید (دیگر system fault نیست). |
| شکست‌ها | خطای provider مثل قبل استثنا می‌ماند (شمارنده‌ی `FAULT_LIMIT` کار می‌کند). `StructuredOutputError` (مدل جواب قابل‌استفاده نداد) متن `ERROR:` می‌شود، نه خرابی سیستم. |
| برچسب مصرف | `<agent>:look` برای `each` و `<agent>:compare` برای `compare` (در صفحه‌ی مصرف «مقایسه‌ی بصری»). |
| سازگاری | شکل قدیمی آرگومان (`{"target": ...}` برای `look` و `{"scene": ...}` برای `look_slide`) هنوز پذیرفته می‌شود، چون تاریخچه‌ی `AgentThread` و بعضی مدل‌ها همان را می‌فرستند. |

## نقشه‌ی کار از ۰ تا ۱۰۰

0. `make test` را اجرا کن و مطمئن شو مبنای فعلی سبز است (یک شکست قدیمی `test_fetch_image_bytes_wraps_httpx_errors` از قبل هست).
1. ماژول تازه‌ی `vision_multi.py` (بخش ۱).
2. `tools_media.py`: `LookArgs` چندهدفه، `ask_images_for`، `look` و `LOOK_TOOL` (بخش ۲).
3. `orchestrator_chat.py`: `look_slide` با `mode` (بخش ۳).
4. پرامپت‌ها (بخش ۴) و برچسب‌ها (بخش ۵).
5. `tests/agent_fakes.py` + دو فایل تست تازه (بخش ۶).
6. بازنویسی تست‌های قدیمی (بخش ۷).
7. اسناد (بخش ۸).
8. اجرای کامل، commit و آزمون روی ماشین واقعی (معیار پذیرش).

---

## بخش ۱ — `apps/workflows/vision_multi.py` (فایل تازه، کامل)

```python
"""Many images, ONE question, an answer for EVERY image addressed by its ID.

A vision model that sees several pictures easily mixes up "which picture is which". Four defenses:
  1. a text line `image 2 of 3 - ID: img_b` before every picture;
  2. the ID is BURNED INTO THE PIXELS: a dark bar above every picture prints `#2  img_b`, so the label
     travels with the picture even if the provider reorders the message (the bar is ADDED above the
     picture, nothing of the picture is covered);
  3. the answer is JSON over the CLOSED set of IDs we sent;
  4. the JSON is validated in code (unknown ids rejected, missing ids asked again once by generate_model),
     and the text the calling agent reads is BUILT HERE from that JSON, never copied from the model.

Pixels live only inside one call; the agent keeps the returned TEXT (rules 4 and 28 of CLAUDE.md).
This module has no ORM and no Ctx on purpose: the caller passes `generate` (router.generate or a test hook).
"""

import base64
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.llm.structured import generate_model

MAX_IMAGES = 8
SIDE_BY_COUNT = ((2, 1280), (4, 1024), (8, 768))  # (up to n images, longest side in px)
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
BAR_BG, BAR_FG = "#111111", "#ffffff"
MAX_LABEL = 40
NOT_STATED = "(not stated)"
DEFAULT_QUESTION = {
    "each": "Describe what is visible in each image.",
    "compare": "What differs between these images?",
}

SYSTEM_EACH = (
    "You look at several images and answer ONE question about them. Every image has a dark bar on top that "
    "prints its ID (for example '#2  img_ab12cd34'), and a text line before the image says the same ID. "
    "Always address an image by its ID exactly as written in that text line, never by position or by your own "
    "description. Answer for EVERY image, once each. "
    "verdict: for a yes/no question use yes, no or unclear; for an open question use n/a. "
    "detail: the answer for this image in one to three short concrete sentences (what, where, color, size, "
    "readable text). Describe only what is visible; if the thing asked about is not there, say it is absent. "
    "Never guess and never judge taste. The dark ID bar is NOT part of the image: ignore it."
)
SYSTEM_COMPARE = (
    "You compare several images with each other. Every image has a dark bar on top that prints its ID (for "
    "example '#2  s5'), and a text line before the image says the same ID. Address an image only by its ID. "
    "Report only concrete, visible differences (place, size, thickness, color, presence or absence, readable "
    "text). For each difference give the aspect in plain words and its value in EVERY image. List aspects that "
    "are the same in all images under 'same'. If the question names details, compare exactly those; if it is "
    "general, list every visible difference. No opinions and no advice. The dark ID bar is NOT part of the "
    "image: ignore it."
)


@dataclass(frozen=True)
class Item:
    id: str  # exactly what the calling agent used to name the picture
    path: Path


# ---------------------------------------------------------------- pictures
def side_for(n: int) -> int:
    for upto, side in SIDE_BY_COUNT:
        if n <= upto:
            return side
    return SIDE_BY_COUNT[-1][1]


def split_readable(items: list[Item]) -> tuple[list[Item], dict[str, str]]:
    """Pictures a vision model can take, and {id: reason} for the rest (SVG logos, missing files)."""
    readable: list[Item] = []
    skipped: dict[str, str] = {}
    for it in items:
        ext = it.path.suffix.lower()
        if ext == ".svg":
            skipped[it.id] = (
                "SVG logo cannot be viewed here; use list_assets or slide_card for its facts"
            )
        elif ext not in RASTER_EXT:
            skipped[it.id] = f"not a picture ({ext or 'no extension'})"
        elif not it.path.is_file():
            skipped[it.id] = "file not found"
        else:
            readable.append(it)
    return readable, skipped


def bar_label(n: int, ident: str) -> str:
    prefix = f"#{n}  "
    room = MAX_LABEL - len(prefix)
    short = ident if len(ident) <= room else ".." + ident[-(room - 2) :]
    return prefix + short


def stamp(path: Path, label: str, side: int) -> Image.Image:
    """The picture (scaled to `side`) under a dark bar that prints `label`. Nothing of the picture is covered."""
    im = Image.open(path).convert("RGB")
    im.thumbnail((side, side))
    bar_h = max(40, min(72, round(im.width / 22)))
    font = max(20, bar_h - 18)
    out = Image.new("RGB", (im.width, im.height + bar_h), BAR_BG)
    out.paste(im, (0, bar_h))
    ImageDraw.Draw(out).text((12, (bar_h - font) // 2), label, fill=BAR_FG, font_size=font)
    return out


def to_data_url(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def build_messages(items: list[Item], question: str, mode: str) -> list[dict]:
    """[system, user]; the user message pairs every ID line with its stamped picture, then closes the ID set."""
    side, ids = side_for(len(items)), [it.id for it in items]
    parts: list[dict] = [
        {
            "type": "text",
            "text": f"QUESTION: {question}\nYou get {len(items)} images. IDs in order: {', '.join(ids)}",
        }
    ]
    for n, it in enumerate(items, 1):
        parts.append({"type": "text", "text": f"image {n} of {len(items)} - ID: {it.id}"})
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": to_data_url(stamp(it.path, bar_label(n, it.id), side))},
            }
        )
    parts.append({"type": "text", "text": "END OF IMAGES. Closed set of IDs: " + ", ".join(ids)})
    system = SYSTEM_COMPARE if mode == "compare" else SYSTEM_EACH
    return [{"role": "system", "content": system}, {"role": "user", "content": parts}]


# ---------------------------------------------------------------- addressing
_PREFIX = re.compile(r"^(?:image|id)\s*[:\-]\s*", re.I)
_BAR = re.compile(r"^#\d{1,2}\s+")
_NUM = re.compile(r"^(?:image\s*)?#?(\d{1,2})$", re.I)


def resolve_id(raw: str, ids: list[str]) -> str | None:
    """Map what the model wrote to one of OUR ids: exact, '#2  id', 'image: id', '2', 'image 2', any case."""
    s = _PREFIX.sub("", (raw or "").strip())
    s = _BAR.sub("", s).strip()
    if s in ids:
        return s
    m = _NUM.match(s)
    if m and 1 <= int(m.group(1)) <= len(ids):
        return ids[int(m.group(1)) - 1]
    return {i.lower(): i for i in ids}.get(s.lower())


# ---------------------------------------------------------------- schemas
class ImageAnswer(BaseModel):
    id: str = Field(description="The ID of the image, exactly as printed on it")
    verdict: Literal["yes", "no", "unclear", "n/a"] = Field(
        "n/a", description="yes/no/unclear for a yes/no question, n/a for an open question"
    )
    detail: str = Field(
        "", description="The answer for this image: one to three short concrete sentences"
    )


class EachReport(BaseModel):
    answers: list[ImageAnswer] = Field(min_length=1, description="ONE entry for EVERY image")


class IdValue(BaseModel):
    id: str
    value: str


class Difference(BaseModel):
    aspect: str = Field(description="The detail, in plain words (e.g. 'divider line')")
    values: list[IdValue] = Field(min_length=1, description="Its value in EVERY image, by ID")


class CompareReport(BaseModel):
    same: list[str] = Field(default_factory=list, description="Aspects identical in all images")
    differences: list[Difference] = Field(default_factory=list)
    summary: str = ""


def each_schema(ids: list[str]) -> type[EachReport]:
    """EachReport over THIS closed set of ids: unknown ids are rejected, missing ids are asked again."""
    expected = list(ids)

    class _Each(EachReport):
        model_config = ConfigDict(title="EachReport")

        @model_validator(mode="after")
        def _closed_and_complete(self):
            seen: dict[str, ImageAnswer] = {}
            unknown: list[str] = []
            for a in self.answers:
                rid = resolve_id(a.id, expected)
                if rid is None:
                    unknown.append(a.id)
                    continue
                a.id = rid
                seen.setdefault(rid, a)  # the FIRST answer for an id wins
            if unknown:
                raise ValueError(f"unknown ids {unknown}; the only ids are {expected}")
            missing = [i for i in expected if i not in seen]
            if missing:
                raise ValueError(
                    f"no answer for {missing}; answer EVERY image exactly once, by its ID"
                )
            self.answers = [seen[i] for i in expected]
            return self

    return _Each


def compare_schema(ids: list[str]) -> type[CompareReport]:
    """CompareReport over THIS closed set of ids; a value the model forgot becomes '(not stated)'."""
    expected = list(ids)

    class _Compare(CompareReport):
        model_config = ConfigDict(title="CompareReport")

        @model_validator(mode="after")
        def _closed(self):
            unknown: list[str] = []
            for d in self.differences:
                by: dict[str, IdValue] = {}
                for v in d.values:
                    rid = resolve_id(v.id, expected)
                    if rid is None:
                        unknown.append(v.id)
                        continue
                    v.id = rid
                    by.setdefault(rid, v)
                d.values = [by.get(i) or IdValue(id=i, value=NOT_STATED) for i in expected]
            if unknown:
                raise ValueError(f"unknown ids {unknown}; the only ids are {expected}")
            return self

    return _Compare


# ---------------------------------------------------------------- text for the agent
def _one_line(s: str) -> str:
    return " ".join((s or "").split())


def format_each(
    question: str, order: list[str], report: EachReport, skipped: dict[str, str]
) -> str:
    by = {a.id: a for a in report.answers}
    groups: dict[str, list[str]] = {"yes": [], "no": [], "unclear": []}
    tag = {"yes": "YES", "no": "NO", "unclear": "UNCLEAR"}
    lines = [f"QUESTION: {question}"]
    for i in order:
        if i in skipped:
            lines.append(f"{i}: SKIPPED - {skipped[i]}")
            continue
        a = by[i]
        if a.verdict in groups:
            groups[a.verdict].append(i)
        body = " - ".join(x for x in (tag.get(a.verdict, ""), _one_line(a.detail)) if x)
        lines.append(f"{i}: {body or '(no detail)'}")
    if any(groups.values()):  # a yes/no question: the code, not the model, adds up the verdicts
        lines.append("YES: " + (", ".join(groups["yes"]) or "none"))
        lines.append("NO: " + (", ".join(groups["no"]) or "none"))
        if groups["unclear"]:
            lines.append("UNCLEAR: " + ", ".join(groups["unclear"]))
    return "\n".join(lines)


def format_compare(
    question: str, order: list[str], report: CompareReport, skipped: dict[str, str]
) -> str:
    ids = [i for i in order if i not in skipped]
    lines = [f"QUESTION: {question}", "COMPARED: " + ", ".join(ids)]
    if report.same:
        lines.append("SAME: " + "; ".join(_one_line(s) for s in report.same))
    if report.differences:
        lines.append("DIFFERENCES:")
        for d in report.differences:
            by = {v.id: _one_line(v.value) for v in d.values}
            cells = " | ".join(f"{i} = {by.get(i, NOT_STATED)}" for i in ids)
            lines.append(f"- {_one_line(d.aspect)}: {cells}")
    else:
        lines.append("DIFFERENCES: none seen")
    if report.summary:
        lines.append("SUMMARY: " + _one_line(report.summary))
    lines += [f"{i}: SKIPPED - {why}" for i, why in skipped.items()]
    return "\n".join(lines)


# ---------------------------------------------------------------- entry point
def ask_images(
    generate,
    run_id,
    agent: str,
    items: list[Item],
    question: str,
    *,
    mode: Literal["each", "compare"] = "each",
) -> str:
    """ONE vision call about 1..MAX_IMAGES pictures; returns the TEXT for the agent (it may start with 'ERROR:').

    Raises StructuredOutputError when the model cannot give a valid answer after one repair; provider errors
    (LLMError, AllAttemptsFailed) propagate so the agent loop can count them as system faults.
    """
    if not 1 <= len(items) <= MAX_IMAGES:
        raise ValueError(f"1 to {MAX_IMAGES} images per call, got {len(items)}")
    order = [it.id for it in items]
    if len(set(order)) != len(order):
        raise ValueError("duplicate image ids")
    question = _one_line(question) or DEFAULT_QUESTION[mode]
    readable, skipped = split_readable(items)
    why = "; ".join(f"{i} ({r})" for i, r in skipped.items())
    if not readable:
        return f"ERROR: none of the images can be viewed: {why}"
    if mode == "compare" and len(readable) < 2:
        return f"ERROR: compare needs at least 2 viewable images ({why or 'only one was given'})"
    ids = [it.id for it in readable]
    schema = compare_schema(ids) if mode == "compare" else each_schema(ids)
    report = generate_model(
        "vision",
        build_messages(readable, question, mode),
        schema,
        retries=1,  # every retry resends all the pictures
        generate=generate,
        run_id=run_id,
        agent=agent,
    )
    return (format_compare if mode == "compare" else format_each)(question, order, report, skipped)
```

نکته‌ها:
- `model_config = ConfigDict(title=...)` فقط برای این است که schema که به مدل نشان داده می‌شود نام `_Each` نداشته باشد.
- `generate_model` پیام schema را **بعد از** پیام کاربر اضافه می‌کند (سه پیام: system، user با عکس‌ها، user با schema). آداپتر Gemini پیام‌های user پشت‌سرهم را ادغام می‌کند؛ مثل `choose` در `image_finder`.
- `router.redact` بایت عکس‌ها را از `LLMCall.request` حذف می‌کند (`[image N chars]`)؛ شناسه‌ها و سوال در لاگ می‌مانند.

---

## بخش ۲ — `apps/workflows/tools_media.py` (جایگزین کامل)

تغییر نسبت به فاز ۲۸ و ۲۶: `LookArgs` چندهدفه با `mode`، دو تابع تازه (`resolve_items`، `ask_images_for`)، `look` که از `vision_multi` می‌گذرد و توضیح `LOOK_TOOL`. بقیه (`ask_vision`، `describe_images`، `asset_line`، `list_assets`، `view_image`) عیناً همان است.

```python
"""Seeing images: `look` (text answers from a vision model, many images, addressed by id) and `view_image`."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from apps.llm import router
from apps.llm.structured import StructuredOutputError
from apps.workflows import vision_multi
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError

LOOK_SIDE = 1280  # detail matters: a thin line must survive the downscale
LOOK_SYSTEM = "Answer about the image briefly and concretely."
NO_ANSWER = (
    "ERROR: the vision model gave no usable answer; ask again more simply, with fewer images, "
    "or use view_image"
)


class LookArgs(BaseModel):
    """Also accepts the old single-image shape {"target": ...}: old thread histories still use it."""

    @model_validator(mode="before")
    @classmethod
    def _old_shape(cls, data):
        if isinstance(data, dict) and "targets" not in data and "target" in data:
            data = {**{k: v for k, v in data.items() if k != "target"}, "targets": [data["target"]]}
        return data

    targets: list[str] = Field(
        min_length=1,
        max_length=vision_multi.MAX_IMAGES,
        description="Images to ask about, at most 8: asset_ids (img_xxxx) or paths under renders/ or assets/",
    )
    question: str = Field(description="ONE question, asked about every listed image")
    mode: Literal["each", "compare"] = Field(
        "each",
        description=(
            "each = an answer for EVERY image (YES/NO/UNCLEAR for a yes/no question); "
            "compare = needs 2+ images: what is the same and what differs, with the value in each"
        ),
    )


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


def generate_for(ctx: Ctx):
    """The generate function of this ctx.

    `ctx.extra["generate"]` is a test hook and the key can exist with the value None (the chat passes
    generate=None). `.get(key, default)` would then return None and crash with
    "'NoneType' object is not callable": always combine with `or`.
    """
    return ctx.extra.get("generate") or router.generate


def ask_vision(
    ctx: Ctx,
    images: list[tuple[str, Path]],
    question: str,
    *,
    system: str = LOOK_SYSTEM,
    suffix: str = "look",
    labels: bool | None = None,
) -> str:
    """ONE vision call over one or more images; returns the text answer (free text; see ask_images_for).

    images: [(name, path)]. With several images (or labels=True) every image is announced by a text
    part `image: <name>`. The pixels live only inside this call; the caller keeps the returned TEXT.
    Used for the saved visual NOTES (describe_images, view_slide). Questions about several images, where
    the answer must be tied to each image, go through ask_images_for.
    """
    named = len(images) > 1 if labels is None else labels
    parts: list[dict] = [{"type": "text", "text": question}]
    for name, path in images:
        if named:
            parts.append({"type": "text", "text": f"image: {name}"})
        parts.append(
            {"type": "image_url", "image_url": {"url": image_data_url(path, max_side=LOOK_SIDE)}}
        )
    res = generate_for(ctx)(
        "vision",
        [{"role": "system", "content": system}, {"role": "user", "content": parts}],
        run_id=ctx.run_id,
        agent=f"{ctx.agent}:{suffix}",
    )
    return (res.text or "").strip()


def ask_images_for(
    ctx: Ctx,
    items: list[vision_multi.Item],
    question: str,
    *,
    mode: str = "each",
    suffix: str | None = None,
) -> str:
    """ONE vision call about 1..8 pictures; each answer is tied to its id (see vision_multi)."""
    return vision_multi.ask_images(
        generate_for(ctx),
        ctx.run_id,
        f"{ctx.agent}:{suffix or ('compare' if mode == 'compare' else 'look')}",
        items,
        question,
        mode=mode,
    )


IMAGES_SYSTEM = (
    "You look at images. Every image is announced by a line 'image: <name>'. Answer with one short "
    "block per image that starts with its name and a colon. Be concrete (place, color, size, "
    "readable text). Never judge taste."
)
DESCRIBE_IMAGES = (
    "Describe each image with FACTS only, two short lines: every visible element with its place "
    "(top/middle/bottom, left/right/center) and color, and any readable text. No opinions, no advice."
)


def describe_images(ctx: Ctx, paths: list[Path], hint: str = "") -> str:
    """The saved text memory of pictures a tool returned (used by run_agent for every image tool)."""
    images = [(p.stem, p) for p in dict.fromkeys(paths)]
    question = (hint[:300] + "\n" if hint else "") + DESCRIBE_IMAGES
    return ask_vision(ctx, images, question, system=IMAGES_SYSTEM, suffix="notes", labels=True)


def asset_line(a: Asset) -> str:
    m = a.meta or {}
    who = "user" if a.found_by == "user" else (a.found_by or "found")
    line = (
        f"{a.asset_id} [{who}] {a.width}x{a.height} aspect={round(a.width / (a.height or 1), 2)} "
        f"lum={m.get('luminance')} top={m.get('lum_top')} bottom={m.get('lum_bottom')} "
        f"caption={(a.caption or '')[:60]!r}"
    )
    return line + (f" note={a.alt!r}" if a.alt else "")


class NoArgs(BaseModel):
    pass


def list_assets(ctx: Ctx, a: NoArgs):
    rows = Asset.objects.filter(run_id=ctx.run_id).order_by("id")
    return ToolOutput("\n".join(asset_line(x) for x in rows) or "no images yet")


LIST_ASSETS_TOOL = ToolSpec(
    "list_assets",
    "All images of this project (user uploads and found photos) with size, brightness and notes.",
    NoArgs,
    list_assets,
)


def look(ctx: Ctx, a: LookArgs):
    targets = list(dict.fromkeys(a.targets))  # the same target twice is one picture
    if a.mode == "compare" and len(targets) < 2:
        return ToolOutput("ERROR: mode='compare' needs at least 2 different targets")
    items = [vision_multi.Item(t, resolve_image(ctx, t)) for t in targets]
    try:
        return ToolOutput(ask_images_for(ctx, items, a.question, mode=a.mode))
    except StructuredOutputError:
        return ToolOutput(NO_ANSWER)


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look",
    "Ask a vision model ONE question about 1 to 8 images at once (targets: asset_ids img_xxxx or paths under "
    "renders/ or assets/). mode='each' (default): an answer for EVERY image, addressed by the exact target "
    "you passed, with YES/NO/UNCLEAR when the question is yes/no (use it to find which candidates contain "
    "something). mode='compare' (2+ images): what is the same and what differs, with the value in each image. "
    "Text only and saved: your memory of what the pictures show.",
    LookArgs,
    look,
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays visible for a while, then is removed from memory.",
    ViewArgs,
    view_image,
)
```

---

## بخش ۳ — `apps/workflows/orchestrator_chat.py` (سه تغییر)

۱) **importها:** این سه خط را عوض یا اضافه کن (بقیه‌ی importها همان می‌مانند):

```python
from typing import Annotated, Literal

from apps.llm.structured import StructuredOutputError
from apps.workflows.tools_media import LOOK_TOOL, VIEW_TOOL, ask_images_for, ask_vision
from apps.workflows.vision_multi import Item
```

۲) **`LookSlideArgs`** (جایگزین کلاس فعلی؛ `ViewSlideArgs` و `_SeveralScenes` دست‌نخورده):

```python
class LookSlideArgs(_SeveralScenes):
    scenes: list[SceneId] = Field(
        min_length=1, max_length=8, description="Slides to ask about, at most 8"
    )
    question: str = Field(description="ONE concrete question, asked about every listed slide")
    mode: Literal["each", "compare"] = Field(
        "each",
        description=(
            "each = one answer per slide (YES/NO/UNCLEAR for a yes/no question); "
            "compare = needs 2+ slides: what is the same and what differs, with the value in each slide"
        ),
    )
```

۳) **تابع `look_slide`** (جایگزین کامل؛ `SLIDES_SYSTEM` و `DESCRIBE_SLIDES` برای `view_slide` می‌مانند):

```python
def look_slide(ctx: Ctx, a: LookSlideArgs) -> ToolOutput:
    """ONE vision call about many slides; the answer is saved text, addressed by scene id."""
    scenes = _checked(ctx, a.scenes)
    have, missing = _renders(ctx, scenes)
    if not have:
        return ToolOutput(f"ERROR: no render yet for {', '.join(missing)}")
    tail = f"\n(no render yet: {', '.join(missing)})" if missing else ""
    if a.mode == "compare" and len(have) < 2:
        return ToolOutput("ERROR: mode='compare' needs at least 2 slides that have a render" + tail)
    items = [Item(sid, png) for sid, png in have]
    try:
        text = ask_images_for(ctx, items, a.question, mode=a.mode)
    except StructuredOutputError:
        return ToolOutput(
            "ERROR: the vision model gave no usable answer; ask again more simply or with fewer slides"
        )
    return ToolOutput(text + tail)
```

۴) **`ToolSpec` مربوط به `look_slide` در `CHAT_TOOLS`:** فقط متن توضیح عوض شود (نام و آرگومان‌ها همان):

```python
(
    ToolSpec(
        "look_slide",
        "Ask a vision model ONE question about up to 8 slides at once. mode='each': one line per slide "
        "(YES/NO/UNCLEAR for a yes/no question), the best way to FIND something among slides. "
        "mode='compare' (2+ slides): what is the same and what differs between the slides, with the value "
        "in each. The answer is saved text addressed by scene id.",
        LookSlideArgs,
        look_slide,
    ),
)
```

بخش‌های دیگر `orchestrator_chat.py` (کارت‌ها، `view_slide`، `read_slide`، ابزارهای اسکیل، `run_turn`) دست نمی‌خورند. `orchestrate.tools()` همین `CHAT_TOOLS` را می‌گیرد و خودکار تازه می‌شود. `solo.FROM_CHAT` هم همین ابزار را دارد.

---

## بخش ۴ — پرامپت‌ها (`apps/workflows/prompts.py`)

فقط دو افزودنی کوچک؛ هیچ بخش دیگری عوض نمی‌شود.

**الف) `ORCHESTRATOR`:** در بخش `PICTURES ARE NOT MEMORY` جمله‌ی `Never inspect the same slide twice for the same question.` را پیدا کن (جمله‌ی بعدی `If after 3 inspection calls ...` می‌ماند) و **بعد از آن** اضافه کن:

```text
To see how slides DIFFER (a divider, a card style, a title size) call look_slide with mode='compare' and
name the details to compare in the question: the answer lists what is the same and the value in each slide,
addressed by scene id. For 'which slides have X' keep mode='each': it answers YES/NO/UNCLEAR per slide.
```

**ب) `IMAGE_AGENT`:** در پاراگراف `Tools:` عبارت `view_image / look (see or ask about one image)` را با این عوض کن:

```text
view_image (see one image yourself), look (ask ONE question about up to 8 images at once; it answers for
EVERY asset_id: YES/NO/UNCLEAR for a yes/no question, so use it to check all candidates in one call, e.g.
'which of these shows a tree?')
```

و در بخش `Work:` بعد از جمله‌ی `...then describe the winners with describe_asset.` اضافه کن: `Check candidates against the need with ONE look call over all of them instead of one call per image.`

---

## بخش ۵ — برچسب‌های فارسی (`apps/panel/labels.py`)

۱) `SUFFIX_FA` یک کلید تازه می‌گیرد:

```python
SUFFIX_FA = {
    "plan": "برنامه‌ریزی",
    "review": "بازبینی",
    "look": "پرسش بصری",
    "compare": "مقایسه‌ی بصری",
    "notes": "یادداشت بصری",
    "deck": "کل دک",
}
```

۲) در `TOOL_FA` دو ردیف عوض شود:

```python
    "look": "پرسش بصری از تصویرها",
    "look_slide": "پرسش یا مقایسه‌ی اسلایدها با مدل بینایی",
```

۳) `HINT_KEYS` و `action_title` (آرگومان‌های `targets` و `scenes` فهرست‌اند و باید خوانا نشان داده شوند):

```python
HINT_KEYS = ("path", "scene", "scenes", "targets", "id", "query", "url", "goal", "target", "slug")


def _hint(value) -> str:
    return "، ".join(str(x) for x in value) if isinstance(value, (list, tuple)) else str(value)


def action_title(tool: str, args: dict, why: str) -> str:
    """هدفی که مدل نوشته؛ اگر ننوشته بود، نام فارسی ابزار + یک نشانه از ورودی."""
    if why:
        return why
    base = TOOL_FA.get(tool, tool)
    hint = next((_hint(args[k]) for k in HINT_KEYS if args.get(k)), "")
    return f"{base}: {hint}"[:140] if hint else base
```

---

## بخش ۶ — تست‌ها

### `tests/agent_fakes.py` (افزودنی)

به انتهای فایل اضافه شود (importهای `json`، `re`، `ChatResult` و `Usage` اگر نیست اضافه شوند). این مدل بینایی جعلی همان‌طور جواب می‌دهد که مدل خوب باید: شناسه‌ها را از خط‌های `image k of n - ID: x` می‌خواند و JSON هم‌شکل با schema درخواستی می‌دهد.

```python
import json
import re

from apps.llm.types import ChatResult, Usage

ID_LINE = re.compile(r"^image \d+ of \d+ - ID: (.+)$")


def vision_ids(messages: list[dict]) -> list[str]:
    """The ids a multi-image vision request announced, in order (what a model reads before each picture)."""
    out: list[str] = []
    for m in messages:
        if m["role"] == "user" and isinstance(m["content"], list):
            for p in m["content"]:
                if p.get("type") == "text":
                    hit = ID_LINE.match(p["text"])
                    if hit:
                        out.append(hit.group(1))
    return out


def fake_vision(yes=(), raw=None, seen=None):
    """A `generate` for the vision profile that answers the multi-image schemas.

    yes  - ids that get verdict "yes" in `each` mode (everything else "no")
    raw  - raw replies to return first, one per call (to test repair and failure)
    seen - a list that receives {"messages": ..., **kw} of every call
    """
    script = list(raw or [])

    def generate(profile, messages, **kw):
        assert profile == "vision"
        if seen is not None:
            seen.append({"messages": messages, **kw})
        if script:
            text = script.pop(0)
        else:
            ids = vision_ids(messages)
            ask = next(
                m["content"]
                for m in messages
                if isinstance(m["content"], str) and "JSON Schema" in m["content"]
            )
            if '"differences"' in ask:
                text = json.dumps(
                    {
                        "same": ["canvas size"],
                        "differences": [
                            {
                                "aspect": "divider line",
                                "values": [{"id": i, "value": f"line of {i}"} for i in ids],
                            }
                        ],
                        "summary": "they differ",
                    }
                )
            else:
                text = json.dumps(
                    {
                        "answers": [
                            {
                                "id": i,
                                "verdict": "yes" if i in yes else "no",
                                "detail": f"detail for {i}",
                            }
                            for i in ids
                        ]
                    }
                )
        return ChatResult(text=text, usage=Usage(10, 5), finish_reason="stop")

    return generate
```

و در `ByAgent` (فیک چندایجنتی فاز ۲۹): پیش از پاسخ عمومی پروفایل `vision` این شاخه را اضافه کن تا تماس‌های `look`/`look_slide` در تست‌های e2e قدیمی JSON معتبر بگیرند (agentهای `qa`، `image_finder:*` و `*:notes` همان رفتار قبلی را نگه می‌دارند):

```python
if profile == "vision" and kw.get("agent", "").endswith((":look", ":compare")):
    return fake_vision()(profile, messages, **kw)
```

### `tests/test_vision_multi.py` (جدید؛ بدون دیتابیس)

```python
import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from apps.llm.structured import StructuredOutputError
from apps.panel import labels
from apps.workflows import vision_multi as vm
from tests.agent_fakes import fake_vision, vision_ids

IDS = ["img_a", "img_b", "img_c"]


def png(path: Path, color, size=(300, 200)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


def three(tmp_path):
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    return [vm.Item(i, png(tmp_path / f"{i}.png", c)) for i, c in zip(IDS, colors, strict=True)]


def test_stamp_puts_the_id_in_a_bar_above_the_picture_and_covers_nothing(tmp_path):
    out = vm.stamp(png(tmp_path / "a.png", (200, 0, 0)), "#1  img_a", 1280)
    bar = out.height - 200
    assert out.width == 300 and bar >= 40
    assert out.getpixel((299, 2)) == (17, 17, 17)  # the dark bar, far from the text
    assert out.getpixel((150, bar + 100)) == (200, 0, 0)  # the whole picture sits below the bar
    assert any(
        sum(out.getpixel((x, y))) > 600 for x in range(200) for y in range(bar)
    )  # white label pixels


def test_side_shrinks_as_images_are_added():
    assert [vm.side_for(n) for n in (1, 2, 3, 4, 5, 8)] == [1280, 1280, 1024, 1024, 768, 768]


def test_bar_label_keeps_the_number_and_the_end_of_a_long_id():
    assert vm.bar_label(2, "img_b") == "#2  img_b"
    long = vm.bar_label(3, "renders/some/very/long/deck/name/s2.png")
    assert long.startswith("#3  ..") and long.endswith("s2.png") and len(long) <= vm.MAX_LABEL


def test_every_id_is_announced_right_before_its_picture(tmp_path):
    items = three(tmp_path)
    msgs = vm.build_messages(items, "which has a tree?", "each")
    assert msgs[0]["role"] == "system" and "ID" in msgs[0]["content"]
    parts = msgs[1]["content"]
    assert parts[0]["text"].startswith("QUESTION: which has a tree?")
    for n, it in enumerate(items):
        label, pic = parts[1 + 2 * n], parts[2 + 2 * n]
        assert label["text"] == f"image {n + 1} of 3 - ID: {it.id}"
        assert pic["type"] == "image_url" and pic["image_url"]["url"].startswith(
            "data:image/jpeg;base64,"
        )
    assert (
        parts[-1]["text"].startswith("END OF IMAGES") and "img_a, img_b, img_c" in parts[-1]["text"]
    )
    assert vision_ids(msgs) == IDS


@pytest.mark.parametrize(
    "raw,want",
    [
        ("img_b", "img_b"),
        ("IMG_B", "img_b"),
        ("image: img_b", "img_b"),
        ("ID: img_b", "img_b"),
        ("#2  img_b", "img_b"),
        ("#2", "img_b"),
        ("2", "img_b"),
        ("image 3", "img_c"),
        ("img_zzz", None),
        ("7", None),
        ("", None),
    ],
)
def test_resolve_id_is_tolerant_but_closed(raw, want):
    assert vm.resolve_id(raw, IDS) == want


def test_each_schema_is_closed_complete_and_ordered():
    S = vm.each_schema(IDS)
    ok = S.model_validate(
        {
            "answers": [
                {"id": "#3", "verdict": "no"},
                {"id": "img_a", "verdict": "yes", "detail": "oak"},
                {"id": "image: img_b", "verdict": "no"},
                {"id": "img_a", "verdict": "no"},  # a second answer for the same id is ignored
            ]
        }
    )
    assert [a.id for a in ok.answers] == IDS
    assert ok.answers[0].verdict == "yes"
    with pytest.raises(ValidationError, match="unknown ids"):
        S.model_validate({"answers": [{"id": "img_x", "verdict": "yes"}]})
    with pytest.raises(ValidationError, match="no answer for"):
        S.model_validate({"answers": [{"id": "img_a"}, {"id": "img_b"}]})


def test_compare_schema_fills_gaps_and_rejects_strangers():
    S = vm.compare_schema(["s2", "s5"])
    r = S.model_validate(
        {"differences": [{"aspect": "divider", "values": [{"id": "#1", "value": "thin"}]}]}
    )
    assert [v.id for v in r.differences[0].values] == ["s2", "s5"]
    assert r.differences[0].values[1].value == vm.NOT_STATED
    with pytest.raises(ValidationError, match="unknown ids"):
        S.model_validate({"differences": [{"aspect": "x", "values": [{"id": "s9", "value": "y"}]}]})


def test_format_each_lists_yes_no_unclear_and_skipped():
    S = vm.each_schema(["img_a", "img_b", "img_c"])
    rep = S.model_validate(
        {
            "answers": [
                {"id": "img_a", "verdict": "no"},
                {"id": "img_b", "verdict": "yes", "detail": "big oak,\n left third"},
                {"id": "img_c", "verdict": "unclear", "detail": "blurry tree-like shape"},
            ]
        }
    )
    text = vm.format_each(
        "which has a tree?",
        ["img_a", "img_b", "img_c", "img_d"],
        rep,
        {"img_d": "SVG logo cannot be viewed here"},
    )
    assert text.splitlines() == [
        "QUESTION: which has a tree?",
        "img_a: NO",
        "img_b: YES - big oak, left third",
        "img_c: UNCLEAR - blurry tree-like shape",
        "img_d: SKIPPED - SVG logo cannot be viewed here",
        "YES: img_b",
        "NO: img_a",
        "UNCLEAR: img_c",
    ]
    open_q = vm.each_schema(["a"]).model_validate(
        {"answers": [{"id": "a", "detail": "a red wall"}]}
    )
    out = vm.format_each("what is it?", ["a"], open_q, {})
    assert out.splitlines() == [
        "QUESTION: what is it?",
        "a: a red wall",
    ]  # no verdict lines for an open question


def test_format_compare():
    rep = vm.compare_schema(["s2", "s5"]).model_validate(
        {
            "same": ["canvas size"],
            "differences": [
                {
                    "aspect": "divider line",
                    "values": [
                        {"id": "s2", "value": "2px gold"},
                        {"id": "s5", "value": "4px white"},
                    ],
                }
            ],
            "summary": "dividers differ",
        }
    )
    assert vm.format_compare("dividers", ["s2", "s5"], rep, {}).splitlines() == [
        "QUESTION: dividers",
        "COMPARED: s2, s5",
        "SAME: canvas size",
        "DIFFERENCES:",
        "- divider line: s2 = 2px gold | s5 = 4px white",
        "SUMMARY: dividers differ",
    ]


def test_ask_images_end_to_end_names_the_image_with_the_tree(tmp_path):
    seen = []
    text = vm.ask_images(
        fake_vision(yes={"img_b"}, seen=seen),
        "run-1",
        "image:look",
        three(tmp_path),
        "which has a tree?",
    )
    assert "img_b: YES" in text and "YES: img_b" in text and "NO: img_a, img_c" in text
    call = seen[0]
    assert call["run_id"] == "run-1" and call["agent"] == "image:look"
    assert vision_ids(call["messages"]) == IDS
    assert sum(1 for p in call["messages"][1]["content"] if p.get("type") == "image_url") == 3


def test_the_answer_does_not_depend_on_the_order_the_images_are_sent(tmp_path):
    items = three(tmp_path)
    a = vm.ask_images(fake_vision(yes={"img_b"}), None, "x", items, "tree?")
    b = vm.ask_images(fake_vision(yes={"img_b"}), None, "x", list(reversed(items)), "tree?")
    assert "YES: img_b" in a and "YES: img_b" in b


def test_a_missing_id_is_asked_again_once(tmp_path):
    bad = json.dumps(
        {"answers": [{"id": "img_a", "verdict": "no"}, {"id": "img_b", "verdict": "yes"}]}
    )
    good = json.dumps(
        {"answers": [{"id": i, "verdict": "yes" if i == "img_c" else "no"} for i in IDS]}
    )
    seen = []
    text = vm.ask_images(
        fake_vision(raw=[bad, good], seen=seen), None, "x", three(tmp_path), "tree?"
    )
    assert len(seen) == 2 and "YES: img_c" in text
    assert "no answer for" in seen[1]["messages"][-1]["content"]


def test_a_model_that_never_answers_validly_raises_structured_output_error(tmp_path):
    with pytest.raises(StructuredOutputError):
        vm.ask_images(fake_vision(raw=["nope", "nope"]), None, "x", three(tmp_path), "tree?")


def test_svg_is_skipped_and_compare_needs_two_viewable(tmp_path):
    svg = tmp_path / "logo.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    a = vm.Item("img_a", png(tmp_path / "a.png", (9, 9, 9)))
    items = [a, vm.Item("img_logo", svg)]
    text = vm.ask_images(fake_vision(yes={"img_a"}), None, "x", items, "tree?")
    assert "img_logo: SKIPPED" in text and "img_a: YES" in text
    assert vm.ask_images(
        fake_vision(), None, "x", items, "differences?", mode="compare"
    ).startswith("ERROR: compare needs at least 2")
    assert vm.ask_images(fake_vision(), None, "x", [items[1]], "q").startswith(
        "ERROR: none of the images can be viewed"
    )


def test_compare_two_slides(tmp_path):
    seen = []
    items = [
        vm.Item("s2", png(tmp_path / "s2.png", (1, 1, 1))),
        vm.Item("s5", png(tmp_path / "s5.png", (2, 2, 2))),
    ]
    text = vm.ask_images(
        fake_vision(seen=seen), None, "orchestrator:compare", items, "divider line", mode="compare"
    )
    assert text.splitlines()[:2] == ["QUESTION: divider line", "COMPARED: s2, s5"]
    assert "s2 = line of s2" in text and "s5 = line of s5" in text
    assert "compare" in seen[0]["messages"][0]["content"].lower()


def test_limits_and_duplicates(tmp_path):
    one = vm.Item("a", png(tmp_path / "a.png", (1, 1, 1)))
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [], "q")
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [one] * 2, "q")
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [vm.Item(f"i{n}", one.path) for n in range(9)], "q")


def test_action_title_joins_a_list_of_targets():
    assert (
        labels.action_title("look", {"targets": ["img_a", "img_b"]}, "")
        == "پرسش بصری از تصویرها: img_a، img_b"
    )
    assert labels.action_title("look_slide", {"scenes": ["s2", "s5"]}, "") == (
        "پرسش یا مقایسه‌ی اسلایدها با مدل بینایی: s2، s5"
    )
    assert (
        labels.action_title("look", {"targets": ["img_a"]}, "برای انتخاب عکس درخت‌دار")
        == "برای انتخاب عکس درخت‌دار"
    )
    assert labels.agent_label("orchestrator:compare") == "ارکستراتور · مقایسه‌ی بصری"
```

### `tests/test_look_tools.py` (جدید؛ با دیتابیس)

```python
import pytest
from PIL import Image

from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner
from apps.workflows import tools_media as tm
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError
from tests.agent_fakes import fake_vision, vision_ids

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, input={}, output={})
    root = runner.workspace_root(run.id)
    for d in ("assets", "slides/main", "renders/main"):
        (root / d).mkdir(parents=True)
    for aid, color in (("img_a", (200, 0, 0)), ("img_b", (0, 200, 0)), ("img_c", (0, 0, 200))):
        Image.new("RGB", (300, 200), color).save(root / "assets" / f"{aid}.png")
        Asset.objects.create(
            run=run,
            asset_id=aid,
            path=f"assets/{aid}.png",
            sha256=aid * 8,
            mime="image/png",
            width=300,
            height=200,
            size_bytes=10,
            source_url=f"https://x.test/{aid}",
        )
    for sid, color in (("s1", (10, 10, 10)), ("s2", (90, 90, 90)), ("s3", (200, 200, 200))):
        (root / "slides" / "main" / f"{sid}.html").write_text("<html></html>", encoding="utf-8")
        Image.new("RGB", (270, 338), color).save(root / "renders" / "main" / f"{sid}.png")
    return run, root


def ctx_for(run, root, generate):
    return Ctx(
        run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {"generate": generate}
    )


def test_look_answers_for_every_asset_by_id(world):
    run, root = world
    seen = []
    ctx = ctx_for(run, root, fake_vision(yes={"img_b"}, seen=seen))
    out = tm.look(
        ctx, tm.LookArgs(targets=["img_a", "img_b", "img_c"], question="which has a tree?")
    )
    assert out.text.splitlines()[1:4] == [
        "img_a: NO - detail for img_a",
        "img_b: YES - detail for img_b",
        "img_c: NO - detail for img_c",
    ]
    assert out.text.splitlines()[-2:] == ["YES: img_b", "NO: img_a, img_c"]
    assert out.images == []  # text only: pixels never reach the agent's conversation
    assert seen[0]["agent"] == "orchestrator:look" and seen[0]["run_id"] == run.id


def test_the_old_single_target_shape_still_works(world):
    run, root = world
    args = tm.LookArgs.model_validate({"target": "img_a", "question": "what is it?"})
    assert args.targets == ["img_a"] and args.mode == "each"
    out = tm.look(ctx_for(run, root, fake_vision()), args)
    assert out.text.startswith("QUESTION: what is it?") and "img_a:" in out.text


def test_look_works_on_render_paths_and_compares_them(world):
    run, root = world
    seen = []
    out = tm.look(
        ctx_for(run, root, fake_vision(seen=seen)),
        tm.LookArgs(
            targets=["renders/main/s1.png", "renders/main/s2.png"], question="same?", mode="compare"
        ),
    )
    assert "COMPARED: renders/main/s1.png, renders/main/s2.png" in out.text
    assert seen[0]["agent"] == "orchestrator:compare"


def test_look_errors_are_text_or_workspace_errors(world):
    run, root = world
    ctx = ctx_for(run, root, fake_vision())
    assert tm.look(
        ctx, tm.LookArgs(targets=["img_a", "img_a"], question="diff", mode="compare")
    ).text.startswith("ERROR: mode='compare' needs at least 2")
    with pytest.raises(WorkspaceError):
        tm.look(ctx, tm.LookArgs(targets=["img_zzz"], question="q"))
    with pytest.raises(WorkspaceError):
        tm.look(ctx, tm.LookArgs(targets=["../../etc/passwd"], question="q"))
    bad = tm.look(
        ctx_for(run, root, fake_vision(raw=["nope", "nope"])),
        tm.LookArgs(targets=["img_a"], question="q"),
    )
    assert bad.text.startswith("ERROR: the vision model gave no usable answer")


def test_look_schema_for_the_model():
    params = tm.LOOK_TOOL.schema()["function"]["parameters"]
    assert (
        params["properties"]["targets"]["type"] == "array" and "target" not in params["properties"]
    )
    assert params["properties"]["mode"]["enum"] == ["each", "compare"]
    assert (
        params["required"][0] == "why"
        and "targets" in params["required"]
        and "mode" not in params["required"]
    )


def test_look_slide_compares_two_slides_by_scene_id(world):
    run, root = world
    seen = []
    out = oc.look_slide(
        ctx_for(run, root, fake_vision(seen=seen)),
        oc.LookSlideArgs(scenes=["s1", "s3"], question="divider line", mode="compare"),
    )
    assert (
        "COMPARED: s1, s3" in out.text
        and "s1 = line of s1" in out.text
        and "s3 = line of s3" in out.text
    )
    assert seen[0]["agent"] == "orchestrator:compare"
    assert vision_ids(seen[0]["messages"]) == ["s1", "s3"]


def test_look_slide_each_finds_the_slides_that_have_something(world):
    run, root = world
    out = oc.look_slide(
        ctx_for(run, root, fake_vision(yes={"s2"})),
        oc.LookSlideArgs(scenes=["s1", "s2", "s3"], question="is there a gold line?"),
    )
    assert "s2: YES" in out.text and out.text.splitlines()[-2:] == ["YES: s2", "NO: s1, s3"]


def test_look_slide_compare_needs_two_renders_and_names_the_missing(world):
    run, root = world
    (root / "renders" / "main" / "s3.png").unlink()
    ctx = ctx_for(run, root, fake_vision())
    err = oc.look_slide(ctx, oc.LookSlideArgs(scenes=["s1", "s3"], question="diff", mode="compare"))
    assert (
        err.text.startswith("ERROR: mode='compare' needs at least 2")
        and "no render yet: s3" in err.text
    )
    each = oc.look_slide(ctx, oc.LookSlideArgs(scenes=["s1", "s3"], question="gold line?"))
    assert each.text.endswith("(no render yet: s3)") and "s1:" in each.text


def test_look_slide_old_shape_and_limits():
    assert oc.LookSlideArgs.model_validate({"scene": "s2", "question": "x"}).scenes == ["s2"]
    with pytest.raises(ValueError):
        oc.LookSlideArgs(scenes=[f"s{n}" for n in range(9)], question="x")
```

---

## بخش ۷ — تست‌های قدیمی که باید بازنویسی شوند (نه حذف)

علت: `look` و `look_slide` حالا از `generate_model` می‌گذرند؛ مدل جعلیِ vision باید **JSON هم‌شکل با schema** بدهد، نه متن ساده، و چیدمان پیام عوض شده است (`QUESTION: ...`، جفت‌های `image k of n - ID: x` + عکس، پایان با `END OF IMAGES`).

| فایل | کار |
| --- | --- |
| `test_web_tools.py::test_look_and_view` | بخش `look` را با `fake_vision()` بنویس؛ به‌جای «پیام دوم یک `image_url` دارد» بسنج: `vision_ids(messages) == [target]`، و یک `image_url` در `messages[1]["content"]`. بخش `view_image` و `resolve_image("../../etc/passwd")` بدون تغییر. |
| `test_vision_tools.py` | تست‌های `look`/`look_slide` (چند اسلاید یک سوال در یک تماس، `agent == orchestrator:look`، ترتیب partها): ترتیب جدید `QUESTION:` ← (خط `image k of n - ID: <scene>` + تصویر) ← `END OF IMAGES`؛ نتیجه‌ی ابزار حالا ردیف‌های `s1: ...` و خط‌های `YES:/NO:` است. تست «شکل قدیمی آرگومان» برای `look` با `LookArgs.model_validate({"target": ...})`. تست‌های `view_slide` (یادداشت `orchestrator:notes`) دست نمی‌خورند. |
| `test_orchestrator_chat.py`، `test_image_agent.py`، `test_builders.py`، `test_one_builder.py`، `test_orchestrate.py` | فقط اگر یک FakeLLM برای agentهای `*:look` متن ساده می‌داد: به `fake_vision()` (یا شاخه‌ی تازه‌ی `ByAgent`) تبدیلش کن. |
| `test_orchestrator_boundary.py`، `test_chat_turn_guards.py` | احتمالاً دست‌نخورده سبزند (نام ابزارها و `scenes` آرایه است؛ `mode` فقط یک ویژگی اختیاری تازه است). اگر عبارت `Pictures are NOT memory`/`look_slide` را در پرامپت می‌سنجند، افزودنی بخش ۴ آن‌ها را نمی‌شکند. |
| `test_agent_loop_guards.py`، `test_image_window.py` | نباید تغییر کنند (`describe_images` و `ask_vision` دست‌نخورده‌اند). |

---

## بخش ۸ — اسناد

**`CLAUDE.md`:** قاعده‌ی تازه (و یک جمله به قاعده‌ی ۲۸):

- **۳۸. پرسش بصری چندتصویری:** `look` و `look_slide` تا ۸ تصویر با یک سوال می‌گیرند و هر دو فقط از `vision_multi.ask_images` می‌گذرند (`mode="each"` جواب برای هر شناسه؛ `mode="compare"` تفاوت‌ها). شناسه‌ی هر تصویر هم به‌صورت متن پیش از تصویر و هم **روی خود پیکسل‌ها** (نوار تیره‌ی بالای تصویر) می‌آید؛ جواب مدل JSON روی مجموعه‌ی بسته‌ی شناسه‌هاست و در کد اعتبارسنجی می‌شود (شناسه‌ی ناشناخته رد، جاافتاده یک بار دوباره پرسیده)؛ متن خروجی را کد می‌سازد، نه مدل. SVG و فایل ناموجود به مدل نمی‌رود (`SKIPPED`). `StructuredOutputError` متن `ERROR` است، خرابی سیستم نیست. `ask_vision` فقط برای یادداشت‌های متنی (`describe_images`، `view_slide`) می‌ماند.
- (به انتهای قاعده‌ی ۲۸ اضافه شود:) «سوال درباره‌ی چند تصویر با `look`/`look_slide` پرسیده می‌شود، نه با چند تماس جدا.»

و در «ساختار»: `vision_multi.py` (بینایی چندتصویری: برچسب روی پیکسل، schema بسته، متن خروجی).

**`STATUS.md`:** ردیف فاز ۳۲:

| ۳۲ | بینایی چندتصویری | ⚠ تمام ولی مورد باز دارد | `vision_multi.py` (برچسب شناسه روی پیکسل، schema بسته با اعتبارسنجی و ترمیم، متن ساخته‌شده توسط کد)، `look` چندهدفه و `look_slide` با `mode=each|compare`، `SKIPPED` برای SVG، برچسب‌های `مقایسه‌ی بصری`، دو فایل تست تازه |

«فاز جاری» و «سشن بعدی از اینجا شروع کند» را به‌روز کن و موارد «روی ماشین خودت» معیار پذیرش پایین را اضافه کن.

**`docs/README.md`:** ردیف ۳۲ در جدول فازها:

| ۳۲ | بینایی چندتصویری | `look`/`look_slide` تا ۸ تصویر با یک سوال؛ شناسه روی پیکسل و در متن؛ جواب JSON اعتبارسنجی‌شده برای هر شناسه؛ حالت مقایسه | [phase-32](phases/phase-32-vision-multi.md) |

**`docs/architecture-agents.md`:** بخش تازه‌ی «۱۱.۱۱ بینایی چندتصویری (فاز ۳۲)»: `look` و `look_slide` چند تصویر را با یک سوال به مدل بینایی می‌دهند. برای اینکه مدل عکس‌ها را قاطی نکند، شناسه‌ی هر تصویر هم در متن پیش از آن، هم روی خود تصویر (نوار تیره‌ی اضافه‌شده در بالا) آمده است؛ جواب JSON روی مجموعه‌ی بسته‌ی شناسه‌هاست و در کد اعتبارسنجی می‌شود و متن نهایی را کد می‌سازد. `mode="each"` برای «کدام‌ها X دارند»، `mode="compare"` برای «چه چیزی فرق دارد». پیکسل فقط درون همان تماس است و حافظه‌ی ایجنت همان متن برگشتی است.

---

## ترتیب اجرا

1. بخش ۱ (`vision_multi.py`) و `tests/test_vision_multi.py` به‌همراه افزودنی `agent_fakes.py`.
2. بخش‌های ۲ و ۳ (`tools_media.py`، `orchestrator_chat.py`) و `tests/test_look_tools.py`.
3. بخش‌های ۴ و ۵ (پرامپت‌ها، برچسب‌ها).
4. بازنویسی تست‌های قدیمی (بخش ۷).
5. اسناد (بخش ۸).
6. اجرای کامل و commit: ابتدا دو فایل تست تازه، بعد تست‌های وابسته (`test_vision_tools.py`، `test_web_tools.py`، `test_orchestrator_chat.py`، `test_image_agent.py`، `test_orchestrator_boundary.py`، `test_chat_turn_guards.py`)، سپس `make lint && make test && uv run python manage.py doctor` و commit با پیام `phase-32: multi-image vision, ids burned into the pixels, compare mode`.

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز، هیچ migration تازه‌ای ساخته نشده و تنها شکست باقی‌مانده همان شکست قدیمی `test_fetch_image_bytes_wraps_httpx_errors` است.
- [ ] دو فایل تست تازه سبز؛ تست‌های فاز ۲۵ تا ۳۱ (مرز Orchestrator، پنجره‌ی تصویر، سازنده‌ی واحد) بدون تغییر منطق سبز.
- [ ] **روی ماشین خودت، آدرس‌دهی (اصل کار):** ۴ عکس واقعی با موضوع معلوم بساز (مثلاً یکی درخت، یکی ماشین، یکی ساختمان، یکی درخت). با `look(targets=[...۴ شناسه...], question="کدام عکس‌ها درخت دارند؟")` بپرس. جواب باید دقیقاً دو شناسه‌ی درست را `YES` بدهد و `NO` بقیه. **همان سوال را با ترتیب برعکس و ترتیب درهم هم بپرس**؛ مجموعه‌ی `YES` باید یکی بماند (آزمون حساسیت به ترتیب).
- [ ] **روی ماشین خودت، ایجنت تصویر:** یک پروژه با عکس بخواه؛ در روند کار ایجنت تصویر بعد از `search_images` **یک** `look` با چند `asset_id` بزند (نه یک `look` برای هر عکس) و بر اساس `YES:` کاندیدا را انتخاب و با `describe_asset` ثبت کند.
- [ ] **روی ماشین خودت، مقایسه:** دو اسلاید بساز که عمداً در ضخامت خط جداکننده فرق دارند (یکی را با `instruct_builder` عوض کن). بنویس «ضخامت خط جداکننده و شعاع کارت‌ها را در اسلاید ۲ و ۵ مقایسه کن». باید یک `look_slide` با `mode="compare"` ببینی و جوابی که برای هر دو اسلاید مقدار مجزا می‌دهد و شناسه‌ها درست‌اند. یک جفت اسلاید کاملاً یکسان هم امتحان کن: خروجی `DIFFERENCES: none seen` (یا فهرست خالی) باشد، نه تفاوت ساختگی.
- [ ] **روی ماشین خودت، SVG و خطا:** `look` روی یک لوگوی SVG خطای PIL ندهد و `SKIPPED - SVG logo...` / `ERROR: none of the images can be viewed` بدهد. کلید پروفایل `vision` را موقتاً بردار: خطای provider مثل قبل از شمارنده‌ی `FAULT_LIMIT` رد شود (بعد از دوبار خاموش شدن ابزار).
- [ ] **روی ماشین خودت، مصرف:** در `/panel/usage/` ایجنت‌های «ارکستراتور · مقایسه‌ی بصری» و «ارکستراتور · پرسش بصری» (و «ایجنت تصویر · پرسش بصری») دیده شوند. توکن ورودی یک تماس ۲ عکسه و یک تماس ۸ عکسه را در `STATUS.md` ثبت کن.
- [ ] `CLAUDE.md` (قاعده‌ی ۳۸ و جمله‌ی افزوده به ۲۸)، `STATUS.md`، `docs/README.md` و `docs/architecture-agents.md` به‌روزند.

## دام‌ها

- **هزینه:** هر تماس همه‌ی عکس‌ها را می‌فرستد و در شکست یک بار دوباره (`retries=1`). برای ۸ عکس ۷۶۸px هم ورودی قابل‌توجه است؛ پرسش‌های جزئی‌نگر (خط نازک، متن ریز) را با ۱ تا ۲ عکس بپرس، نه ۸.
- **جزئیات ریز در ۸ عکس:** کوچک‌شدن به ۷۶۸px خط ۱ تا ۲ پیکسلی را می‌خورد. اگر `compare` دو اسلاید جزئیات نازک را نمی‌بیند، همان دو اسلاید را جدا و با ۲ عکس بپرس (۱۲۸۰px).
- **نوار برچسب جزو عکس نیست:** پرامپت صریحاً می‌گوید نادیده‌اش بگیرد. اگر مدل «نوار تیره‌ی بالا» را در جواب تفاوت اسلایدها آورد، متن `SYSTEM_COMPARE` را قوی‌تر کن، نه منطق را.
- **شناسه‌ی عددی یا شبیه عدد** (مثلاً صحنه‌ای به نام `2`): `resolve_id` اول تطابق دقیق شناسه‌ها را می‌گیرد، پس مشکلی نیست؛ ولی شناسه‌های شبیه `1` و `#1` را در یک تماس نیاور.
- **شناسه‌ی بلند (مسیر):** روی نوار از ابتدا کوتاه می‌شود (`..` + انتها) ولی خط متنی پیش از عکس کامل است و جواب با شناسه‌ی کامل اعتبارسنجی می‌شود.
- **تاریخچه‌ی `AgentThread`‌های قدیمی** `tool_call` با شکل `{"target": ...}` دارند. فقط به‌عنوان تاریخچه خوانده می‌شوند و دوباره اجرا نمی‌شوند؛ اگر مدل همان شکل را تقلید کرد، `LookArgs` آن را می‌پذیرد.
- **ابزار را خاموش نکن:** نام و جای `look` در فهرست ابزارها عوض نمی‌شود، فقط schema؛ پس پیشوند کش برای رشته‌های جدید ثابت می‌ماند (رشته‌های قدیمی یک‌بار کش را از دست می‌دهند).
- **تماس‌های `*:notes`** (یادداشت خودکار `view_slide`) متن ساده می‌مانند و از این فاز تأثیر نمی‌گیرند؛ آن‌ها حافظه‌اند و نیازی به شناسه‌ی اعتبارسنجی‌شده ندارند.

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. آیا مدل اول پروفایل `vision` (`gemini-3-5-flash-lite`) با ۸ عکس و برچسب روی پیکسل هنوز شناسه‌ها را درست می‌گذارد؟ آزمون ترتیب‌های مختلف بالا جوابش را می‌دهد. اگر قاطی کرد: `SIDE_BY_COUNT` را کم‌حجم‌تر کن یا `MAX_IMAGES` را به ۶ کاهش بده (هر دو یک ثابت‌اند)، منطق را عوض نکن.
2. آیا مدل‌های fallback پروفایل `vision` (`gemini-3-1-flash-lite`) JSON با schema بسته را درست می‌دهند یا باید `retries` را ۲ کنی؟
3. آیا `compare` روی دو اسلاید تقریباً یکسان تفاوت ساختگی می‌سازد؟ اگر آری، به `SYSTEM_COMPARE` جمله‌ی «اگر تفاوتی نمی‌بینی `differences` را خالی بگذار» را اضافه کن.
4. آیا اندازه‌ی نوار (۴۰ تا ۷۲px) و فونت روی عکس‌های خیلی کوچک (زیر ۳۰۰px) خوانا است؟
5. آیا `Pillow` روی ماشین شما `font_size=` را بدون فایل فونت می‌پذیرد (همان چیزی که `numbered_sheet` استفاده می‌کند)؟ اگر خطا داد، یک فونت مونو سیستم را در `stamp` مشخص کن.

## ایده‌های بعدی (خارج از دامنه‌ی این فاز؛ ساخته نشود)

- پارامتر `region` برای crop/zoom روی ناحیه‌ای از عکس (خط نازک، متن ریز).
- تفاضل پیکسلی قطعی (`ImageChops.difference`) به‌عنوان یک گزارش متنی کمکی برای `compare` دو اسلاید هم‌اندازه، تا مدل فقط تفسیر کند.
- مقایسه‌ی «اسلاید قبل و بعد از ویرایش» به‌صورت خودکار بعد از هر `instruct_builder` در Orchestrator.
