# فاز ۱۶ — اسکیل‌های دستی و اتصال جداگانه به هر ایجنت

**هدف:** کاربر بتواند اسکیل‌های خودش (مثل پوشه‌ی `unslop` با `SKILL.md`، `references/` و ...) را آپلود کند و برای **هر ایجنت جداگانه** تعیین کند چه اسکیلی ببیند، جدا از اسکیل‌های قالبی که `skill_author` می‌سازد.
**پیش‌نیاز:** فازهای ۱۲ تا ۱۵.
**وضعیت کد این سند:** پیش‌نویس مرجع، اجرا نشده.

## مشکل

- مدل `Skill` فقط «قالب اسلاید بازتولیدشده» است (`manifest` با کلیدهای `templates` و `assets`)؛ نوع و اتصال به ایجنت ندارد.
- صفحه‌ی `/panel/skills/` فقط آپلود لوگو برای اسکیل‌های از قبل ساخته‌شده دارد؛ آپلود اسکیل از بیرون ندارد.
- هیچ‌کدام از `research`، `scenario`، `build_slide`، `delegate_edit` و چت Orchestrator اسکیل متنی را نمی‌بینند و ابزاری برای خواندنش ندارند.
- کد فعلی با اسکیل غیرقالبی می‌شکند: `list_skills`، `read_skill` و `_skill_ctx` مستقیم `manifest["templates"]` را می‌خوانند، و `_persist_manifest` فایل `SKILL.md` را از روی manifest قالبی بازنویسی می‌کند.

## تصمیم‌ها

1. **دو نوع اسکیل:** `template` (فعلی؛ ساخته‌شده با `skill_author` و فقط برای `use_template` در چت Orchestrator) و `playbook` (راهنمای متنی دستی: `SKILL.md` + فایل‌های مرجع). بقیه‌ی این سند درباره‌ی `playbook` است.
2. **اتصال با `SkillBinding(skill, agent)`**، نه فیلد روی `Skill`؛ ماتریس «اسکیل × ایجنت» در UI.
3. **پیش‌فرض: هیچ اتصالی نیست.** اسکیل تازه به هیچ ایجنتی وصل نمی‌شود تا هزینه‌ی توکن غافلگیر نکند.
4. **دو حالت تحویل** (`delivery`): `index` (فقط نام و توضیح در سیستم‌پرامپت + ابزارهای خواندن) و `inline` (متن `SKILL.md` داخل پرامپت). ایجنت‌های بدون حلقه‌ی ابزار (`scenario`، `skill_author`) فقط `inline` می‌توانند.
5. **عکس لحظه‌ای (snapshot) در `Run.skills`:** در لحظه‌ی ساخت اجرا ثبت می‌شود کدام اسکیل و **کدام نسخه** به کدام ایجنت می‌رسد؛ تغییر بعدی اتصال، اجرای در حال انجام را عوض نمی‌کند و پیشوند پرامپت (کش) ثابت می‌ماند.
6. **فقط‌خواندنی و بی‌اجرا:** `scripts/` ذخیره و اجرا نمی‌شود (ایجنت‌ها shell ندارند)؛ ابزارها فقط متن می‌خوانند و فقط از اسکیل‌های snapshot همان ایجنت.
7. **نسخه‌دار و تغییرناپذیر** مثل قبل (قاعده‌ی ۱۳): آپلود هر بار نسخه‌ی draft جدید می‌سازد و با تایید کاربر فعال می‌شود.

## ایجنت‌ها

**`apps/workflows/skill_runtime.py`**

