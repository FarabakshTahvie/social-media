from django.contrib import admin

from apps.workflows.models import (
    Asset,
    FileRevision,
    Run,
    RunEvent,
    RunMessage,
    Skill,
    SkillBinding,
    SkillVersion,
    Upload,
)

admin.site.register(
    [Run, RunEvent, FileRevision, Asset, RunMessage, Upload, Skill, SkillBinding, SkillVersion]
)
