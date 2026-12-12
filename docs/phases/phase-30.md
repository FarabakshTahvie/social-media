# فاز ۳۰ — رفع `UnicodeEncodeError`، ردیابی خطا و نمایش باز گزارش ایجنت‌ها

**هدف:**
- هیچ فایل متنی بدون `encoding="utf-8"` نوشته یا خوانده نشود و تستی این را برای همیشه نگه دارد.
- خطای حسابداری بعد از نوبت هرگز پاسخ تمام‌شده را از بین نبرد.
- هر خطای ذخیره‌شده یا نمایش‌داده‌شده محل خودش را (`فایل:خط`) داشته باشد و traceback بدون کلید در کنسول چاپ شود.
- گزارش ایجنت‌ها همیشه باز و کامل دیده شود، بدون تکرار گزارش نهایی Orchestrator.

**پیش‌نیاز:** فازهای ۰ تا ۲۹ سبز.
**وضعیت سند:** مرجع، اجرا نشده. بدون migration و بدون وابستگی تازه.

## قواعد سخت کار (نقض هرکدام اضافه‌کاری است)

1. **فقط این فایل‌ها را بخوان:**
   - `apps/workflows/{guards,solo,orchestrate,builders,orchestrator_chat,tools_slides,render_policy,skill_author,runner}.py`
   - `apps/panel/flow.py`
   - `apps/panel/templates/panel/{_flow_item,_flow_lanes}.html`
   - `apps/panel/static/panel/panel.css`
   - `Makefile`، `CLAUDE.md`، `STATUS.md`، `docs/README.md`
   - `tests/agent_fakes.py`
   - از تست‌های قدیمی فقط آن‌هایی که شکست خوردند.
2. **دستورهای مجاز:** `uv run pytest <فایل> -q`، `make lint`، `make test`، `uv run python manage.py doctor`، `git`، و یک بار `uv run python manage.py shell -c "..."` فقط برای وارسی در بخش معیار پذیرش. **هیچ migration**، `uv add` یا تماس شبکه‌ای.
3. **دست نزن به:** مدل‌ها، `settings.py`، `router.py`، `agent_loop.py`، `prompts.py`، گراف، `views.py`، `panel.js`، قالب‌های دیگر، و منطق ابزارها. در `flow.py` فقط `build_flow` و در `runner.py` فقط `_scrub_error` عوض می‌شود.
4. **ممنوع:**
   - پنهان‌کردن خطا به‌جای رفع ریشه، مثلاً `errors="replace"` یا `errors="ignore"` یا `try/except` دور `write_text`.
   - هر `try/except` تازه جز `safe_snapshot`.
   - فیلد یا کلاس تازه روی `Note`.
   - JS یا کتابخانه‌ی تازه.
   - `<details>` یا کوتاه‌کردن متن برای گزارش‌ها.
   - ایموجی و رنگ بیرون از توکن‌های `panel.css`.
   - `|safe`.
5. **تست:** فقط سه فایل بخش تست‌ها. تست قدیمی که با رفتار تازه تداخل دارد **بازنویسی شود، حذف نشود**.
6. **ابهام:** حدس نزن. اگر تست راهبر (AST) جای دیگری هم پیدا کرد، همان‌جا با `encoding="utf-8"` درستش کن و در `STATUS.md` بنویس.
7. **پایان:** `make lint && make test && uv run python manage.py doctor`، به‌روزرسانی اسناد و commit با پیام `phase-30: ...`.

## تصمیم‌ها