```python
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from apps.workflows import skills
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.models import Run, SkillBinding
from apps.workflows.workspace import WorkspaceError


@dataclass(frozen=True)
class Role:
    label: str
    tools: bool  # حلقه‌ی ابزار دارد؟ (می‌تواند فایل بخواند)
    interactive: bool = False


ROLES = {
    "research": Role("پژوهشگر", True),
    "scenario": Role("نویسنده‌ی سناریو و DesignSpec", False),
    "builder": Role("سازنده‌ی اسلاید", True),
    "editor": Role("ویرایشگر اسلاید", True),
    "orchestrator_chat": Role("Orchestrator (گفتگو)", True, interactive=True),
    "skill_author": Role("سازنده‌ی اسکیل قالبی", False),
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
    """عکس لحظه‌ای اتصال‌ها برای یک اجرا. selected=None یعنی همه‌ی اتصال‌های فعال."""
    out = []
    qs = SkillBinding.objects.filter(
        enabled=True, skill__is_enabled=True, skill__kind="playbook"
    ).select_related("skill")
    for b in qs.order_by("order", "id"):
        if selected is not None and b.skill.slug not in selected:
            continue
        try:
            v = skills.resolve(b.skill.slug, b.pinned_version or "latest")
        except skills.SkillError:
            continue  # هنوز نسخه‌ی تاییدشده ندارد
        out.append(
            {"slug": b.skill.slug, "version": v.number, "agent": b.agent, "delivery": b.delivery}
        )
    return out


@dataclass
class Bundle:
    system: str = ""
    tools: list = field(default_factory=list)
    allowed: dict = field(default_factory=dict)  # slug -> version؛ به Ctx.extra["skills"] می‌رود


def for_run(run_id, role: str) -> Bundle:
    snap = Run.objects.filter(pk=run_id).values_list("skills", flat=True).first() or []
    mine = [s for s in snap if s["agent"] == role]
    if not mine:
        return Bundle()
    r = ROLES[role]
    parts = [PREAMBLE_INTERACTIVE if r.interactive else PREAMBLE]
    index, allowed = [], {}
    for s in mine:
        v = skills.resolve(s["slug"], s["version"])
        d = skills.version_dir(s["slug"], v.number)
        allowed[s["slug"]] = v.number
        if s["delivery"] == "inline" or not r.tools:
            body = (d / "SKILL.md").read_text(encoding="utf-8")[:INLINE_MAX]
            parts.append(f"## Skill: {v.skill.name} (`{s['slug']}`)\n{body}")
        else:
            index.append(f"- `{s['slug']}`: {v.skill.description}")
    if index:
        parts.append(
            "## Skills you can read on demand (skill_list, skill_read)\n" + "\n".join(index)
        )
    return Bundle("\n\n" + "\n\n".join(parts), SKILL_TOOLS if r.tools else [], allowed)


# ------------------------------------------------------------------ ابزارها
class SkillListArgs(BaseModel):
    slug: str


class SkillReadArgs(BaseModel):
    slug: str
    path: str = Field(
        "SKILL.md", description="relative path inside the skill, e.g. references/tokens.md"
    )
    start: int = Field(1, ge=1)
    end: int | None = Field(None, ge=1)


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
    body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(s, e + 1))
    if e < len(lines):
        body += f"\n... ({len(lines) - e} more lines; call skill_read with start={e + 1})"
    return ToolOutput(body or "(empty file)")


def skill_view_image(ctx: Ctx, a: SkillReadArgs) -> ToolOutput:
    n = _allowed(ctx, a.slug)
    p = skills.safe_file(a.slug, n, a.path)
    if p.suffix.lower() not in skills.IMG_EXT:
        raise WorkspaceError("not an image")
    return ToolOutput(f"showing {a.slug}/{a.path} (this turn only)", [p])


SKILL_TOOLS = [
    ToolSpec("skill_list", "List the files of one of your skills.", SkillListArgs, skill_list),
    ToolSpec(
        "skill_read",
        "Read a text file of one of your skills (SKILL.md, references/...). Read-only.",
        SkillReadArgs,
        skill_read,
    ),
    ToolSpec(
        "skill_view_image",
        "See an image of a skill (only if your model has vision; one turn only).",
        SkillReadArgs,
        skill_view_image,
    ),
]
```

## مدل‌ها

