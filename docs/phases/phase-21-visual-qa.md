# فاز ۲۱ — بازبینی بصری کور و حلقه‌ی اصلاح با Orchestrator

**هدف:** بعد از ساخت همه‌ی اسلایدها یک نود **کور** (بدون خبر از موضوع و متن) فقط با «قرارداد طراحی» و عکس رندر همه‌ی اسلایدها بررسی می‌کند که همه بر یک مبنا ساخته شده‌اند یا نه. گزارش را به Orchestrator می‌دهد؛ Orchestrator با ایجنت سازنده/ویرایشگر فنی حرف می‌زند، اصلاح می‌کند و در پایان **یک گزارش کوتاه و غیرفنی فارسی** به کاربر می‌دهد.
**پیش‌نیاز:** فاز ۲۰.
**وضعیت سند:** پیش‌نویس مرجع؛ کد اجرا نشده. بخش‌های «ابهام» را با تست قطعی کن و نتیجه را در `STATUS.md` بنویس.

## قواعد کار (برای Claude Code)

1. فقط این فایل‌ها را بخوان: `apps/workflows/graphs/slides.py`، `orchestrator_chat.py`، `tools_slides.py` (فقط `slide_status`)، `contracts.py`، `prompts.py`، `events.py`، `assets.py` (فقط `image_data_url`)، `apps/llm/structured.py`، `apps/panel/labels.py`، `apps/panel/templates/panel/_event.html`، `config/settings.py` و تست `tests/test_e2e_slides.py` (برای الگوی FakeLLM).
2. دستورهای مجاز: `make lint`، `make test`، `doctor`. مهاجرت دیتابیس ندارد.
3. تست قدیمی که با ساختار جدید گراف (`build_slide → visual_qa → …`) می‌شکند **بازنویسی شود، حذف نشود**: به‌ویژه FakeLLM در `test_e2e_slides.py` باید به پرامپت ساخت‌یافته‌ی `QAReport` پاسخ بدهد.
4. فقط تست‌های بخش «تست‌ها».
5. پایان: `make lint && make test && doctor`، به‌روزرسانی `STATUS.md`، `CLAUDE.md` (قانون ۲۲)، `docs/README.md`، `docs/architecture-agents.md` و commit `phase-21: ...`.

## تصمیم‌ها

1. **کور بودن یعنی:** ورودی نود فقط (۱) `DesignSpec` تاییدشده، (۲) ابعاد بوم، (۳) برای هر اسلاید `scene_id` + نام کلاس layout + تصویر رندر. متن اسلاید، عنوان، موضوع و یادداشت‌های پژوهش **نمی‌روند**.
2. **تصویرها جدا و برچسب‌دار:** به‌جای یک contact sheet (فونت/فاصله ریز می‌شود و ممکن است شماره با `scene_id` قاطی شود)، در **یک پیام چندرسانه‌ای** به‌ترتیب «متن `scene_id` ← تصویر» می‌رود. پروفایل `vision` (بدون پروفایل جدید). پیکسل فقط در همین یک تماس است (قاعده‌ی ۴).
3. **دو منبع یافته:** گزارش مدل vision + یافته‌های خودکار بدون هزینه از `scene_state` (اسلاید `failed` یا `needs_attention`). فقط یافته‌های `blocker` اصلاح را راه می‌اندازند.
4. **Orchestrator مرحله‌ی review یک ایجنت با ابزارهای موجود چت است** (`slide_card`، `read_slide`، `view_slide`، `list_slides`، `delegate_edit`). یعنی قانون ۱۱ رعایت می‌شود: قبل از هر تصمیم اسلاید را می‌بیند و خودش ویرایش نمی‌کند؛ دستور فنی دقیق به ویرایشگر می‌دهد.
5. **حلقه‌ی محدود:** `QA_MAX_ROUNDS=2`: `qa₁ → review₁ → qa₂ → review₂ → assemble`. اگر در هر دور بازبینی مشکلی نبود، بلافاصله `assemble`. بعد از review دوم بازبینی سوم نداریم؛ باقی‌مانده در گزارش می‌آید.
6. **خرابی QA اجرا را نمی‌اندازد:** اگر `vision` در دسترس نبود، `consistent=True` با `summary="بازبینی در دسترس نبود"` و ادامه.
7. **گزارش نهایی به کاربر** را کد می‌سازد (`final_report`، قطعی و کوتاه، حداکثر ۴ جمله) و یک `RunMessage` با نقش `assistant` ثبت می‌شود (بدون تکرار در ازسرگیری).

