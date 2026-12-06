# فاز ۱۲ — رفع باگ‌های فوری

**هدف:** خطاهای فعلی Gateway و پنل رفع شوند تا فازهای UI روی پایه‌ی سالم ساخته شوند. قابلیت جدیدی اضافه نمی‌شود.
**پیش‌نیاز:** فازهای ۰ تا ۱۱.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده. تست‌ها را اجرا کن؛ اگر با متن سند نخواند، تست معیار است.

## باگ‌ها

| # | نشانه | علت | فایل |
| --- | --- | --- | --- |
| ۱ | تست کلید Gemini: `unknown RuntimeError: Cannot send a request, as the client has been closed.` | `self.client(...).models.generate_content(...)`؛ کلاینت موقت است و فقط `.models` از آن خوانده می‌شود. `Client.__del__` کلاینت HTTP را می‌بندد، پیش از ارسال درخواست. تست‌های قبلی کلاینت را با `SimpleNamespace` جایگزین کرده بودند و باگ را ندیدند | `adapters/gemini.py` |
| ۲ | خطای timeout و شبکه‌ی Gemini به‌جای `timeout` و `network`، `unknown` ثبت می‌شود و `retry_same` کار نمی‌کند | `google-genai` و `openai` در `uv.lock` به `httpx2` وابسته‌اند، ولی کد فقط `httpx.*` را چک می‌کند | `adapters/gemini.py` |
| ۳ | متن پاسخ مدل در چت و تایم‌لاین سفید و ناخواناست | `github-markdown.css` در Dark Mode سیستم `color: #f0f6fc` می‌گذارد، و `background: transparent` پس‌زمینه‌ی تیره‌اش را حذف می‌کند، پس متن سفید روی حباب روشن می‌ماند | `base.html` |
| ۴ | کلیک روی هر اجرا در فهرست، 404 | `href="{% url 'panel-run' r.pk %}\"`؛ بک‌اسلش اضافه در فایل واقعی (در سند فاز ۴ نیست) | `runs.html` |
| ۵ | پیام «اجرا مشغول است» و خطای 409 دیده نمی‌شود | htmx 2 پاسخ 4xx را به‌طور پیش‌فرض swap نمی‌کند | `base.html` |
| ۶ | پیام خطای provider بدون پاک‌سازی در `LLMCall.error_message`، `key.last_error` و UI ذخیره می‌شود. بعضی providerها بخشی از کلید را در پیام 401 برمی‌گردانند، و تست `test_secret_never_lands_in_logs` فقط مسیر موفق را می‌سنجد | نبود `scrub` | `router.py` |
| ۷ | کلید چسبنده با ری‌استارت از بین می‌رود، دیکشنری `_STICKY` همیشه رشد می‌کند، و برای چت بدون `run_id` اصلاً کار نمی‌کند | حافظه‌ی پروسه به‌جای DB | `router.py` |
| ۸ | `ServiceKeyViewSet` مسیر `test` را از دست می‌دهد | override بدون `@action` | `api.py` |

## ۱. Gemini: نگه‌داشتن و بستن کلاینت

```python
def chat(self, *, provider, api_key, model, messages, tools, params, timeout) -> ChatResult:
    system, contents = to_gemini(messages)
    config = build_config(system, tools, params)
    client = self.client(api_key, timeout)  # مرجع نگه داشته می‌شود تا __del__ زودهنگام صدا نخورد
    try:
        resp = client.models.generate_content(
            model=model.model_id, contents=contents, config=config
        )
    except Exception as exc:  # noqa: BLE001
        raise map_gemini_error(exc) from exc
    finally:
        close = getattr(client, "close", None)  # mockهای تست ممکن است close نداشته باشند
        if callable(close):
            close()
    ...  # ادامه‌ی پارس پاسخ بدون تغییر
```

همین الگو را در `OpenAICompatAdapter.chat` هم اعمال کن (`client = self.client(...)` و `client.close()` در `finally`)، تا کلاینت‌ها نشت نکنند و دو adapter یکسان باشند.

## ۲. خطاهای `httpx2`