**`apps/workflows/models.py`** (`makemigrations workflows`؛ اسکیل‌های موجود `kind="template"` می‌مانند)

```python
class Skill(models.Model):
    ...

    class Kind(models.TextChoices):
        TEMPLATE = "template"
        PLAYBOOK = "playbook"

    kind = models.CharField(max_length=10, choices=Kind.choices, default="template")
    source = models.CharField(max_length=10, default="generated")  # generated | uploaded
    is_enabled = models.BooleanField(default=True)


class SkillBinding(models.Model):
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="bindings")
    agent = models.CharField(max_length=30)  # کلیدهای ROLES
    delivery = models.CharField(max_length=10, default="index")  # index | inline
    enabled = models.BooleanField(default=True)
    pinned_version = models.PositiveIntegerField(null=True, blank=True)  # خالی = آخرین تاییدشده
    order = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["skill", "agent"], name="uniq_skill_agent")]


class Run(models.Model):
    ...
    skills = models.JSONField(default=list, blank=True)  # snapshot اتصال‌ها در لحظه‌ی ساخت اجرا
```

## ورود اسکیل (آپلود)

`pyyaml` را مستقیم اضافه کن (`uv add pyyaml`؛ الان فقط وابستگی غیرمستقیم است).

**`apps/workflows/skills.py`** (اضافه)