| موضوع | تصمیم |
| --- | --- |
| ریشه‌ی رمزنگاری | رفع در منبع (`encoding="utf-8"`). تست AST روی `apps/` و `config/` جلوی تکرارش را می‌گیرد. |
| `PYTHONUTF8=1` در Makefile | فقط تور ایمنی. حفاظت واقعی همان تست است، چون این متغیر فقط دستورهای اجراشده با `make` را می‌پوشاند. |
| حسابداری بعد از نوبت | `solo.safe_snapshot` هرگز استثنا نمی‌دهد و در شکست `Run.output` فعلی را برمی‌گرداند. اگر `{}` برمی‌گرداند، `scenario` و `approval` پاک می‌شدند، چون runner خروجی گره را جایگزین `Run.output` می‌کند. |
| ردیابی خطا | `guards.failure_text(exc, label)` سه کار می‌کند: متن کوتاه + `@ فایل:خط in تابع` برمی‌گرداند، traceback را با `scrub` در کنسول (`logging`) چاپ می‌کند، و کلید هرگز در متن یا لاگ نمی‌آید (قاعده‌ی ۲ و ۱۹). |
| گزارش ایجنت (`Note`) | همیشه باز، markdown کامل، بدون خلاصه. در حالت چندلانه خارج از `<details>` و زیر عنوان lane. |
| تکرار | گزارش نهایی Orchestrator که با پیام دستیار یکی است یک‌بار نشان داده می‌شود (همان پیام). |

## بخش ۱ — `encoding="utf-8"` در همه‌جا

فقط همین خطوط عوض می‌شوند.

**`apps/workflows/tools_slides.py`:**

```python
def init_workspace(root: Path, canvas: dict) -> None:
    """Called once per run: copy the kit and write the canvas so slides can use it."""
    shutil.copytree(KIT_DIR, Path(root) / "slide-kit", dirs_exist_ok=True)  # base.css + fonts/
    (Path(root) / "canvas.json").write_text(json.dumps(canvas), encoding="utf-8")
```

در `_canvas`:

```python
    return json.loads((ctx.workspace.root / "canvas.json").read_text(encoding="utf-8"))
```

در انتهای `build_manifest` (**همین‌جاست که خطا رخ داد**):

```python
    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
```

**`apps/workflows/solo.py`** (در `set_plan`) و **`apps/workflows/orchestrate.py`** (در `apply_plan`):

```python
    (root / "canvas.json").write_text(json.dumps(data["canvas"]), encoding="utf-8")
```

**`apps/workflows/render_policy.py`** (`RequestCache`):

```python
        return {**json.loads(meta.read_text(encoding="utf-8")), "body": body.read_bytes()}
```

```python
        meta.write_text(
            json.dumps({"url": url, "status": status, "content_type": content_type}),
            encoding="utf-8",
        )
```

**`apps/workflows/skill_author.py`:** در `_canvas`:

```python
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"width": 1080, "height": 1350}
```

و در `save`، آرگومان `design=`:

```python
design = (json.loads(design_p.read_text(encoding="utf-8")) if design_p.exists() else {},)
```

(این یکی خطای دیگری بود که منتظر ماندنش روی ویندوز نبود. `design.json` فارسی دارد و با `cp1252` خوانده می‌شد.)

**`Makefile`** (بعد از خط `.PHONY`):

```make
export PYTHONUTF8 := 1
```

برای اجرای مستقیم بدون make در PowerShell می‌توانی یک‌بار `setx PYTHONUTF8 1` بزنی (اختیاری).

## بخش ۲ — `apps/workflows/guards.py` (جایگزین کامل)

