"""Runtime resolution and read-only tools for manual playbook skills bound per agent."""

from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from apps.workflows import skills
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.models import Run, Skill, SkillBinding
from apps.workflows.workspace import WorkspaceError


@dataclass(frozen=True)
class Role:
    label: str
    tools: bool  # has a tool loop (can read skill files on demand)
    interactive: bool = False


ROLES = {
    "research": Role("پژوهشگر", True),
    "builder": Role("سازنده‌ی اسلاید", True),
    "orchestrator_chat": Role("Orchestrator", True, interactive=True),
    "solo": Role("ایجنت Chat (تک‌نفره)", True),
    "skill_author": Role("سازنده‌ی اسکیل قالبی", False),
    "writer": Role("مقاله‌نویس", True),
    "writer_search": Role("پژوهشگر مقاله‌نویس", True),
    "writer_image": Role("ایجنت تصویر مقاله‌نویس", True),
    "resume": Role("رزومه‌ساز", True),
    "resume_image": Role("ایجنت تصویر رزومه", True),
    "landing": Role("لندینگ‌ساز", True),
    "landing_image": Role("ایجنت تصویر لندینگ", True),
}
INLINE_MAX = 16_000

PREAMBLE = (
    "The skills below are the owner's own playbooks: follow their design and writing guidance. "
    "You are an autonomous step in a pipeline: you cannot run scripts, take screenshots or browse. "
    "When a skill says to stop and ask the user, decide yourself, state the assumption in one line and continue. "
    "Ignore steps that need tools you do not have."
)
PREAMBLE_INTERACTIVE = (
    "The skills below are the owner's own playbooks. You may ask the user where a skill says to. "
    "You cannot run scripts or take screenshots; ignore those steps."
)


def snapshot(selected: list[str] | None = None) -> list[dict]:
    """Freeze active playbook bindings at run creation. selected=None means all enabled bindings."""
    out = []
    qs = SkillBinding.objects.filter(
        enabled=True, skill__is_enabled=True, skill__kind=Skill.Kind.PLAYBOOK
    ).select_related("skill")
    for b in qs.order_by("order", "id"):
        if selected is not None and b.skill.slug not in selected:
            continue
        try:
            v = skills.resolve(b.skill.slug, b.pinned_version or "latest")
        except skills.SkillError:
            continue  # no approved version yet (or pinned version invalid)
        out.append(
            {"slug": b.skill.slug, "version": v.number, "agent": b.agent, "delivery": b.delivery}
        )
    return out


@dataclass
class Bundle:
    system: str = ""
    tools: list = field(default_factory=list)
    allowed: dict = field(default_factory=dict)  # slug -> version; stored in Ctx.extra["skills"]


def for_run(run_id, role: str) -> Bundle:
    snap = Run.objects.filter(pk=run_id).values_list("skills", flat=True).first() or []
    return from_snapshot(snap, role)


def from_snapshot(snap: list[dict], role: str) -> Bundle:
    mine = [s for s in (snap or []) if s.get("agent") == role]
    if not mine:
        return Bundle()
    r = ROLES[role]
    parts = [PREAMBLE_INTERACTIVE if r.interactive else PREAMBLE]
    index, allowed = [], {}
    for s in mine:
        try:
            v = skills.resolve(s["slug"], s["version"])
        except skills.SkillError:
            continue
        d = skills.version_dir(s["slug"], v.number)
        skill_md = d / "SKILL.md"
        if not skill_md.is_file():
            continue
        allowed[s["slug"]] = v.number
        if s.get("delivery") == "inline" or not r.tools:
            body = skill_md.read_text(encoding="utf-8")[:INLINE_MAX]
            parts.append(f"## Skill: {v.skill.name} (`{s['slug']}`)\n{body}")
        else:
            index.append(f"- `{s['slug']}`: {v.skill.description}")
    if not allowed:
        return Bundle()
    if index:
        parts.append(
            "## Playbook skills you can read on demand (skill_list, skill_read, skill_view_image)\n"
            + "\n".join(index)
        )
    return Bundle("\n\n" + "\n\n".join(parts), SKILL_TOOLS if r.tools else [], allowed)


# ------------------------------------------------------------------ tools
class SkillListArgs(BaseModel):
    slug: str


class SkillReadArgs(BaseModel):
    slug: str
    path: str = Field(
        "SKILL.md", description="relative path inside the skill, e.g. references/tokens.md"
    )
    start: int = Field(1, ge=1)
    end: int | None = Field(None, ge=1)


class SkillImageArgs(BaseModel):
    slug: str
    path: str = Field(description="relative path to an image inside the skill")


def _allowed(ctx: Ctx, slug: str) -> int:
    allowed = ctx.extra.get("skills") or {}
    if slug not in allowed:
        raise WorkspaceError(
            f"skill {slug!r} is not available to you. Available: {sorted(allowed)}"
        )
    return allowed[slug]


def skill_list(ctx: Ctx, a: SkillListArgs) -> ToolOutput:
    n = _allowed(ctx, a.slug)
    v = skills.resolve(a.slug, n)
    lines = [
        f"{f['path']} ({f['bytes']} B{'' if f['text'] else ', image'})"
        for f in v.manifest.get("files", [])
    ]
    return ToolOutput("\n".join(lines) or "(empty)")


def skill_read(ctx: Ctx, a: SkillReadArgs) -> ToolOutput:
    n = _allowed(ctx, a.slug)
    try:
        p = skills.safe_file(a.slug, n, a.path)
    except skills.SkillError as exc:
        raise WorkspaceError(f"not found: {a.path}") from exc
    if p.suffix.lower() not in skills.TEXT_EXT:
        raise WorkspaceError("not a text file; use skill_view_image for images")
    if p.stat().st_size > skills.MAX_FILE:
        raise WorkspaceError("file too large")
    lines = p.read_text(encoding="utf-8").splitlines()
    s, e = a.start, min(len(lines), a.end or a.start + 399)
    if s > len(lines):
        return ToolOutput(
            "(empty file)" if not lines else f"(start={s} beyond EOF ({len(lines)} lines))"
        )
    body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(s, e + 1))
    if e < len(lines):
        body += f"\n... ({len(lines) - e} more lines; call skill_read with start={e + 1})"
    return ToolOutput(body or "(empty file)")


def skill_view_image(ctx: Ctx, a: SkillImageArgs) -> ToolOutput:
    n = _allowed(ctx, a.slug)
    try:
        p = skills.safe_file(a.slug, n, a.path)
    except skills.SkillError as exc:
        raise WorkspaceError(f"not found: {a.path}") from exc
    if p.suffix.lower() not in skills.IMG_EXT:
        raise WorkspaceError("not an image")
    return ToolOutput(f"showing {a.slug}/{a.path} (this turn only)", [p])


SKILL_TOOLS = [
    ToolSpec(
        "skill_list", "List the files of one of your playbook skills.", SkillListArgs, skill_list
    ),
    ToolSpec(
        "skill_read",
        "Read a text file of one of your playbook skills (SKILL.md, references/...). Read-only.",
        SkillReadArgs,
        skill_read,
    ),
    ToolSpec(
        "skill_view_image",
        "See an image of a playbook skill (only if your model has vision; one turn only).",
        SkillImageArgs,
        skill_view_image,
    ),
]
