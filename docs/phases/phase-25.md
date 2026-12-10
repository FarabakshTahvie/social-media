# فاز ۲۵ — بریف اصلاحی: مرز نقش Orchestrator و اسکرول پایدار روند کار

*بریف اصلاحی برای Claude Code · 2026-12-10 · این فایل را در `docs/phases/phase-25-corrections.md` بگذار.*

**هدف:** دو اصلاح کوچک و مستقل، بدون migration و بدون وابستگی تازه.

۱) Orchestrator فقط **ببیند** (رندر اسلاید، عکس، کارت متنی) و **تصمیم بگیرد**؛ خواندن کد اسلاید و هر ویرایش و اصلاح با ویرایشگر است.

۲) در صفحه‌ی پروژه آمدن رویداد تازه هیچ‌وقت صفحه را از جایی که کاربر هست نپراند؛ یک دکمه‌ی رو به پایین ته ستون وسط باشد و دنبال‌کردن خودکار فقط وقتی کاربر ته صفحه است.

**پیش‌نیاز:** فازهای ۰ تا ۲۴ سبز. **وضعیت سند:** مرجع، اجرا نشده.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:** `apps/workflows/prompts.py`، `apps/workflows/orchestrator_chat.py`، `apps/workflows/graphs/slides.py` (فقط ثابت `REVIEW_TOOLS`)، `apps/panel/static/panel/panel.js`، `apps/panel/static/panel/panel.css`، `apps/panel/templates/panel/run_detail.html`، `CLAUDE.md`، `STATUS.md`، `docs/README.md`، `docs/architecture-agents.md`، و تست‌های `tests/test_orchestrator_chat.py`، `tests/test_qa_loop.py`، `tests/test_workspace_page.py`، `tests/test_panel_shell.py`. چیز دیگری نخوان.
2. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor` و `git`. migration، `uv add`، `playwright install` و هر دستور دیگری ممنوع است.
3. **دست نزن به:** `apps/panel/flow.py`، `views.py`، `urls.py`، `tree.py`، قالب‌های دیگر جز `run_detail.html`، `agent_loop.py`، تابع `delegate_edit`، `SLIDE_TOOLS`، `workspace.py`، مدل‌ها، `settings.py`، فاصله‌ی poll (`every 1s`)، تنظیم `htmx-config`، و اسناد فازهای قبلی.
4. **ممنوع:** ابزار تازه برای Orchestrator؛ محدود کردن بیشتر Orchestrator (فقط `read_slide` برداشته می‌شود)؛ کتابخانه‌ی CDN تازه (idiomorph و مشابه)؛ SSE/WebSocket؛ دیف جریان در سرور؛ هر `scrollTop` یا `scrollIntoView` جدا از `settle()` برای رویدادهای جریان؛ `setTimeout` برای اسکرول؛ شمارنده‌ی «رویداد تازه» یا هر تزئین دیگر؛ ایموجی و پیکان یونیکدی (آیکون فقط با `{% icon %}`)؛ رنگ بیرون از توکن‌های `panel.css`.
5. **تست:** فقط دو فایل بخش «تست‌ها». تست قدیمی که با این فاز تداخل دارد (مثلاً فیکی که `read_slide` صدا می‌زند) **بازنویسی شود، حذف نشود**.
6. **ابهام:** حدس نزن؛ با کنسول مرورگر یا تست روشنش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد (بخش «به‌روزرسانی اسناد») و commit با پیام `phase-25: ...`.

## ریشه‌ی دو مشکل

### ۱. چرا Orchestrator خودش فایل خواند

ایراد از مدل نبود، از تعریف نقش بود: در `CHAT_TOOLS` ابزار `read_slide` (کد HTML اسلاید) هست و پرامپت `ORCHESTRATOR_CHAT` صریحاً می‌گوید قبل از تصمیم `read_slide` را بخوان؛ پرامپت `REVIEW` هم «دستور فنی» می‌خواهد و `read_slide` را در فهرستش دارد. پس مدل همان کاری را کرد که گفته بودیم. قانون ۱۱ در `CLAUDE.md` هم می‌گفت «می‌بیند (`slide_card`/`view_slide`)» ولی ابزار و پرامپت با آن هم‌خوان نبودند.

### ۲. چرا صفحه می‌پرید

poller هر ثانیه `#flow` را با OOB جایگزین می‌کند و گره‌ها از نو ساخته می‌شوند: سطرهای باز، بسته می‌شوند و بدنه‌شان اسپینر می‌شود (ارتفاع می‌افتد) و مرورگر `scrollTop` را کوتاه می‌کند. بعد `restoreFlow` در فریم بعد سطرها را باز می‌کند، ارتفاع برمی‌گردد ولی اسکرول همان‌جای کوتاه‌شده می‌ماند، یعنی «وسطای صفحه». پرچم `stick` هم با رویدادهای scroll همین کوتاه‌شدن اشتباه می‌شد. anchoring خود مرورگر هم کمک نمی‌کند، چون گره‌ی لنگر جایگزین می‌شود.