```python
"""Small guards shared by the long agent turns."""

import logging
import traceback
from pathlib import Path

from django.conf import settings

from apps.llm import router
from apps.workflows.models import Run

log = logging.getLogger(__name__)


class RunCancelled(Exception):
    """The user pressed cancel: stop before the next model call."""


def guarded(generate, max_tokens: int | None = None):
    """Wrap a generate function: refuse to call the model once the run is cancelled."""

    def wrapped(profile, messages, **kw):
        if Run.objects.filter(pk=kw.get("run_id"), status=Run.Status.CANCELLED).exists():
            raise RunCancelled
        if max_tokens:
            kw.setdefault("params", {"max_tokens": max_tokens})
        return generate(profile, messages, **kw)

    return wrapped


def _secrets() -> list[str]:
    """Every stored key. Never raises: this runs inside error handlers."""
    try:
        from apps.llm.models import ApiKey
        from apps.services.models import ServiceKey

        return [
            *ApiKey.objects.values_list("secret", flat=True),
            *ServiceKey.objects.values_list("secret", flat=True),
        ]
    except Exception:  # noqa: BLE001  (wrong encryption key, no table...)
        return []


def safe_error(exc: Exception, limit: int = 300) -> str:
    """'Type: message' with every stored key removed (rule 19)."""
    return router.scrub(f"{type(exc).__name__}: {str(exc)[:limit]}", *_secrets())


def _where(exc: BaseException) -> str:
    """The innermost frame of OUR code (not .venv): 'apps/workflows/x.py:12 in func'."""
    base = Path(settings.BASE_DIR).resolve()
    found = ""
    for f in traceback.extract_tb(exc.__traceback__):
        try:
            rel = Path(f.filename).resolve().relative_to(base)
        except (ValueError, OSError):
            continue
        if ".venv" in rel.parts or "site-packages" in rel.parts:
            continue
        found = f"{rel.as_posix()}:{f.lineno} in {f.name}"
    return found


def failure_text(exc: Exception, label: str = "", limit: int = 300) -> str:
    """The text a user may see, and a scrubbed traceback in the server console.

    Returns 'Type: message' and, when known, a second line '@ path:line in function'.
    No stored key is ever in the returned text or in the log (rules 2 and 19).
    """
    secrets = _secrets()
    trace = router.scrub("".join(traceback.format_exception(exc)), *secrets)
    log.error("%s failed:\n%s", label or "task", trace)
    short = router.scrub(f"{type(exc).__name__}: {str(exc)[:limit]}", *secrets)
    where = _where(exc)
    return f"{short}\n@ {where}" if where else short
```

### جاهایی که از آن استفاده می‌کنند

**`orchestrate.py`:** در importها `safe_error` را با `failure_text` عوض کن:

```python
from apps.workflows.guards import RunCancelled, failure_text, guarded
```

و در `build`:

```python
    except Exception as exc:  # noqa: BLE001
        reply = (
            f"خطا در این نوبت: {failure_text(exc, 'orchestrate.build')}\n"
            "بنویس «ادامه بده» تا از همین‌جا ادامه دهد."
        )
```

**`builders.py`:** در importها `safe_error` ← `failure_text`، و در `_safe`:

```python
        return {"scene": scene, "error": failure_text(exc, f"builder {scene}"), "retry": True}
```

**`orchestrator_chat.py`** (`run_turn`): در import لازی `from apps.workflows.guards import RunCancelled, failure_text` و:

```python
    except Exception as exc:  # noqa: BLE001  (a failed turn must still answer, never hang the UI)
        reply = f"خطا در این نوبت: {failure_text(exc, 'chat turn')}"
```

**`runner.py`:** تابع `_scrub_error` را کامل با این عوض کن. `make lint` import بلااستفاده‌ی `scrub` را پاک می‌کند:

```python
def _scrub_error(exc: Exception) -> str:
    from apps.workflows.guards import failure_text  # lazy: guards imports the models

    return failure_text(exc, "run", limit=2000)
```

## بخش ۳ — خطای حسابداری پاسخ را نمی‌کُشد

**`apps/workflows/solo.py`:** در import، `failure_text` را اضافه کن:

```python
from apps.workflows.guards import RunCancelled, failure_text, guarded
```

تابع `sync_output` را با این دو تابع جایگزین کن (`_snapshot` دست‌نخورده می‌ماند):

```python
def safe_snapshot(run_id) -> dict:
    """Run.output merged with the live slide state. NEVER raises.

    A failure here must not erase an answer the agent already gave, and must not wipe the plan or the
    approval state (the runner stores this dict as the new Run.output): on failure the current output stays.
    """
    out = Run.objects.filter(pk=run_id).values_list("output", flat=True).first() or {}
    try:
        return {**out, **_snapshot(run_id)}
    except Exception as exc:  # noqa: BLE001
        failure_text(exc, f"snapshot of run {run_id}")
        return out


def sync_output(run_id) -> None:
    Run.objects.filter(pk=run_id).update(output=safe_snapshot(run_id))
```

