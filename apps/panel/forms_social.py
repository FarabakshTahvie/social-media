import re

from django import forms

TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,50}")
CHANNEL_RE = re.compile(r"@[A-Za-z][A-Za-z0-9_]{3,31}|-?\d{5,}")


class BaseMessengerForm(forms.Form):
    token = forms.CharField(
        required=False,
        label="توکن",
        widget=forms.PasswordInput(render_value=False, attrs={"autocomplete": "off"}),
    )
    channel_id = forms.CharField(max_length=120, label="شناسه‌ی کانال")
    base_url = forms.URLField(required=False, label="آدرس پایه / پروکسی")

    def __init__(self, *args, has_token: bool = False, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_token = has_token

    def clean_token(self):
        token = (self.cleaned_data.get("token") or "").strip()
        if not token and not self.has_token:
            raise forms.ValidationError("توکن را وارد کن")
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
        return url


class TelegramAccountForm(BaseMessengerForm):
    def clean_token(self):
        token = (self.cleaned_data.get("token") or "").strip()
        if token and not TOKEN_RE.fullmatch(token):
            raise forms.ValidationError("قالب توکن درست نیست؛ آن را عیناً از BotFather کپی کن")
        if not token and not self.has_token:
            raise forms.ValidationError("توکن بات را وارد کن")
        return token

    def clean_base_url(self):
        url = super().clean_base_url()
        if url and re.search(r"/bot\d", url):
            raise forms.ValidationError("فقط ریشه‌ی آدرس را بنویس، بدون /bot...")
        return url


class BaleAccountForm(BaseMessengerForm):
    pass


class RubikaAccountForm(BaseMessengerForm):
    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip()
        if len(value) < 3:
            raise forms.ValidationError("شناسه‌ی کانال روبیکا معتبر نیست")
        return value


class EitaaAccountForm(BaseMessengerForm):
    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip().lstrip("@")
        if len(value) < 3:
            raise forms.ValidationError("شناسه‌ی کانال یا یوزرنیم ایتا معتبر نیست")
        return value


class InstagramAccountForm(BaseMessengerForm):
    def clean_channel_id(self):
        value = (self.cleaned_data.get("channel_id") or "").strip()
        if not re.fullmatch(r"\d{8,25}", value):
            raise forms.ValidationError(
                "شناسه‌ی حساب اینستاگرام یک عدد بلند است (Instagram account ID)، نه نام کاربری"
            )
        return value

    def clean_base_url(self):
        url = super().clean_base_url()
        if url and not url.startswith("https://"):
            raise forms.ValidationError("آدرس باید با https:// شروع شود (توکن در هدر می‌رود)")
        return url