## تصمیم‌ها

**Orchestrator (کم‌ترین محدودیت لازم):**

- چشم‌ها می‌مانند: `list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet`، `view_image`، `look`، ابزارهای ورودی (`read_document`، `transcribe_audio`) و ابزارهای اسکیل. دست‌ها هم می‌مانند: `delegate_edit` و `find_image`.
- فقط `read_slide` از ابزارهای Orchestrator (چت و نود `review`) برداشته می‌شود؛ تابعش در فایل می‌ماند.
- مهم‌تر از برداشتن ابزار، شفافیت پرامپت است: نقش او «ببین و تصمیم بگیر» است و دستور به ویرایشگر را به زبان **چیزهای دیدنی** می‌نویسد (کدام المان به زبان ساده، چه چیزی غلط است، مقدار هدف از DesignSpec، چه چیزی دست‌نخورده بماند)، نه سلکتور و شماره‌ی خط و کد. ویرایشگر خودش فایل را می‌خواند.
- اگر روزی اطلاعاتی کم بود، آن را به کارت متنی `slide_card` اضافه کن، نه ابزار خواندن کد.

**اسکرول (کوچک‌ترین راه درست):** جریان را در سرور دیف نمی‌کنیم و کتابخانه نمی‌آوریم. یک `ResizeObserver` روی ستون جریان، بعد از **هر** تغییر ارتفاع (رویداد تازه، بدنه‌ی لودشده، باز و بسته شدن سطر) و پیش از رسم صفحه، تابع `settle()` را اجرا می‌کند:

- حالت **دنبال‌کردن** (کاربر ته صفحه است): برو ته.
- حالت **ایستا** (کاربر بالاتر است): عنصری که بالای دید بود به همان فاصله برگردد (لنگر دستی).

فقط اسکرول **خود کاربر** حالت را عوض می‌کند؛ رویدادهای scroll که از خود swap یا کوتاه‌شدن ارتفاع می‌آیند نادیده گرفته می‌شوند. دکمه‌ی «رفتن به آخرین رویداد» فقط وقتی دنبال نمی‌کنی دیده می‌شود و تو را به حالت دنبال‌کردن برمی‌گرداند.

## بخش ۱ — مرز نقش Orchestrator

### ۱.۱ `apps/workflows/orchestrator_chat.py`

در `CHAT_TOOLS` فقط `ToolSpec` با نام `read_slide` را حذف کن. تابع `read_slide` بماند (تست‌ها مستقیم صدایش می‌زنند). بالای `CHAT_TOOLS` این کامنت را بگذار:

```python
# read_slide stays defined but is NOT given to the Orchestrator: the editor reads code, the Orchestrator looks.
```

### ۱.۲ `apps/workflows/graphs/slides.py`

```python
REVIEW_TOOLS = {"list_slides", "slide_card", "view_slide", "delegate_edit"}
```

### ۱.۳ `apps/workflows/prompts.py`

