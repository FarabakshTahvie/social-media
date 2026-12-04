# فاز ۳ — API و پنل شخصی (htmx)

**هدف:** پنل فارسی راست‌چین برای: ثبت کلید، ساخت پروفایل و ترتیب fallback، چت آزمایشی، و دیدن مصرف توکن. HTML از سرور می‌آید (تکه‌تکه با htmx)؛ DRF برای API جیسون.
**پیش‌نیاز:** فاز ۲.

## اصول (الگوی htmx برای Django)
- صفحه‌ی کامل = `page.html` که `base.html` را extend می‌کند؛ تکه‌ها = `_partial.html` (پیشوند `_`).
- `django-htmx` فعال است؛ در view می‌شود `request.htmx` را چک کرد.
- CSRF: روی `<body>` یک بار `hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'`.
- هر دکمه‌ی اقدام: `hx-disabled-elt` (جلوگیری از دوبار کلیک) و برای کارهای کند `hx-indicator`.
- خطای فرم را **همان تکه** برگردان: `HX-Retarget` + `HX-Reswap` روی خطا، `HX-Trigger` روی موفقیت.
- کوئری‌ها `select_related/prefetch_related` داشته باشند.
- متن مدل فقط با auto-escape در `<div data-md>` می‌رود و مرورگر آن را با marked + DOMPurify + highlight.js رندر می‌کند. `|safe` روی داده‌ی مدل ممنوع.

## کتابخانه‌های CDN (pin‌شده)
مسیر فایل‌ها داخل بسته‌های npm بررسی شده‌اند و همه‌ی نسخه‌ها قدیمی‌تر از ۱۴ روز هستند.

| کتابخانه | نسخه | فایل |
| --- | --- | --- |
| وزیرمتن | v33.003 | `gh/rastikerdar/vazirmatn@v33.003/Vazirmatn-font-face.css` |
| Tailwind (مرورگری) | 4.3.5 | `npm/@tailwindcss/browser@4.3.5` (برای محصول نهایی با CLI کامپایل کن) |
| daisyUI | 5.8.0 | `daisyui.css` و `themes.css` |
| htmx | 2.0.11 | `htmx.org@2.0.11/dist/htmx.min.js` |
| marked | 18.2.0 | `lib/marked.umd.js` |
| DOMPurify | 3.4.18 | `dist/purify.min.js` |
| highlight.js | 11.12.0 | `@highlightjs/cdn-assets` → `highlight.min.js`، `styles/github.min.css` |
| github-markdown-css | 5.9.0 | `github-markdown.css` |

دو نکته: کد باید همیشه LTR باشد (`.markdown-body pre, code { direction: ltr }`)، و چون marked خروجی را sanitize نمی‌کند، DOMPurify اجباری است. highlight.js بعد از درج HTML روی `pre code` اجرا می‌شود (marked جدید گزینه‌ی highlight ندارد).

## وظایف
1. `apps/llm/keytest.py` و `apps/panel/usage.py` (منطق مشترک API و صفحه‌ها).
2. DRF (`apps/panel/api.py`): CRUD برای provider/key/model/profile، `PUT profiles/<id>/steps/` (جایگزینی اتمیک فهرست گام‌ها)، `calls` (فهرست سبک و جزئیات کامل)، `usage`، `playground`. `secret` فقط نوشتنی است.
3. فرم‌ها (`forms.py`) و view های htmx (`views.py`)، `urls.py`.
4. قالب‌ها: `base`، چت، کلیدها (LLM و سرویس)، پروفایل‌ها، مصرف، جزئیات یک تماس (modal با JSON هایلایت‌شده).
5. صفحه‌های اجراها در فاز ۴ می‌آیند (لینکشان در منو هست).

## قابلیت‌های پنل که باید ببینی
- **کلیدها:** افزودن (با خطای فرم داخل همان فرم)، تست واقعی کلید، ریست، فعال/غیرفعال، حذف؛ وضعیت با رنگ و زمان پایان cooldown و آخرین خطا.
- **پروفایل‌ها:** هر گام: مدل، **effort (متن آزاد با پیشنهاد datalist و هشدار برای مقدار ناشناخته)**، قانون خطا (JSON با اعتبارسنجی)، تلاش مجدد، timeout، و کلیدهای گام با **شماره‌ی ترتیب**؛ بالا/پایین، افزودن و حذف گام؛ انتخاب `ordered/smart`.
- **چت:** پروفایل را انتخاب می‌کنی؛ زیر هر پاسخ: مدل، کلید، شماره‌ی تلاش، توکن ورودی/خروجی/reasoning/cache، تاخیر و دکمه‌ی «جزئیات» (request و response کامل).
- **مصرف:** جمع و تفکیک بر اساس مدل، کلید و پروفایل؛ هر ۱۰ ثانیه تازه می‌شود.

## کد مرجع
**`apps/llm/keytest.py`**

```python
from apps.llm import router
from apps.llm.errors import LLMError


def test_key(key) -> dict:
    """One tiny real call with THIS key on the provider's first active model."""
    model = key.provider.models.filter(is_active=True).first()
    if not model:
        return {"ok": False, "error": "provider has no active model"}
    try:
        res = router.ADAPTERS[key.provider.kind].chat(
            provider=key.provider,
            api_key=key.secret,
            model=model,
            messages=[{"role": "user", "content": "Reply with the single word OK"}],
            tools=None,
            params={},
            timeout=30,
        )
    except LLMError as e:
        return {"ok": False, "kind": e.kind, "status": e.status, "error": e.message[:300]}
    return {
        "ok": True,
        "model": model.model_id,
        "reply": res.text[:50],
        "tokens": res.usage.input_tokens + res.usage.output_tokens,
    }
```

**`apps/panel/usage.py`**

```python
from datetime import timedelta

from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.llm.models import LLMCall

AGG = {
    "calls": Count("id"),
    "ok": Count("id", filter=Q(ok=True)),
    "input": Sum("input_tokens"),
    "output": Sum("output_tokens"),
    "reasoning": Sum("reasoning_tokens"),
    "cached": Sum("cached_tokens"),
    "cost_usd": Sum("cost_usd"),
}


def _clean(row: dict) -> dict:
    return {
        k: (float(v or 0) if k == "cost_usd" else (v or 0) if k != "calls" else v)
        for k, v in row.items()
    }


def summarize(run_id=None, days: int = 7) -> dict:
    qs = LLMCall.objects.all()
    if run_id:
        qs = qs.filter(run_id=run_id)
    else:
        qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=days))

    def rows(field):
        return [_clean(r) for r in qs.values(field).annotate(**AGG).order_by("-calls")]

    return {
        "total": _clean(qs.aggregate(**AGG)),
        "by_model": rows("model__display_name"),
        "by_key": rows("key__label"),
        "by_profile": rows("profile"),
    }
```

**`apps/panel/api.py`**