در `build` (گره‌ی `solo`) خط آخر را عوض کن:

```python
    return {"result": safe_snapshot(run_id)}
```

**`apps/workflows/orchestrate.py`:** تابع `snapshot` را این‌طور کن:

```python
def snapshot(run_id) -> dict:
    return solo.safe_snapshot(
        run_id
    )  # live slide lists merged into Run.output; plan and approval stay
```

## بخش ۴ — `apps/panel/flow.py` (فقط `build_flow`)

۱) کنار `last_action: Action | None = None` اضافه کن:

```python
    last_note: tuple[Phase, str, Note] | None = None
```

۲) شاخه‌ی `kind == 1` را کامل با این جایگزین کن:

```python
        if kind == 1:  # RunMessage: فاز جاری بسته می‌شود
            if obj.role == "assistant" and last_note:
                ph, key, note = last_note
                ln = ph.lanes.get(key)
                if ln and note in ln.items and obj.content.strip().startswith(note.text.strip()):
                    ln.items.remove(note)  # the same text is shown below as the reply itself
                    if not ln.items:
                        del ph.lanes[key]
            last_note = None
            phase, last_action = None, None
            open_.clear()
            chips = [names.get(str(x), str(x)) for x in (obj.attachments or [])]
            flow.items.append(Bubble(f"m{obj.id}", obj.role, obj.content, chips, at))
            continue
```

۳) شاخه‌ی `llm` را کامل با این جایگزین کن:

```python
        elif t == "llm":  # پاسخ بدون ابزار = گزارش یا جواب نهایی ایجنت
            text = (p.get("text") or "").strip()
            if text and not p.get("tool_calls"):
                ln = lane(e.agent, at)
                note = Note(e.id, text)
                ln.items.append(note)
                last_note = (phase, ln.agent, note)
```

## بخش ۵ — قالب‌ها و CSS

### `_flow_item.html`

بلوک `{% elif it.kind == "note" %} ... {% endif %}` (از ابتدای `elif` تا قبل از `{% elif it.kind == "qa" %}`) را با این جایگزین کن:

```html
{% elif it.kind == "note" %}
<div class="note" id="n-{{ it.id }}"><div class="markdown-body" data-md>{{ it.text }}</div></div>
```

### `_flow_lanes.html` (جایگزین کامل)

```html
{% load panel_extras %}
<div class="lanes">
  {% for lane in phase.lane_list %}
    {% if phase.single %}
      <div class="lane">{% for it in lane.items %}{% include "panel/_flow_item.html" %}{% endfor %}</div>
    {% else %}
      <div class="lane">
        <details id="ln-{{ phase.id }}-{{ forloop.counter }}" data-keep{% if lane.running and active %} open{% endif %}>
          <summary class="lane-head">
            {% icon "bot" "size-4" %}<span>{{ lane.label }}</span><span class="num">{{ lane.actions|length }}</span>
            {% if lane.running and active %}<span class="loading loading-dots loading-xs"></span>{% endif %}
          </summary>
          {% for it in lane.items %}{% if it.kind != "note" %}{% include "panel/_flow_item.html" %}{% endif %}{% endfor %}
        </details>
        {% for it in lane.items %}{% if it.kind == "note" %}{% include "panel/_flow_item.html" %}{% endif %}{% endfor %}
      </div>
    {% endif %}
  {% empty %}
    <div class="text-xs text-3">{% if active %}هنوز اقدامی ثبت نشده{% else %}این مرحله اقدامی نداشت{% endif %}</div>
  {% endfor %}
</div>
```

### `panel.css`

قاعده‌ی موجود `.note { padding: 4px 8px; font-size: .8125rem; color: var(--text-2); }` را با این سه خط جایگزین کن:

