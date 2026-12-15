import json
import re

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
            if isinstance(f, forms.ModelChoiceField):
                f.empty_label = "انتخاب کنید"
            elif isinstance(f, forms.ChoiceField):
                f.choices = [
                    ("", "انتخاب کنید") if value in ("", None) else (value, label)
                    for value, label in f.choices
                ]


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


TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,50}")
CHANNEL_RE = re.compile(r"@[A-Za-z][A-Za-z0-9_]{3,31}|-?\d{5,}")


class TelegramAccountForm(forms.Form):
    """An empty token keeps the stored one (it is never shown again)."""

    token = forms.CharField(
        required=False,
        label="توکن بات",
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
    )
    channel_id = forms.CharField(max_length=120, label="شناسه‌ی کانال")
    base_url = forms.URLField(required=False, label="آدرس پروکسی")

    def __init__(self, *args, has_token: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_token = has_token

    def clean_token(self):
        token = (self.cleaned_data.get("token") or "").strip()
        if token and not TOKEN_RE.fullmatch(token):
            raise forms.ValidationError("قالب توکن درست نیست؛ آن را عیناً از BotFather کپی کن")
        if not token and not self.has_token:
            raise forms.ValidationError("توکن بات را وارد کن")
        return token

    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip()
        if not CHANNEL_RE.fullmatch(value):
            raise forms.ValidationError(
                "شناسه‌ی کانال باید @نام_کاربری یا عدد (مثل -1001234567890) باشد"
            )
        return value

    def clean_base_url(self):
        url = (self.cleaned_data.get("base_url") or "").strip().rstrip("/")
        if url and re.search(r"/bot\d", url):
            raise forms.ValidationError("فقط ریشه‌ی آدرس را بنویس، بدون /bot...")
        return url
