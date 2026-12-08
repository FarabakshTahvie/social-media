# فاز ۱۵ — آزمایشگاه مدل‌ها: تاریخچه، پیوست و هشدار انقضای کش

**هدف:** صفحه‌ی «چت» که به همه‌ی ایجنت‌ها وصل بود و کاربر را گیج می‌کرد، به **آزمایشگاه مدل‌ها** تبدیل شود: ابزار تست پروفایل و کلید، با تاریخچه‌ی ذخیره‌شده، پیوست تصویر و صوت، و **مودال هشدار هزینه** وقتی گفتگوی قدیمی ادامه پیدا می‌کند. همان مودال و پیوست در چت Orchestrator هر پروژه هم کار کند.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۴ (مدل `Upload`، آپلود و toast).
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل‌ها

- `/panel/playground/` هر بار تاریخچه را پاک می‌کند (`request.session["pg"] = []`) و هیچ مدلی برای گفتگو نیست؛ رفرش یعنی از دست رفتن همه‌چیز.
- منوی پروفایل ۹ پروفایل داخلی را نشان می‌دهد (`web_cleaner`, `builder`, `skill_author` ...) و کاربر فکر می‌کند اینجا جای ساخت اسلاید است؛ در حالی که فقط یک `router.generate` ساده بدون ابزار و گراف است.
- گفتگو `run_id` ندارد، پس کلید چسبنده کار نمی‌کند: با استراتژی `smart` هر نوبت روی کلید دیگری می‌رود و کش هر بار می‌پرد.
- هیچ هشداری نیست که کش پیشوندی ارائه‌دهنده منقضی می‌شود و ادامه‌ی گفتگوی قدیمی کل کانتکست را دوباره با قیمت کامل حساب می‌کند.
- نه چت آزمایشگاه و نه چت پروژه پیوست ندارند، با آنکه آداپتر Gemini از `image_url` و `input_audio` پشتیبانی می‌کند.

## تصمیم‌ها

1. **نام و نقش:** «آزمایشگاه مدل‌ها»؛ پیش‌فرض فقط پروفایل‌های `chat`، `vision`، `transcript` را نشان می‌دهد و یک گزینه‌ی «نمایش همه‌ی پروفایل‌ها» دارد. بالای صفحه یک خط توضیح: «اینجا برای آزمودن مدل و کلید است؛ برای ساخت اسلاید از "پروژه‌ی جدید" شروع کن.»
2. **دامنه‌ی چسبندگی کلید:** `ChatThread.id` به‌عنوان `run_id` و `agent="lab"` به `router.generate` می‌رود (فاز ۱۲)، پس کلید گفتگو ثابت می‌ماند و کش هم می‌ماند.
3. **تاریخچه append-only:** پیام‌ها و پیوست‌ها هرگز وسط تاریخچه عوض نمی‌شوند (قاعده‌ی کش پیشوندی). تصویر پیوست‌شده در همه‌ی نوبت‌های بعد با **همان بایت‌ها** فرستاده می‌شود؛ بنابراین نسخه‌ی کوچک‌شده‌ی ثابت (`image_data_url`) از روی فایل ذخیره‌شده ساخته می‌شود. سقف: ۶ پیوست در هر گفتگو و یک نشانگر «حجم کانتکست».
4. **TTL کش داده است:** فیلد `Provider.cache_ttl_seconds` (پیش‌فرض ۳۰۰ ثانیه، در ادمین ویرایش‌پذیر). مقدار واقعی هر provider را با نگاه به ستون `cached_tokens` تنظیم کن؛ من اعداد رسمی را نمی‌دانم و پیش‌فرض عمداً محافظه‌کارانه است.
5. **مودال فقط وقتی می‌آید که ارزشش را داشته باشد:** گفتگو آخرین تماس موفق قدیمی‌تر از TTL و حجم کانتکست ≥ `CACHE_WARN_MIN_TOKENS` (پیش‌فرض ۳۰۰۰).
6. ضبط صدا از میکروفون در این فاز نیست: مرورگر `webm` تولید می‌کند و `FORMATS` آن را ندارد. فقط آپلود فایل.

## مدل‌ها

**`apps/panel/models.py`** (`makemigrations panel`)