```css
.note { margin: 4px 0; padding: 4px 12px; border-inline-start: 2px solid var(--color-base-300); font-size: .875rem; line-height: 1.8; color: var(--color-base-content); }
.note .markdown-body > :first-child { margin-top: 0; }
.note .markdown-body > :last-child { margin-bottom: 0; }
```

## بخش ۶ — تست‌ها (فقط این سه فایل)

### `tests/test_utf8_io.py`

```python
import ast
from pathlib import Path

import pytest

from apps.workflows.models import Asset, Run
from apps.workflows.tools_slides import build_manifest

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("apps", "config")


def _flag(call: ast.Call) -> str | None:
    f, kw = call.func, {k.arg for k in call.keywords}
    if isinstance(f, ast.Attribute):
        if f.attr == "write_text" and "encoding" not in kw and len(call.args) < 2:
            return "write_text() without encoding"
        if f.attr == "read_text" and "encoding" not in kw and not call.args:
            return "read_text() without encoding"
    if isinstance(f, ast.Name) and f.id == "open":
        mode = next(
            (
                k.value.value
                for k in call.keywords
                if k.arg == "mode" and isinstance(k.value, ast.Constant)
            ),
            None,
        )
        if mode is None and len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
            mode = call.args[1].value
        if "b" not in (mode or "") and "encoding" not in kw and len(call.args) < 4:
            return "text-mode open() without encoding"
    return None


def test_every_text_file_access_names_its_encoding():
    """Windows opens text files as cp1252 unless told otherwise: one missing encoding loses a finished turn."""
    bad = []
    for top in SCANNED:
        for path in (ROOT / top).rglob("*.py"):
            if "migrations" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and (why := _flag(node)):
                    bad.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno} {why}")
    assert not bad, "\n".join(bad)


@pytest.mark.django_db
def test_manifest_keeps_characters_outside_cp1252(tmp_path):
    run = Run.objects.create(workflow="slides")
    Asset.objects.create(
        run=run,
        asset_id="img_aaaa0001",
        path="assets/x.jpg",
        sha256="x",
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
        source_url="https://x/y",
        caption="\u1405 عکس برج",
    )
    build_manifest(run.id, tmp_path)
    raw = (tmp_path / "manifest.json").read_bytes().decode("utf-8")
    assert "\u1405" in raw and "عکس برج" in raw
```

### `tests/test_failure_reports.py`

```python
import logging

import pytest

from tests.agent_fakes import Script, fake_renderer, make_deck, say

from apps.llm.models import ApiKey, Provider
from apps.workflows import guards, solo

pytestmark = pytest.mark.django_db


def test_failure_text_names_the_project_line_and_hides_stored_keys(caplog):
    caplog.set_level(logging.ERROR)
    ApiKey.objects.create(
        provider=Provider.objects.create(slug="p", name="p", kind="openai_compat"),
        label="k",
        secret="sk-test-123456789",
    )

    def where_it_fails():
        raise RuntimeError("provider said sk-test-123456789 is bad")

    try:
        where_it_fails()
    except RuntimeError as exc:
        text = guards.failure_text(exc, "t")
    assert text.splitlines()[0].startswith("RuntimeError:")
    assert "tests/test_failure_reports.py" in text and "in where_it_fails" in text
    assert "sk-test-123456789" not in text and "sk-test-123456789" not in caplog.text
    assert "Traceback" in caplog.text  # the console shows the whole path


def test_a_finished_turn_is_not_lost_when_the_bookkeeping_after_it_fails(monkeypatch, caplog):
    caplog.set_level(logging.ERROR)
    run = make_deck(1)  # output holds a plan and an approved state

    def boom(run_id):
        raise UnicodeEncodeError("charmap", "x", 0, 1, "character maps to <undefined>")

    monkeypatch.setattr(solo, "_snapshot", boom)
    res = solo.chat_turn(run, "سلام", renderer=fake_renderer, generate=Script(say("کار تمام شد")))
    assert res.text == "کار تمام شد"
    run.refresh_from_db()
    assert run.output["approval"]["status"] == "approved" and run.output["scenario"]["scenes"]
    assert "UnicodeEncodeError" in caplog.text and "snapshot of run" in caplog.text
    assert solo.safe_snapshot(run.id)["scenario"][
        "scenes"
    ]  # still never raises, still returns the saved plan
```