## ۱. تنظیمات (`config/settings.py`)

```python
QA_ENABLED = env.bool("QA_ENABLED", default=True)
QA_MAX_ROUNDS = env.int("QA_MAX_ROUNDS", default=2)
QA_IMAGE_SIDE = env.int("QA_IMAGE_SIDE", default=1024)
```

## ۲. منطق خالص (`apps/workflows/qa.py`، جدید)

```python
"""Blind visual QA: pure helpers (no graph, no ORM writes except reading render state)."""

import json
from typing import Literal

from django.conf import settings
from pydantic import BaseModel, Field

from apps.workflows.assets import image_data_url

QA_PROMPT = """You are a strict visual QA reviewer for a set of slides that must look like ONE deck.
You know NOTHING about the topic or the text; judge only what you see against the DESIGN CONTRACT.
Check, per slide and across slides:
- palette: backgrounds, text and accents use the contract colors (no foreign hues, no gradients unless in the contract);
- typography: the contract fonts; heading / body sizes comparable across slides of the same layout;
- spacing: content stays inside the safe margin; similar gaps; no clipped or overlapping text or images;
- layout: slides with the same layout class share structure; logos required by the contract are present;
- readability: sufficient contrast, text not on busy image areas;
- a slide that looks like it belongs to a different deck.
Do NOT judge the topic, copy, facts or translation. Report `blocker` only for a clear defect a viewer would notice;
use `minor` for taste. If everything is consistent, set consistent=true with no findings.
Each finding: the scene_id, what is visibly wrong, and an editor-ready fix that uses exact contract values
(e.g. "set h1 font-size to var(--fs-h1) = 84px, color var(--fg)")."""


class QAFinding(BaseModel):
    scene_id: str
    severity: Literal["blocker", "minor"] = "minor"
    issue: str
    fix: str = ""


class QAReport(BaseModel):
    consistent: bool
    findings: list[QAFinding] = []
    summary: str = ""


def blockers(report: QAReport, auto: list[QAFinding]) -> list[QAFinding]:
    return [f for f in report.findings if f.severity == "blocker"] + list(auto)


def build_messages(design: dict, canvas: dict, slides: list[dict]) -> list[dict]:
    """slides: [{id, layout, png: Path}] -> one multimodal user message; ids come BEFORE their images."""
    parts: list[dict] = [
        {
            "type": "text",
            "text": "DESIGN CONTRACT (json):\n"
            + json.dumps(design, ensure_ascii=False)
            + f"\nCanvas: {canvas['width']}x{canvas['height']}\nEach slide image is preceded by its id and layout class.",
        }
    ]
    for s in slides:
        parts.append({"type": "text", "text": f"scene_id: {s['id']} | layout: {s['layout']}"})
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": image_data_url(s["png"], max_side=settings.QA_IMAGE_SIDE)},
            }
        )
    return [{"role": "system", "content": QA_PROMPT}, {"role": "user", "content": parts}]


def final_report(
    *,
    n_slides: int,
    qa_rounds: int,
    first_clean: bool,
    edited: list[str],
    unresolved: list[str],
    attention: list[str],
    no_image: int,
    review_note: str = "",
) -> str:
    """Short, non-technical Persian report for the user (≤ 4 sentences)."""
    out = [f"{n_slides} اسلاید ساخته شد."]
    if qa_rounds:
        if first_clean:
            out.append("بازبینی یکدستی بدون مشکل بود.")
        elif edited:
            out.append("بعد از بازبینی، اسلاید " + "، ".join(sorted(set(edited))) + " اصلاح شد.")
            if review_note:
                out.append(review_note.strip())
    rest = sorted(set(unresolved) | set(attention))
    if rest:
        out.append("این اسلایدها هنوز به نگاه شما نیاز دارند: " + "، ".join(rest) + ".")
    if no_image:
        out.append(f"برای {no_image} اسلاید تصویر مناسب پیدا نشد.")
    return " ".join(out[:4])
```

