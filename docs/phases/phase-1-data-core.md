# فاز ۱ — هسته‌ی داده: مدل‌ها، کلیدها، سید

**هدف:** جدول‌هایی که «مدل‌ها، کلیدها و ترتیب fallback» را نگه می‌دارند، با کلیدهای رمزنگاری‌شده، ادمین و سید اولیه‌ی همه‌ی مدل‌ها (بدون کلید).
**پیش‌نیاز:** فاز ۰ سبز.

## طراحی
| جدول | کار |
| --- | --- |
| `Provider` | نوع (`openai_compat` یا `gemini`) و `base_url`. برای Claude و DeepSeek آدرس را شما می‌گذارید. فلگ `echo_reasoning_content` برای DeepSeek. |
| `ApiKey` | کلید رمزنگاری‌شده، برچسب، `priority`، وضعیت (`ok/cooldown/disabled`)، `cooldown_until`، آخرین خطا |
| `LLMModel` | `model_id` (دقیقاً همان که به API می‌رود)، vision/tools/json، قیمت، `blocked_params`، `default_params`، **`effort_template` / `effort_overrides` / `effort_choices`** |
| `Profile` | نقش با نام ثابت و `key_strategy` (`ordered` / `smart`) و `max_attempts` |
| `ProfileStep` | یک مدل در پروفایل، ترتیب، قانون خطا (`on_error` JSON)، **`effort` (متن آزاد)**، `max_retries_same`، `timeout_s` |
| `StepKey` | کلیدهای مجاز یک گام با ترتیب؛ خالی یعنی همه‌ی کلیدهای provider |
| `LLMCall` | هر تلاش: مدل، کلید، توکن‌ها (ورودی/خروجی/reasoning/cache)، تاخیر، خطا، اکشن fallback، request و response |
| `ServiceKey` | کلید Tavily/Firecrawl: فقط ترتیب و وضعیت، بدون سوئیچ مدل |

قاعده‌ها: اگر یک provider هیچ کلید قابل‌استفاده‌ای نداشته باشد، گام‌های آن **رد می‌شوند** (نه خطا). پس پروفایلی که گام Claude دارد ولی هنوز کلید Claude ثبت نشده، بی‌صدا به گام بعد می‌رود.

## وظایف
1. `apps/core/crypto.py`: فیلد رمزنگاری Fernet و `mask()`.
2. مدل‌های `apps/llm/models.py` و `apps/services/models.py`.
3. `makemigrations llm services` و `migrate`.
4. ادمین برای همه‌ی مدل‌ها (کلید فقط `masked`، پروفایل با inline گام‌ها).
5. `apps/llm/seed.py` و دستور `seed_models` (idempotent؛ ویرایش‌های شما را بازنویسی نمی‌کند مگر با `--force`؛ providerها هرگز بازنویسی نمی‌شوند).
6. تست‌های این فاز.

## کد مرجع
**`apps/core/crypto.py`**

```python
"""Fernet-based encryption for secrets stored in the database."""

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if not key:
        raise RuntimeError("FIELD_ENCRYPTION_KEY is empty")
    return Fernet(key.encode())


class EncryptedTextField(models.TextField):
    """Stores ciphertext in the DB, exposes plaintext in Python."""

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if not value:
            return value
        return _fernet().encrypt(value.encode()).decode()

    def from_db_value(self, value, expression, connection):
        if not value:
            return value
        try:
            return _fernet().decrypt(value.encode()).decode()
        except InvalidToken as exc:
            raise ValueError("cannot decrypt secret: wrong FIELD_ENCRYPTION_KEY?") from exc


def mask(secret: str) -> str:
    """AIza...wXyZ -> 'AIza…yZ' (never return the full secret to the UI)."""
    if not secret:
        return ""
    if len(secret) <= 8:
        return "•" * len(secret)
    return f"{secret[:4]}…{secret[-2:]}"
```

**`apps/llm/models.py`**