### `tests/test_flow_notes.py`

```python
from html.parser import HTMLParser

import pytest
from django.template.loader import render_to_string

from apps.panel.flow import build_flow
from apps.workflows.models import Run, RunEvent, RunMessage

pytestmark = pytest.mark.django_db

REPORT = "اسلایدها آماده است و هیچ مشکلی ندارد. " * 12  # longer than the old 240-character limit


class Depth(HTMLParser):
    """How many <details> are open around the first text that contains `needle`."""

    def __init__(self, needle):
        super().__init__(convert_charrefs=True)
        self.needle, self.depth, self.at = needle, 0, None

    def handle_starttag(self, tag, attrs):
        self.depth += tag == "details"

    def handle_endtag(self, tag):
        self.depth -= tag == "details"

    def handle_data(self, data):
        if self.at is None and self.needle in data:
            self.at = self.depth


def ev(run, type, agent="", **payload):
    return RunEvent.objects.create(run=run, type=type, agent=agent, payload=payload)


def acts(run, agent, why):
    ev(run, "tool_call", agent, tool="list_slides", why=why, args={})
    ev(run, "tool_result", agent, tool="list_slides", ok=True, text="x")


def new_run():
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    ev(run, "step", label="گفتگو با Orchestrator")
    return run


def notes(flow):
    return [i for ph in flow.phases for ln in ph.lane_list for i in ln.items if i.kind == "note"]


def lanes_html(run):
    flow = build_flow(run)
    return render_to_string(
        "panel/_flow_lanes.html",
        {"run": run, "phase": flow.phases[-1], "flow": flow, "active": False},
    )


def test_the_final_reply_is_shown_once_as_the_message_not_as_a_second_note():
    run = new_run()
    acts(run, "orchestrator", "بررسی")
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    RunMessage.objects.create(run=run, role="assistant", content=REPORT)
    flow = build_flow(run)
    assert notes(flow) == []
    assert [b.text for b in flow.items if b.kind == "bubble" and b.role == "assistant"] == [REPORT]


def test_a_note_that_is_not_the_reply_stays_and_an_empty_lane_disappears():
    run = new_run()
    acts(run, "builder:s1", "ساخت")
    ev(run, "llm", "builder:s1", text="ساخته شد؛ چک‌ها سبز.", tool_calls=[])
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    RunMessage.objects.create(run=run, role="assistant", content=REPORT)
    flow = build_flow(run)
    assert [n.text for n in notes(flow)] == ["ساخته شد؛ چک‌ها سبز."]
    assert [ln.agent for ln in flow.phases[0].lane_list] == [
        "builder:s1"
    ]  # the orchestrator lane had nothing else


def test_a_long_report_is_open_and_complete_in_a_single_lane():
    run = new_run()
    acts(run, "orchestrator", "بررسی")
    ev(run, "llm", "orchestrator", text=REPORT, tool_calls=[])
    html = lanes_html(run)
    assert html.count("اسلایدها آماده است") == 12 and "data-md" in html
    p = Depth("اسلایدها آماده است")
    p.feed(html)
    assert p.at == 0  # not inside any <details>


def test_in_a_team_phase_the_reports_of_builders_stay_visible_outside_the_closed_lane():
    run = new_run()
    acts(run, "orchestrator", "هماهنگی")
    acts(run, "builder:s1", "ساخت")
    ev(run, "llm", "builder:s1", text="گزارش سازنده: عنوان بزرگ شد.", tool_calls=[])
    ev(run, "llm", "image", text="گزارش تصویر: یک عکس مناسب پیدا شد.", tool_calls=[])
    html = lanes_html(run)
    for needle in ("گزارش سازنده", "گزارش تصویر"):
        p = Depth(needle)
        p.feed(html)
        assert p.at == 0, needle
    assert html.count("<details") >= 2  # the actions are still folded away
```

