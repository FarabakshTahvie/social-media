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


TOKEN_BUDGETS = {"": None, "300k": 300_000, "1m": 1_000_000, "3m": 3_000_000}
MAX_CELLS = 2000
MAX_SEEDS = 30


def _lines(raw: str) -> list[str]:
    out: list[str] = []
    for line in (raw or "").splitlines():
        s = line.strip()
        if s and s not in out:
            out.append(s)
    return out


class CampaignForm(forms.Form):
    name = forms.CharField(max_length=120, label="نام کمپین")
    brief = forms.CharField(
        label="بریف (چه می‌فروشید و به چه کسی)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    topics = forms.CharField(
        required=False,
        label="موضوع‌ها (خط‌به‌خط)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    seed_urls = forms.CharField(
        required=False,
        label="آدرس‌های بذر (خط‌به‌خط)",
        widget=forms.Textarea(attrs={"rows": 3}),
    )
    geo_iran = forms.BooleanField(required=False, label="همه‌ی استان‌های ایران")
    dims_geo = forms.CharField(
        required=False,
        label="جغرافیا (خط‌به‌خط)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    dims_kind = forms.CharField(
        required=False,
        label="نوع پروژه (خط‌به‌خط)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    dims_source = forms.CharField(
        required=False,
        label="نوع منبع (خط‌به‌خط)",
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    profile_types = forms.ModelMultipleChoiceField(queryset=None, label="انواع پروفایل (نوع lead)")
    interval_hours = forms.TypedChoiceField(choices=(), coerce=int, label="فاصله‌ی اجرا")
    max_queries = forms.IntegerField(
        min_value=1, max_value=20, initial=8, label="حداکثر کوئری در اجرا"
    )
    cells_per_run = forms.IntegerField(
        min_value=1, max_value=20, initial=4, label="سلول در هر اجرا"
    )
    max_pages = forms.IntegerField(
        min_value=1, max_value=200, initial=30, label="حداکثر صفحه در اجرا"
    )
    max_depth = forms.TypedChoiceField(
        choices=((0, "۰"), (1, "۱"), (2, "۲")), coerce=int, initial=1, label="عمق دنبال‌کردن لینک"
    )
    enrich_min_score = forms.IntegerField(
        min_value=0, max_value=100, initial=55, label="آستانه‌ی امتیاز برای تکمیل"
    )
    token_budget = forms.TypedChoiceField(
        choices=(
            ("", "بدون سقف"),
            ("300k", "سقف ۳۰۰ هزار توکن"),
            ("1m", "سقف ۱ میلیون توکن"),
            ("3m", "سقف ۳ میلیون توکن"),
        ),
        required=False,
        label="سقف مصرف",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.leads.models import Campaign, ProfileType
        from apps.leads.seed import IRAN_PROVINCES

        self.fields["profile_types"].queryset = ProfileType.objects.filter(is_active=True)
        self.fields["interval_hours"].choices = Campaign.INTERVALS
        self.iran_provinces = IRAN_PROVINCES
        for f in self.fields.values():
            if isinstance(f.widget, forms.CheckboxInput):
                f.widget.attrs["class"] = "checkbox checkbox-sm"
            elif isinstance(f.widget, forms.CheckboxSelectMultiple):
                f.widget.attrs["class"] = "checkbox checkbox-sm"
            elif isinstance(f.widget, forms.Select):
                f.widget.attrs["class"] = "select select-bordered w-full"
            elif isinstance(f.widget, forms.Textarea):
                f.widget.attrs["class"] = INPUT + " text-sm leading-6"
            else:
                f.widget.attrs["class"] = INPUT

    def clean_seed_urls(self):
        urls = _lines(self.cleaned_data.get("seed_urls") or "")
        if len(urls) > MAX_SEEDS:
            raise forms.ValidationError(f"حداکثر {MAX_SEEDS} آدرس بذر مجاز است")
        for u in urls:
            if len(u) > 500 or not re.match(r"^https?://[^\s]+$", u):
                raise forms.ValidationError(f"آدرس باید با http:// یا https:// شروع شود: {u[:60]}")
        return urls

    def clean_topics(self):
        return _lines(self.cleaned_data.get("topics") or "")

    def clean(self):
        data = super().clean()
        if data.get("seed_urls") is None and "seed_urls" in self.errors:
            return data
        geo = list(self.iran_provinces) if data.get("geo_iran") else []
        for g in _lines(data.get("dims_geo") or ""):
            if g not in geo:
                geo.append(g)
        kind = _lines(data.get("dims_kind") or "")
        source = _lines(data.get("dims_source") or "")
        dims = {"geo": geo, "kind": kind, "source": source}
        data["dims"] = dims
        if not data.get("topics") and not data.get("seed_urls") and not any(dims.values()):
            raise forms.ValidationError("حداقل یکی از موضوع‌ها، آدرس‌های بذر یا ابعاد را بده")
        cells = (len(geo) or 1) * (len(kind) or 1) * (len(source) or 1)
        if cells > MAX_CELLS:
            raise forms.ValidationError(
                f"حاصل‌ضرب ابعاد ({cells}) بیشتر از {MAX_CELLS} است؛ ابعاد را کمتر کن"
            )
        return data

    def save(self, campaign=None):
        from apps.leads.models import Campaign

        d = self.cleaned_data
        fields = {
            "name": d["name"],
            "brief": d["brief"],
            "topics": d["topics"],
            "seed_urls": d["seed_urls"],
            "dims": d["dims"],
            "interval_hours": d["interval_hours"],
            "max_queries": d["max_queries"],
            "cells_per_run": d["cells_per_run"],
            "max_pages": d["max_pages"],
            "max_depth": d["max_depth"],
            "enrich_min_score": d["enrich_min_score"],
            "token_budget": TOKEN_BUDGETS.get(d.get("token_budget") or ""),
        }
        if campaign is None:
            campaign = Campaign.objects.create(**fields)
        else:
            for k, v in fields.items():
                setattr(campaign, k, v)
            campaign.save()
        campaign.profile_types.set(d["profile_types"])
        return campaign

    def initial_from(self, campaign) -> dict:
        dims = campaign.dims or {}
        return {
            "name": campaign.name,
            "brief": campaign.brief,
            "topics": "\n".join(campaign.topics or []),
            "seed_urls": "\n".join(campaign.seed_urls or []),
            "geo_iran": False,
            "dims_geo": "\n".join(dims.get("geo") or []),
            "dims_kind": "\n".join(dims.get("kind") or []),
            "dims_source": "\n".join(dims.get("source") or []),
            "profile_types": list(campaign.profile_types.values_list("pk", flat=True)),
            "interval_hours": campaign.interval_hours,
            "max_queries": campaign.max_queries,
            "cells_per_run": campaign.cells_per_run,
            "max_pages": campaign.max_pages,
            "max_depth": campaign.max_depth,
            "enrich_min_score": campaign.enrich_min_score,
            "token_budget": next(
                (k for k, v in TOKEN_BUDGETS.items() if v == campaign.token_budget), ""
            ),
        }
