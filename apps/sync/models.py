from django.db import models


class SyncRecord(models.Model):
    class Kind(models.TextChoices):
        RESUME = "resume", "رزومه"
        LANDING = "landing", "لندینگ"
        ARTICLE = "article", "مقاله"

    class Status(models.TextChoices):
        IDLE = "idle", "بیکار"
        PENDING = "pending", "در صف"
        RUNNING = "running", "در حال ارسال"
        DONE = "done", "ارسال‌شده"
        FAILED = "failed", "ناموفق"
        DISABLED = "disabled", "غیرفعال"

    kind = models.CharField(max_length=16, choices=Kind.choices)
    key = models.CharField(max_length=120)
    wanted_sha = models.CharField(max_length=64, blank=True, default="")
    content_sha = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.IDLE)
    attempts = models.PositiveIntegerField(default=0)
    fatal = models.BooleanField(default=False)
    next_attempt_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    pushed_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    remote_url = models.URLField(max_length=500, blank=True, default="")
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kind", "key"], name="unique_sync_record_kind_key")
        ]
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return f"{self.kind}:{self.key} [{self.status}]"