### تست‌های قدیمی

- هر تستی که `<details class="lane"` یا `class="note"` همراه `data-keep` یا بریدن ۱۴۰ کاراکتری را می‌سنجد (`test_flow.py`، `test_workspace_page.py`) برای رفتار تازه بازنویسی شود.
- هر تستی که خروجی دقیق `Run.error` یا `runner._scrub_error` را می‌سنجد فقط خط اول (`Type: message`) را بسنجد، چون خط دوم `@ فایل:خط` است.
- هر تستی که `guards.safe_error` یا `solo.sync_output` را با رفتار قدیمی می‌سنجد با `failure_text` و `safe_snapshot` بازنویسی شود.

## بخش ۷ — اسناد

**`CLAUDE.md`:** سه قاعده‌ی تازه:

- **۳۴. فایل متنی:** هر `read_text`، `write_text` و `open` متنی در `apps/` و `config/` `encoding="utf-8"` صریح دارد، چون ویندوز پیش‌فرض `cp1252` است. تست `test_utf8_io.py` با AST این را برای همه‌ی فایل‌ها می‌سنجد؛ `errors="replace"` برای پنهان‌کردن خطا ممنوع است.
- **۳۵. خطا:** حسابداری بعد از نوبت (`solo.safe_snapshot`) هرگز استثنا نمی‌دهد و `Run.output` را پاک نمی‌کند. هر خطای ذخیره‌شده یا نمایش‌داده‌شده از `guards.failure_text` می‌گذرد: `scrub`، محل خطا (`@ فایل:خط`) و traceback بدون کلید در کنسول.
- **۳۶. گزارش ایجنت‌ها:** `Note` (گزارش ایجنت‌ها) همیشه باز، کامل و با markdown نمایش داده می‌شود. در `<details>` یا کوتاه‌شده نیست. در حالت چندلانه زیر عنوان lane و بیرون از بخش جمع‌شونده می‌آید. گزارش نهایی که با `RunMessage` دستیار یکی است تکرار نمی‌شود.

در دام‌های شناخته‌شده: *پایتون ۳.۱۳ روی ویندوز متن را بدون `encoding` با `cp1252` می‌خواند و می‌نویسد؛ `json.dumps(ensure_ascii=False)` به فایل بدون `encoding` اولین کاراکتر خارج از `cp1252` را می‌شکند (عنوان عکس‌های وب این را دارند).*

**`STATUS.md`:** ردیف فاز ۳۰ با وضعیت ⚠. موارد «روی ماشین خودت»:
- (۱) پروژه‌ی قبلی را باز کن و بنویس «گزارش نهایی را دوباره بنویس»؛ نباید خطا بیاید.
- (۲) یک ساخت کامل جدید با جستجوی تصویر و ادامه‌ی چند نوبت؛ `manifest.json` را در `media/jobs/<run>/` با ویرایشگر UTF-8 باز کن.
- (۳) در روند کار گزارش سازنده‌ها و ایجنت تصویر بدون باز کردن هیچ بخشی دیده شود.

**`docs/README.md`:** ردیف تازه:

```markdown
| ۳۰ | رفع `UnicodeEncodeError` و نمایش گزارش‌ها | `encoding="utf-8"` همه‌جا + تست AST، `guards.failure_text` (محل خطا + لاگ بدون کلید)، `safe_snapshot`، گزارش ایجنت‌ها باز و بدون تکرار | [phase-30](phases/phase-30-utf8-and-reports.md) |
```

## ترتیب اجرا