```python
from django.db import models

from apps.core.crypto import EncryptedTextField, mask


class Provider(models.Model):
    class Kind(models.TextChoices):
        OPENAI_COMPAT = "openai_compat", "OpenAI-compatible (Claude, DeepSeek, ...)"
        GEMINI = "gemini", "Google AI Studio (Gemini)"

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    base_url = models.URLField(blank=True, help_text="Only for openai_compat providers.")
    echo_reasoning_content = models.BooleanField(
        default=False, help_text="Send reasoning_content back (DeepSeek thinking + tools)."
    )
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class ApiKey(models.Model):
    class Status(models.TextChoices):
        OK = "ok"
        COOLDOWN = "cooldown"
        DISABLED = "disabled"

    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="keys")
    label = models.CharField(max_length=100)
    secret = EncryptedTextField()
    priority = models.PositiveIntegerField(default=100, help_text="Lower = earlier (ordered mode).")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OK)
    cooldown_until = models.DateTimeField(null=True, blank=True)
    fail_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["provider", "priority", "id"]

    def __str__(self):
        return f"{self.provider.slug}/{self.label}"

    @property
    def masked(self) -> str:
        return mask(self.secret)


class LLMModel(models.Model):
    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="models")
    slug = models.SlugField(unique=True)
    display_name = models.CharField(max_length=100)
    model_id = models.CharField(max_length=200, help_text="Exact string sent to the API.")
    supports_vision = models.BooleanField(default=False)
    supports_tools = models.BooleanField(default=True)
    supports_json = models.BooleanField(default=True)
    context_window = models.PositiveIntegerField(null=True, blank=True)
    price_in_per_m = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    price_out_per_m = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    blocked_params = models.JSONField(
        default=list, blank=True, help_text="Params stripped before sending, e.g. temperature."
    )
    default_params = models.JSONField(default=dict, blank=True)
    # --- reasoning effort -------------------------------------------------------------
    # The effort VALUE is free text on each ProfileStep (xhigh, max, … whatever the model accepts).
    # How a value becomes API parameters differs per provider, so it is data, not code:
    #   effort_template: params with a "{effort}" placeholder; empty = this model has no effort knob
    #   effort_overrides: value-specific replacements, e.g. {"none": {"extra_body": {...}}}
    #   effort_choices: only suggestions for the UI (datalist); any other text is still accepted
    effort_template = models.JSONField(default=dict, blank=True)
    effort_overrides = models.JSONField(default=dict, blank=True)
    effort_choices = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.display_name


class Profile(models.Model):
    class Strategy(models.TextChoices):
        ORDERED = "ordered", "Ordered (manual priority)"
        SMART = "smart", "Smart (least recently used, healthy first)"

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    key_strategy = models.CharField(max_length=10, choices=Strategy.choices, default=Strategy.SMART)
    max_attempts = models.PositiveIntegerField(default=8)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.slug


class ProfileStep(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="steps")
    order = models.PositiveIntegerField()
    model = models.ForeignKey(LLMModel, on_delete=models.CASCADE)
    keys = models.ManyToManyField(
        ApiKey, through="StepKey", blank=True, help_text="Empty = every key of the provider."
    )
    on_error = models.JSONField(
        default=dict, blank=True, help_text='{"503": "next_model", "rate_limit": "next_key"}'
    )
    effort = models.CharField(
        max_length=20, blank=True, help_text="Reasoning effort; empty = the model's own default."
    )
    params = models.JSONField(default=dict, blank=True)
    max_retries_same = models.PositiveIntegerField(default=1)
    timeout_s = models.PositiveIntegerField(default=120)

    class Meta:
        ordering = ["profile", "order"]
        constraints = [models.UniqueConstraint(fields=["profile", "order"], name="uniq_step_order")]

    def __str__(self):
        return f"{self.profile.slug}#{self.order} -> {self.model.slug}"


class StepKey(models.Model):
    step = models.ForeignKey(ProfileStep, on_delete=models.CASCADE)
    key = models.ForeignKey(ApiKey, on_delete=models.CASCADE)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["step", "key"], name="uniq_step_key")]


class LLMCall(models.Model):
    """One attempt against one key. The panel's token/latency/error source of truth."""

    run_id = models.UUIDField(null=True, blank=True, db_index=True)
    agent = models.CharField(max_length=60, blank=True)
    profile = models.CharField(max_length=60)
    step_order = models.PositiveIntegerField(default=0)
    model = models.ForeignKey(LLMModel, null=True, on_delete=models.SET_NULL, related_name="calls")
    key = models.ForeignKey(ApiKey, null=True, on_delete=models.SET_NULL, related_name="calls")
    attempt = models.PositiveIntegerField(default=1)
    ok = models.BooleanField(default=False)
    error_kind = models.CharField(max_length=20, blank=True)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    effort = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=20, blank=True, help_text="Fallback action taken.")
    latency_ms = models.PositiveIntegerField(default=0)
    input_tokens = models.PositiveIntegerField(default=0)
    output_tokens = models.PositiveIntegerField(default=0)
    reasoning_tokens = models.PositiveIntegerField(default=0)
    cached_tokens = models.PositiveIntegerField(default=0)
    cost_usd = models.DecimalField(max_digits=12, decimal_places=6, null=True, blank=True)
    params = models.JSONField(default=dict, blank=True)
    request = models.JSONField(default=dict, blank=True)
    response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-id"]
```

