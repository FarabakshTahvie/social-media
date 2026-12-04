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
