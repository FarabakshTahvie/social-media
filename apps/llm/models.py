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
    cache_ttl_seconds = models.PositiveIntegerField(
        default=300,
        help_text="After this idle time the provider-side prompt cache may be gone.",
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
    class Api(models.TextChoices):
        CHAT = "chat", "Chat (messages, tools)"
        TRANSCRIPTIONS = "transcriptions", "Audio transcriptions (POST /audio/transcriptions)"

    provider = models.ForeignKey(Provider, on_delete=models.CASCADE, related_name="models")
    slug = models.SlugField(unique=True)
    display_name = models.CharField(max_length=100)
    model_id = models.CharField(max_length=200, help_text="Exact string sent to the API.")
    api = models.CharField(
        max_length=20,
        choices=Api.choices,
        default=Api.CHAT,
        help_text="chat = the normal chat API; transcriptions = Whisper-style upload endpoint.",
    )
    supports_vision = models.BooleanField(default=False)
    supports_tools = models.BooleanField(default=True)
    supports_json = models.BooleanField(default=True)
    context_window = models.PositiveIntegerField(null=True, blank=True)
    price_in_per_m = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    price_out_per_m = models.DecimalField(max_digits=10, decimal_places=4, null=True, blank=True)
    price_cached_per_m = models.DecimalField(
        max_digits=10,
        decimal_places=4,
        null=True,
        blank=True,
        help_text="Price of an input token served from the provider cache; empty = same as price_in_per_m.",
    )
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