```python
import io
import zipfile
from pathlib import PurePosixPath

import yaml

MAX_FILES, MAX_TOTAL, MAX_FILE = 200, 10 * 1024 * 1024, 1_000_000
TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".css", ".html", ".csv", ".svg"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
SKIP_DIRS = {"scripts", "node_modules", ".git", "__pycache__"}
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
FRONT = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.S)


def read_package(filename: str, data: bytes) -> dict[str, bytes]:
    """zip یا یک SKILL.md ← {مسیر نسبی: بایت}. zip-slip، بمب و حجم کنترل می‌شود."""
    if not filename.lower().endswith(".zip"):
        if not filename.lower().endswith(".md") or len(data) > MAX_FILE:
            raise SkillError("یک فایل zip یا SKILL.md بده (حداکثر ۱ مگابایت برای فایل تکی)")
        return {"SKILL.md": data}
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise SkillError("فایل zip خراب است") from exc
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise SkillError(f"بیش از {MAX_FILES} فایل")
    files, total = {}, 0
    for i in infos:
        p = PurePosixPath(i.filename)
        if p.is_absolute() or ".." in p.parts or i.filename.startswith("__MACOSX"):
            if ".." in p.parts or p.is_absolute():
                raise SkillError(f"مسیر نامعتبر در zip: {i.filename}")
            continue
        with zf.open(i) as fh:
            raw = fh.read(MAX_FILE + 1)  # حجم واقعی، نه اعلام‌شده در هدر
        if len(raw) > MAX_FILE:
            continue  # فایل بزرگ‌تر از سقف؛ در گزارش «رد شد»
        total += len(raw)
        if total > MAX_TOTAL:
            raise SkillError("حجم کل بیش از ۱۰ مگابایت است")
        files[str(p)] = raw
    tops = {PurePosixPath(k).parts[0] for k in files}
    if len(tops) == 1 and f"{next(iter(tops))}/SKILL.md" in files:  # پوشه‌ی بالایی را بردار
        top = next(iter(tops))
        files = {k[len(top) + 1 :]: v for k, v in files.items()}
    return files


def parse_skill_md(raw: bytes) -> tuple[dict, str]:
    text = raw.decode("utf-8")
    m = FRONT.match(text)
    if not m:
        raise SkillError("SKILL.md باید با front-matter (--- name و description ---) شروع شود")
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict) or not meta.get("name") or not meta.get("description"):
        raise SkillError("front-matter باید name و description داشته باشد")
    if not SLUG.fullmatch(str(meta["name"])):
        raise SkillError("name فقط حروف کوچک انگلیسی، عدد، - و _ (حداکثر ۴۱ نویسه)")
    if len(str(meta["description"])) > 1024:
        raise SkillError("description بیش از ۱۰۲۴ نویسه است")
    return meta, text[m.end() :]


@transaction.atomic
def ingest_playbook(filename: str, data: bytes) -> tuple[SkillVersion, dict]:
    files = read_package(filename, data)
    if "SKILL.md" not in files:
        raise SkillError("SKILL.md در ریشه‌ی بسته نیست")
    meta, body = parse_skill_md(files["SKILL.md"])
    slug = str(meta["name"])
    skill = Skill.objects.filter(slug=slug).first()
    if skill and skill.kind != "playbook":
        raise SkillError(f"اسکیل قالبی با نام {slug} وجود دارد؛ نام دیگری بگذار")
    if not skill:
        skill = Skill.objects.create(
            slug=slug,
            name=str(meta.get("name")),
            description=str(meta["description"]),
            kind="playbook",
            source="uploaded",
        )
    else:
        Skill.objects.filter(pk=skill.pk).update(description=str(meta["description"]))
    n = (skill.versions.order_by("-number").values_list("number", flat=True).first() or 0) + 1
    d = version_dir(slug, n)
    kept, skipped = [], []
    for path, raw in sorted(files.items()):
        p = PurePosixPath(path)
        ext = p.suffix.lower()
        if p.parts[0] in SKIP_DIRS:
            skipped.append(f"{path} (اجرا نمی‌شود)")
            continue
        if ext in TEXT_EXT:
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                skipped.append(f"{path} (utf-8 نیست)")
                continue
            if ext == ".svg":
                raw = sanitize_svg(raw)
            is_text = True
        elif ext in IMG_EXT:
            is_text = False
        else:
            skipped.append(f"{path} (نوع پشتیبانی‌نشده)")
            continue
        (d / path).parent.mkdir(parents=True, exist_ok=True)
        (d / path).write_bytes(raw)
        kept.append(
            {
                "path": path,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "text": is_text,
            }
        )
    manifest = {
        "kind": "playbook",
        "frontmatter": meta,
        "files": kept,
        "skipped": skipped,
        "license": str(meta.get("license", "")),
        "approx_tokens": len(body) // 3,  # تخمین خشن
    }
    version = SkillVersion.objects.create(
        skill=skill, number=n, manifest=manifest, changelog=f"v{n}: آپلود دستی ({len(kept)} فایل)"
    )
    _write_json(d / "manifest.json", manifest)
    return version, manifest
```
اشکال‌زدایی را روی `read_package` بکن: شرط `__MACOSX` را ساده‌تر کن (اول `..`/مطلق را رد کن، بعد `__MACOSX` را بی‌صدا نادیده بگیر)؛ کد بالا فقط ایده است.

**سازگاری با کد موجود** (حتماً):
- `_skill_ctx`: `cur.manifest.get("templates", [])`.
- `orchestrator_chat.list_skills`: فقط `kind="template"`؛ `v.manifest.get("templates", [])`، `v.manifest.get("assets", {})`.
- `read_skill` و `use_template`: اگر `skill.kind != "template"` خطای متنی («این اسکیل راهنماست؛ از skill_read استفاده کن»).
- `new_version` و `_new_version` (ارتقای قالب): برای `playbook` `SkillError("اسکیل راهنما را دوباره آپلود کن")`.
- `_persist_manifest` هرگز برای playbook صدا زده نشود (`SKILL.md` را بازنویسی می‌کند).

## اتصال به ایجنت‌ها

در هر نقطه‌ای که ایجنتی ساخته می‌شود (عین الگوی ایجنت = `Ctx.extra["skills"]` + `system` + `tools`):