```python
import uuid

from django.db import models


class ChatThread(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200, blank=True)
    profile = models.CharField(max_length=60, default="chat")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        ordering = ["-updated_at"]


class ChatMessage(models.Model):
    thread = models.ForeignKey(ChatThread, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10)  # user | assistant
    content = models.TextField(blank=True)
    attachments = models.JSONField(default=list, blank=True)  # فهرست uuid آپلودها، به ترتیب
    llm_call_id = models.PositiveIntegerField(null=True, blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
```

**`apps/llm/models.py`** (+ migration `llm`)

```python
class Provider(models.Model):
    ...
    cache_ttl_seconds = models.PositiveIntegerField(
        default=300, help_text="After this idle time the provider-side prompt cache may be gone."
    )
```
به `ProviderAdmin.list_display` اضافه شود. **`settings.py`:** `CACHE_WARN_MIN_TOKENS = env.int("CACHE_WARN_MIN_TOKENS", default=3000)` و `LAB_PROFILES = ("chat", "vision", "transcript")`.

## منطق مشترک

**`apps/panel/chat.py`**

```python
import base64

from django.conf import settings
from django.utils import timezone

from apps.llm.models import LLMCall, Profile
from apps.workflows.assets import image_data_url
from apps.workflows.models import Upload
from apps.workflows.transcript import FORMATS

MAX_ATTACHMENTS = 6


def upload_part(u: Upload) -> dict:
    if u.kind == "audio":
        fmt = FORMATS[u.abspath().suffix.lower()]
        return {
            "type": "input_audio",
            "input_audio": {
                "data": base64.b64encode(u.abspath().read_bytes()).decode(),
                "format": fmt,
            },
        }
    return {"type": "image_url", "image_url": {"url": image_data_url(u.abspath())}}


def build_messages(thread) -> list[dict]:
    out = []
    for m in thread.messages.all():
        if m.role == "assistant" and not m.content:
            continue  # پیام خطا به مدل نمی‌رود
        if m.role == "user" and m.attachments:
            by_id = {str(u.pk): u for u in Upload.objects.filter(pk__in=m.attachments)}
            parts = [{"type": "text", "text": m.content or "(بدون متن)"}]
            parts += [upload_part(by_id[i]) for i in m.attachments if i in by_id]  # ترتیب ثابت
            out.append({"role": "user", "content": parts})
        else:
            out.append({"role": m.role, "content": m.content})
    return out


def cache_state(scope_id, *, agent: str | None = None) -> dict | None:
    """وضعیت کش پروایدر برای ادامه‌ی یک گفتگو (آخرین تماس موفق همین scope)."""
    qs = LLMCall.objects.filter(run_id=scope_id, ok=True)
    if agent:
        qs = qs.filter(agent=agent)
    last = qs.select_related("model__provider").order_by("-id").first()
    if not last or not last.model:
        return None
    ttl = last.model.provider.cache_ttl_seconds
    age = (timezone.now() - last.created_at).total_seconds()
    tokens = last.input_tokens + last.output_tokens
    price = last.model.price_in_per_m
    return {
        "age": age,
        "ttl": ttl,
        "tokens": tokens,
        "model": last.model.display_name,
        "last_at": last.created_at,
        "stale": age > ttl and tokens >= settings.CACHE_WARN_MIN_TOKENS,
        "max_usd": (last.input_tokens * price / 1_000_000)
        if price is not None
        else None,  # حد بالا: بدون کش
    }


def capability_problem(profile_slug: str, uploads: list[Upload]) -> str | None:
    """اگر اولین گام فعال پروفایل از نوع پیوست پشتیبانی نکند، fallback بعدی خطا را پنهان نمی‌کند (bad_request = fail)."""
    if not uploads:
        return None
    step = (
        Profile.objects.get(slug=profile_slug)
        .steps.select_related("model__provider")
        .filter(model__is_active=True)
        .first()
    )
    if not step:
        return "این پروفایل هیچ مدل فعالی ندارد"
    if any(u.kind in ("image", "logo") for u in uploads) and not step.model.supports_vision:
        return f"مدل اول این پروفایل ({step.model.display_name}) تصویر را نمی‌فهمد؛ پروفایل vision یا chat را انتخاب کن"
    if any(u.kind == "audio" for u in uploads) and step.model.provider.kind != "gemini":
        return "فایل صوتی فعلاً فقط با مدل‌های Gemini پشتیبانی می‌شود (پروفایل transcript)"
    return None
```

