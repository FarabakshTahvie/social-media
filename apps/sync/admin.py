from django.contrib import admin

from .models import SyncRecord


@admin.register(SyncRecord)
class SyncRecordAdmin(admin.ModelAdmin):
    list_display = ("kind", "key", "status", "attempts", "fatal", "pushed_at", "updated_at")
    list_filter = ("kind", "status", "fatal")
    search_fields = ("key", "last_error", "remote_url")