```python
from django.db import transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import (
    ApiKey,
    LLMCall,
    LLMModel,
    Profile,
    ProfileStep,
    Provider,
    StepKey,
)
from apps.panel.usage import summarize
from apps.services.models import ServiceKey


class ProviderSerializer(serializers.ModelSerializer):
    class Meta:
        model = Provider
        fields = "__all__"


class ApiKeySerializer(serializers.ModelSerializer):
    secret = serializers.CharField(write_only=True, required=False)  # never returned
    masked = serializers.CharField(read_only=True)

    class Meta:
        model = ApiKey
        fields = [
            "id",
            "provider",
            "label",
            "secret",
            "masked",
            "priority",
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
        ]
        read_only_fields = ["status", "cooldown_until", "fail_count", "last_error", "last_used_at"]

    def validate(self, attrs):
        if self.instance is None and not attrs.get("secret"):
            raise serializers.ValidationError({"secret": "required"})
        return attrs


class ServiceKeySerializer(ApiKeySerializer):
    class Meta:
        model = ServiceKey
        fields = [
            "id",
            "service",
            "label",
            "secret",
            "masked",
            "priority",
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
            "calls_total",
        ]
        read_only_fields = [
            "status",
            "cooldown_until",
            "fail_count",
            "last_error",
            "last_used_at",
            "calls_total",
        ]


class LLMModelSerializer(serializers.ModelSerializer):
    class Meta:
        model = LLMModel
        fields = "__all__"


class StepSerializer(serializers.ModelSerializer):
    keys = serializers.SerializerMethodField()
    model_slug = serializers.CharField(source="model.slug", read_only=True)

    class Meta:
        model = ProfileStep
        fields = [
            "id",
            "order",
            "model",
            "model_slug",
            "keys",
            "on_error",
            "effort",
            "params",
            "max_retries_same",
            "timeout_s",
        ]

    def get_keys(self, obj):
        return list(obj.stepkey_set.order_by("order").values_list("key_id", flat=True))


class ProfileSerializer(serializers.ModelSerializer):
    steps = StepSerializer(many=True, read_only=True)

    class Meta:
        model = Profile
        fields = [
            "id",
            "slug",
            "name",
            "description",
            "key_strategy",
            "max_attempts",
            "is_active",
            "steps",
        ]


class StepInput(serializers.Serializer):
    model = serializers.PrimaryKeyRelatedField(queryset=LLMModel.objects.all())
    keys = serializers.ListField(child=serializers.IntegerField(), required=False, default=list)
    on_error = serializers.JSONField(required=False, default=dict)
    effort = serializers.CharField(required=False, allow_blank=True, default="", max_length=20)
    params = serializers.JSONField(required=False, default=dict)
    max_retries_same = serializers.IntegerField(required=False, default=1, min_value=0)
    timeout_s = serializers.IntegerField(required=False, default=120, min_value=5)


class LLMCallListSerializer(serializers.ModelSerializer):
    model_name = serializers.CharField(source="model.display_name", default="", read_only=True)
    key_label = serializers.CharField(source="key.label", default="", read_only=True)

    class Meta:
        model = LLMCall
        exclude = ["request", "response", "params"]


class LLMCallDetailSerializer(LLMCallListSerializer):
    class Meta:
        model = LLMCall
        fields = "__all__"


class ProviderViewSet(viewsets.ModelViewSet):
    queryset = Provider.objects.all()
    serializer_class = ProviderSerializer


class ApiKeyViewSet(viewsets.ModelViewSet):
    queryset = ApiKey.objects.select_related("provider")
    serializer_class = ApiKeySerializer

    @action(detail=True, methods=["post"])
    def reset(self, request, pk=None):
        k = self.get_object()
        k.status, k.cooldown_until, k.fail_count, k.last_error = "ok", None, 0, ""
        k.save()
        return Response(self.get_serializer(k).data)

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        return Response(test_key(self.get_object()))


class ServiceKeyViewSet(ApiKeyViewSet):
    queryset = ServiceKey.objects.all()
    serializer_class = ServiceKeySerializer

    def test(self, request, pk=None):  # pragma: no cover - service pings are per-service
        return Response({"ok": False, "error": "not implemented"}, status=501)


class LLMModelViewSet(viewsets.ModelViewSet):
    queryset = LLMModel.objects.select_related("provider")
    serializer_class = LLMModelSerializer


class ProfileViewSet(viewsets.ModelViewSet):
    queryset = Profile.objects.prefetch_related("steps__model")
    serializer_class = ProfileSerializer

    @action(detail=True, methods=["put"])
    def steps(self, request, pk=None):
        """Replace the whole ordered step list atomically (what the drag-and-drop UI sends)."""
        profile = self.get_object()
        ser = StepInput(data=request.data, many=True)
        ser.is_valid(raise_exception=True)
        with transaction.atomic():
            profile.steps.all().delete()
            for order, d in enumerate(ser.validated_data, start=1):
                step = ProfileStep.objects.create(
                    profile=profile,
                    order=order,
                    model=d["model"],
                    on_error=d["on_error"],
                    effort=d["effort"].strip().lower(),
                    params=d["params"],
                    max_retries_same=d["max_retries_same"],
                    timeout_s=d["timeout_s"],
                )
                for i, key_id in enumerate(d["keys"]):
                    StepKey.objects.create(step=step, key_id=key_id, order=i)
        return Response(ProfileSerializer(profile).data)


class LLMCallViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = LLMCall.objects.select_related("model", "key")

    def get_serializer_class(self):
        return LLMCallDetailSerializer if self.action == "retrieve" else LLMCallListSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        for f in ("run_id", "profile", "agent"):
            if p.get(f):
                qs = qs.filter(**{f: p[f]})
        if p.get("ok") in ("0", "1"):
            qs = qs.filter(ok=p["ok"] == "1")
        return qs


class UsageView(APIView):
    """Token and cost totals, grouped by model, key and profile. ?run_id=... or ?days=7"""

    def get(self, request):
        return Response(
            summarize(request.query_params.get("run_id"), int(request.query_params.get("days", 7)))
        )


class PlaygroundView(APIView):
    def post(self, request):
        profile = request.data.get("profile", "chat")
        messages = request.data.get("messages") or []
        if not messages:
            return Response({"error": "messages required"}, status=400)
        try:
            res = router.generate(
                profile, messages, params=request.data.get("params"), agent="playground"
            )
        except AllAttemptsFailed as e:
            return Response({"error": "all attempts failed", "attempts": e.attempts}, status=502)
        except LLMError as e:
            return Response({"error": e.kind, "detail": e.message}, status=502)
        call = LLMCall.objects.select_related("model", "key").get(pk=res.call_id)
        return Response(
            {
                "text": res.text,
                "call_id": call.pk,
                "model": call.model.display_name,
                "key": call.key.label,
                "attempt": call.attempt,
                "usage": {
                    "input": res.usage.input_tokens,
                    "output": res.usage.output_tokens,
                    "reasoning": res.usage.reasoning_tokens,
                    "cached": res.usage.cached_tokens,
                },
                "latency_ms": call.latency_ms,
            },
            status=status.HTTP_200_OK,
        )
```

**`apps/panel/forms.py`**

```python
import json

from django import forms

from apps.llm.models import ApiKey
from apps.services.models import ServiceKey

INPUT = "input input-bordered w-full"


class _Styled(forms.ModelForm):
    secret = forms.CharField(
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}), label="کلید"
    )

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for name, f in self.fields.items():
            css = "select select-bordered w-full" if isinstance(f.widget, forms.Select) else INPUT
            f.widget.attrs["class"] = css + (" ltr" if name in ("secret", "label") else "")


class ApiKeyForm(_Styled):
    class Meta:
        model = ApiKey
        fields = ["provider", "label", "secret", "priority"]


class ServiceKeyForm(_Styled):
    class Meta:
        model = ServiceKey
        fields = ["service", "label", "secret", "priority"]


class StepForm(forms.Form):
    on_error = forms.CharField(required=False)
    effort = forms.CharField(required=False, max_length=20)
    max_retries_same = forms.IntegerField(min_value=0, max_value=5)
    timeout_s = forms.IntegerField(min_value=5, max_value=600)

    def clean_effort(self):
        return (self.cleaned_data.get("effort") or "").strip().lower()

    def clean_on_error(self):
        raw = (self.cleaned_data.get("on_error") or "").strip() or "{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise forms.ValidationError(f"JSON نامعتبر: {exc.msg}") from exc
        allowed = {"retry_same", "next_key", "next_model", "disable_key", "fail"}
        if not isinstance(data, dict) or any(v not in allowed for v in data.values()):
            raise forms.ValidationError(f"مقدارها باید یکی از {sorted(allowed)} باشند")
        return data
```

**`apps/panel/views.py`**