نام کلاس‌های `httpx2` را تأیید نکرده‌ام، پس تشخیص بر اساس نام ماژول و کلاس است، نه import. `httpx.ReadTimeout` هم همان‌طور که تست قبلی می‌خواهد کار می‌کند.

```python
_NET_MODULES = {"httpx", "httpx2", "httpcore", "httpcore2"}


def _transport_kind(exc: BaseException) -> str | None:
    for _ in range(4):  # زنجیره‌ی __cause__ / __context__
        if exc is None:
            break
        if type(exc).__module__.split(".")[0] in _NET_MODULES:
            name = type(exc).__name__
            if "Status" in name:
                return None
            return "timeout" if "Timeout" in name else "network"
        exc = exc.__cause__ or exc.__context__
    return None


def map_gemini_error(exc: Exception) -> LLMError:
    kind = _transport_kind(exc)
    if kind:
        return LLMError(kind, f"{type(exc).__name__}: {exc}")
    if isinstance(exc, genai_errors.APIError):
        ...  # بدون تغییر
```
`import httpx` از `gemini.py` اگر دیگر استفاده نمی‌شود حذف شود.

## ۳. رنگ متن مدل

`github-markdown-css` را از `base.html` حذف کن و به‌جایش استایل زیر را بگذار (در فاز ۱۳ به `panel.css` منتقل می‌شود). رنگ از والد ارث می‌رسد، پس روی هر حباب و هر تم خوانا می‌ماند.

```css
.markdown-body { font-family: inherit; color: inherit; background: transparent; line-height: 1.8; overflow-wrap: anywhere; }
.markdown-body :where(p, ul, ol, pre, blockquote, table) { margin-block: .6em; }
.markdown-body :where(ul, ol) { padding-inline-start: 1.4em; list-style: revert; }
.markdown-body :where(h1, h2, h3, h4) { font-weight: 600; margin-block: 1em .4em; line-height: 1.4; }
.markdown-body h1 { font-size: 1.25rem } .markdown-body h2 { font-size: 1.125rem } .markdown-body h3 { font-size: 1rem }
.markdown-body a { color: var(--color-primary); text-decoration: underline; }
.markdown-body :not(pre) > code { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; background: color-mix(in oklab, currentColor 8%, transparent); padding: .1em .35em; border-radius: 4px; direction: ltr; unicode-bidi: isolate; }
.markdown-body pre { background: color-mix(in oklab, currentColor 6%, transparent); padding: .75rem 1rem; border-radius: 8px; overflow: auto; }
.markdown-body pre code.hljs { background: transparent; padding: 0; }
.markdown-body table { border-collapse: collapse; }
.markdown-body :where(th, td) { border: 1px solid color-mix(in oklab, currentColor 12%, transparent); padding: .3em .6em; }
.markdown-body blockquote { border-inline-start: 3px solid color-mix(in oklab, currentColor 20%, transparent); padding-inline-start: .8em; opacity: .85; }
```
قاعده‌های `direction: ltr` برای `pre` که قبلاً بود بماند.

## ۴. لینک اجراها

در `runs.html` بک‌اسلش را بردار: `href="{% url 'panel-run' r.pk %}"`.

## ۵. پاسخ‌های 4xx در htmx

در `<head>` و قبل از اسکریپت htmx:

```html
<meta name="htmx-config" content='{"responseHandling":[{"code":"204","swap":false},{"code":"[23]..","swap":true},{"code":"409","swap":true},{"code":"[45]..","swap":false,"error":true}]}'>
```
و یک جایگاه خطای ساده تا فاز ۱۳ toast کامل را جایگزین کند:

```html
<div id="toast-slot" class="toast toast-top toast-start z-50"></div>
<script>
  const toast = (text) => {
    const el = document.createElement("div");
    el.className = "alert alert-error"; el.textContent = text;
    document.getElementById("toast-slot").appendChild(el);
    setTimeout(() => el.remove(), 6000);
  };
  document.body.addEventListener("htmx:responseError", (e) => toast(`خطا ${e.detail.xhr.status}`));
  document.body.addEventListener("htmx:sendError", () => toast("ارتباط با سرور برقرار نشد"));
</script>
```

