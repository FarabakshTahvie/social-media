from django.contrib import admin

from apps.llm.models import ApiKey, LLMCall, LLMModel, Profile, ProfileStep, Provider, StepKey


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "kind", "base_url", "cache_ttl_seconds", "is_active")


@admin.register(ApiKey)
class ApiKeyAdmin(admin.ModelAdmin):
    list_display = ("provider", "label", "masked", "status", "cooldown_until", "fail_count")
    list_filter = ("provider", "status")
    readonly_fields = ("last_error", "last_used_at", "fail_count")


@admin.register(LLMModel)
class LLMModelAdmin(admin.ModelAdmin):
    list_display = ("slug", "provider", "model_id", "api", "supports_vision", "is_active")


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
