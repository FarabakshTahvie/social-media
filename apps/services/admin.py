from django.contrib import admin

from apps.services.models import ServiceKey


@admin.register(ServiceKey)
class ServiceKeyAdmin(admin.ModelAdmin):
    list_display = ("service", "label", "masked", "status", "cooldown_until", "calls_total")
    list_filter = ("service", "status")