## ۶. پاک‌سازی کلید از پیام خطا

```python
def scrub(text: str, *secrets: str) -> str:
    for s in secrets:
        if s and len(s) >= 8:
            text = text.replace(s, "***")
    return text
```
در `generate`، بلافاصله بعد از `except LLMError as err:`:

```python
err.message = scrub(err.message, key.secret)
err.args = (f"{err.kind}: {err.message}",)
```
و در `keytest.test_key` همین کار برای `e.message`. تا اینجا هر چیزی که ذخیره یا برگردانده می‌شود (`LLMCall`، `ApiKey.last_error`، پاسخ API، UI) از یک `err.message` پاک‌شده می‌آید.

## ۷. کلید چسبنده از روی DB

`_STICKY` را حذف کن و جایش:

```python
def _sticky_key_id(run_id, agent: str, step_order: int) -> int | None:
    """کلیدی که آخرین تماس موفق همین (run, agent, step) با آن انجام شد."""
    if not (run_id and agent):
        return None
    return (
        LLMCall.objects.filter(run_id=run_id, agent=agent, step_order=step_order, ok=True)
        .order_by("-id")
        .values_list("key_id", flat=True)
        .first()
    )
```
در `generate`:
```python
keys = _candidate_keys(step, profile, _sticky_key_id(run_id, agent, step.order))
```
و خط‌های `sticky_key = ...` و `_STICKY[sticky_key] = key.pk` را بردار.
تصمیم: ستون `LLMCall.run_id` از این پس «شناسه‌ی دامنه» است. برای چت آزمایشگاه (فاز ۱۵) `ChatThread.id` همان‌جا می‌رود. هر دو UUID هستند و `enforce_budget` برای شناسه‌ای که `Run` نیست بودجه‌ای پیدا نمی‌کند و رد می‌شود.

## ۸. کلید سرویس‌ها

در `ServiceKeyViewSet` متد `test` را حذف کن و `test = None` بگذار، تا مسیر از router برداشته شود. تست واقعی در فاز ۱۷ پیاده می‌شود.

## تست‌ها

**`tests/test_phase12_hotfixes.py`**