## ۳. نودها در `graphs/slides.py`

`State` کلیدهای تازه: `qa_round: int`، `qa: dict`، `last_edited: list`، `review_notes: Annotated[list[str], operator.add]`، `first_clean: bool`.

```python
from apps.workflows import qa
from apps.workflows.orchestrator_chat import CHAT_TOOLS, scene_state
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.structured import StructuredOutputError

REVIEW_TOOLS = {"list_slides", "slide_card", "read_slide", "view_slide", "delegate_edit"}


def _auto_findings(rid, scene_ids) -> list[qa.QAFinding]:
    root = runner.workspace_root(rid)
    ctx = Ctx(rid, "qa", Workspace(root, SCOPES["orchestrator"]), {})
    out = []
    for sid in scene_ids:
        status, problems = scene_state(ctx, sid)
        if status != "ok":
            out.append(
                qa.QAFinding(
                    scene_id=sid,
                    severity="blocker",
                    issue=f"automatic: {status}: {'; '.join(problems)[:300]}",
                    fix="fix the listed render problems, keep the shared design",
                )
            )
    return out


@node
def visual_qa(state: State, config):
    rid = _run_id(config)
    rnd = state.get("qa_round", 0) + 1
    step(rid, "بررسی یکدستی اسلایدها" if rnd == 1 else "بازبینی بعد از اصلاح")
    pkg = ScenarioPackage.model_validate(state["scenario"])
    root = runner.workspace_root(rid)
    ids = [s.id for s in pkg.scenes]
    auto = _auto_findings(rid, ids)
    slides = [
        {
            "id": s.id,
            "layout": f"layout-{pkg.design.layout_for(s.role)}",
            "png": root / "renders" / "main" / f"{s.id}.png",
        }
        for s in pkg.scenes
        if (root / "renders" / "main" / f"{s.id}.png").exists()
    ]
    report = qa.QAReport(consistent=True, summary="بازبینی در دسترس نبود")
    if slides:
        try:
            report = generate_model(
                "vision",
                qa.build_messages(pkg.design.model_dump(), state["canvas"], slides),
                qa.QAReport,
                run_id=rid,
                agent="qa",
            )
        except (AllAttemptsFailed, LLMError, StructuredOutputError):
            pass
    need = qa.blockers(report, auto)
    emit(
        rid,
        "qa",
        agent="qa",
        round=rnd,
        consistent=not need,
        summary=report.summary,
        findings=[f.model_dump() for f in [*report.findings, *auto]][:20],
    )
    out = {
        "qa_round": rnd,
        "qa": {
            "report": report.model_dump(),
            "auto": [a.model_dump() for a in auto],
            "need": [n.model_dump() for n in need],
        },
    }
    if rnd == 1:
        out["first_clean"] = not need
    return out


def route_after_qa(state: State) -> str:
    return "review" if state["qa"]["need"] else "assemble"


def _recording(spec: ToolSpec, edited: list[str]) -> ToolSpec:
    def fn(ctx, a):
        out = spec.fn(ctx, a)
        if a.scene not in edited:
            edited.append(a.scene)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


@node
def review(state: State, config):
    rid = _run_id(config)
    step(rid, "اصلاح اسلایدهای مشکل‌دار")
    bundle = skill_runtime.for_run(rid, "orchestrator_chat")
    edited: list[str] = []
    ctx = Ctx(
        rid,
        "orchestrator:review",
        Workspace(
            runner.workspace_root(rid), SCOPES["orchestrator"], settings.WORKSPACE_MAX_TEXT_BYTES
        ),
        {"renderer": RENDERER, "skills": bundle.allowed},
    )
    tools = [
        (_recording(t, edited) if t.name == "delegate_edit" else t)
        for t in CHAT_TOOLS
        if t.name in REVIEW_TOOLS
    ]
    task = (
        f"QA ROUND {state['qa_round']}.\nFINDINGS (from a reviewer who never saw the topic):\n"
        + json.dumps(state["qa"]["need"], ensure_ascii=False)
        + "\nDESIGN CONTRACT:\n"
        + json.dumps(state["scenario"]["design"], ensure_ascii=False)
    )
    res = run_agent(
        ctx=ctx,
        profile="orchestrator",
        system=prompts.REVIEW + bundle.system,
        task=task,
        tools=[*tools, *bundle.tools],
        max_steps=16,
    )
    return {"last_edited": edited, "review_notes": [(res.text or "").strip()[:300]]}


def route_after_review(state: State) -> str:
    if state.get("last_edited") and state.get("qa_round", 0) < settings.QA_MAX_ROUNDS:
        return "visual_qa"
    return "assemble"
```