1. بخش ۱ (رمزنگاری) و `tests/test_utf8_io.py`. اگر تست جای دیگری هم پیدا کرد، همان را با `encoding="utf-8"` درست کن.
2. بخش‌های ۲ و ۳ (`guards.py` و جاهای استفاده، `solo.py`، `orchestrate.py`) و `tests/test_failure_reports.py`.
3. بخش‌های ۴ و ۵ (`flow.py`، دو قالب، CSS) و `tests/test_flow_notes.py`، سپس بازنویسی تست‌های قدیمی.
4. اسناد و commit:

```bash
uv run pytest tests/test_utf8_io.py tests/test_failure_reports.py tests/test_flow_notes.py -q
make lint && make test && uv run python manage.py doctor
git add -A && git commit -m "phase-30: utf-8 file io, failure location, never lose a finished turn, open agent reports"
```

## معیار پذیرش

- [ ] `make lint && make test && uv run python manage.py doctor` سبز و هیچ migration تازه‌ای ساخته نشده.
- [ ] **روی ماشین خودت (ریشه‌ی باگ):** عنوان‌های عکس‌هایی که کاراکتر خارج از `cp1252` دارند را وارسی کن. نتیجه باید حداقل یک `asset_id` باشد:

```bash
uv run python manage.py shell -c "from apps.workflows.models import Asset; print([a.asset_id for a in Asset.objects.all() if any(ord(c) > 255 and not 0x600 <= ord(c) <= 0x6FF for c in (a.caption + a.alt))][:5])"
```

- [ ] **روی ماشین خودت (رفع):** همان پروژه را ادامه بده؛ نوبت به‌جای خطا با گزارش نهایی تمام شود. در کنسول هیچ traceback نیست.
- [ ] **روی ماشین خودت (ردیابی):** اگر خطای دیگری پیش آمد، پیام خط دوم `@ apps/...:خط in تابع` را دارد و کنسول traceback کامل را نشان می‌دهد.
- [ ] **روی ماشین خودت (گزارش‌ها):**
  - گزارش نهایی Orchestrator یک‌بار و باز دیده شود، نه به‌صورت `<details>` و نه تکراری.
  - گزارش هر سازنده و ایجنت تصویر زیر عنوان همان lane و بدون باز کردن چیزی خوانده شود.
  - با اسکرول بالا در حین اجرای زنده صفحه نپرد.
- [ ] `CLAUDE.md`، `STATUS.md` و `docs/README.md` به‌روزند.

## دام‌ها

- `PYTHONUTF8=1` در Makefile خطای نبودن `encoding` را روی ماشین خودت پنهان می‌کند. برای همین تست AST ملاک است و بدون آن کافی نیست.
- `failure_text` ممکن است یک قاب پروژه‌ای پیدا نکند (مثلاً خطای کامل داخل کتابخانه). در این صورت خط `@` نمی‌آید ولی traceback کامل در کنسول است.
- اگر متن نهایی Orchestrator با `RunMessage` کاملاً یکی نباشد (مثلاً بیش از ۲۰ هزار کاراکتر بریده شود)، هر دو دیده می‌شوند. این عمدی است، چون حذف نادرست گزارش بدتر از تکرار است.
- `safe_snapshot` در شکست `Run.output` قبلی را نگه می‌دارد. لیست `slides` ممکن است تا نوبت بعد کهنه بماند. درخت فایل از خود فایل‌ها خوانده می‌شود و تحت تأثیر نیست.
- ردیف‌های `error` قبلی در `RunEvent` همان‌طور می‌مانند. فقط خطاهای تازه خط `@` دارند.

## ابهام‌ها (با اجرای واقعی قطعی کن و در `STATUS.md` بنویس)

1. کاراکتر `\u1405` واقعاً در `Asset.caption` یا `alt` یک عکس است (دستور وارسی بالا). اگر در هیچ asset‌ای نبود، خطای دیگری هم‌زمان در کار است. در این صورت خط `@` در پیام تازه نشانش می‌دهد، چون سیستم حالا محل را می‌گوید.
2. آیا تست AST جای دیگری در `apps/` هم پیدا می‌کند؟ همان را درست کن.