## نمایش‌ها (`views.py`) و مسیرها

| مسیر | کار |
| --- | --- |
| `GET /panel/lab/` | فهرست گفتگوها و حالت خالی |
| `POST /panel/lab/new/` | ساخت گفتگو (`profile`) و `HX-Redirect` |
| `GET /panel/lab/<uuid>/` | گفتگو (سایدبار تاریخچه + پیام‌ها + نوشتن) |
| `POST /panel/lab/<uuid>/send/` | ارسال پیام |
| `POST /panel/lab/<uuid>/rename/`، `/delete/` | تغییر نام و حذف |
| `GET /panel/playground/` | ریدایرکت 302 به `/panel/lab/` |

```python
@staff
@require_POST
def lab_send(request, pk):
    thread = get_object_or_404(ChatThread, pk=pk)
    text = request.POST.get("message", "").strip()
    ids = request.POST.getlist("upload")
    if not text and not ids:
        return HttpResponse(status=204)
    order = {i: n for n, i in enumerate(ids)}
    uploads = sorted(Upload.objects.filter(pk__in=ids), key=lambda u: order[str(u.pk)])
    used = sum(len(m.attachments) for m in thread.messages.all())
    if used + len(uploads) > MAX_ATTACHMENTS:
        return toast(
            HttpResponse(status=422),
            f"هر گفتگو حداکثر {MAX_ATTACHMENTS} پیوست دارد؛ گفتگوی تازه شروع کن",
            "error",
        )
    if problem := capability_problem(thread.profile, uploads):
        return toast(HttpResponse(status=422), problem, "error")
    if not request.POST.get("confirm_stale"):
        st = cache_state(thread.pk, agent="lab")
        if st and st["stale"]:
            resp = render(
                request,
                "panel/_stale_modal.html",
                {
                    "st": st,
                    "post_url": request.path,
                    "target": "#log",
                    "swap": "beforeend scroll:bottom",
                    "new_url": reverse("panel-lab-new"),
                    "fields": {"message": text, "upload": ids, "confirm_stale": "1"},
                },
            )
            resp["HX-Retarget"], resp["HX-Reswap"] = "#modal-slot", "innerHTML"
            return resp
    user_msg = ChatMessage.objects.create(
        thread=thread, role="user", content=text, attachments=[str(u.pk) for u in uploads]
    )
    if not thread.title:
        thread.title = (text or uploads[0].original_name)[:50]
        thread.save(update_fields=["title", "updated_at"])
    try:
        res = router.generate(thread.profile, build_messages(thread), run_id=thread.pk, agent="lab")
    except (AllAttemptsFailed, LLMError) as exc:
        detail = (
            json.dumps(exc.attempts, ensure_ascii=False)
            if isinstance(exc, AllAttemptsFailed)
            else f"{exc.kind}: {exc.message[:300]}"
        )
        bot = ChatMessage.objects.create(thread=thread, role="assistant", error=detail)
    else:
        bot = ChatMessage.objects.create(
            thread=thread, role="assistant", content=res.text, llm_call_id=res.call_id
        )
    thread.save(update_fields=["updated_at"])
    return render(
        request, "panel/_lab_turn.html", {"user": user_msg, "bot": bot, "call": _call(bot)}
    )
```
`BudgetExceeded` در آزمایشگاه رخ نمی‌دهد (شناسه‌ی گفتگو `Run` نیست)؛ هزینه را همان نشانگر نشان می‌دهد.

**`_stale_modal.html`** (مشترک بین آزمایشگاه و چت پروژه):