سه ثابت را عوض کن. متن‌ها عمداً بدون گیومه‌ی دوتایی‌اند تا داخل سه‌گیومه‌های فایل بنشینند. عبارت‌های `MUST look` و `precise instruction` را همان‌طور نگه دار؛ تست‌ها به آن‌ها تکیه دارند.

**الف) `ORCHESTRATOR_CHAT`:** خط اول (`You are the Orchestrator and the ONLY agent ...`) بماند. همه‌ی خط‌ها از دوم تا قبل از خطی که با `For a new photo use find_image` شروع می‌شود را با این متن عوض کن. بقیه‌ی ثابت (Skills، مصاحبه، پیوست‌ها، خط آخر) دست‌نخورده بماند.

```text
Your job is to LOOK and to DECIDE. You never edit anything and you never open slide code (HTML or CSS):
the slide editor reads and changes the files, you only describe what must change.
Your eyes: list_slides (status of every slide), slide_card (text facts: copy, images really used, layout,
revisions, render problems), view_slide and look_slide (the rendered picture), contact_sheet (the whole deck),
view_image and look (an attached or found image).
Your hands: delegate_edit (the editor changes ONE slide) and find_image (a new photo).
Before answering about or changing a slide you MUST look at it: slide_card first, then view_slide or look_slide.
When the user asks for a change: (1) identify the exact slide from their words, asking if it is ambiguous;
(2) call delegate_edit(scene, instruction) with a precise instruction written in terms of what is VISIBLE:
which element in plain words (the main headline, the logo row, the photo), what to change, to what value
(use the numbers of the design contract when there is one, for example headline size 84px), and what must
stay untouched (the shared design). Never write CSS selectors, line numbers or code, and never ask the editor
to check the HTML: it finds the element itself; (3) look at the result again and confirm or refine (at most
2 rounds); (4) tell the user what changed in one or two sentences.
```

**ب) `EDITOR` (کل بدنه):**

```text
You are the Slide editor. You change ONE EXISTING slide exactly as instructed.
The instruction comes from someone who only SAW the slide, so it names elements in plain words
(the main headline, the logo row), not in code: you find the element in the HTML yourself.
fs_read it first. Make the smallest change that satisfies the instruction with fs_edit (never rewrite the
whole file). Keep the shared design (CSS variables, fonts, layout class) and everything not mentioned.
Photos are only ../../assets/img_xxxx.jpg ids that exist. Then render_slide, fix every CHECK FAILED/LINT
line, render again. Finish with one line saying what you changed and whether the checks pass.
```

**ج) `REVIEW` (کل بدنه):**

```text
You are the Orchestrator reviewing a finished deck after a blind QA pass.
You receive FINDINGS from a reviewer who never saw the topic, and the DESIGN CONTRACT.
You look, decide and delegate: you never open slide code and never edit anything.
For each blocker: look at the slide first (slide_card for the facts, view_slide for the picture) and decide
whether it is a real, visible defect. If real, call delegate_edit with a precise instruction in visible terms:
which element in plain words, what is wrong, the exact target value from the contract (for example headline
size 84px, text color = fg), and what must stay untouched. No CSS selectors, no line numbers, no code: the
editor reads the file itself. Skip findings that are wrong or purely taste. At most 6 edits.
Every tool call has a `why` field: one short Persian sentence.
Finish with ONE short Persian sentence for the user, no technical terms (what you fixed, or why you left it).
```

### ۱.۴ تست‌های قدیمی

اگر فیک `test_qa_loop.py` یا `test_orchestrator_chat.py` ابزار `read_slide` را از Orchestrator صدا می‌زند، همان tool\_call را به `slide_card` تغییر بده. بقیه‌ی آن تست‌ها نباید عوض شوند.

## بخش ۲ — اسکرول پایدار روند کار

### ۲.۱ `apps/panel/templates/panel/run_detail.html`

`div#flow-scroll` را در یک پوشش بگذار و دکمه را کنارش (داخل همان پوشش) اضافه کن. محتوای داخل `#flow-scroll` بدون تغییر می‌ماند.