```python
# graphs/slides.py — research
bundle = skill_runtime.for_run(rid, "research")
ctx = _ctx(config, "research", "research", skills=bundle.allowed)
res = run_agent(
    ctx=ctx,
    profile="search_agent",
    system=prompts.RESEARCH + bundle.system,
    task=...,
    tools=[*WEB_TOOLS, *FS_TOOLS[:2], *bundle.tools],
    max_steps=12,
)

# scenario (بدون ابزار؛ فقط inline)
bundle = skill_runtime.for_run(rid, "scenario")
messages = [{"role": "system", "content": prompts.SCENARIO + bundle.system}, ...]

# build_slide
bundle = skill_runtime.for_run(rid, "builder")
ctx = _ctx(config, f"builder:{scene['id']}", "builder", renderer=RENDERER, skills=bundle.allowed)
system = prompts.builder_prompt() + bundle.system
tools = [*SLIDE_TOOLS, LOOK_TOOL, *bundle.tools]
```
- `orchestrator_chat.delegate_edit`: همان برای نقش `editor`؛ `editor = Ctx(..., {"renderer": ..., "generate": ..., "skills": bundle.allowed})`.
- `orchestrator_chat.run_turn`: `for_run(run_id, "orchestrator_chat")` به `system=prompts.ORCHESTRATOR_CHAT + bundle.system` و `tools=[*CHAT_TOOLS, *bundle.tools]` و `ctx.extra["skills"]`.
- `skill_author.draft_for`: `for_run(run_id, "skill_author")` به پیام سیستم؛ `create_skill_tool` برای اجرای `skill_author` همان `skills=` اجرای والد را کپی کند.
- `run_new` (فاز ۱۴): `skills=skill_runtime.snapshot(request.POST.getlist("skill") or None)`.

## رابط (`/panel/skills/`)

سه تب:
1. **کتابخانه:** کارت هر اسکیل (نام، توضیح، نوع: «قالب» یا «راهنما»، منبع، `chip` وضعیت نسخه‌ها، تعداد فایل و `~N توکن`). نسخه‌ها مثل قبل: draft با «تایید» و «رد»؛ draft و ردشده «حذف». برای راهنما: «درخت فایل» (لینک `panel-skill-file`؛ `.md` در modal با `data-md` رندر می‌شود) و هشدارهای `skipped` (مثلاً «`scripts/` اجرا نمی‌شود»). کارت‌های قالبی همان رفتار قبلی را دارند.
2. **اتصال به ایجنت‌ها:** جدول: ردیف = اسکیل راهنما، ستون = نقش‌های `ROLES` با برچسب فارسی. هر سلول: سوییچ + منوی «فقط فهرست / متن کامل» (برای نقش‌های بدون ابزار فقط «متن کامل» و بدون انتخاب). تغییر سلول با `hx-post` ذخیره می‌شود. زیر هر سلول `~N توکن` اضافه به پرامپت آن ایجنت؛ اگر `inline` و `approx_tokens > 4000` یک هشدار.
3. **آپلود:** dropzone برای `.zip` یا `SKILL.md`؛ بعد از ارسال، کارت draft نمایش داده می‌شود؛ تا تایید نشده هیچ اجرایی از آن استفاده نمی‌کند.

مسیرها:

| مسیر | کار |
| --- | --- |
| `POST /panel/skills/upload/` | `ingest_playbook` ← کارت draft؛ خطا با toast |
| `GET /panel/skills/matrix/` | تکه‌ی ماتریس |
| `POST /panel/skills/<slug>/bind/` | `agent`، `delivery`، `enabled` ← سلول |
| `POST /panel/skills/<slug>/v<n>/delete/` | فقط draft و ردشده (در `skill_version_action`) |

(مسیر `skills/upload/` و `skills/matrix/` را **قبل** از الگوهای `<slug:slug>` بگذار.) در فرم «پروژه‌ی جدید» فاز ۱۴ چک‌لیست «اسکیل‌های این اجرا» از اتصال‌های فعال پر می‌شود (همه تیک‌خورده).

## تست‌ها

**`tests/test_playbook_skills.py`** (طرح)