```python
import json
import mimetypes
import re

from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.llm import router
from apps.llm.errors import AllAttemptsFailed, LLMError
from apps.llm.keytest import test_key
from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, StepKey
from apps.panel.forms import ApiKeyForm, ServiceKeyForm, StepForm
from apps.panel.usage import summarize
from apps.services.models import ServiceKey
from apps.workflows import registry, runner, skills
from apps.workflows.models import Run, RunEvent, RunMessage, Skill, SkillVersion


def staff(view):
    return staff_member_required(login_url="/admin/login/")(view)


# ---------------------------------------------------------------- playground
@staff
def playground(request):
    request.session["pg"] = []  # opening the page starts a fresh conversation
    return render(
        request,
        "panel/playground.html",
        {"page": "playground", "profiles": Profile.objects.filter(is_active=True)},
    )


@staff
@require_POST
def playground_send(request):
    text = request.POST.get("message", "").strip()
    if not text:
        return HttpResponse(status=204)
    history = request.session.get("pg", [])
    history.append({"role": "user", "content": text})
    ctx = {"user_text": text}
    try:
        res = router.generate(request.POST.get("profile", "chat"), history, agent="playground")
    except AllAttemptsFailed as e:
        history.pop()
        ctx["error"], ctx["attempts"] = (
            "همه‌ی تلاش‌ها ناموفق بود",
            json.dumps(e.attempts, ensure_ascii=False, indent=1),
        )
    except LLMError as e:
        history.pop()
        ctx["error"], ctx["attempts"] = f"{e.kind}: {e.message[:300]}", ""
    else:
        history.append({"role": "assistant", "content": res.text})
        ctx["call"] = LLMCall.objects.select_related("model", "key").get(pk=res.call_id)
        ctx["reply"] = res.text
    request.session["pg"] = history
    return render(request, "panel/_chat_turn.html", ctx)


@staff
def call_detail(request, pk):
    call = get_object_or_404(LLMCall.objects.select_related("model", "key"), pk=pk)
    dump = lambda d: json.dumps(d, ensure_ascii=False, indent=1)  # noqa: E731
    return render(
        request,
        "panel/_call_detail.html",
        {"call": call, "request_json": dump(call.request), "response_json": dump(call.response)},
    )


# ---------------------------------------------------------------------- keys
KEY_MODELS = {"llm": ApiKey, "service": ServiceKey}
KEY_FORMS = {"llm": ApiKeyForm, "service": ServiceKeyForm}


@staff
def keys(request):
    return render(
        request,
        "panel/keys.html",
        {
            "page": "keys",
            "llm_keys": ApiKey.objects.select_related("provider"),
            "service_keys": ServiceKey.objects.all(),
            "llm_form": ApiKeyForm(),
            "service_form": ServiceKeyForm(),
        },
    )


@staff
@require_POST
def key_create(request, kind):
    form = KEY_FORMS[kind](request.POST)
    if form.is_valid():
        resp = render(request, "panel/_key_row.html", {"k": form.save(), "kind": kind})
        resp["HX-Trigger"] = "key-created"  # the form listens and resets itself
        return resp
    resp = render(request, "panel/_key_form.html", {"form": form, "kind": kind})
    resp["HX-Retarget"], resp["HX-Reswap"] = f"#key-form-{kind}", "outerHTML"
    return resp


@staff
@require_POST
def key_action(request, kind, pk, action):
    key = get_object_or_404(KEY_MODELS[kind], pk=pk)
    result = None
    if action == "delete":
        key.delete()
        return HttpResponse("")
    if action == "reset":
        key.status, key.cooldown_until, key.fail_count, key.last_error = "ok", None, 0, ""
        key.save()
    elif action == "toggle":
        key.status = "ok" if key.status == "disabled" else "disabled"
        key.save()
    elif action == "test":
        result = (
            test_key(key) if kind == "llm" else {"ok": None, "error": "تست فقط برای کلید مدل‌ها"}
        )
    else:
        raise Http404
    return render(request, "panel/_key_row.html", {"k": key, "kind": kind, "result": result})


# ------------------------------------------------------------------- profiles
def _profile_ctx(profile, **extra):
    steps = []
    for s in profile.steps.select_related("model__provider").order_by("order"):
        chosen = dict(s.stepkey_set.values_list("key_id", "order"))
        provider_keys = [
            {"key": k, "pos": (chosen[k.pk] + 1) if k.pk in chosen else ""}
            for k in ApiKey.objects.filter(provider=s.model.provider)
        ]
        steps.append(
            {
                "s": s,
                "keys": provider_keys,
                "effort_warning": bool(
                    s.effort and s.model.effort_choices and s.effort not in s.model.effort_choices
                ),
                "no_effort_knob": bool(s.effort and not s.model.effort_template),
                "on_error": json.dumps(s.on_error, ensure_ascii=False) if s.on_error else "",
            }
        )
    return {
        "p": profile,
        "steps": steps,
        "models": LLMModel.objects.filter(is_active=True),
        **extra,
    }


@staff
def profiles(request):
    return render(
        request,
        "panel/profiles.html",
        {
            "page": "models",
            "profiles": Profile.objects.all(),
            "ctxs": [_profile_ctx(p) for p in Profile.objects.all()],
            "all_models": LLMModel.objects.select_related("provider"),
        },
    )


@staff
@require_POST
def profile_action(request, pk, action):
    profile = get_object_or_404(Profile, pk=pk)
    f, error = request.POST, ""
    with transaction.atomic():
        if action == "strategy":
            profile.key_strategy = f["key_strategy"]
            profile.save()
        elif action == "add_step":
            order = (
                profile.steps.order_by("-order").values_list("order", flat=True).first() or 0
            ) + 1
            ProfileStep.objects.create(
                profile=profile, order=order, model=get_object_or_404(LLMModel, pk=f["model"])
            )
        elif action == "delete_step":
            get_object_or_404(ProfileStep, pk=f["step"], profile=profile).delete()
            for i, s in enumerate(profile.steps.order_by("order"), start=1):
                ProfileStep.objects.filter(pk=s.pk).update(order=i)
        elif action in ("up", "down"):
            step = get_object_or_404(ProfileStep, pk=f["step"], profile=profile)
            other = (
                profile.steps.filter(order__lt=step.order).order_by("-order").first()
                if action == "up"
                else profile.steps.filter(order__gt=step.order).order_by("order").first()
            )
            if other:  # swap through a temporary order because (profile, order) is unique
                a, b = step.order, other.order
                ProfileStep.objects.filter(pk=step.pk).update(order=0)
                ProfileStep.objects.filter(pk=other.pk).update(order=a)
                ProfileStep.objects.filter(pk=step.pk).update(order=b)
        elif action == "save_step":
            step = get_object_or_404(ProfileStep, pk=f["step"], profile=profile)
            form = StepForm(f)
            if form.is_valid():
                step.on_error = form.cleaned_data["on_error"]
                step.effort = form.cleaned_data["effort"]
                step.max_retries_same = form.cleaned_data["max_retries_same"]
                step.timeout_s = form.cleaned_data["timeout_s"]
                step.save()
                chosen = sorted(
                    (int(f[k]), int(k.removeprefix("key_")))
                    for k in f
                    if k.startswith("key_") and f[k].strip().isdigit()
                )
                StepKey.objects.filter(step=step).delete()
                for i, (_, key_id) in enumerate(chosen):
                    StepKey.objects.create(step=step, key_id=key_id, order=i)
            else:
                error = "; ".join(e for errs in form.errors.values() for e in errs)
        else:
            raise Http404
    return render(request, "panel/_profile.html", _profile_ctx(profile, error=error))


# ---------------------------------------------------------------------- usage
@staff
def usage(request):
    return render(request, "panel/usage.html", {"page": "usage"})


@staff
def usage_table(request):
    return render(
        request,
        "panel/_usage.html",
        {"u": summarize(request.GET.get("run_id") or None, int(request.GET.get("days", 7)))},
    )


# ----------------------------------------------------------------------- runs
@staff
def runs(request):
    return render(
        request,
        "panel/runs.html",
        {"page": "runs", "runs": Run.objects.all()[:50], "workflows": sorted(_workflows())},
    )


def _workflows():
    from apps.workflows import graphs  # noqa: F401

    return registry.WORKFLOWS


@staff
@require_POST
def run_create(request):
    try:
        data = json.loads(request.POST.get("input") or "{}")
    except json.JSONDecodeError as exc:
        return HttpResponse(f'<div class="alert alert-error">JSON نامعتبر: {exc.msg}</div>')
    run = Run.objects.create(
        workflow=request.POST["workflow"],
        title=request.POST.get("title", ""),
        input=data,
        token_budget=request.POST.get("token_budget") or None,
    )
    runner.start(run.id)
    resp = HttpResponse(status=204)
    resp["HX-Redirect"] = reverse("panel-run", args=[run.pk])
    return resp


@staff
def run_detail(request, pk):
    run = get_object_or_404(Run, pk=pk)
    return render(
        request,
        "panel/run_detail.html",
        {
            "page": "runs",
            "run": run,
            "usage": summarize(run_id=run.pk)["total"],
            "messages": run.messages.all(),
            "can_chat": run.status == Run.Status.DONE and "scenario" in (run.output or {}),
        },
    )


def _events_ctx(run, after: int):
    run.refresh_from_db()
    events = list(RunEvent.objects.filter(run=run, id__gt=after)[:300])
    calls = {
        c.pk: c
        for c in LLMCall.objects.filter(
            pk__in=[e.llm_call_id for e in events if e.llm_call_id]
        ).select_related("model", "key")
    }
    for e in events:
        e.llm = calls.get(e.llm_call_id)
    interrupt, interrupt_json, interrupt_kind, interrupt_images = None, "", "", []
    if run.status == Run.Status.WAITING:
        interrupt = RunEvent.objects.filter(run=run, type="interrupt").order_by("-id").first()
        payload = ((interrupt.payload.get("payload") or [{}])[0]) if interrupt else {}
        interrupt_kind = payload.get("kind", "")
        interrupt_images = payload.get("images", [])
        shown = {
            k: v for k, v in payload.items() if k != "images"
        }  # pictures are shown as pictures
        interrupt_json = json.dumps(shown, ensure_ascii=False, indent=1)
    return {
        "run": run,
        "events": events,
        "after": events[-1].id if events else after,
        "interrupt": interrupt,
        "interrupt_json": interrupt_json,
        "interrupt_kind": interrupt_kind,
        "interrupt_images": interrupt_images,
        "usage": summarize(run_id=run.pk)["total"],
        "polling": run.status in (Run.Status.QUEUED, Run.Status.RUNNING) or run.busy,
    }


@staff
def run_events(request, pk):
    run = get_object_or_404(Run, pk=pk)
    return render(request, "panel/_events.html", _events_ctx(run, int(request.GET.get("after", 0))))


@staff
@require_POST
def run_resume(request, pk):
    run = get_object_or_404(Run, pk=pk)
    if run.status != Run.Status.WAITING:
        return HttpResponse('<div id="slot"></div>', status=409)
    value = {"approved": request.POST.get("decision") == "approve"}
    if request.POST.get("scenario", "").strip():
        try:
            value["scenario"] = json.loads(request.POST["scenario"])
        except json.JSONDecodeError as exc:
            return HttpResponse(
                f'<div id="slot" class="alert alert-error">JSON نامعتبر: {exc.msg}</div>'
            )
    runner.start(run.id, resume=value)
    return render(
        request,
        "panel/_events.html",
        {**_events_ctx(run, int(request.POST.get("after", 0))), "polling": True},
    )


@staff
@require_POST
def run_cancel(request, pk):
    Run.objects.filter(pk=pk).exclude(status__in=["done", "failed"]).update(status="cancelled")
    return HttpResponse(status=204)


# ----------------------------------------------------------- orchestrator chat
def _last_event_id(run) -> int:
    ev = RunEvent.objects.filter(run=run).order_by("-id").first()
    return ev.id if ev else 0


@staff
@require_POST
def run_chat(request, pk):
    run = get_object_or_404(Run, pk=pk)
    text = request.POST.get("message", "").strip()
    if not text:
        return HttpResponse(status=204)
    if run.busy or run.status != Run.Status.DONE:
        return HttpResponse(
            '<div id="chat-slot" class="alert alert-warning">اجرا هنوز مشغول است.</div>', status=409
        )
    msg = RunMessage.objects.create(run=run, role="user", content=text)
    Run.objects.filter(pk=pk).update(busy=True)  # set before the thread starts: no double submit
    runner.start_chat(run.id, text, user_message_id=msg.pk)
    return render(
        request, "panel/_chat_post.html", {"run": run, "m": msg, "event_after": _last_event_id(run)}
    )


@staff
def run_chat_poll(request, pk):
    run = get_object_or_404(Run, pk=pk)
    after = int(request.GET.get("after", 0))
    new = list(run.messages.filter(id__gt=after))
    last = new[-1].id if new else after
    pending = run.busy or (new and new[-1].role == "user")
    return render(
        request,
        "panel/_chat_poll.html",
        {"run": run, "new": new, "after": last, "pending": pending},
    )


# --------------------------------------------------------------------- skills
def _skill_ctx(skill: Skill, **extra):
    return {
        "sk": skill,
        "versions": skill.versions.all(),
        "templates": (skill.current().manifest["templates"] if skill.current() else []),
        **extra,
    }


@staff
def skills_page(request):
    return render(
        request,
        "panel/skills.html",
        {"page": "skills", "items": [_skill_ctx(s) for s in Skill.objects.all()]},
    )


@staff
@require_POST
def skill_version_action(request, slug, number, action):
    version = get_object_or_404(SkillVersion, skill__slug=slug, number=number)
    error = ""
    try:
        if action not in ("approved", "rejected"):
            raise Http404
        skills.set_status(version, action)
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(version.skill, error=error))


@staff
@require_POST
def skill_logo_upload(request, slug):
    skill = get_object_or_404(Skill, slug=slug)
    f, error = request.FILES.get("file"), ""
    key, name, template = (
        request.POST.get("key", "").strip(),
        request.POST.get("name", "").strip(),
        request.POST.get("template", ""),
    )
    try:
        if not f or not re.fullmatch(r"[a-z0-9_]{1,30}", key) or not name:
            raise skills.SkillError(
                "file, a key like acme_corp (a-z 0-9 _) and a name are required"
            )
        if f.size > 5_000_000:
            raise skills.SkillError("logo is larger than 5 MB")
        ops = [
            {"op": "add_asset", "key": key, "filename": f.name, "bytes": f.read(), "label": name}
        ]
        if template:
            ops.append(
                {
                    "op": "append_data",
                    "template": template,
                    "path": "logos",
                    "value": {"key": key, "name": name},
                }
            )
        skills.new_version(skill, ops, f"logo added in the panel: {name}")
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(skill, error=error))


@staff
def skill_file(request, slug, number, path):
    try:
        real = skills.safe_file(slug, number, path)
    except skills.SkillError as exc:
        raise Http404 from exc
    resp = FileResponse(
        open(real, "rb"),
        content_type=mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; sandbox"  # an SVG opened directly runs nothing
    )
    return resp
```