**`apps/services/models.py`**

```python
from django.db import models

from apps.core.crypto import EncryptedTextField, mask


class ServiceKey(models.Model):
    """Keys for non-LLM services (Tavily, Firecrawl, ...). Rotation only, no model switching."""

    class Service(models.TextChoices):
        TAVILY = "tavily"
        FIRECRAWL = "firecrawl"

    class Status(models.TextChoices):
        OK = "ok"
        COOLDOWN = "cooldown"
        DISABLED = "disabled"

    service = models.CharField(max_length=20, choices=Service.choices)
    label = models.CharField(max_length=100)
    secret = EncryptedTextField()
    priority = models.PositiveIntegerField(default=100)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OK)
    cooldown_until = models.DateTimeField(null=True, blank=True)
    fail_count = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    calls_total = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["service", "priority", "id"]

    def __str__(self):
        return f"{self.service}/{self.label}"

    @property
    def masked(self) -> str:
        return mask(self.secret)
```

**`apps/llm/seed.py`**

```python
"""Default providers, models and profiles. Keys are NEVER seeded."""

PROVIDERS = [
    dict(slug="gemini", name="Google AI Studio", kind="gemini", base_url=""),
    dict(
        slug="deepseek",
        name="DeepSeek",
        kind="openai_compat",
        base_url="https://api.deepseek.com",
        echo_reasoning_content=True,
    ),
    dict(
        slug="claude", name="Claude (OpenAI-compatible endpoint)", kind="openai_compat", base_url=""
    ),  # you set this in the panel
]

NO_SAMPLING = ["temperature", "top_p", "top_k"]  # rejected by Gemini 3.5+ models

# Reasoning effort is FREE TEXT on each profile step; these only say how a value becomes API
# params (verified against the vendors' docs on 2026-11-30) and what the UI suggests.
GEMINI_EFFORT = dict(  # thinking_level: minimal | low | medium | high (support varies per model)
    effort_template={"thinking_level": "{effort}"},
    effort_choices=["minimal", "low", "medium", "high"],
)
DEEPSEEK_EFFORT = dict(  # reasoning_effort: low | high | max; "none" switches thinking off
    effort_template={
        "reasoning_effort": "{effort}",
        "extra_body": {"thinking": {"type": "enabled"}},
    },
    effort_overrides={"none": {"extra_body": {"thinking": {"type": "disabled"}}}},
    effort_choices=["none", "low", "high", "max"],  # minimal->low, medium/xhigh->high server-side
)
CLAUDE_EFFORT = dict(  # output_config.effort: low|medium|high|xhigh|max. Through an OpenAI-style
    # endpoint it is usually reasoning_effort, but THAT DEPENDS ON YOUR GATEWAY: edit this template.
    effort_template={"reasoning_effort": "{effort}"},
    effort_choices=["low", "medium", "high", "xhigh", "max"],
)

MODELS = [
    dict(
        slug="gemini-3-5-flash-lite",
        provider="gemini",
        display_name="Gemini 3.5 Flash-Lite",
        model_id="gemini-3.5-flash-lite",
        supports_vision=True,
        blocked_params=NO_SAMPLING,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="gemini-3-1-flash-lite",
        provider="gemini",
        display_name="Gemini 3.1 Flash-Lite",
        model_id="gemini-3.1-flash-lite",
        supports_vision=True,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="gemini-3-6-flash",
        provider="gemini",
        display_name="Gemini 3.6 Flash",
        model_id="gemini-3.6-flash",
        supports_vision=True,
        blocked_params=NO_SAMPLING,
        **GEMINI_EFFORT,
    ),
    dict(
        slug="deepseek-flash",
        provider="deepseek",
        display_name="DeepSeek V4.1 Flash",
        model_id="deepseek-flash",
        **DEEPSEEK_EFFORT,
    ),  # older docs: deepseek-v4-flash — verify with your key
    dict(
        slug="claude-sonnet-5-5",
        provider="claude",
        display_name="Claude Sonnet 5.5",
        model_id="claude-sonnet-5-5",
        supports_vision=True,
        **CLAUDE_EFFORT,
    ),
    dict(
        slug="claude-haiku-5-5",
        provider="claude",
        display_name="Claude Haiku 5.5",
        model_id="claude-haiku-5-5",
        supports_vision=True,
        **CLAUDE_EFFORT,
    ),
]

# profile slug -> (name, key_strategy, [model slug | (model slug, effort)] in fallback order)
# Efforts are left empty on purpose (= the model's own default) so nothing breaks on an endpoint that
# rejects the parameter. Suggested once verified: cleaner/transcript low, builder medium, orchestrator high.
PROFILES = {
    "chat": ("Playground chat", "smart", ["gemini-3-5-flash-lite", "deepseek-flash"]),
    "transcript": ("Transcript", "smart", ["gemini-3-5-flash-lite"]),
    "web_cleaner": (
        "Web content filter",
        "smart",
        ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite", "deepseek-flash"],
    ),
    "search_agent": ("Search agent", "smart", ["claude-haiku-5-5", "deepseek-flash"]),
    "orchestrator": ("Orchestrator", "ordered", ["claude-sonnet-5-5", "gemini-3-6-flash"]),
    "builder": ("Slide builder", "ordered", ["claude-haiku-5-5", "deepseek-flash"]),
    "skill_author": (
        "Skill author (template from good slides)",
        "ordered",
        ["claude-sonnet-5-5", "gemini-3-6-flash"],
    ),
    "image_query": (
        "Image query expansion",
        "smart",
        ["gemini-3-5-flash-lite", "deepseek-flash"],
    ),
    "vision": ("Vision (look tool)", "smart", ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite"]),
}
```

