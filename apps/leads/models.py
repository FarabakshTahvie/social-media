from django.db import models
from django.utils import timezone


class ProfileType(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    fields = models.JSONField(default=list)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class Campaign(models.Model):
    INTERVALS = [
        (12, "هر ۱۲ ساعت"),
        (24, "روزانه"),
        (48, "هر ۲ روز"),
        (72, "هر ۳ روز"),
        (168, "هفتگی"),
    ]

    name = models.CharField(max_length=120)
    brief = models.TextField()
    topics = models.JSONField(default=list, blank=True)
    seed_urls = models.JSONField(default=list, blank=True)
    profile_types = models.ManyToManyField(ProfileType, related_name="campaigns")
    dims = models.JSONField(default=dict, blank=True)
    interval_hours = models.PositiveSmallIntegerField(choices=INTERVALS, default=24)
    enabled = models.BooleanField(default=True)
    next_run_at = models.DateTimeField(default=timezone.now)
    last_run_at = models.DateTimeField(null=True, blank=True)
    max_queries = models.PositiveSmallIntegerField(default=8)
    cells_per_run = models.PositiveSmallIntegerField(default=4)
    max_pages = models.PositiveSmallIntegerField(default=30)
    max_depth = models.PositiveSmallIntegerField(default=1)
    enrich_min_score = models.PositiveSmallIntegerField(default=55)
    token_budget = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name


class Lead(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "تازه"
        REVIEWED = "reviewed", "بررسی‌شده"
        CONTACTED = "contacted", "تماس‌گرفته‌شده"
        IGNORED = "ignored", "نادیده"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="leads")
    type = models.ForeignKey(ProfileType, on_delete=models.PROTECT, related_name="leads")
    name = models.CharField(max_length=200)
    name_key = models.CharField(max_length=200, db_index=True)
    city = models.CharField(max_length=80, blank=True)
    summary = models.TextField(blank=True)
    attributes = models.JSONField(default=dict, blank=True)
    relevance = models.SmallIntegerField(default=0)
    score = models.SmallIntegerField(default=0, db_index=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.NEW)
    note = models.TextField(blank=True)
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    enriched_at = models.DateTimeField(null=True, blank=True)
    created_run = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-score", "-last_seen_at"]

    def __str__(self):
        return self.name


class LeadIdentifier(models.Model):
    class Kind(models.TextChoices):
        PHONE = "phone"
        EMAIL = "email"
        WEBSITE = "website"
        INSTAGRAM = "instagram"
        TELEGRAM = "telegram"
        LINKEDIN = "linkedin"

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="identifiers")
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="identifiers")
    kind = models.CharField(max_length=15, choices=Kind.choices)
    value = models.CharField(max_length=200)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "kind", "value"], name="uniq_lead_campaign_ident"
            )
        ]


class Evidence(models.Model):
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="evidence")
    field = models.CharField(max_length=60)
    value = models.CharField(max_length=500)
    source_url = models.URLField(max_length=1000)
    snippet = models.CharField(max_length=300, blank=True)
    seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-seen_at", "-id"]


class Project(models.Model):
    class Stage(models.TextChoices):
        PLANNING = "planning", "برنامه‌ریزی"
        DESIGN = "design", "طراحی"
        STRUCTURE = "structure", "سفت‌کاری"
        FINISHING = "finishing", "نازک‌کاری"
        DONE = "done", "تکمیل‌شده"
        UNKNOWN = "unknown", "نامشخص"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="projects")
    name = models.CharField(max_length=200)
    name_key = models.CharField(max_length=200)
    city = models.CharField(max_length=80, blank=True)
    kind = models.CharField(max_length=80, blank=True)
    stage = models.CharField(max_length=15, choices=Stage.choices, default=Stage.UNKNOWN)
    size = models.CharField(max_length=80, blank=True)
    summary = models.TextField(blank=True)
    announced_on = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=1000, blank=True)
    first_seen_at = models.DateTimeField(default=timezone.now)
    last_seen_at = models.DateTimeField(default=timezone.now)
    created_run = models.UUIDField(null=True, blank=True)

    class Meta:
        ordering = ["-last_seen_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "name_key", "city"], name="uniq_lead_project"
            )
        ]