```html
{% load panel_extras humanize %}
<dialog class="modal modal-open" id="stale-modal">
  <div class="modal-box">
    <h3 class="flex items-center gap-2 text-base font-medium">{% icon "clock" %}ادامه‌ی یک گفتگوی قدیمی</h3>
    <p class="mt-3 text-sm leading-7">
      آخرین پاسخ این گفتگو <b>{{ st.last_at|timesince }}</b> پیش بوده. کش پرامپت <b>{{ st.model }}</b>
      معمولاً بعد از حدود <span class="num">{{ st.ttl }}</span> ثانیه بی‌کاری از بین می‌رود.
      ادامه‌ی همین گفتگو ممکن است کل کانتکست قبلی (حدود <span class="num">{{ st.tokens }}</span> توکن)
      را دوباره با قیمت کامل ورودی حساب کند{% if st.max_usd is not None %}، تا حدود <span class="num">${{ st.max_usd|floatformat:4 }}</span>{% endif %}.
    </p>
    <form class="modal-action" hx-post="{{ post_url }}" hx-target="{{ target }}" hx-swap="{{ swap }}"
          hx-on::after-request="document.getElementById('stale-modal').remove()">
      {% for k, v in fields.items %}{% if v|length and v.0|length > 1 and k == "upload" %}{% for i in v %}<input type="hidden" name="upload" value="{{ i }}">{% endfor %}{% else %}<input type="hidden" name="{{ k }}" value="{{ v }}">{% endif %}{% endfor %}
      <button type="button" class="btn btn-ghost" onclick="document.getElementById('stale-modal').remove()">انصراف</button>
      {% if new_url %}<button type="button" class="btn" hx-post="{{ new_url }}" hx-vals='{"profile": "{{ profile }}"}'>گفتگوی تازه</button>{% endif %}
      <button class="btn btn-primary">ادامه با همین گفتگو</button>
    </form>
  </div>
</dialog>
```
حلقه‌ی `fields` را ساده‌تر بنویس: برای `upload` لیست `<input name="upload">` بساز و برای بقیه یک hidden؛ منطق بالا فقط طرح است. «گفتگوی تازه» پیام فعلی را در `session["draft"]` می‌گذارد و به گفتگوی جدید می‌رود تا در جعبه‌ی نوشتن پر شود.

**چت پروژه** (`run_chat` در `views.py`): قبل از ساخت `RunMessage`:

```python
if not request.POST.get("confirm_stale"):
    st = cache_state(run.pk, agent="orchestrator")
    if st and st["stale"]:
        resp = render(
            request,
            "panel/_stale_modal.html",
            {
                "st": st,
                "post_url": request.path,
                "target": "#chat-slot",
                "swap": "outerHTML",
                "fields": {"message": text, "upload": ids, "confirm_stale": "1"},
            },
        )
        resp["HX-Retarget"], resp["HX-Reswap"] = "#modal-slot", "innerHTML"
        return resp
```
(در چت پروژه دکمه‌ی «گفتگوی تازه» نیست.)

## پیوست در چت پروژه

- `RunMessage.attachments = JSONField(default=list)` (migrate `workflows`).
- هنگام ارسال: هر `Upload` با `register_upload` به `Asset` تبدیل می‌شود؛ متن پیام به Orchestrator به‌علاوه‌ی یک خط می‌رود: `ATTACHED: img_ab12cd34 (logo, "acme.svg", 512x256)`. تاریخچه همان `RunMessage` است و این خط هنگام ساخت تاریخچه از `attachments` بازسازی می‌شود تا بایت‌به‌بایت ثابت بماند. **هیچ بایت تصویر در تاریخچه نیست** (قاعده‌ی ۴).
- به `CHAT_TOOLS` اضافه شود: `LOOK_TOOL` و `VIEW_TOOL` (از `tools_media`)، تا Orchestrator با `asset_id` تصویر کاربر را ببیند، و به `delegate_edit` بگوید «`img_ab12cd34` را در اسلاید ۲ بگذار».
- در `prompts.ORCHESTRATOR_CHAT` یک بند: «پیوست‌های کاربر با `ATTACHED:` می‌آیند؛ قبل از استفاده با look یا view_image نگاهشان کن.»

## رابط