`assemble` را این‌طور گسترش بده (بقیه‌ی `result` بدون تغییر):

```python
reports = sorted(state.get("reports", []), key=lambda r: r["scene"])
attention = [r["scene"] for r in reports if r["status"] == "needs_attention"]
need = [f["scene_id"] for f in (state.get("qa") or {}).get("need", [])]
# اگر آخرین بازبینی مشکلی نداشت یا هنوز بعد از آخرین review بازبینی نشده، need آخرین QA ملاک است
unresolved = (
    [] if route_after_review.__name__ and not state.get("last_edited") is None and False else need
)
edited = list(
    dict.fromkeys(s for e in [state.get("last_edited") or []] for s in e)
)  # جایگزین با انباشت واقعی، پایین‌تر
...
```
**ساده‌تر و درست (همین را پیاده کن، کد بالا فقط توضیح بود):** برای انباشت اسلایدهای اصلاح‌شده یک کلید `edited_all: Annotated[list[str], operator.add]` در `State` بگذار و در `review` `{"edited_all": edited, ...}` برگردان. در `assemble`:

```python
qa_state = state.get("qa") or {}
settled = not qa_state.get("need") or (
    state.get("last_edited") and state["qa_round"] >= settings.QA_MAX_ROUNDS and False
)
unresolved = (
    [f["scene_id"] for f in qa_state.get("need", [])] if state.get("last_edited") is None else []
)
report = qa.final_report(
    n_slides=len(manifest["renders"]),
    qa_rounds=state.get("qa_round", 0),
    first_clean=state.get("first_clean", False),
    edited=state.get("edited_all", []),
    unresolved=unresolved,
    attention=attention,
    no_image=sum(1 for r in state.get("find_reports", []) if r.get("status") != "ok"),
    review_note=(state.get("review_notes") or [""])[-1],
)
```
**ابهام:** تعریف دقیق `unresolved` را با تست قطعی کن: بعد از `review` آخر، اگر دور بعدی QA اجرا نشد، اسلایدهای `qa.need` آخرین QA که در `edited_all` نیستند «حل‌نشده» حساب می‌شوند؛ اگر QA بعد از اصلاح اجرا شد، فقط `need` همان QA. عبارت‌های بالا را با این قاعده‌ی ساده جایگزین کن.

در پایان `assemble`، پیام برای کاربر (ازسرگیری‌پذیر):

```python
    if not RunMessage.objects.filter(run_id=rid, role="assistant", content=report).exists():
        RunMessage.objects.create(run_id=rid, role="assistant", content=report)
    result["report"] = report
```
(`RunMessage` از `apps.workflows.models`.)

### سیم‌کشی در `build()`

```python
    g.add_node("assemble", assemble)
    if settings.QA_ENABLED:
        g.add_node("visual_qa", visual_qa)
        g.add_node("review", review)
        g.add_edge("build_slide", "visual_qa")
        g.add_conditional_edges("visual_qa", route_after_qa, ["review", "assemble"])
        g.add_conditional_edges("review", route_after_review, ["visual_qa", "assemble"])
    else:
        g.add_edge("build_slide", "assemble")
```
(یال قبلی `build_slide → assemble` فقط در شاخه‌ی else می‌ماند.)

## ۴. پرامپت و برچسب‌ها

`prompts.py`:

```python
REVIEW = """You are the Orchestrator reviewing a finished deck after a blind QA pass.
You receive FINDINGS from a reviewer who never saw the topic, and the DESIGN CONTRACT.
For each blocker: look at the slide first (slide_card, read_slide, view_slide) and decide whether it is a real defect.
If real, call delegate_edit with a precise TECHNICAL instruction: which element, which property, which exact value from
the contract, and what must stay untouched. Skip findings that are wrong or purely taste. At most 6 edits.
Every tool call has a `why` field: one short Persian sentence.
Finish with ONE short Persian sentence for the user, no technical terms (what you fixed, or why you left it)."""
```
`labels.py`: `AGENT_LABELS["qa"] = "بازبین بصری"`؛ توضیح `PROFILE_LABELS["vision"]` را به «انتخاب تصویر و بازبینی یکدستی اسلایدها» تغییر بده. `_event.html`: شاخه‌ی `qa`:

