from django.contrib import admin

from apps.leads.models import (
    Campaign,
    CoverageCell,
    DomainState,
    Evidence,
    Lead,
    LeadIdentifier,
    ProfileType,
    Project,
    ProjectRole,
    QueryLog,
    SourcePage,
)


@admin.register(ProfileType)
class ProfileTypeAdmin(admin.ModelAdmin):
    list_display = ("slug", "name", "is_active")


@admin.register(Campaign)
class CampaignAdmin(admin.ModelAdmin):
    list_display = ("name", "interval_hours", "enabled", "next_run_at", "last_run_at")


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("name", "type", "city", "score", "status", "campaign")
    list_filter = ("status", "type", "campaign")
    search_fields = ("name", "name_key", "city")


@admin.register(LeadIdentifier)
class LeadIdentifierAdmin(admin.ModelAdmin):
    list_display = ("kind", "value", "lead", "campaign")


@admin.register(Evidence)
class EvidenceAdmin(admin.ModelAdmin):
    list_display = ("lead", "field", "value", "seen_at")


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "stage", "campaign", "last_seen_at")


@admin.register(ProjectRole)
class ProjectRoleAdmin(admin.ModelAdmin):
    list_display = ("project", "lead", "role")


@admin.register(CoverageCell)
class CoverageCellAdmin(admin.ModelAdmin):
    list_display = ("campaign", "geo", "kind", "source", "searches", "new_leads", "yield_ema")


@admin.register(QueryLog)
class QueryLogAdmin(admin.ModelAdmin):
    list_display = ("campaign", "purpose", "query", "results", "new_pages", "new_leads")


@admin.register(SourcePage)
class SourcePageAdmin(admin.ModelAdmin):
    list_display = ("url", "domain", "status", "fetched_by", "depth", "leads_found")
    exclude = ("content_hash",)


@admin.register(DomainState)
class DomainStateAdmin(admin.ModelAdmin):
    list_display = ("domain", "fail_streak", "blocked_until", "robots_at")
    exclude = ("robots_text",)