```python
def make_zip(files: dict[str, bytes]) -> bytes: ...  # با zipfile


def test_unslop_like_package_is_ingested_as_draft_and_scripts_are_skipped():
    ...
    # SKILL.md + references/tokens.md + references/refs/a.webp + scripts/story.mjs
    # → kept: SKILL.md, tokens.md, a.webp؛ skipped شامل scripts/story.mjs؛ status == "draft"


def test_zip_slip_and_absolute_paths_are_rejected(): ...
def test_missing_or_bad_frontmatter_is_rejected_with_a_clear_message(): ...
def test_top_level_folder_is_stripped(): ...
def test_new_upload_of_same_slug_makes_next_draft_and_does_not_touch_approved(): ...
def test_template_skill_name_collision_is_rejected(): ...
def test_existing_chat_tools_do_not_crash_with_a_playbook_present(): ...  # list_skills/_skill_ctx


def test_snapshot_only_contains_enabled_bindings_with_an_approved_version(): ...
def test_default_is_no_binding(): ...
def test_bundle_inline_for_no_tool_role_and_index_for_tool_role(): ...
def test_bundle_is_frozen_by_run_snapshot_even_if_binding_changes_later(): ...
def test_skill_tools_only_see_the_agents_own_skills_and_block_traversal(): ...  # "../../etc/passwd"، اسکیل دیگر
def test_skill_read_is_text_only_and_line_numbered(): ...
def test_scenario_system_prompt_contains_inline_skill_text(
    e2e, fake_llm
): ...  # پیام‌های ضبط‌شده‌ی FakeLLM
def test_builder_gets_skill_tools_and_can_read_a_reference(e2e, fake_llm): ...
def test_matrix_toggle_and_delivery_persist(c): ...
def test_upload_view_returns_draft_card_and_toast_on_error(c): ...
```

## معیار پذیرش
- [ ] تست‌های بالا و کل مجموعه سبز؛ تست‌های قدیمی `test_skills.py` و `test_chat_skills.py` دست‌نخورده سبزند.
- [ ] **روی ماشین خودت:** `unslop.zip` را آپلود می‌کنی؛ کارت draft با `SKILL.md`، `references/` و هشدار «`scripts/` اجرا نمی‌شود» می‌آید. تایید می‌کنی.
- [ ] **روی ماشین خودت:** `unslop` را به `scenario` (متن کامل) و `builder` و `editor` (فهرست) وصل می‌کنی؛ در تایم‌لاین `builder` دیده می‌شود که `skill_read` را صدا می‌زند.
- [ ] **روی ماشین خودت:** اتصال را وسط یک اجرا عوض می‌کنی؛ همان اجرا بی‌تغییر ادامه می‌دهد و اجرای بعدی اتصال تازه را می‌گیرد.

## دام‌ها
- `unslop` برای ایجنتی تعاملی نوشته شده («بعد از Direction بایست و بپرس»، «اسکرین‌شات بگیر»). `PREAMBLE` برای ایجنت‌های خودکار این را خنثی می‌کند؛ باز هم کیفیت را روی خروجی واقعی بسنج و اسکیل را فقط به نقش‌هایی وصل کن که سودش را می‌برند.
- متن کامل بزرگ پرامپت را کش‌پذیر ولی گران می‌کند. `INLINE_MAX` ۱۶ هزار نویسه است؛ بیشتر را ببُر و در UI هشدار بده.
- اسکیل راهنما تصویر را فقط با `skill_view_image` می‌بیند و فقط اگر مدل ایجنت vision داشته باشد (سازنده‌ی پیش‌فرض Haiku/DeepSeek است؛ DeepSeek خطا می‌دهد).
- نام ابزارها `skill_*` با `list_skills/read_skill` (قالبی) فرق دارد؛ در پرامپت‌ها هر دو را شفاف توضیح بده تا مدل قاطی نکند.
- قاعده‌ی تازه‌ی `CLAUDE.md` (فاز ۱۸): اسکیل راهنما فقط با ابزارهای `skill_*`، فقط‌خواندنی، فقط از snapshot همان اجرا خوانده می‌شود.