```html
    <div class="ws-scrollwrap">
      <div id="flow-scroll" class="ws-scroll">
        ... محتوای فعلی بدون تغییر ...
      </div>
      <button type="button" id="jump-bottom" class="btn btn-circle btn-sm ws-jump" aria-label="رفتن به آخرین رویداد" title="رفتن به آخرین رویداد" hidden>{% icon "arrow-down" %}</button>
    </div>
```

### ۲.۲ `apps/panel/static/panel/panel.css`

در قاعده‌ی موجود `.ws-scroll` فقط `overflow-anchor: none;` را اضافه کن (لنگر را خودمان نگه می‌داریم). بعد از آن قاعده‌ها را اضافه کن:

```css
.ws-scrollwrap { position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; }
.ws-jump { position: absolute; inset-inline-end: 20px; bottom: 16px; z-index: 5; background: var(--color-base-100); border: 1px solid var(--color-base-300); color: var(--text-2); box-shadow: none; transition: background-color .15s, color .15s; }
.ws-jump:hover { background: var(--raised); color: var(--color-base-content); }
.ws-jump[hidden] { display: none; }
```

### ۲.۳ `apps/panel/static/panel/panel.js`

**الف) حذف (در بخش «flow: keep state across OOB swaps»):** خط `var stick = true; ...`؛ دو خط آخر `restoreFlow` (`var sc = ...` و `if (sc && stick) ...`)؛ و کل شنونده‌ی capture روی `scroll` که `stick` را حساب می‌کرد. بقیه‌ی `restoreFlow` و `schedule` و شنونده‌ی `toggle` بماند.

**ب) اضافه (درست بعد از شنونده‌ی `toggle`):**

```javascript
  // ------------------------------------------- flow scroll: follow the end, or stay put
  // follow = the user is at the bottom, so everything new scrolls into view.
  // Not following = nothing may move: after every layout change the element that was at the
  // top of the view goes back to the same offset. The browser's own anchoring cannot do this
  // because the poller replaces the flow's nodes. settle() is the only writer of scroll position.
  var fs = null;
  var jumpBtn = null;
  var follow = true;
  var anchor = null; // {id, off}: element at the top of the view and its distance from the top
  var mine = -1; // scroll position we set ourselves: its scroll event is not the user
  var quiet = 0; // scroll events caused by a swap (layout clamp) are ignored until this time
  var picking = false;

  function atEnd() {
    return fs.scrollHeight - fs.scrollTop - fs.clientHeight < 60;
  }

  function pickAnchor() {
    picking = false;
    var top = fs.getBoundingClientRect().top;
    var best = null;
    var bestBottom = Infinity;
    fs.querySelectorAll("#flow [id]").forEach(function (el) {
      var r = el.getBoundingClientRect(); // zero rect = inside a closed <details>: skipped by the test below
      if (r.bottom > top + 1 && r.bottom < bestBottom) {
        best = el;
        bestBottom = r.bottom;
      }
    });
    anchor = best ? { id: best.id, off: best.getBoundingClientRect().top - top } : null;
  }

  function settle() {
    if (!fs) return;
    if (follow) {
      fs.scrollTop = fs.scrollHeight;
    } else {
      var el = anchor && document.getElementById(anchor.id);
      if (!el) return pickAnchor();
      var d = el.getBoundingClientRect().top - fs.getBoundingClientRect().top - anchor.off;
      if (Math.abs(d) > 0.5) fs.scrollTop += d;
    }
    mine = fs.scrollTop;
  }

  function onFlowScroll() {
    if (fs.scrollTop === mine || performance.now() < quiet) return;
    follow = atEnd();
    jumpBtn.hidden = follow;
    if (!picking) {
      picking = true;
      requestAnimationFrame(pickAnchor);
    }
  }

  function initFlowScroll() {
    fs = document.getElementById("flow-scroll");
    jumpBtn = document.getElementById("jump-bottom");
    var col = fs && fs.querySelector(".ws-col");
    if (!fs || !jumpBtn || !col) {
      fs = null;
      return;
    }
    var ro = new ResizeObserver(settle); // runs after layout and before paint: no visible jump
    ro.observe(col); // the stable column, NOT #flow (it is replaced every second)
    ro.observe(fs); // the viewport itself changes size too (strip <-> composer)
    fs.addEventListener("scroll", onFlowScroll, { passive: true });
    jumpBtn.addEventListener("click", function () {
      follow = true;
      jumpBtn.hidden = true;
      settle();
    });
  }

  document.body.addEventListener("htmx:beforeSwap", function (e) {
    if (e.detail.shouldSwap) quiet = performance.now() + 150;
  });
```