**`apps/panel/templatetags/panel_extras.py`**

```python
import json

from django import template

register = template.Library()


@register.filter
def pretty(value):
    """dict/list -> indented JSON text. Returns a plain str, so Django still auto-escapes it."""
    return json.dumps(value, ensure_ascii=False, indent=1, default=str)
```

### قالب‌ها
**`apps/panel/templates/panel/base.html`**

```html
<!doctype html>
<html lang="fa" dir="rtl" data-theme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{% block title %}Slidegen{% endblock %}</title>
  <!-- Every front-end library comes from a CDN (not self-hosted). Versions are pinned. -->
  <link href="https://cdn.jsdelivr.net/gh/rastikerdar/vazirmatn@v33.003/Vazirmatn-font-face.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/daisyui@5.8.0/daisyui.css" rel="stylesheet" type="text/css">
  <link href="https://cdn.jsdelivr.net/npm/daisyui@5.8.0/themes.css" rel="stylesheet" type="text/css">
  <link href="https://cdn.jsdelivr.net/npm/github-markdown-css@5.9.0/github-markdown.css" rel="stylesheet">
  <link href="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.12.0/styles/github.min.css" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4.3.5"></script>
  <script src="https://cdn.jsdelivr.net/npm/htmx.org@2.0.11/dist/htmx.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/marked@18.2.0/lib/marked.umd.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/dompurify@3.4.18/dist/purify.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/@highlightjs/cdn-assets@11.12.0/highlight.min.js"></script>
  <style type="text/tailwindcss">
    @theme { --font-sans: Vazirmatn, ui-sans-serif, system-ui, sans-serif; }
  </style>
  <style>
    .markdown-body { font-family: Vazirmatn, sans-serif; background: transparent; }
    .markdown-body pre, .markdown-body code, pre code { direction: ltr; text-align: left; unicode-bidi: plaintext; }
    .ltr { direction: ltr; text-align: left; }
    .htmx-indicator { display: none; }
    .htmx-request .htmx-indicator, .htmx-request.htmx-indicator { display: inline-block; }
  </style>
</head>
<body class="bg-base-200 min-h-screen" hx-headers='{"X-CSRFToken": "{{ csrf_token }}"}'>
  <div class="navbar bg-base-100 shadow-sm flex-wrap">
    <a class="btn btn-ghost text-xl" href="/panel/">Slidegen</a>
    <ul class="menu menu-horizontal">
      <li><a href="/panel/playground/" class="{% if page == 'playground' %}menu-active{% endif %}">چت</a></li>
      <li><a href="/panel/runs/" class="{% if page == 'runs' %}menu-active{% endif %}">اجراها</a></li>
      <li><a href="/panel/skills/" class="{% if page == 'skills' %}menu-active{% endif %}">اسکیل‌ها</a></li>
      <li><a href="/panel/keys/" class="{% if page == 'keys' %}menu-active{% endif %}">کلیدها</a></li>
      <li><a href="/panel/models/" class="{% if page == 'models' %}menu-active{% endif %}">مدل‌ها و پروفایل‌ها</a></li>
      <li><a href="/panel/usage/" class="{% if page == 'usage' %}menu-active{% endif %}">مصرف</a></li>
      <li><a href="/admin/">ادمین</a></li>
    </ul>
  </div>
  <main class="max-w-6xl mx-auto p-4">{% block content %}{% endblock %}</main>
  <div id="modal-slot"></div>

  <script>
    // Server sends plain text inside [data-md]; we render it as markdown, sanitize, then highlight.
    function enhance() {
      document.querySelectorAll('[data-md]:not([data-done])').forEach(el => {
        el.dataset.done = '1';
        el.innerHTML = DOMPurify.sanitize(marked.parse(el.textContent));
      });
      document.querySelectorAll('pre code:not([data-hl])').forEach(c => { c.dataset.hl = '1'; hljs.highlightElement(c); });
    }
    document.addEventListener('DOMContentLoaded', enhance);
    document.body.addEventListener('htmx:afterSettle', enhance);
  </script>
  {% block scripts %}{% endblock %}
</body>
</html>
```

**`apps/panel/templates/panel/playground.html`**

```html
{% extends "panel/base.html" %}
{% block title %}چت{% endblock %}
{% block content %}
<div class="card bg-base-100 shadow">
  <div class="card-body gap-3">
    <div class="flex gap-2 items-center">
      <select name="profile" form="chat-form" class="select select-bordered w-56 ltr">
        {% for p in profiles %}<option value="{{ p.slug }}">{{ p.slug }}</option>{% endfor %}
      </select>
      <span class="text-sm opacity-70">پروفایل = ترتیب مدل‌ها و کلیدها (از صفحه‌ی «مدل‌ها» تنظیم می‌شود)</span>
    </div>
    <div id="log" class="space-y-3 min-h-40"></div>
    <form id="chat-form" class="flex gap-2"
          hx-post="{% url 'panel-pg-send' %}" hx-target="#log" hx-swap="beforeend scroll:bottom"
          hx-disabled-elt="find button" hx-indicator="#spin"
          hx-on::after-request="if(event.detail.successful) this.querySelector('textarea').value=''">
      <textarea name="message" class="textarea textarea-bordered flex-1" rows="2" placeholder="پیام..." required></textarea>
      <button class="btn btn-primary">ارسال <span id="spin" class="loading loading-spinner loading-sm htmx-indicator"></span></button>
    </form>
  </div>
</div>
{% endblock %}
```

**`apps/panel/templates/panel/_chat_turn.html`**

```html
<div class="chat chat-end"><div class="chat-bubble whitespace-pre-wrap">{{ user_text }}</div></div>
{% if error %}
<div class="alert alert-error block"><div>{{ error }}</div>{% if attempts %}<pre class="ltr text-xs mt-2"><code class="language-json">{{ attempts }}</code></pre>{% endif %}</div>
{% else %}
<div class="chat chat-start">
  <div class="chat-bubble bg-base-200 text-base-content max-w-full">
    <div class="markdown-body" data-md>{{ reply }}</div>
    <div class="mt-2 text-xs opacity-70 ltr flex flex-wrap gap-2 items-center">
      <span class="badge badge-outline">{{ call.model.display_name }}</span>
      <span class="badge badge-outline">key: {{ call.key.label }}</span>
      <span>attempt {{ call.attempt }}</span>{% if call.effort %}<span class="badge badge-ghost">effort {{ call.effort }}</span>{% endif %}
      <span>in {{ call.input_tokens }} · out {{ call.output_tokens }} · reasoning {{ call.reasoning_tokens }} · cached {{ call.cached_tokens }}</span>
      <span>{{ call.latency_ms }}ms</span>
      <button class="btn btn-xs btn-ghost" hx-get="{% url 'panel-call' call.pk %}" hx-target="#modal-slot">جزئیات</button>
    </div>
  </div>
</div>
{% endif %}
```

**`apps/panel/templates/panel/_call_detail.html`**

