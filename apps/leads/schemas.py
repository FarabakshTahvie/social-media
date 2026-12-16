from typing import Literal

from pydantic import BaseModel, Field


class PlannedQuery(BaseModel):
    query: str
    cell: int | None = None
    kind: Literal["web", "news"] = "web"


class QueryPlan(BaseModel):
    queries: list[PlannedQuery] = Field(min_length=1, max_length=20)


class ExtractedAttribute(BaseModel):
    key: str
    values: list[str] = Field(default_factory=list)


class ExtractedContact(BaseModel):
    kind: Literal["phone", "email", "website", "instagram", "telegram", "linkedin"]
    value: str


class ExtractedLead(BaseModel):
    type: str
    name: str
    city: str = ""
    summary: str = ""
    relevance: int = Field(default=0, ge=0, le=100)
    contacts: list[ExtractedContact] = Field(default_factory=list)
    attributes: list[ExtractedAttribute] = Field(default_factory=list)
    evidence: str = Field(default="", max_length=300)


class RoleLink(BaseModel):
    lead_name: str
    role: Literal["client", "contractor", "consultant", "designer", "other"] = "other"


class ExtractedProject(BaseModel):
    name: str
    city: str = ""
    kind: str = ""
    stage: Literal["planning", "design", "structure", "finishing", "done", "unknown"] = "unknown"
    size: str = ""
    summary: str = ""
    announced: str = ""
    roles: list[RoleLink] = Field(default_factory=list)


class PageExtraction(BaseModel):
    page_status: Literal["ok", "blocked", "login_wall", "not_found", "irrelevant"]
    leads: list[ExtractedLead] = Field(default_factory=list, max_length=25)
    projects: list[ExtractedProject] = Field(default_factory=list, max_length=15)
    follow: list[int] = Field(default_factory=list, max_length=6)


class SameVerdict(BaseModel):
    same: bool
    reason: str = ""