class ProjectRole(models.Model):
    class Role(models.TextChoices):
        CLIENT = "client", "کارفرما"
        CONTRACTOR = "contractor", "پیمانکار"
        CONSULTANT = "consultant", "مشاور"
        DESIGNER = "designer", "طراح"
        OTHER = "other", "سایر"

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="roles")
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="project_roles")
    role = models.CharField(max_length=15, choices=Role.choices, default=Role.OTHER)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["project", "lead", "role"], name="uniq_project_lead_role"
            )
        ]


class CoverageCell(models.Model):
    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="cells")
    geo = models.CharField(max_length=100, blank=True)
    kind = models.CharField(max_length=100, blank=True)
    source = models.CharField(max_length=100, blank=True)
    last_searched_at = models.DateTimeField(null=True, blank=True)
    searches = models.PositiveIntegerField(default=0)
    new_leads = models.PositiveIntegerField(default=0)
    yield_ema = models.FloatField(default=0.0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "geo", "kind", "source"], name="uniq_coverage_cell"
            )
        ]


class QueryLog(models.Model):
    class Purpose(models.TextChoices):
        PLAN = "plan"
        ENRICH = "enrich"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="queries")
    run_id = models.UUIDField(db_index=True)
    query = models.CharField(max_length=250)
    query_key = models.CharField(max_length=250, db_index=True)
    cell = models.ForeignKey(CoverageCell, null=True, blank=True, on_delete=models.SET_NULL)
    purpose = models.CharField(max_length=10, choices=Purpose.choices, default=Purpose.PLAN)
    results = models.PositiveSmallIntegerField(default=0)
    new_pages = models.PositiveSmallIntegerField(default=0)
    new_leads = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class SourcePage(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        OK = "ok"
        UNCHANGED = "unchanged"
        DUPLICATE = "duplicate"
        BLOCKED = "blocked"
        LOGIN = "login"
        DEAD = "dead"
        ERROR = "error"
        SKIPPED = "skipped"

    campaign = models.ForeignKey(Campaign, on_delete=models.CASCADE, related_name="pages")
    url_key = models.CharField(max_length=500)
    url = models.URLField(max_length=1000)
    domain = models.CharField(max_length=253, db_index=True)
    title = models.CharField(max_length=300, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    http_status = models.SmallIntegerField(null=True, blank=True)
    fetched_by = models.CharField(max_length=15, blank=True)
    content_hash = models.CharField(max_length=64, blank=True)
    simhash = models.BigIntegerField(null=True, blank=True)
    depth = models.PositiveSmallIntegerField(default=0)
    is_seed = models.BooleanField(default=False)
    fail_count = models.PositiveSmallIntegerField(default=0)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    last_fetched_at = models.DateTimeField(null=True, blank=True)
    last_extracted_at = models.DateTimeField(null=True, blank=True)
    leads_found = models.PositiveSmallIntegerField(default=0)
    note = models.CharField(max_length=200, blank=True)
    queued_run = models.UUIDField(null=True, blank=True, db_index=True)
    query_log = models.ForeignKey(QueryLog, null=True, blank=True, on_delete=models.SET_NULL)
    focus_lead = models.ForeignKey(
        Lead, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["campaign", "url_key"], name="uniq_campaign_url_key")
        ]


class DomainState(models.Model):
    domain = models.CharField(max_length=253, unique=True)
    fail_streak = models.PositiveSmallIntegerField(default=0)
    blocked_until = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=200, blank=True)
    robots_text = models.TextField(blank=True)
    robots_at = models.DateTimeField(null=True, blank=True)