**`apps/llm/management/commands/seed_models.py`**

```python
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.llm import seed
from apps.llm.models import LLMModel, Profile, ProfileStep, Provider


class Command(BaseCommand):
    help = "Create default providers, models and profiles (idempotent, never touches keys)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--force",
            action="store_true",
            help="Overwrite models and rebuild steps of seeded profiles.",
        )

    @transaction.atomic
    def handle(self, *args, force=False, **opts):
        providers = {}
        for d in seed.PROVIDERS:
            d = dict(d)
            obj, created = Provider.objects.get_or_create(slug=d.pop("slug"), defaults=d)
            providers[obj.slug] = obj
        for d in seed.MODELS:
            d = dict(d)
            slug, prov = d.pop("slug"), providers[d.pop("provider")]
            if force:
                LLMModel.objects.update_or_create(slug=slug, defaults={"provider": prov, **d})
            else:
                LLMModel.objects.get_or_create(slug=slug, defaults={"provider": prov, **d})
        for slug, (name, strategy, model_slugs) in seed.PROFILES.items():
            profile, created = Profile.objects.get_or_create(
                slug=slug, defaults={"name": name, "key_strategy": strategy}
            )
            if created or force:
                profile.steps.all().delete()
                for order, entry in enumerate(model_slugs, start=1):
                    ms, effort = (entry, "") if isinstance(entry, str) else entry
                    ProfileStep.objects.create(
                        profile=profile,
                        order=order,
                        model=LLMModel.objects.get(slug=ms),
                        effort=effort,
                    )
        self.stdout.write(
            self.style.SUCCESS(
                f"providers={Provider.objects.count()} models={LLMModel.objects.count()} "
                f"profiles={Profile.objects.count()}"
            )
        )
```

**`apps/llm/admin.py`**

```python
from django.contrib import admin

from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, Provider, StepKey


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "kind", "base_url", "is_active")


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ("provider", "label", "masked", "status", "cooldown_until", "fail_count")
    list_filter = ("provider", "status")
    readonly_fields = ("last_error", "last_used_at", "fail_count")


@admin.register(LLMModel)
class LLMModelAdmin(admin.ModelAdmin):
    list_display = ("slug", "provider", "model_id", "supports_vision", "is_active")


class StepKeyInline(admin.TabularInline):
    model = StepKey
    extra = 0


class ProfileStepInline(admin.StackedInline):
    model = ProfileStep
    extra = 0
    show_change_link = True


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("slug", "key_strategy", "max_attempts", "is_active")
    inlines = [ProfileStepInline]


@admin.register(ProfileStep)
class ProfileStepAdmin(admin.ModelAdmin):
    inlines = [StepKeyInline]


@admin.register(LLMCall)
class LLMCallAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "profile",
        "model",
        "key",
        "ok",
        "error_kind",
        "input_tokens",
        "output_tokens",
        "latency_ms",
    )
    list_filter = ("ok", "profile", "error_kind")
```

**`apps/services/admin.py`**