- **سایدبار تاریخچه** (۲۶۰px): دکمه‌ی «گفتگوی تازه»، فهرست با عنوان، پروفایل (چیپ) و زمان نسبی؛ ردیف فعال با پله‌ی سطح؛ نگه‌داشتن موس: آیکون‌های تغییر نام و حذف (`hx-confirm`).
- **هدر گفتگو:** انتخاب پروفایل (فقط برای گفتگوی خالی؛ بعد قفل می‌شود)، «نمایش همه‌ی پروفایل‌ها»، نشانگر حجم کانتکست (`~N توکن`، نوار باریک نسبت به `context_window` مدل آخر).
- **جعبه‌ی نوشتن:** textarea (Enter ارسال، Shift+Enter خط تازه)، دکمه‌ی گیره‌ی کاغذ (`paperclip`) که `POST /panel/uploads/` می‌زند و چیپ‌ها را بالای جعبه می‌گذارد، دکمه‌ی ارسال.
- **هر پاسخ مدل:** متن، و نوار ریز: مدل، کلید، تلاش، توکن (`num mono`)، تاخیر، «جزئیات».
- **پیام خطا** با پس‌زمینه‌ی ملایم و دکمه‌ی «جزئیات تلاش‌ها»؛ پیام کاربر باقی می‌ماند.
- حالت خالی: سه مثال‌نمونه («سلام»، «این تصویر را توصیف کن»، «این صوت را پیاده کن») با توضیح کوتاه اینکه پروفایل چه می‌کند.

## تست‌ها

**`tests/test_lab.py`** (طرح)

```python
def test_thread_history_survives_reload_and_orders_messages(c): ...
def test_lab_uses_one_key_per_thread_across_turns(c, two_keys): ...      # sticky با run_id=thread.id
def test_attachment_goes_as_image_part_every_turn_with_identical_bytes(c, fake_adapter):
    # دو نوبت پشت‌سرهم؛ پیام اول در درخواست دوم عیناً (==) همان data URL قبلی است
def test_image_to_non_vision_first_step_is_blocked_before_calling(c): ...
def test_audio_needs_gemini_first_step(c): ...
def test_attachment_cap_is_six_per_thread(c): ...
def test_stale_thread_shows_modal_and_does_not_call_the_model(c, fake_adapter, age=1000):
    # LLMCall.created_at را قدیمی کن؛ بدون confirm_stale → مودال، Adapter صدا نخورده
def test_confirm_stale_proceeds(c): ...
def test_small_context_never_warns(c): ...                                # tokens < CACHE_WARN_MIN_TOKENS
def test_error_turn_is_saved_and_not_sent_to_the_model_next_time(c): ...
def test_project_chat_has_the_same_modal(c): ...
def test_project_chat_attachment_becomes_asset_and_history_stays_text(c): ...
def test_playground_redirects_to_lab(c): ...
```

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز.
- [ ] **روی ماشین خودت:** گفتگو را رفرش می‌کنی و همه‌چیز می‌ماند؛ فهرست تاریخچه کار می‌کند.
- [ ] **روی ماشین خودت:** دو نوبت پشت‌هم با Gemini؛ در نوبت دوم `cached_tokens` غیرصفر است (کلید چسبنده + تاریخچه‌ی ثابت).
- [ ] **روی ماشین خودت:** `cache_ttl_seconds` را موقتاً ۱۰ بگذار، ده ثانیه صبر کن و ارسال کن؛ مودال می‌آید و «ادامه» کار می‌کند. همین در چت یک پروژه‌ی تمام‌شده.
- [ ] **روی ماشین خودت:** عکس و بعد mp3 را به مدل مناسب می‌دهی و درست توصیف می‌کند؛ در چت پروژه لوگو می‌فرستی و Orchestrator آن را در یک اسلاید می‌گذارد.

## دام‌ها
- دو لحظه‌ی کلید: اگر کلید چسبنده cooldown شود، کلید بعدی کش را از صفر شروع می‌کند؛ مودال این را نمی‌داند، فقط TTL و حجم را می‌سنجد.
- `cache_state` مدل آخرین تماس را می‌بیند؛ اگر تماس بعدی به‌خاطر fallback روی مدل دیگری برود، کش ناگزیر پریده است.
- تصویر پیوست‌شده در هر نوبت دوباره base64 می‌شود؛ هزینه‌ی ورودی (کش‌شده) دارد. نشانگر حجم همین را نشان می‌دهد.
- حذف گفتگو `Upload` را پاک نمی‌کند (ممکن است جای دیگر ارجاع باشد)؛ پاک‌سازی در فاز ۱۸.
- `HX-Retarget` برای مودال فقط وقتی کار می‌کند که `#modal-slot` در `base.html` باشد (هست).