```python
import uuid
from types import SimpleNamespace

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from google.genai import types

from apps.llm import router
from apps.llm.adapters import gemini as gm
from apps.llm.errors import LLMError
from apps.llm.models import ApiKey, LLMCall, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
OK = types.GenerateContentResponse.model_validate(
    {
        "candidates": [
            {"content": {"role": "model", "parts": [{"text": "ok"}]}, "finish_reason": "STOP"}
        ]
    }
)


def make_client(resp):
    """شبیه‌ساز رفتار SDK: __del__ کلاینت، حالت مشترک را می‌بندد؛ models به خود کلاینت وصل نیست."""
    state = SimpleNamespace(closed=False)

    class FakeClient:
        def __init__(self, **kw):
            def gen(model, contents, config):
                if state.closed:
                    raise RuntimeError("Cannot send a request, as the client has been closed.")
                return resp

            self.models = SimpleNamespace(generate_content=gen)

        def close(self):
            state.closed = True

        def __del__(self):
            state.closed = True

    return FakeClient, state


def test_gemini_client_is_alive_during_the_call_and_closed_after(monkeypatch):
    cls, state = make_client(OK)
    monkeypatch.setattr(gm.genai, "Client", cls)
    r = gm.GeminiAdapter().chat(
        provider=None,
        api_key="k",
        model=SimpleNamespace(model_id="m"),
        messages=[{"role": "user", "content": "hi"}],
        tools=None,
        params={},
        timeout=5,
    )
    assert r.text == "ok" and state.closed  # بعد از تماس بسته می‌شود


def _exc(module, name):
    cls = type(name, (Exception,), {})
    cls.__module__ = module
    return cls("x")


def test_httpx2_errors_are_classified():
    assert gm.map_gemini_error(_exc("httpx2", "ReadTimeout")).kind == "timeout"
    assert gm.map_gemini_error(_exc("httpx2", "ConnectError")).kind == "network"
    assert gm.map_gemini_error(_exc("httpcore2", "ReadError")).kind == "network"
    assert gm.map_gemini_error(RuntimeError("boom")).kind == "unknown"


def test_secret_is_scrubbed_from_error_paths(monkeypatch):
    call_command("seed_models")
    secret = "AIzaSECRETSECRET99"
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g", secret=secret)

    class Boom:
        def chat(self, **kw):
            raise LLMError("bad_request", f"key {kw['api_key']} rejected", status=400)

    monkeypatch.setitem(router.ADAPTERS, "gemini", Boom())
    with pytest.raises(LLMError) as e:
        router.generate("chat", [{"role": "user", "content": "x"}])
    assert secret not in e.value.message and secret not in str(e.value)
    assert secret not in LLMCall.objects.get().error_message
    assert secret not in ApiKey.objects.get().last_error


def test_sticky_key_survives_without_process_memory(monkeypatch):
    call_command("seed_models")
    g = Provider.objects.get(slug="gemini")
    for label in ("g1", "g2"):
        ApiKey.objects.create(provider=g, label=label, secret=f"secret-{label}")
    used = []

    class Fake:
        def chat(self, **kw):
            used.append(kw["api_key"])
            return ChatResult(text="a", usage=Usage(input_tokens=1, output_tokens=1))

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    scope = uuid.uuid4()  # مثلاً شناسه‌ی یک گفتگو
    for _ in range(4):
        router.generate("chat", [{"role": "user", "content": "x"}], run_id=scope, agent="lab")
    assert len(set(used)) == 1 and not hasattr(router, "_STICKY")


@pytest.fixture
def staff_client():
    u = get_user_model().objects.create_user("a", password="x", is_staff=True)
    c = Client()
    c.force_login(u)
    return c


def test_run_links_resolve(staff_client):
    run = Run.objects.create(workflow="demo")
    html = staff_client.get("/panel/runs/").content.decode()
    assert f'href="/panel/runs/{run.pk}/"' in html and "\\" not in html.split("href=")[1][:80]
    assert staff_client.get(f"/panel/runs/{run.pk}/").status_code == 200


def test_base_has_no_github_markdown_and_swaps_409(staff_client):
    html = staff_client.get("/panel/keys/").content.decode()
    assert "github-markdown" not in html
    assert 'name="htmx-config"' in html and '"code":"409"' in html
```
تست‌های قبلی `test_gemini_chat_parses_response` و `test_gemini_block_reason_is_content_filter` بدون تغییر سبز می‌مانند (کلاینت جعلی‌شان `close` ندارد و `getattr` آن را رد می‌کند).

## معیار پذیرش
- [ ] `make lint && make test` سبز؛ تست رگرسیون Gemini قبل از fix قرمز و بعد از آن سبز است (یک بار با `git stash` بررسی کن).
- [ ] **روی ماشین خودت:** «تست» روی کلید Gemini واقعی `OK` می‌دهد.
- [ ] **روی ماشین خودت:** سیستم‌عامل را روی Dark بگذار؛ پاسخ مدل در چت و تایم‌لاین خوانا است. روی Light هم همین‌طور.
- [ ] لینک اجراها باز می‌شود. وقتی `/panel/runs/<id>/chat/` را وسط کار می‌زنی، پیام «اجرا هنوز مشغول است» دیده می‌شود.
- [ ] کلید غلط عمداً بگذار؛ هیچ‌جای UI، `LLMCall` و `last_error` رشته‌ی کلید نیست.

## دام‌ها
- `del` و refcount: این باگ فقط در CPython با شمارش مرجع فوری رخ می‌دهد؛ تست رگرسیون هم به همین وابسته است.
- `err.args` را حتماً به‌روز کن؛ بعضی لایه‌ها `str(exc)` را لاگ می‌کنند.
- بعد از حذف `_STICKY` یک query اضافه در هر `generate` با `run_id` و `agent` داریم؛ برای ابزار تک‌کاربره اهمیتی ندارد.