**ج)** در شنونده‌ی `DOMContentLoaded` (همان که `applyTheme` و `enhance` را صدا می‌زند) بعد از `restoreFlow();` یک خط `initFlowScroll();` اضافه کن.

## تست‌ها (فقط این دو فایل)

کد با گیومه‌ی تکی نوشته شده؛ `make lint` آن را به سبک پروژه تبدیل می‌کند.

### `tests/test_orchestrator_boundary.py`

```python
from apps.workflows import prompts
from apps.workflows.graphs import slides
from apps.workflows.orchestrator_chat import CHAT_TOOLS

CODE = {"read_slide", "fs_list", "fs_read", "fs_write", "fs_edit"}
EYES_AND_HANDS = {
    "list_slides",
    "slide_card",
    "view_slide",
    "look_slide",
    "contact_sheet",
    "find_image",
    "delegate_edit",
}


def test_chat_tools_have_eyes_and_hands_but_no_code_access():
    names = {t.name for t in CHAT_TOOLS}
    assert EYES_AND_HANDS <= names
    assert not names & CODE


def test_review_node_has_the_same_boundary():
    assert {"slide_card", "view_slide", "delegate_edit"} <= slides.REVIEW_TOOLS
    assert not slides.REVIEW_TOOLS & CODE


def test_prompts_state_the_boundary():
    for text in (prompts.ORCHESTRATOR_CHAT, prompts.REVIEW):
        assert "never open slide code" in text
        assert "precise instruction" in text
        assert "read_slide" not in text
    assert "MUST look" in prompts.ORCHESTRATOR_CHAT
    assert "yourself" in prompts.EDITOR
```

### `tests/test_flow_scroll.py`

اگر `staff_client` در `conftest.py` نیست، الگوی ساخت کاربر staff را از `tests/test_workspace_page.py` کپی کن.

```python
from pathlib import Path

import pytest
from django.urls import reverse

from apps.workflows.models import Run

STATIC = Path(__file__).resolve().parent.parent / "apps" / "panel" / "static" / "panel"


def test_only_settle_writes_the_flow_scroll_position():
    js = (STATIC / "panel.js").read_text(encoding="utf-8")
    assert "stick" not in js  # the old at-bottom guess is gone
    assert js.count("scrollTop = ") + js.count("scrollTop += ") == 2
    settle = js.split("function settle()")[1].split("function onFlowScroll")[0]
    assert settle.count("scrollTop = ") + settle.count("scrollTop += ") == 2


def test_css_turns_browser_anchoring_off_and_hides_the_button_by_default():
    css = (STATIC / "panel.css").read_text(encoding="utf-8")
    assert "overflow-anchor: none" in css
    assert ".ws-jump[hidden]" in css


@pytest.mark.django_db
def test_run_page_has_a_hidden_jump_button_inside_the_scroll_wrapper(
    staff_client, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, output={})
    html = staff_client.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert 'class="ws-scrollwrap"' in html
    button = html.split('id="jump-bottom"')[1].split(">")[0]
    assert " hidden" in button and "aria-label=" in button
    assert 'data-lucide="arrow-down"' in html
```

## به‌روزرسانی اسناد

**`CLAUDE.md`:** قانون ۱۱ را با این متن عوض کن و قانون ۲۷ را بعد از ۲۶ اضافه کن.

