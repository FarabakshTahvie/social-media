from django.db import models

from apps.core.crypto import EncryptedTextField, mask


class SocialAccount(models.Model):
    """The account of one social network that slides can be published to (one row per platform)."""

    class Platform(models.TextChoices):
        TELEGRAM = "telegram", "تلگرام"
        BALE = "bale", "بله"
        RUBIKA = "rubika", "روبیکا"
        EITAA = "eitaa", "ایتا"
        INSTAGRAM = "instagram", "اینستاگرام"

    platform = models.CharField(max_length=20, choices=Platform.choices, unique=True)
    token = EncryptedTextField(blank=True)
    channel_id = models.CharField(max_length=120, blank=True, help_text="@username or -100...")
    base_url = models.URLField(
        blank=True, help_text="Root of a Bot API proxy; empty = https://api.telegram.org"
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.get_platform_display()

    @property
    def masked(self) -> str:
        return mask(self.token)


class SocialPost(models.Model):
    """One post prepared by the Orchestrator. It is sent only after the user approves it."""

    class Status(models.TextChoices):
        PENDING = "pending"
        SENDING = "sending"
        SENT = "sent"
        REJECTED = "rejected"
        SUPERSEDED = "superseded"

    run = models.ForeignKey("workflows.Run", on_delete=models.CASCADE, related_name="social_posts")
    platform = models.CharField(max_length=20, choices=SocialAccount.Platform.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    caption = models.TextField()
    slides = models.JSONField(
        default=list
    )  # [{"scene": "s1", "sha256": "..."}] in publishing order
    feedback = models.TextField(blank=True)
    error = models.TextField(blank=True)
    remote_id = models.CharField(max_length=64, blank=True)
    remote_url = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    reported_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.platform}#{self.pk} {self.status}"
