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
| ۴ | کلیک روی هر اجرا در فهرست، 404 | `href="{% url 'panel-run' r.pk %}\\"`؛ بک‌اسلش اضافه در فایل واقعی (در سند فاز ۴ نیست) | `runs.html` |
| ۵ | پیام «اجرا مشغول است» و خطای 409 دیده نمی‌شود | htmx 2 پاسخ 4xx را به‌طور پیش‌فرض swap نمی‌کند | `base.html` |
| ۶ | پیام خطای provider بدون پاک‌سازی در `LLMCall.error_message`، `key.last_error` و UI ذخیره می‌شود. بعضی providerها بخشی از کلید را در پیام 401 برمی‌گردانند، و تست `test_secret_never_lands_in_logs` فقط مسیر موفق را می‌سنجد | نبود `scrub` | `router.py` |
| ۷ | کلید چسبنده با ری‌استارت از بین می‌رود، دیکشنری `_STICKY` همیشه رشد می‌کند، و برای چت بدون `run_id` اصلاً کار نمی‌کند | حافظه‌ی پروسه به‌جای DB | `router.py` |
| ۸ | `ServiceKeyViewSet` مسیر `test` را از دست می‌دهد | override بدون `@action` | `api.py` |

## ۱. Gemini: نگه‌داشتن و بستن کلاینت
کلاینت در متغیر محلی نگه داشته و همان صدا زده می‌شود؛ استثنا با `map_gemini_error(exc)` و `from exc`، بستن در `finally` با `getattr(client, "close", None)` فقط اگر callable. همین الگو در `OpenAICompatAdapter.chat`.

## ۲. خطاهای `httpx2`
تشخیص با نام ماژول/کلاس نه import: `httpx`, `httpx2`, `httpcore`, `httpcore2` روی بخش اول `__module__`؛ `_transport_kind` تا ۴ پله در `__cause__`/`__context__`؛ `Status`→`None`، `Timeout`→`timeout`، وگرنه `network`. `map_gemini_error` اول این را می‌پرسد، بعد `genai_errors.APIError`؛ `import httpx` حذف.

## ۳. رنگ متن مدل
`github-markdown-css` از `base.html` حذف و جایش `.markdown-body` (فاز ۱۳: `panel.css`)؛ `color: inherit` + `background: transparent` رنگ را از والد می‌گیرد تا در هر تم و حباب خوانا بماند. بقیه‌ی قواعد (فاصله‌ها، لیست `list-style: revert`، تیترها، لینک `var(--color-primary)`، کد inline مونواسپیس با `direction: ltr`/`unicode-bidi: isolate`، `pre` اسکرول‌دار، جدول، نقل‌قول) رنگ را با `color-mix` روی `currentColor` می‌سازند؛ `direction: ltr` قبلی `pre` بماند.

## ۴. لینک اجراها
در `runs.html` بک‌اسلش انتهای `href` حذف می‌شود: `href="{% url 'panel-run' r.pk %}"`.

## ۵. پاسخ‌های 4xx در htmx
متای `htmx-config` در `<head>` قبل از htmx: `204` بدون swap، `[23]..` با swap، `409` با swap، `[45]..` بدون swap با `error: true`. جایگاه خطا `div#toast-slot` (`toast toast-top toast-start z-50`) با `toast(text)` که `div.alert.alert-error` می‌سازد و بعد از ۶۰۰۰ms برمی‌دارد؛ شنونده‌های `htmx:responseError` («خطا <status>») و `htmx:sendError` («ارتباط با سرور برقرار نشد»).

## ۶. پاک‌سازی کلید از پیام خطا
`scrub(text, *secrets)` هر رازِ غیرخالی با طول ≥ ۸ را `***` می‌کند. در `generate` بعد از `except LLMError as err:`: `err.message = scrub(err.message, key.secret)` و `err.args = (f"{err.kind}: {err.message}",)` — `args` اجباری است چون بعضی لایه‌ها `str(exc)` را لاگ می‌کنند؛ همین در `keytest.test_key` برای `e.message`. پس `LLMCall`، `last_error`، پاسخ API و UI از پیام پاک‌شده می‌آیند.

## ۷. کلید چسبنده از روی DB
`_STICKY` حذف و `_sticky_key_id(run_id, agent, step_order)` جایگزین: اگر `run_id` یا `agent` خالی باشد `None`، وگرنه آخرین `LLMCall` موفق همان سه‌گانه با `order_by("-id")` و `key_id`. در `generate`: `keys = _candidate_keys(step, profile, _sticky_key_id(run_id, agent, step.order))`. تصمیم: `LLMCall.run_id` = «شناسه‌ی دامنه»؛ فاز ۱۵ `ChatThread.id` را همان‌جا می‌گذارد و `enforce_budget` برای شناسه‌ی غیر‑`Run` بودجه‌ای نمی‌یابد و رد می‌شود.

## ۸. کلید سرویس‌ها
در `ServiceKeyViewSet` متد `test` حذف و `test = None` گذاشته می‌شود تا مسیر از router برداشته شود. تست واقعی در فاز ۱۷.

## تست‌ها
**`tests/test_phase12_hotfixes.py`** — همه با `pytest.mark.django_db`. پاسخ موفق از `types.GenerateContentResponse.model_validate` با `finish_reason: STOP` و `make_client(resp)` کلاینتی جعلی با `state.closed` مشترک که `__del__`/`close` می‌بندندش.
- `test_gemini_client_is_alive_during_the_call_and_closed_after` — پاسخ `ok` و سپس `state.closed`.
- `test_httpx2_errors_are_classified` — `httpx2.ReadTimeout`→`timeout`، `httpx2.ConnectError`/`httpcore2.ReadError`→`network`، `RuntimeError`→`unknown`.
- `test_secret_is_scrubbed_from_error_paths` — راز نه در `e.value.message`/`str(e.value)` نه در `LLMCall.error_message`/`ApiKey.last_error`.
- `test_sticky_key_survives_without_process_memory` — چهار `generate` با `run_id`/`agent="lab"` یک کلید؛ `_STICKY` نیست.
- `test_run_links_resolve` — با fixture `staff_client` (کاربر staff لاگین‌شده): `href="/panel/runs/<pk>/"` بدون بک‌اسلش و صفحه‌ی جزئیات ۲۰۰.
- `test_base_has_no_github_markdown_and_swaps_409` — نبود `github-markdown` و متای `htmx-config` با `"code":"409"`.

`test_gemini_chat_parses_response` و `test_gemini_block_reason_is_content_filter` بدون تغییر سبز می‌مانند (کلاینت جعلی‌شان `close` ندارد).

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
