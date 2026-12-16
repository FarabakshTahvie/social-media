import uuid

from django.db import models


class Run(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued"
        RUNNING = "running"
        WAITING = "waiting_input"  # paused on interrupt()
        DONE = "done"
        FAILED = "failed"
        CANCELLED = "cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workflow = models.CharField(max_length=60)
    title = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.QUEUED)
    input = models.JSONField(default=dict)
    output = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    token_budget = models.PositiveIntegerField(null=True, blank=True)
    busy = models.BooleanField(default=False)  # an orchestrator chat turn is running
    skills = models.JSONField(default=list, blank=True)  # snapshot of SkillBindings at run creation
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def thread_id(self) -> str:  # LangGraph checkpointer thread
        return str(self.id)

    @property
    def is_solo(self) -> bool:  # one "Chat" agent does everything; missing key = team
        return (self.input or {}).get("agent_mode") == "solo"

    @property
    def agent_mode(
        self,
    ) -> str:  # solo | one_builder | team (a missing or unknown key is the old team mode)
        mode = (self.input or {}).get("agent_mode")
        return mode if mode in ("solo", "one_builder") else "team"

    @property
    def one_builder(self) -> bool:  # the whole deck is built by ONE builder with ONE conversation
        return self.agent_mode == "one_builder"


class RunEvent(models.Model):
    """Append-only timeline. Order by id; the panel polls/streams `id > last_id`."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="events")
    type = models.CharField(
        max_length=30
    )  # node_start node_end llm tool_call tool_result file render asset interrupt error
    agent = models.CharField(max_length=60, blank=True)
    node = models.CharField(max_length=60, blank=True)
    payload = models.JSONField(default=dict)
    llm_call_id = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        indexes = [models.Index(fields=["run", "id"])]


class FileRevision(models.Model):
    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="revisions")
    path = models.CharField(max_length=300)
    agent = models.CharField(max_length=60, blank=True)
    before_sha = models.CharField(max_length=64, blank=True)
    after_sha = models.CharField(max_length=64)
    content = models.TextField()  # full text after the change (rollback + diff view)
    diff = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Asset(models.Model):
    """An image inside a run's workspace. Agents exchange `asset_id`, never bytes."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="assets")
    asset_id = models.CharField(max_length=20)  # img_ab12cd34
    path = models.CharField(max_length=300)  # relative to the workspace root
    sha256 = models.CharField(max_length=64)
    mime = models.CharField(max_length=40)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    source_url = models.URLField(max_length=1000)
    page_url = models.URLField(max_length=1000, blank=True)
    query = models.CharField(max_length=300, blank=True)
    caption = models.TextField(blank=True)
    alt = models.CharField(max_length=300, blank=True)
    meta = models.JSONField(default=dict, blank=True)  # dominant color, luminance, ...
    found_by = models.CharField(max_length=60, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "asset_id"], name="uniq_run_asset")]

    def brief(self) -> dict:
        """What agents get to see about an image (text only)."""
        return {
            "asset_id": self.asset_id,
            "path": self.path,
            "width": self.width,
            "height": self.height,
            "aspect": round(self.width / self.height, 3) if self.height else 0,
            "caption": self.caption,
            "alt": self.alt,
            "page_url": self.page_url,
            **self.meta,
        }


class RunMessage(models.Model):
    """The user <-> Orchestrator conversation about a finished run. Text only: images never live here."""

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10)  # user | assistant
    content = models.TextField()
    attachments = models.JSONField(default=list, blank=True)  # list of Asset ids (img_...)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]


class Upload(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image"
        LOGO = "logo"  # sanitized SVG
        AUDIO = "audio"
        DOCUMENT = "document"
        VIDEO = "video"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    original_name = models.CharField(max_length=200)
    path = models.CharField(max_length=300)  # relative to MEDIA_ROOT
    mime = models.CharField(max_length=100)
    size_bytes = models.PositiveIntegerField()
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    def abspath(self):
        from pathlib import Path

        from django.conf import settings

        return Path(settings.MEDIA_ROOT) / self.path


class Skill(models.Model):
    """A reusable, versioned style/template or manual playbook package (MEDIA_ROOT/skills/<slug>/vN/)."""

    class Kind(models.TextChoices):
        TEMPLATE = "template"
        PLAYBOOK = "playbook"

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(
        blank=True
    )  # WHEN to use it: this is what the Orchestrator reads
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.TEMPLATE)
    source = models.CharField(max_length=10, default="generated")  # generated | uploaded
    is_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def current(self):
        return self.versions.filter(status="approved").order_by("-number").first()


class SkillBinding(models.Model):
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="bindings")
    agent = models.CharField(max_length=30)  # keys of skill_runtime.ROLES
    delivery = models.CharField(max_length=10, default="index")  # index | inline
    enabled = models.BooleanField(default=True)
    pinned_version = models.PositiveIntegerField(null=True, blank=True)  # empty = latest approved
    order = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["skill", "agent"], name="uniq_skill_agent")]


class SkillVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        APPROVED = "approved"
        REJECTED = "rejected"

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    changelog = models.TextField(blank=True)
    manifest = models.JSONField(default=dict)
    source_run = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(fields=["skill", "number"], name="uniq_skill_version")
        ]


class RenderCDN(models.Model):
    host = models.CharField(max_length=253, unique=True)
    is_active = models.BooleanField(default=True)
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["host"]


class RenderSettings(models.Model):  # singleton: pk=1
    MODES = [("offline", "آفلاین"), ("allowlist", "فقط CDNهای مجاز"), ("open", "هر میزبان عمومی")]
    mode = models.CharField(max_length=10, choices=MODES, default="allowlist")


class AgentThread(models.Model):
    """The conversation of one persistent agent of a run: key = orchestrator | builder:<scene> | image | chat.

    Text only (OpenAI-style messages, provider_data included). Pictures are never stored.
    """

    run = models.ForeignKey(Run, on_delete=models.CASCADE, related_name="threads")
    key = models.CharField(max_length=60)
    messages = models.JSONField(default=list)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["run", "key"], name="uniq_run_thread")]
