from django.contrib import admin

from apps.social.models import SocialAccount, SocialPost


@admin.register(SocialAccount)
class SocialAccountAdmin(admin.ModelAdmin):
    list_display = ("platform", "channel_id", "base_url", "masked")
    exclude = ("token",)  # the token is set from the panel only; the admin never shows it


@admin.register(SocialPost)
class SocialPostAdmin(admin.ModelAdmin):
    list_display = ("id", "run", "platform", "status", "created_at", "sent_at")
    list_filter = ("platform", "status")