```html
<dialog class="modal modal-open" id="call-modal">
  <div class="modal-box w-11/12 max-w-5xl">
    <h3 class="font-bold text-lg ltr">{{ call.model.display_name }} · {{ call.key.label }} · attempt {{ call.attempt }}{% if call.effort %} · effort {{ call.effort }}{% endif %}</h3>
    <p class="text-sm opacity-70 ltr">{{ call.created_at|date:"Y-m-d H:i:s" }} · {{ call.latency_ms }}ms ·
      in {{ call.input_tokens }} / out {{ call.output_tokens }} / reasoning {{ call.reasoning_tokens }} / cached {{ call.cached_tokens }}
      {% if call.cost_usd %}· ${{ call.cost_usd }}{% endif %}</p>
    {% if not call.ok %}<div class="alert alert-warning my-2 ltr">{{ call.error_kind }} {{ call.http_status|default:"" }} → {{ call.action }}: {{ call.error_message }}</div>{% endif %}
    <div role="tablist" class="tabs tabs-lift mt-3">
      <input type="radio" name="t" class="tab" aria-label="Request" checked>
      <div class="tab-content bg-base-100 p-3 overflow-auto max-h-[60vh]"><pre><code class="language-json">{{ request_json }}</code></pre></div>
      <input type="radio" name="t" class="tab" aria-label="Response">
      <div class="tab-content bg-base-100 p-3 overflow-auto max-h-[60vh]"><pre><code class="language-json">{{ response_json }}</code></pre></div>
    </div>
    <div class="modal-action"><button class="btn" onclick="document.getElementById('call-modal').remove()">بستن</button></div>
  </div>
</dialog>
```

**`apps/panel/templates/panel/keys.html`**

```html
{% extends "panel/base.html" %}
{% block title %}کلیدها{% endblock %}
{% block content %}
{% include "panel/_key_section.html" with kind="llm" title="کلیدهای مدل‌ها" rows=llm_keys form=llm_form %}
<div class="divider"></div>
{% include "panel/_key_section.html" with kind="service" title="کلیدهای سرویس‌ها (Tavily و Firecrawl)" rows=service_keys form=service_form %}
{% endblock %}
```

**`apps/panel/templates/panel/_key_section.html`**

```html
<div class="card bg-base-100 shadow mb-4">
  <div class="card-body">
    <h2 class="card-title">{{ title }}</h2>
    <div class="overflow-x-auto">
      <table class="table">
        <thead><tr><th>{% if kind == "llm" %}ارائه‌دهنده{% else %}سرویس{% endif %}</th><th>برچسب</th><th>کلید</th><th>وضعیت</th><th>اولویت</th><th>آخرین استفاده</th><th></th></tr></thead>
        <tbody id="rows-{{ kind }}">{% for k in rows %}{% include "panel/_key_row.html" %}{% endfor %}</tbody>
      </table>
    </div>
    {% include "panel/_key_form.html" %}
  </div>
</div>
```

**`apps/panel/templates/panel/_key_form.html`**

```html
<form id="key-form-{{ kind }}" class="grid grid-cols-2 md:grid-cols-5 gap-2 items-start"
      hx-post="{% url 'panel-key-create' kind %}" hx-target="#rows-{{ kind }}" hx-swap="beforeend"
      hx-disabled-elt="find button" hx-on:key-created="this.reset()">
  {% for f in form %}
    <div>{{ f }}{% for e in f.errors %}<div class="text-error text-xs mt-1">{{ e }}</div>{% endfor %}</div>
  {% endfor %}
  <button class="btn btn-primary">افزودن</button>
</form>
```

**`apps/panel/templates/panel/_key_row.html`**

```html
<tr id="key-{{ kind }}-{{ k.pk }}">
  <td class="ltr">{% if kind == "llm" %}{{ k.provider.slug }}{% else %}{{ k.service }}{% endif %}</td>
  <td class="ltr">{{ k.label }}</td>
  <td class="ltr font-mono">{{ k.masked }}</td>
  <td>
    <span class="badge {% if k.status == 'ok' %}badge-success{% elif k.status == 'cooldown' %}badge-warning{% else %}badge-error{% endif %}">{{ k.status }}</span>
    {% if k.cooldown_until %}<div class="text-xs opacity-70 ltr">تا {{ k.cooldown_until|date:"H:i:s" }}</div>{% endif %}
    {% if k.last_error %}<div class="text-xs text-error ltr max-w-56 truncate" title="{{ k.last_error }}">{{ k.last_error }}</div>{% endif %}
    {% if result %}<div class="text-xs ltr {% if result.ok %}text-success{% else %}text-error{% endif %}">
      {% if result.ok %}OK · {{ result.model }} · {{ result.tokens }} tokens{% else %}{{ result.kind|default:"" }} {{ result.error }}{% endif %}</div>{% endif %}
  </td>
  <td>{{ k.priority }}</td>
  <td class="text-xs">{{ k.last_used_at|date:"m/d H:i"|default:"—" }}</td>
  <td class="whitespace-nowrap">
    <button class="btn btn-xs" hx-post="{% url 'panel-key-action' kind k.pk 'test' %}" hx-target="closest tr" hx-swap="outerHTML" hx-disabled-elt="this">تست</button>
    <button class="btn btn-xs" hx-post="{% url 'panel-key-action' kind k.pk 'reset' %}" hx-target="closest tr" hx-swap="outerHTML">ریست</button>
    <button class="btn btn-xs" hx-post="{% url 'panel-key-action' kind k.pk 'toggle' %}" hx-target="closest tr" hx-swap="outerHTML">{% if k.status == 'disabled' %}فعال{% else %}غیرفعال{% endif %}</button>
    <button class="btn btn-xs btn-error btn-outline" hx-post="{% url 'panel-key-action' kind k.pk 'delete' %}" hx-target="closest tr" hx-swap="outerHTML" hx-confirm="این کلید حذف شود؟">حذف</button>
  </td>
</tr>
```

**`apps/panel/templates/panel/profiles.html`**

```html
{% extends "panel/base.html" %}
{% block title %}مدل‌ها و پروفایل‌ها{% endblock %}
{% block content %}
<div class="alert alert-info mb-4 text-sm">هر <b>پروفایل</b> یک نقش است (مثلاً <span class="ltr">transcript</span>) با فهرست مرتب‌شده‌ی مدل‌ها. اگر یک مدل خطا بدهد، قانون همان گام تعیین می‌کند چه شود: کلید بعدی، مدل بعدی، تلاش دوباره یا توقف.</div>
{% for ctx in ctxs %}{% include "panel/_profile.html" with p=ctx.p steps=ctx.steps models=ctx.models error="" %}{% endfor %}
<div class="card bg-base-100 shadow mt-6"><div class="card-body">
  <h2 class="card-title">همه‌ی مدل‌ها</h2>
  <div class="overflow-x-auto"><table class="table table-sm ltr">
    <thead><tr><th>name</th><th>provider</th><th>model_id</th><th>vision</th><th>blocked params</th><th>$ in/out per 1M</th><th></th></tr></thead>
    <tbody>{% for m in all_models %}<tr>
      <td>{{ m.display_name }}</td><td>{{ m.provider.slug }}</td><td class="font-mono">{{ m.model_id }}</td>
      <td>{{ m.supports_vision|yesno:"✓,—" }}</td><td>{{ m.blocked_params|join:", "|default:"—" }}</td>
      <td>{{ m.price_in_per_m|default:"—" }} / {{ m.price_out_per_m|default:"—" }}</td>
      <td><a class="btn btn-xs" href="/admin/llm/llmmodel/{{ m.pk }}/change/">ویرایش</a></td></tr>{% endfor %}</tbody>
  </table></div>
  <p class="text-xs opacity-70">مدل‌ها و provider جدید را از ادمین اضافه کنید؛ شناسه‌ی مدل (model_id) داده است نه کد ثابت.</p>
</div></div>
{% endblock %}
```

**`apps/panel/templates/panel/_profile.html`**