```html
{% elif e.type == "qa" %}
<div class="surface p-3 text-sm">
  <div class="flex items-center gap-2">{% icon "scan-eye" "size-4 text-3" %}<b>بازبینی یکدستی</b>
    <span class="chip" data-s="{% if e.payload.consistent %}ok{% else %}needs_attention{% endif %}">{% if e.payload.consistent %}یکدست{% else %}نیاز به اصلاح{% endif %}</span></div>
  {% for f in e.payload.findings %}<div class="mt-1 text-xs text-2"><span class="mono">{{ f.scene_id }}</span> · {{ f.issue }}</div>{% endfor %}
</div>
```
(نام آیکون `scan-eye` را اگر در lucide نسخه‌ی pin‌شده نبود با `eye` عوض کن؛ تست guard فاز ۱۳ سبز بماند.)

## تست‌ها (فقط این دو)

1. **`tests/test_qa.py`** (بدون دیتابیس) — `build_messages`: برای ۳ اسلاید دقیقاً ۳ part `image_url` هست، هر تصویر درست بعد از متن `scene_id: <id>` خودش می‌آید، و هیچ فیلد متن/عنوان اسلاید در پیام نیست (فقط design و layout)؛ `final_report` برای حالت‌های «تمیز»، «اصلاح‌شده»، «حل‌نشده + بی‌تصویر» جمله‌های درست و حداکثر ۴ جمله می‌دهد؛ `blockers` فقط `blocker`ها را به‌علاوه‌ی auto برمی‌گرداند.
2. **`tests/test_qa_loop.py`** (الگوی `test_e2e_slides.py`، `django_db(transaction=True)`) — دو سناریو روی کل گراف با FakeLLM و رندرر جعلی: (الف) پاسخ vision `consistent=true`: هیچ تماس با پروفایل `orchestrator` برای review نیست، `RunMessage` پایانی شامل «بازبینی یکدستی بدون مشکل بود» است و تعداد تصویرهای ارسالی در تماس `qa` برابر تعداد اسلایدهاست و فقط در همان یک تماس؛ (ب) دور اول یک `blocker` برای `s2`، ایجنت review یک `delegate_edit` می‌زند (ویرایشگر جعلی یک `fs_edit` + `render_slide`)، دور دوم `consistent=true`: اجرا `done`، `qa_round==2`، `edited_all==["s2"]`، `FileRevision` با `agent="editor:s2"` ثبت شده و پیام پایانی «اسلاید s2 اصلاح شد» دارد؛ در ازسرگیری/تکرار `assemble` پیام تکراری ساخته نمی‌شود.

## معیار پذیرش

- [ ] `make lint && make test && doctor` سبز؛ با `QA_ENABLED=0` گراف دقیقاً مثل فاز ۲۰ رفتار می‌کند (یک تست قدیمی e2e همین را می‌پوشاند).
- [ ] **روی ماشین خودت:** یک دک ۶ اسلایدی با عمداً یک اسلاید ناهماهنگ (مثلاً با ویرایش دستی `s3.html` پیش از QA یا اجرای واقعی): `qa` آن را `blocker` گزارش کند، review آن را اصلاح و پیام کوتاه فارسی بدهد. حجم توکن تماس vision در صفحه‌ی مصرف (ایجنت «بازبین بصری») دیده شود.
- [ ] **روی ماشین خودت:** اگر مدل vision پیش‌فرض (`gemini-3-5-flash-lite`) ریزه‌کاری‌ها را نمی‌بیند، `QA_IMAGE_SIDE` را بالا ببر یا گام اول پروفایل `vision` را عوض کن؛ منطق را دست نزن.
- [ ] `CLAUDE.md` قانون ۲۲: «نود QA فقط DesignSpec + عکس رندر را می‌بیند؛ تصمیم اصلاح با Orchestrator و فقط از راه `delegate_edit`؛ حداکثر `QA_MAX_ROUNDS` دور».