- **۱۱. Orchestrator ویرایش نمی‌کند و کد اسلاید را نمی‌خواند.** چشم‌ها: `list_slides`، `slide_card`، `view_slide`، `look_slide`، `contact_sheet` (و `view_image`/`look` برای عکس)؛ دست‌ها: `delegate_edit` و `find_image`. دستور به ویرایشگر به زبان چیزهای دیدنی نوشته می‌شود (المان به زبان ساده، مشکل، مقدار هدف از DesignSpec، چه چیزی دست‌نخورده بماند)، نه سلکتور و شماره‌ی خط و کد؛ ویرایشگر خودش فایل را می‌خواند. تصمیم درباره‌ی یک اسلاید بدون دیدنش ممنوع است. ابزار `read_slide` به Orchestrator (چت و نود `review`) داده نمی‌شود.
- **۲۷. اسکرول روند کار:** جریان زنده هیچ‌وقت اسکرول کاربر را نمی‌پراند. فقط `settle()` در `panel.js` موقعیت `#flow-scroll` را می‌نویسد (دنبال‌کردن ته صفحه، یا نگه‌داشتن لنگر)؛ هیچ `scrollTop` یا `scrollIntoView` دیگری برای رویدادهای جریان نیست. حالت فقط با اسکرول خود کاربر عوض می‌شود و `#flow-scroll` باید `overflow-anchor: none` داشته باشد.

**`STATUS.md`:** ردیف فاز ۲۵ را اضافه کن («بریف اصلاحی: مرز نقش Orchestrator و اسکرول پایدار»)، «فاز جاری» و «سشن بعدی از اینجا شروع کند» را به‌روز کن، و این دو مورد را به فهرست «روی ماشین خودت» بیفزای: (۱) بعد از یک ساخت واقعی بنویس «عنوان اسلاید ۲ بزرگه» و بررسی کن `read_slide` نیامده و دستور `delegate_edit` بدون سلکتور و شماره‌ی خط است؛ (۲) در اجرای زنده وسط صفحه بایست، چند سطر قدیمی را باز کن و ببین هیچ پرشی نیست و دکمه کار می‌کند. نتیجه‌ی ابهام‌ها را هم همان‌جا بنویس.

**`docs/README.md`:** ردیف فاز ۲۵ را بعد از ردیف ۲۳ اضافه کن: عنوان «بریف اصلاحی: مرز Orchestrator و اسکرول پایدار»، خروجی «حذف `read_slide` از Orchestrator و شفاف‌کردن پرامپت‌ها؛ `settle()` با ResizeObserver و دکمه‌ی رفتن به آخرین رویداد»، لینک `phases/phase-25-corrections.md`.

**`docs/architecture-agents.md` §۸:** `read_slide` را از فهرست چشم‌های Orchestrator بردار و این جمله را اضافه کن: «Orchestrator کد اسلاید را نمی‌خواند؛ دستورش به ویرایشگر به زبان چیزهای دیدنی است و ویرایشگر خودش فایل را می‌خواند.»

## ترتیب اجرا و دستورها

1. بخش ۱ (سه فایل کد)، سپس `tests/test_orchestrator_boundary.py`.
2. بخش ۲ (`run_detail.html`، `panel.css`، `panel.js`)، سپس `tests/test_flow_scroll.py`.
3. اسناد.
4. اجرای کامل و commit:

```bash
uv run pytest tests/test_orchestrator_boundary.py tests/test_flow_scroll.py -q
uv run pytest tests/test_orchestrator_chat.py tests/test_qa_loop.py tests/test_workspace_page.py tests/test_panel_shell.py -q
make lint && make test && uv run python manage.py doctor
git add -A && git commit -m 'phase-25: orchestrator looks only, stable flow scroll'
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز؛ هیچ migration تازه‌ای ساخته نشده؛ تست guard فاز ۱۳ (بدون ایموجی و پیکان در قالب) سبز.
- [ ] **روی ماشین خودت (چت):** بعد از یک ساخت بنویس «عنوان اسلاید ۲ بزرگه». در روند کار `slide_card` و `view_slide` دیده شود و `read_slide` هرگز؛ دستور `delegate_edit` بدون سلکتور و شماره‌ی خط باشد؛ اولین ابزار ویرایشگر `fs_read` باشد.
- [ ] **روی ماشین خودت (review):** اجرایی که QA برایش blocker می‌دهد؛ Orchestrator با `slide_card` و `view_slide` نگاه کند و بدون خواندن کد `delegate_edit` بدهد.
- [ ] **روی ماشین خودت (اسکرول):** (الف) وسط یک اجرای زنده وسط صفحه بایست و ۳۰ ثانیه صبر کن: هیچ پرشی نیست و دکمه‌ی پایین دیده می‌شود. (ب) چند سطر قدیمی را باز کن و چند poll صبر کن: سطرهای باز می‌مانند و دید تکان نمی‌خورد. (ج) دکمه را بزن: می‌پرد ته و رویدادهای بعدی خودکار دیده می‌شوند؛ با اسکرول به بالا دنبال‌کردن قطع و دکمه برمی‌گردد.
- [ ] **روی ماشین خودت:** رفرش صفحه‌ی یک اجرای تمام‌شده ته صفحه می‌ماند؛ عرض ۳۶۰px دکمه روی ستون وسط است و روی کادر ورودی نمی‌افتد؛ تم روشن و تیره هر دو درست‌اند.
- [ ] `CLAUDE.md` (قانون ۱۱ بازنویسی‌شده و قانون ۲۷)، `STATUS.md`، `docs/README.md` و `docs/architecture-agents.md` به‌روزند.

## دام‌ها

- `.btn` در daisyUI مقدار `display` را تعیین می‌کند و ویژگی `hidden` را بی‌اثر می‌کند؛ قاعده‌ی `.ws-jump[hidden]` همین را درست می‌کند، حذفش نکن.
- `ResizeObserver` را روی `.ws-col` (و `#flow-scroll`) بگذار، نه روی `#flow`؛ `#flow` هر ثانیه جایگزین می‌شود و observer از دست می‌رود.
- دکمه اسکرول را **فوری** انجام می‌دهد، نه `smooth`؛ smooth وسط راه رویداد scroll می‌دهد و حالت را اشتباه عوض می‌کند.
- پنجره‌ی `quiet` (۱۵۰ میلی‌ثانیه) عمدی است: اگر کاربر دقیقاً بعد از یک swap اسکرول کند، همان یک تیک نادیده گرفته می‌شود و تیک بعدی درست کار می‌کند.
- شناسه‌های لنگر (`a-<id>`، `ph-<id>`، `ln-...`) باید بین pollها ثابت بمانند؛ در قالب‌ها عوضشان نکن.
- اگر `slide_card` اطلاعاتی را کم داشت، آن را به کارت (متن) اضافه کن، `read_slide` را برنگردان. فیلد `recent_changes[].diff` در کارت عمداً دست‌نخورده ماند.
- سطرهای باز بعد از هر جایگزینی جریان دوباره لود می‌شوند (لحظه‌ای اسپینر). این فاز فقط پرش را برطرف می‌کند؛ جلوگیری از این لود دوباره موکول به فاز بعدی است و اینجا انجام نشود.

## ابهام‌ها (با کنسول مرورگر قطعی کن و در `STATUS.md` بنویس)

1. آیا `htmx:beforeSwap` برای پاسخ‌های `hx-swap="none"` که فقط OOB دارند فایر می‌شود و `detail.shouldSwap` درست است؟ یک `console.log` موقت بگذار: با poll تغییرکرده باید `quiet` ست شود و با ۲۰۴ نه. اگر رویداد نیامد، همان شنونده را روی `htmx:oobBeforeSwap` بگذار.
2. اگر بعد از اصلاح هنوز در مرورگر خودت می‌پرد، موقتاً `anchor` و `fs.scrollTop` را لاگ کن. علت محتمل: عنصر لنگر `id` ندارد یا id بین pollها عوض می‌شود. منطق را پیچیده نکن؛ id را ثابت کن.
3. اگر بعد از حذف `read_slide` ویرایشگر گاهی المان اشتباه را عوض کرد، به پرامپت Orchestrator اضافه کن که موقعیت تقریبی المان در اسلاید را هم بگوید؛ ابزار خواندن کد را برنگردان.