```html
<div id="profile-{{ p.pk }}" class="card bg-base-100 shadow mb-4">
  <div class="card-body gap-3">
    <div class="flex flex-wrap items-center gap-3">
      <h2 class="card-title ltr">{{ p.slug }}</h2><span class="opacity-70">{{ p.name }}</span>
      <form class="mr-auto flex gap-2 items-center" hx-post="{% url 'panel-profile-action' p.pk 'strategy' %}" hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML">
        <label class="text-sm">انتخاب کلید:</label>
        <select name="key_strategy" class="select select-sm select-bordered" hx-trigger="change" hx-post="{% url 'panel-profile-action' p.pk 'strategy' %}" hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML">
          <option value="ordered" {% if p.key_strategy == 'ordered' %}selected{% endif %}>ترتیبی (دستی)</option>
          <option value="smart" {% if p.key_strategy == 'smart' %}selected{% endif %}>هوشمند</option>
        </select>
      </form>
    </div>
    {% if error %}<div class="alert alert-error">{{ error }}</div>{% endif %}
    {% for item in steps %}{% with s=item.s %}
    <form class="border border-base-300 rounded-box p-3 grid gap-2" hx-post="{% url 'panel-profile-action' p.pk 'save_step' %}" hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML" hx-disabled-elt="find button.save">
      <input type="hidden" name="step" value="{{ s.pk }}">
      <div class="flex items-center gap-2 flex-wrap">
        <span class="badge badge-primary">{{ s.order }}</span>
        <b class="ltr">{{ s.model.display_name }}</b><span class="opacity-60 text-xs ltr">{{ s.model.model_id }} · {{ s.model.provider.slug }}</span>
        <span class="mr-auto"></span>
        <button type="button" class="btn btn-xs" hx-post="{% url 'panel-profile-action' p.pk 'up' %}" hx-vals='{"step": "{{ s.pk }}"}' hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML">↑</button>
        <button type="button" class="btn btn-xs" hx-post="{% url 'panel-profile-action' p.pk 'down' %}" hx-vals='{"step": "{{ s.pk }}"}' hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML">↓</button>
        <button type="button" class="btn btn-xs btn-error btn-outline" hx-post="{% url 'panel-profile-action' p.pk 'delete_step' %}" hx-vals='{"step": "{{ s.pk }}"}' hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML" hx-confirm="این گام حذف شود؟">حذف</button>
      </div>
      <div class="grid md:grid-cols-4 gap-2">
        <label class="form-control"><span class="text-xs">قانون خطا (JSON)</span>
          <input name="on_error" value="{{ item.on_error }}" class="input input-sm input-bordered ltr" placeholder='{"503": "next_model", "rate_limit": "next_key"}'></label>
        <label class="form-control"><span class="text-xs">effort (میزان reasoning)</span>
          <input name="effort" value="{{ s.effort }}" list="effort-{{ s.pk }}" class="input input-sm input-bordered ltr" placeholder="پیش‌فرض خود مدل">
          <datalist id="effort-{{ s.pk }}">{% for c in s.model.effort_choices %}<option value="{{ c }}">{% endfor %}</datalist>
          {% if item.effort_warning %}<span class="text-warning text-xs">خارج از پیشنهادها؛ اگر API رد کرد اینجا را عوض کن</span>{% endif %}
          {% if item.no_effort_knob %}<span class="text-warning text-xs">این مدل effort_template ندارد؛ نادیده گرفته می‌شود</span>{% endif %}</label>
        <label class="form-control"><span class="text-xs">تلاش مجدد با همان کلید</span>
          <input type="number" name="max_retries_same" value="{{ s.max_retries_same }}" class="input input-sm input-bordered"></label>
        <label class="form-control"><span class="text-xs">timeout (ثانیه)</span>
          <input type="number" name="timeout_s" value="{{ s.timeout_s }}" class="input input-sm input-bordered"></label>
      </div>
      <div>
        <span class="text-xs">کلیدهای این گام (شماره = ترتیب؛ خالی = استفاده نشود؛ اگر همه خالی باشد همه‌ی کلیدهای provider):</span>
        <div class="flex flex-wrap gap-2 mt-1">
          {% for kk in item.keys %}<label class="flex items-center gap-1 border border-base-300 rounded px-2 py-1 text-sm ltr">
            <input type="number" min="1" name="key_{{ kk.key.pk }}" value="{{ kk.pos }}" class="input input-xs input-bordered w-12">{{ kk.key.label }}
            <span class="badge badge-xs {% if kk.key.status == 'ok' %}badge-success{% elif kk.key.status == 'cooldown' %}badge-warning{% else %}badge-error{% endif %}"></span></label>
          {% empty %}<span class="text-warning text-sm">هنوز کلیدی برای این provider ثبت نشده؛ این گام در اجرا نادیده گرفته می‌شود.</span>{% endfor %}
        </div>
      </div>
      <div><button class="btn btn-sm btn-primary save">ذخیره‌ی گام</button></div>
    </form>
    {% endwith %}{% endfor %}
    <form class="flex gap-2 items-center" hx-post="{% url 'panel-profile-action' p.pk 'add_step' %}" hx-target="#profile-{{ p.pk }}" hx-swap="outerHTML">
      <select name="model" class="select select-sm select-bordered ltr">{% for m in models %}<option value="{{ m.pk }}">{{ m.display_name }}</option>{% endfor %}</select>
      <button class="btn btn-sm">+ افزودن گام (مدل بعدی در زنجیره)</button>
    </form>
  </div>
</div>
```

**`apps/panel/templates/panel/usage.html`**

```html
{% extends "panel/base.html" %}
{% block title %}مصرف{% endblock %}
{% block content %}
<div class="flex gap-2 mb-3 items-center">
  <select name="days" class="select select-bordered" hx-get="{% url 'panel-usage-table' %}" hx-target="#usage" hx-trigger="change">
    <option value="1">۱ روز</option><option value="7" selected>۷ روز</option><option value="30">۳۰ روز</option>
  </select>
  <span class="loading loading-spinner htmx-indicator"></span>
</div>
<div id="usage" hx-get="{% url 'panel-usage-table' %}" hx-trigger="load, every 10s [document.activeElement.tagName!='SELECT']"></div>
{% endblock %}
```

**`apps/panel/templates/panel/_usage.html`**

```html
<div class="stats shadow bg-base-100 w-full mb-4 ltr">
  <div class="stat"><div class="stat-title">calls</div><div class="stat-value">{{ u.total.calls }}</div><div class="stat-desc">{{ u.total.ok }} ok</div></div>
  <div class="stat"><div class="stat-title">input</div><div class="stat-value">{{ u.total.input }}</div></div>
  <div class="stat"><div class="stat-title">output</div><div class="stat-value">{{ u.total.output }}</div><div class="stat-desc">reasoning {{ u.total.reasoning }} · cached {{ u.total.cached }}</div></div>
  <div class="stat"><div class="stat-title">cost (est.)</div><div class="stat-value">${{ u.total.cost_usd|floatformat:4 }}</div></div>
</div>
<div class="grid md:grid-cols-3 gap-4">
{% include "panel/_usage_table.html" with title="هر مدل" rows=u.by_model f="model__display_name" %}
{% include "panel/_usage_table.html" with title="هر کلید" rows=u.by_key f="key__label" %}
{% include "panel/_usage_table.html" with title="هر پروفایل" rows=u.by_profile f="profile" %}
</div>
```

**`apps/panel/templates/panel/_usage_table.html`**

```html
<div class="card bg-base-100 shadow"><div class="card-body p-4">
  <h3 class="font-bold">{{ title }}</h3>
  <table class="table table-xs ltr"><thead><tr><th></th><th>calls</th><th>in</th><th>out</th><th>$</th></tr></thead>
  <tbody>{% for r in rows %}<tr><td>{% for k, v in r.items %}{% if forloop.first %}{{ v|default:"—" }}{% endif %}{% endfor %}</td><td>{{ r.calls }}</td><td>{{ r.input }}</td><td>{{ r.output }}</td><td>{{ r.cost_usd|floatformat:4 }}</td></tr>{% endfor %}</tbody></table>
</div></div>
```

### آدرس‌ها
در این فاز فقط مسیرهای کلید/مدل/پروفایل/چت/مصرف را نگه دار؛ مسیرهای `runs/…` و `api_runs` در فاز ۴ اضافه می‌شوند.

**`apps/panel/urls.py`**

```python
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.panel import api, api_runs, views

router = DefaultRouter()
router.register("providers", api.ProviderViewSet)
router.register("keys", api.ApiKeyViewSet)
router.register("service-keys", api.ServiceKeyViewSet)
router.register("models", api.LLMModelViewSet)
router.register("profiles", api.ProfileViewSet)
router.register("calls", api.LLMCallViewSet)
router.register("runs", api_runs.RunViewSet)

urlpatterns = [
    # JSON API (DRF): automation, scripts, future clients
    path("api/", include(router.urls)),
    path("api/usage/", api.UsageView.as_view()),
    path("api/playground/", api.PlaygroundView.as_view()),
    path("media/<uuid:run_id>/<path:path>", api_runs.media),
    # HTML pages + htmx fragments (server-rendered)
    path("", views.playground, name="panel-home"),
    path("playground/", views.playground, name="panel-playground"),
    path("playground/send/", views.playground_send, name="panel-pg-send"),
    path("calls/<int:pk>/", views.call_detail, name="panel-call"),
    path("keys/", views.keys, name="panel-keys"),
    path("keys/<str:kind>/create/", views.key_create, name="panel-key-create"),
    path("keys/<str:kind>/<int:pk>/<str:action>/", views.key_action, name="panel-key-action"),
    path("models/", views.profiles, name="panel-models"),
    path("profiles/<int:pk>/<str:action>/", views.profile_action, name="panel-profile-action"),
    path("skills/", views.skills_page, name="panel-skills"),
    path("skills/<slug:slug>/logo/", views.skill_logo_upload, name="panel-skill-logo"),
    path(
        "skills/<slug:slug>/<int:number>/<str:action>/",
        views.skill_version_action,
        name="panel-skill-action",
    ),
    path(
        "skills/<slug:slug>/<int:number>/file/<path:path>",
        views.skill_file,
        name="panel-skill-file",
    ),
    path("usage/", views.usage, name="panel-usage"),
    path("usage/table/", views.usage_table, name="panel-usage-table"),
    path("runs/", views.runs, name="panel-runs"),
    path("runs/create/", views.run_create, name="panel-run-create"),
    path("runs/<uuid:pk>/", views.run_detail, name="panel-run"),
    path("runs/<uuid:pk>/events/", views.run_events, name="panel-run-events"),
    path("runs/<uuid:pk>/resume/", views.run_resume, name="panel-run-resume"),
    path("runs/<uuid:pk>/cancel/", views.run_cancel, name="panel-run-cancel"),
    path("runs/<uuid:pk>/chat/", views.run_chat, name="panel-run-chat"),
    path("runs/<uuid:pk>/chat/poll/", views.run_chat_poll, name="panel-run-chat-poll"),
]
```

### تست‌ها
**`tests/test_panel_api.py`**

