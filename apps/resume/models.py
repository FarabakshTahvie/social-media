from django.db import models
from django.db.models import Q


class ResumeVersion(models.Model):
    """One immutable text of the resume. A change is always a NEW version; the body never changes."""

    class Status(models.TextChoices):
        DRAFT = "draft", "پیش‌نویس"
        PUBLISHED = "published", "منتشرشده"
        SUPERSEDED = "superseded", "جایگزین‌شده"
        REJECTED = "rejected", "ردشده"

    class Source(models.TextChoices):
        AGENT = "agent", "رزومه‌ساز"
        USER = "user", "ویرایش دستی"
        IMPORT = "import", "ورودی اولیه"
        RESTORE = "restore", "بازگردانی"

    number = models.PositiveIntegerField(unique=True)
    body = models.TextField()
    sha256 = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    source = models.CharField(max_length=10, choices=Source.choices)
    note = models.CharField(max_length=300, blank=True)
    feedback = models.CharField(max_length=500, blank=True)
    base = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    run_id = models.UUIDField(
        null=True, blank=True
    )  # the resume chat that made it (not a FK: chats may go)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["status"], condition=Q(status="draft"), name="uniq_resume_one_draft"
            ),
            models.UniqueConstraint(
                fields=["status"], condition=Q(status="published"), name="uniq_resume_one_published"
            ),
        ]

    @property
    def chip(self) -> str:
        return {
            "published": "done",
            "draft": "waiting_input",
            "rejected": "rejected",
            "superseded": "disabled",
        }[self.status]


class ResumeImage(models.Model):
    """The picture library of the resume. The id is img_<sha8> of the stored bytes, like every Asset."""

    asset_id = models.CharField(max_length=20, unique=True)
    file = models.CharField(
        max_length=300
    )  # relative to MEDIA_ROOT: resume/images/<asset_id>.<ext>
    sha256 = models.CharField(max_length=64)
    mime = models.CharField(max_length=40)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    caption = models.CharField(max_length=300, blank=True)
    meta = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


class ResumeSettings(models.Model):  # singleton: pk=1
    default_theme = models.CharField(max_length=30, default="architectural-navy")
    seeded = models.BooleanField(
        default=False
    )  # the sample was offered once; deleting everything never brings it back
    last_number = models.PositiveIntegerField(
        default=0
    )  # highest version number ever used: numbers are never reused
