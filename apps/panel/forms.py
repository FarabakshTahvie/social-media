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