```python
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.llm import router
from apps.llm.models import ApiKey, LLMModel, Profile, Provider
from apps.llm.types import ChatResult, Usage

pytestmark = pytest.mark.django_db


@pytest.fixture
def client():
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    c = APIClient()
    c.force_authenticate(u)
    return c


def test_requires_admin():
    assert APIClient().get("/panel/api/keys/").status_code in (401, 403)


def test_key_secret_is_write_only_and_masked(client):
    g = Provider.objects.get(slug="gemini")
    r = client.post(
        "/panel/api/keys/",
        {"provider": g.pk, "label": "k1", "secret": "AIzaSyABCDEFGH123"},
        format="json",
    )
    assert r.status_code == 201
    assert "secret" not in r.json() and r.json()["masked"] == "AIza…23"
    assert "AIzaSyABCDEFGH123" not in client.get("/panel/api/keys/").content.decode()
    assert (
        client.post("/panel/api/keys/", {"provider": g.pk, "label": "x"}, format="json").status_code
        == 400
    )
    # editing the label must not require re-sending the secret
    kid = r.json()["id"]
    assert (
        client.patch(f"/panel/api/keys/{kid}/", {"label": "k2"}, format="json").status_code == 200
    )
    assert ApiKey.objects.get(pk=kid).secret == "AIzaSyABCDEFGH123"


def test_replace_profile_steps_atomically(client):
    p = Profile.objects.get(slug="web_cleaner")
    m = {x.slug: x.pk for x in LLMModel.objects.all()}
    k = ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="a", secret="s")
    body = [
        {"model": m["gemini-3-1-flash-lite"], "keys": [k.pk], "on_error": {"503": "next_model"}},
        {"model": m["deepseek-flash"]},
    ]
    r = client.put(f"/panel/api/profiles/{p.pk}/steps/", body, format="json")
    assert r.status_code == 200
    steps = r.json()["steps"]
    assert [s["model_slug"] for s in steps] == ["gemini-3-1-flash-lite", "deepseek-flash"]
    assert steps[0]["keys"] == [k.pk] and steps[0]["on_error"] == {"503": "next_model"}


def test_playground_and_usage(client, monkeypatch):
    class Fake:
        def chat(self, **kw):
            return ChatResult(
                text="**salam**",
                usage=Usage(input_tokens=12, output_tokens=4, reasoning_tokens=1, cached_tokens=2),
            )

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s")
    r = client.post(
        "/panel/api/playground/",
        {"profile": "chat", "messages": [{"role": "user", "content": "hi"}]},
        format="json",
    )
    assert r.status_code == 200
    d = r.json()
    assert d["text"] == "**salam**" and d["key"] == "g1" and d["usage"]["cached"] == 2
    u = client.get("/panel/api/usage/").json()
    assert u["total"]["input"] == 12 and u["by_key"][0]["key__label"] == "g1"
    calls = client.get("/panel/api/calls/").json()
    assert "request" not in (calls["results"][0] if "results" in calls else calls[0])
    detail = client.get(f"/panel/api/calls/{d['call_id']}/").json()
    assert detail["request"]["messages"][0]["content"] == "hi"


def test_playground_all_failed_returns_502(client):
    r = client.post(
        "/panel/api/playground/",
        {"profile": "chat", "messages": [{"role": "user", "content": "hi"}]},
        format="json",
    )
    assert r.status_code == 502 and r.json()["attempts"][0]["skipped"] == "no_usable_key"


def test_panel_page_renders_with_cdn_assets():
    u = get_user_model().objects.create_user("a2", password="x", is_staff=True)
    from django.test import Client

    c = Client()
    c.force_login(u)
    html = c.get("/panel/playground/").content.decode()
    for needle in [
        "Vazirmatn-font-face.css",
        "daisyui@",
        "@tailwindcss/browser@",
        "marked@",
        "dompurify@",
        "highlight.min.js",
        'dir="rtl"',
    ]:
        assert needle in html
    assert Client().get("/panel/playground/").status_code == 302  # anonymous -> login
```

**`tests/test_panel_htmx.py`**