```python
from django.contrib import admin

from apps.services.models import ServiceKey


@admin.register(ServiceKey)
class ServiceKeyAdmin(admin.ModelAdmin):
    list_display = ("service", "label", "masked", "status", "cooldown_until", "calls_total")
    list_filter = ("service", "status")
```

### تست‌ها
**`tests/test_phase1_core.py`**

```python
import pytest
from django.core.management import call_command
from django.db import connection

from apps.llm.models import ApiKey, LLMModel, Profile, ProfileStep, Provider

pytestmark = pytest.mark.django_db


def test_secret_is_encrypted_at_rest_and_masked():
    p = Provider.objects.create(slug="x", name="x", kind="gemini")
    k = ApiKey.objects.create(provider=p, label="k", secret="AIzaSECRET123456")
    with connection.cursor() as cur:
        cur.execute("select secret from llm_apikey where id=%s", [k.pk])
        raw = cur.fetchone()[0]
    assert "SECRET" not in raw and raw != "AIzaSECRET123456"
    reloaded = ApiKey.objects.get(pk=k.pk)
    assert reloaded.secret == "AIzaSECRET123456" and reloaded.masked == "AIza…56"


def test_seed_is_idempotent_and_never_creates_keys():
    call_command("seed_models")
    counts = (
        Provider.objects.count(),
        LLMModel.objects.count(),
        Profile.objects.count(),
        ProfileStep.objects.count(),
    )
    call_command("seed_models")
    assert counts == (
        Provider.objects.count(),
        LLMModel.objects.count(),
        Profile.objects.count(),
        ProfileStep.objects.count(),
    )
    assert ApiKey.objects.count() == 0


def test_seed_keeps_user_edits_unless_forced():
    call_command("seed_models")
    LLMModel.objects.filter(slug="deepseek-flash").update(model_id="my-custom-id")
    Provider.objects.filter(slug="claude").update(base_url="https://my-proxy.example/v1")
    call_command("seed_models")
    assert LLMModel.objects.get(slug="deepseek-flash").model_id == "my-custom-id"
    assert Provider.objects.get(slug="claude").base_url == "https://my-proxy.example/v1"
    call_command("seed_models", "--force")
    assert LLMModel.objects.get(slug="deepseek-flash").model_id == "deepseek-flash"
    assert (
        Provider.objects.get(slug="claude").base_url == "https://my-proxy.example/v1"
    )  # providers are never overwritten


def test_seeded_profiles_match_the_plan():
    call_command("seed_models")
    steps = list(
        Profile.objects.get(slug="web_cleaner").steps.values_list("model__slug", flat=True)
    )
    assert steps == ["gemini-3-5-flash-lite", "gemini-3-1-flash-lite", "deepseek-flash"]
    assert list(
        Profile.objects.get(slug="transcript").steps.values_list("model__slug", flat=True)
    ) == ["gemini-3-5-flash-lite"]
```

## معیار پذیرش
- [ ] `seed_models` دوبار اجرا شود → تعداد ردیف‌ها تغییر نکند، و `ApiKey` هیچ‌وقت ساخته نشود.
- [ ] ستون `secret` در دیتابیس متن خام ندارد (تست بالا) و در ادمین فقط `AIza…23` دیده می‌شود.
- [ ] پروفایل `web_cleaner` دقیقاً این ترتیب را دارد: gemini-3.5-flash-lite ← gemini-3.1-flash-lite ← deepseek-flash.
- [ ] ویرایش `model_id` و `base_url` در ادمین با اجرای دوباره‌ی سید از بین نمی‌رود.

## نکته‌ها
- **هرگز** `ApiKey.objects.filter(secret=...)` ننویس؛ Fernet هر بار خروجی متفاوت می‌دهد. برای پیدا کردن کلید از `id` یا `label` استفاده کن.
- `blocked_params`: Gemini 3.5 Flash-Lite و 3.6 Flash پارامترهای `temperature`، `top_p`، `top_k` را قبول نمی‌کنند؛ در سید برای آن‌ها گذاشته شده و Gateway قبل از ارسال حذفشان می‌کند.
- `model_id` دیپ‌سیک: مستندات رسمی جدید `deepseek-flash` می‌گوید و `deepseek-v4-flash` را هم پذیرفته‌شده می‌داند. قبل از تکیه با کلید خودت امتحان کن؛ اگر فرق داشت فقط در ادمین عوض کن.
- مدل‌های Claude در سید با `base_url` خالی آمده‌اند؛ آدرس را خودتان در ادمین یا پنل بگذارید.