```python
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from apps.llm import router
from apps.llm.models import ApiKey, LLMModel, Profile, Provider
from apps.llm.types import ChatResult, Usage
from apps.workflows import runner
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def c(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def test_pages_are_staff_only_and_load_htmx_from_cdn(c):
    for url in [
        "/panel/playground/",
        "/panel/keys/",
        "/panel/models/",
        "/panel/usage/",
        "/panel/runs/",
    ]:
        assert Client().get(url).status_code == 302
        html = c.get(url).content.decode()
        assert (
            "htmx.org@2.0.11/dist/htmx.min.js" in html
            and "hx-headers" in html
            and "csrf" in html.lower()
        )


def test_playground_turn_shows_tokens_and_escapes_html(c, monkeypatch):
    class Fake:
        def chat(self, **kw):
            return ChatResult(
                text="<script>alert(1)</script> **hi**",
                usage=Usage(input_tokens=12, output_tokens=4, reasoning_tokens=1, cached_tokens=2),
            )

    monkeypatch.setitem(router.ADAPTERS, "gemini", Fake())
    ApiKey.objects.create(provider=Provider.objects.get(slug="gemini"), label="g1", secret="s")
    r = c.post("/panel/playground/send/", {"message": "salam", "profile": "chat"}, **HX)
    html = r.content.decode()
    assert "in 12 · out 4 · reasoning 1 · cached 2" in html and "key: g1" in html
    assert (
        "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    )  # data-md gets text, not HTML
    call_id = router.LLMCall.objects.get().pk
    detail = c.get(f"/panel/calls/{call_id}/", **HX).content.decode()
    assert "language-json" in detail and "salam" in detail


def test_playground_failure_shows_attempts(c):
    r = c.post("/panel/playground/send/", {"message": "x", "profile": "chat"}, **HX)
    assert "همه‌ی تلاش‌ها ناموفق بود" in r.content.decode() and "no_usable_key" in r.content.decode()


def test_key_crud_via_htmx(c, monkeypatch):
    g = Provider.objects.get(slug="gemini")
    r = c.post(
        "/panel/keys/llm/create/",
        {"provider": g.pk, "label": "k1", "secret": "AIzaSyABCDEFGH123", "priority": 5},
        **HX,
    )
    assert r.status_code == 200 and r["HX-Trigger"] == "key-created"
    body = r.content.decode()
    assert "AIza…23" in body and "AIzaSyABCDEFGH123" not in body
    bad = c.post(
        "/panel/keys/llm/create/",
        {"provider": g.pk, "label": "", "secret": "", "priority": 1},
        **HX,
    )
    assert bad["HX-Retarget"] == "#key-form-llm" and "text-error" in bad.content.decode()
    k = ApiKey.objects.get()
    assert "disabled" in c.post(f"/panel/keys/llm/{k.pk}/toggle/", **HX).content.decode()
    monkeypatch.setattr(
        "apps.panel.views.test_key", lambda key: {"ok": True, "model": "m", "tokens": 7}
    )
    assert "OK · m · 7 tokens" in c.post(f"/panel/keys/llm/{k.pk}/test/", **HX).content.decode()
    ApiKey.objects.filter(pk=k.pk).update(status="cooldown", fail_count=3)
    assert "ok" in c.post(f"/panel/keys/llm/{k.pk}/reset/", **HX).content.decode()
    assert c.post(f"/panel/keys/llm/{k.pk}/delete/", **HX).content == b""
    assert not ApiKey.objects.exists()
    assert (
        c.post(
            "/panel/keys/service/create/",
            {"service": "firecrawl", "label": "f1", "secret": "fc-123456789", "priority": 1},
            **HX,
        ).status_code
        == 200
    )


def test_profile_editor_actions(c):
    p = Profile.objects.get(slug="web_cleaner")
    g = Provider.objects.get(slug="gemini")
    k1 = ApiKey.objects.create(provider=g, label="a", secret="s1")
    k2 = ApiKey.objects.create(provider=g, label="b", secret="s2")
    first = p.steps.get(order=1)
    url = lambda a: f"/panel/profiles/{p.pk}/{a}/"  # noqa: E731
    # move step 1 down -> order swaps
    c.post(url("down"), {"step": first.pk}, **HX)
    assert list(p.steps.values_list("model__slug", flat=True))[0] == "gemini-3-1-flash-lite"
    # save rules + key order (b before a)
    c.post(
        url("save_step"),
        {
            "step": first.pk,
            "on_error": '{"503": "next_model", "rate_limit": "next_key"}',
            "max_retries_same": 2,
            "timeout_s": 60,
            f"key_{k1.pk}": 2,
            f"key_{k2.pk}": 1,
        },
        **HX,
    )
    first.refresh_from_db()
    assert first.on_error["503"] == "next_model" and first.max_retries_same == 2
    assert list(first.stepkey_set.order_by("order").values_list("key_id", flat=True)) == [
        k2.pk,
        k1.pk,
    ]
    # invalid JSON / invalid action word are rejected with a message
    bad = c.post(
        url("save_step"),
        {"step": first.pk, "on_error": "{oops", "max_retries_same": 1, "timeout_s": 60},
        **HX,
    )
    assert "JSON نامعتبر" in bad.content.decode()
    bad = c.post(
        url("save_step"),
        {
            "step": first.pk,
            "on_error": '{"503": "explode"}',
            "max_retries_same": 1,
            "timeout_s": 60,
        },
        **HX,
    )
    assert "باید یکی از" in bad.content.decode()
    # add + delete step, strategy
    c.post(url("add_step"), {"model": LLMModel.objects.get(slug="gemini-3-6-flash").pk}, **HX)
    assert p.steps.count() == 4
    c.post(url("delete_step"), {"step": p.steps.last().pk}, **HX)
    assert list(p.steps.values_list("order", flat=True)) == [1, 2, 3]
    c.post(url("strategy"), {"key_strategy": "ordered"}, **HX)
    p.refresh_from_db()
    assert p.key_strategy == "ordered"


def test_usage_fragment(c):
    html = c.get("/panel/usage/table/?days=7", **HX).content.decode()
    assert "cost (est.)" in html and "هر مدل" in html


def test_run_timeline_poll_approve(c):
    r = c.post(
        "/panel/runs/create/", {"workflow": "demo", "title": "t", "input": '{"topic": "x"}'}, **HX
    )
    assert r.status_code == 204 and r["HX-Redirect"].startswith("/panel/runs/")
    run = Run.objects.get()
    page = c.get(r["HX-Redirect"]).content.decode()
    assert 'hx-trigger="load"' in page and "every 1s" not in page
    frag = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert (
        "منتظر تایید شماست" in frag and "approve_scenario" in frag and 'hx-swap-oob="true"' in frag
    )
    assert "every 1s" not in frag  # paused: polling stops, approval form appears
    last = frag.split('name="after" value="')[1].split('"')[0]
    done = c.post(
        f"/panel/runs/{run.pk}/resume/", {"decision": "approve", "after": last}, **HX
    ).content.decode()
    run.refresh_from_db()
    assert run.status == "done"
    assert "node_end" in done and "منتظر تایید" not in done
    # right after resume the response keeps a poller; the NEXT poll sees the final state and stops
    assert "every 1s" in done
    after = done.split("?after=")[1].split('"')[0]
    final = c.get(f"/panel/runs/{run.pk}/events/?after={after}", **HX).content.decode()
    assert "every 1s" not in final and "منتظر تایید" not in final and ">done<" in final
    assert c.post(f"/panel/runs/{run.pk}/resume/", {"decision": "approve"}, **HX).status_code == 409
    bad_json = c.post(
        "/panel/runs/create/", {"workflow": "demo", "input": "{bad"}, **HX
    ).content.decode()
    assert "JSON نامعتبر" in bad_json


def test_timeline_shows_image_finder_report(c):
    from apps.workflows.models import RunEvent

    run = Run.objects.create(workflow="slides", status="done")
    RunEvent.objects.create(
        run=run,
        type="find",
        agent="image_finder",
        payload={
            "key": "s1",
            "status": "ok",
            "verified": True,
            "queries": ["a", "b"],
            "candidates": 9,
            "downloaded": 3,
            "asset_id": "img_ab12cd34",
            "reason": "clear",
            "problems": ["x: not an image"],
        },
    )
    RunEvent.objects.create(
        run=run,
        type="asset",
        agent="image_finder",
        payload={
            "asset_id": "img_ab12cd34",
            "path": "assets/img_ab12cd34.jpg",
            "width": 1600,
            "height": 1200,
            "luminance": 0.4,
            "dominant_hex": "#aa8844",
            "caption": "c",
            "page_url": "http://p",
            "chosen": True,
        },
    )
    html = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert "image finder" in html and "vision ✓" in html and "candidates 9 → downloaded 3" in html
    assert "انتخاب‌شده" in html and "not an image" in html


def test_profile_editor_saves_free_text_effort_and_warns_on_unknown(c):
    p = Profile.objects.get(slug="web_cleaner")
    first = p.steps.get(order=1)
    url = f"/panel/profiles/{p.pk}/save_step/"
    base = {"step": first.pk, "on_error": "", "max_retries_same": 1, "timeout_s": 60}
    html = c.post(url, {**base, "effort": " High "}, **HX).content.decode()
    first.refresh_from_db()
    assert first.effort == "high" and "خارج از پیشنهادها" not in html and 'list="effort-' in html
    html = c.post(url, {**base, "effort": "ultra"}, **HX).content.decode()
    first.refresh_from_db()
    assert (
        first.effort == "ultra" and "خارج از پیشنهادها" in html
    )  # free text is stored, only warned
    c.post(url, {**base, "effort": ""}, **HX)
    first.refresh_from_db()
    assert first.effort == ""


# ------------------------------------------------------------------ skills page
def _make_skill(settings, tmp_path):
    from apps.workflows import skills

    settings.MEDIA_ROOT = tmp_path
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#f80"/></svg>'
    v = skills.create_skill(
        "partners",
        "Partners",
        "Use for partner lists",
        templates={
            "partners": {
                "html": "<h1>{{ title }}</h1>{% for l in logos %}{{ l.name }}{% endfor %}",
                "data": {"title": "t", "logos": []},
                "slots": [],
            }
        },
        assets={"acme": {"filename": "a.svg", "bytes": svg, "label": "Acme"}},
        design={},
        interview={},
    )
    skills.set_status(v, "approved")
    return v


def test_skills_page_upload_logo_creates_a_draft_that_needs_approval(c, settings, tmp_path):
    from apps.workflows import skills
    from apps.workflows.models import SkillVersion

    _make_skill(settings, tmp_path)
    html = c.get("/panel/skills/").content.decode()
    assert "Partners" in html and "approved" in html and "افزودن لوگو" in html
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGBA", (20, 20), (0, 0, 255, 255)).save(buf, "PNG")
    up = SimpleUploadedFile("gamma.png", buf.getvalue(), content_type="image/png")
    r = c.post(
        "/panel/skills/partners/logo/",
        {"file": up, "key": "gamma", "name": "Gamma", "template": "partners"},
        **HX,
    )
    body = r.content.decode()
    assert r.status_code == 200 and "v2" in body and "draft" in body and "تایید" in body
    assert skills.resolve("partners").number == 1  # the draft changes nothing until approved
    bad = SimpleUploadedFile("evil.svg", b"<html>not an svg</html>", content_type="image/svg+xml")
    evil = c.post(
        "/panel/skills/partners/logo/", {"file": bad, "key": "evil", "name": "Evil"}, **HX
    ).content.decode()
    assert "not an SVG" in evil or "invalid SVG" in evil  # a fake SVG is refused
    assert SkillVersion.objects.filter(skill__slug="partners").count() == 2  # and creates no draft
    r = c.post("/panel/skills/partners/logo/", {"key": "x", "name": "n"}, **HX)
    assert "required" in r.content.decode()
    c.post("/panel/skills/partners/2/approved/", **HX)
    assert skills.resolve("partners").number == 2
    again = c.post("/panel/skills/partners/2/rejected/", **HX).content.decode()
    assert (
        "immutable" in again
        and SkillVersion.objects.get(skill__slug="partners", number=2).status == "approved"
    )


def test_skill_files_are_served_safely(c, settings, tmp_path):
    _make_skill(settings, tmp_path)
    ok = c.get("/panel/skills/partners/1/file/assets/acme.svg")
    assert (
        ok.status_code == 200
        and "sandbox" in ok["Content-Security-Policy"]
        and ok["X-Content-Type-Options"] == "nosniff"
    )
    assert c.get("/panel/skills/partners/1/file/../../../../etc/passwd").status_code == 404
    assert c.get("/panel/skills/partners/9/file/SKILL.md").status_code == 404
    assert Client().get("/panel/skills/").status_code == 302


def test_skill_approval_shows_original_and_reproduced_pictures(c):
    from apps.workflows.models import RunEvent

    run = Run.objects.create(workflow="skill_author", status="waiting_input")
    RunEvent.objects.create(
        run=run,
        type="interrupt",
        payload={
            "payload": [
                {
                    "kind": "approve_skill",
                    "name": "P",
                    "slug": "p",
                    "scenes": [{"scene": "s1", "ok": True, "distance": 0.0}],
                    "images": [
                        {
                            "run_id": "11111111-1111-1111-1111-111111111111",
                            "path": "renders/main/s1.png",
                            "caption": "s1: original",
                        },
                        {
                            "run_id": "11111111-1111-1111-1111-111111111111",
                            "path": "renders/_verify/s1.png",
                            "caption": "s1: reproduced",
                        },
                    ],
                }
            ]
        },
    )
    html = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    assert "renders/_verify/s1.png" in html and "s1: original" in html and "approve_skill" in html
    assert 'name="scenario"' not in html  # the scenario editor only appears for scenario approvals
```

(تست‌های `runs` داخل فایل بالا به فاز ۴ تعلق دارند؛ تا آن فاز می‌توانی `test_run_timeline_poll_approve` را skip کنی.)

## معیار پذیرش
- [ ] تست‌های بالا سبز؛ بدون لاگین staff همه‌ی صفحه‌ها redirect و API رد می‌شود.
- [ ] کلید ثبت‌شده در هیچ پاسخ HTML یا JSON کامل دیده نمی‌شود (فقط `AIza…23`).
- [ ] خطای فرم کلید داخل همان فرم نمایش داده می‌شود، نه کل صفحه.
- [ ] متن `<script>` از مدل در چت اجرا نمی‌شود (تست XSS).
- [ ] **روی ماشین خودت:** صفحه با RTL و وزیرمتن درست دیده می‌شود، CDNها لود می‌شوند، کد هایلایت و LTR است، و چت با کلید واقعی جواب می‌دهد.

## دام‌ها
- `hx-on:key-created` فقط با نام kebab-case کار می‌کند؛ نام camelCase در HTML به حروف کوچک تبدیل می‌شود.
- حذف ردیف: پاسخ **200 خالی** با `hx-swap="outerHTML"` ردیف را برمی‌دارد (پاسخ 204 چیزی عوض نمی‌کند).
- جابه‌جایی ترتیب گام‌ها به خاطر یکتا بودن `(profile, order)` از طریق ترتیب موقت انجام می‌شود.
