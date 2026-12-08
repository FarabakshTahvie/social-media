"""Skills: reusable, versioned style/template packages made from slides the user liked.

Layout of one version (MEDIA_ROOT/skills/<slug>/v<N>/):
  SKILL.md          when to use it, what is fixed/variable, what is required (the Orchestrator reads this)
  design.json       the DesignSpec it was made with
  templates/<name>.html   Django template (auto-escaped): the slide with {{ slots }}
  data/<name>.json  default data (texts, the LIST OF LOGOS...): upgrades usually change data, not HTML
  assets/<file>     logos/images (normalised; SVG sanitised)
  examples/<name>.png     reference render (what a correct result looks like)
  CHANGELOG.md, manifest.json
Versions are immutable once approved. Changing anything creates the next DRAFT version that the user
must approve; runs can pin a version (skill@2) or follow the latest approved one.
"""

import base64
import hashlib
import io
import json
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

import yaml
from django.conf import settings
from django.db import transaction
from django.template import Context, Engine
from PIL import Image, ImageOps

from apps.workflows.models import Asset, Skill, SkillVersion

MAX_FILES, MAX_TOTAL, MAX_FILE = 200, 10 * 1024 * 1024, 1_000_000
TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".css", ".html", ".csv", ".svg"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
SKIP_DIRS = {"scripts", "node_modules", ".git", "__pycache__"}
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,40}")
FRONT_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|$)", re.S)

DISTANCE_OK = (
    0.02  # mean abs pixel difference (0..1) below which a reproduction counts as "the same slide"
)
SVG_NS = "http://www.w3.org/2000/svg"
SVG_TAGS = {
    "svg",
    "g",
    "path",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "text",
    "tspan",
    "defs",
    "lineargradient",
    "radialgradient",
    "stop",
    "clippath",
    "mask",
    "use",
    "title",
    "desc",
    "symbol",
    "pattern",
}
SVG_DROP = {
    "script",
    "foreignobject",
    "iframe",
    "object",
    "embed",
    "style",
    "image",
    "animate",
    "animatetransform",
    "animatemotion",
    "set",
    "audio",
    "video",
    "handler",
    "listener",
}
SVG_ATTRS = {
    "viewbox",
    "width",
    "height",
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "d",
    "points",
    "fill",
    "fill-opacity",
    "fill-rule",
    "clip-rule",
    "stroke",
    "stroke-width",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-opacity",
    "stroke-dasharray",
    "opacity",
    "transform",
    "id",
    "offset",
    "stop-color",
    "stop-opacity",
    "gradientunits",
    "gradienttransform",
    "clip-path",
    "mask",
    "font-family",
    "font-size",
    "font-weight",
    "text-anchor",
    "dominant-baseline",
    "preserveaspectratio",
    "version",
    "xmlns",
    "href",
    "xlink:href",
    "patternunits",
    "style",
}


class SkillError(Exception):
    pass


# ----------------------------------------------------------------------------- files
def skills_root() -> Path:
    return Path(settings.MEDIA_ROOT) / "skills"


def version_dir(slug: str, number: int) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,40}", slug):
        raise SkillError("invalid skill slug")
    return skills_root() / slug / f"v{number}"


def safe_file(slug: str, number: int, rel: str) -> Path:
    base = version_dir(slug, number).resolve()
    p = (base / rel).resolve()
    if not p.is_relative_to(base) or not p.is_file():
        raise SkillError("not found")
    return p


# ------------------------------------------------------------------------ SVG / images
def sanitize_svg(data: bytes) -> bytes:
    """Allow-list sanitiser: no scripts, no foreignObject, no event handlers, no external references."""
    text = data.decode("utf-8", errors="strict")
    if re.search(r"<!DOCTYPE|<!ENTITY", text, re.I):
        raise SkillError("SVG with DOCTYPE/ENTITY is refused")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise SkillError(f"invalid SVG: {exc}") from exc

    def local(tag):
        return tag.rsplit("}", 1)[-1].lower()

    if local(root.tag) != "svg":
        raise SkillError("not an SVG")

    def clean(el):
        kept = []
        for child in list(el):
            tag = local(child.tag)
            if tag in SVG_DROP:  # dangerous: gone with everything inside
                continue
            clean(child)
            if tag in SVG_TAGS:
                kept.append(child)
            else:  # harmless wrapper such as <a>/<switch>: keep its (cleaned) content, lose the wrapper
                kept.extend(list(child))
        for child in list(el):
            el.remove(child)
        el.extend(kept)
        for name in list(el.attrib):
            key = name.rsplit("}", 1)[-1].lower()
            val = el.attrib[name]
            ok = key in SVG_ATTRS and not key.startswith("on")
            if key in ("href", "xlink:href") and not val.startswith("#"):
                ok = False  # only local #fragment references
            if key == "style" and re.search(r"url\(|expression|@import|javascript:", val, re.I):
                ok = False
            if re.search(r"javascript:|data:text/html", val, re.I):
                ok = False
            if not ok:
                del el.attrib[name]

    clean(root)
    ET.register_namespace("", SVG_NS)
    if not root.tag.startswith("{"):  # input had no namespace: browsers need it for <img src=x.svg>
        root.set("xmlns", SVG_NS)
    return ET.tostring(root, encoding="utf-8")


def prepare_asset(filename: str, data: bytes) -> tuple[bytes, str]:
    """Normalise an uploaded logo/image -> (clean bytes, extension)."""
    ext = Path(filename).suffix.lower()
    if ext == ".svg":
        return sanitize_svg(data), "svg"
    try:
        Image.open(io.BytesIO(data)).verify()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
    except Exception as exc:  # noqa: BLE001
        raise SkillError("file is not a valid image") from exc
    im.thumbnail((2400, 2400))
    out = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        im.convert("RGBA").save(out, "PNG", optimize=True)
        return out.getvalue(), "png"
    im.convert("RGB").save(out, "JPEG", quality=90, optimize=True)
    return out.getvalue(), "jpg"


def image_distance(a: Path, b: Path) -> float:
    """Mean absolute grayscale difference (0 = identical, 1 = opposite) on small copies."""
    size = (270, 338)
    ia = Image.open(a).convert("L").resize(size)
    ib = Image.open(b).convert("L").resize(size)
    pa, pb = ia.tobytes(), ib.tobytes()
    return sum(abs(x - y) for x, y in zip(pa, pb, strict=True)) / (255 * len(pa))


# ------------------------------------------------------------------------------ storage
def _engine(templates_dir: Path | None = None) -> Engine:
    return Engine(
        dirs=[str(templates_dir)] if templates_dir else [],
        autoescape=True,
        builtins=["apps.workflows.skill_filters"],
    )


def render_text(template_html: str, data: dict, assets: dict) -> str:
    """Render a template string with data + {'assets': {key: path}} (also used to verify drafts)."""
    return _engine().from_string(template_html).render(Context({**data, "assets": assets}))


def _write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _skill_md(skill: Skill, manifest: dict) -> str:
    iv = manifest.get("interview", {})
    lines = [
        f"# {skill.name}",
        "",
        skill.description,
        "",
        "## Use it when",
        iv.get("liked", "") or "(see description)",
        "",
        "## Fixed (never change)",
        *[f"- {x}" for x in iv.get("keep", [])],
        "",
        "## Variable (fill per use)",
        *[f"- {x}" for x in iv.get("vary", [])],
        "",
        "## Required elements",
        *[f"- {x}" for x in iv.get("must_include", [])],
        "",
        f"## Mode: {iv.get('mode', 'flexible')}",
        iv.get("notes", ""),
        "",
        "## Templates",
    ]
    for t in manifest["templates"]:
        lines.append(
            f"- **{t['name']}**: {t.get('description', '')} — slots: "
            + ", ".join(f"`{s['key']}` ({s['description']})" for s in t.get("slots", []))
        )
    lines += [
        "",
        "## Assets",
        *[f"- `{k}`: {a['label']} ({a['file']})" for k, a in manifest["assets"].items()],
    ]
    return "\n".join(lines) + "\n"


def _persist_manifest(version: SkillVersion, manifest: dict) -> None:
    if version.skill.kind != Skill.Kind.TEMPLATE:
        raise SkillError("اسکیل راهنما با _persist_manifest بازنویسی نمی‌شود")
    version.manifest = manifest
    version.save(update_fields=["manifest"])
    d = version_dir(version.skill.slug, version.number)
    _write_json(d / "manifest.json", manifest)
    (d / "SKILL.md").write_text(_skill_md(version.skill, manifest), encoding="utf-8")


@transaction.atomic
def create_skill(
    slug: str,
    name: str,
    description: str,
    *,
    templates: dict,
    assets: dict,
    design: dict,
    interview: dict,
    source_run=None,
    examples: dict | None = None,
) -> SkillVersion:
    """templates: {name: {html, data, slots:[{key,description}], description}};
    assets: {key: {filename, bytes, label}}; examples: {template: png Path}. Creates v1 as DRAFT."""
    if Skill.objects.filter(slug=slug).exists():
        raise SkillError(f"skill {slug!r} already exists: upgrade it instead")
    skill = Skill.objects.create(slug=slug, name=name, description=description)
    version = SkillVersion.objects.create(
        skill=skill,
        number=1,
        source_run=source_run,
        changelog="v1: created from slides the user liked",
    )
    d = version_dir(slug, 1)
    manifest = {"templates": [], "assets": {}, "interview": interview, "design_file": "design.json"}
    _write_json(d / "design.json", design)
    for tname, t in templates.items():
        (d / "templates").mkdir(parents=True, exist_ok=True)
        (d / "templates" / f"{tname}.html").write_text(t["html"], encoding="utf-8")
        _write_json(d / "data" / f"{tname}.json", t.get("data", {}))
        ex = (examples or {}).get(tname)
        if ex:
            (d / "examples").mkdir(parents=True, exist_ok=True)
            shutil.copy(ex, d / "examples" / f"{tname}.png")
        manifest["templates"].append(
            {
                "name": tname,
                "description": t.get("description", ""),
                "slots": t.get("slots", []),
                "example": f"examples/{tname}.png" if ex else None,
            }
        )
    for key, a in assets.items():
        data, ext = prepare_asset(a["filename"], a["bytes"])
        rel = f"assets/{key}.{ext}"
        (d / "assets").mkdir(parents=True, exist_ok=True)
        (d / rel).write_bytes(data)
        manifest["assets"][key] = {
            "file": rel,
            "label": a.get("label", key),
            "kind": ext,
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    (d / "CHANGELOG.md").write_text(f"# Changelog\n\n- v1: {version.changelog}\n", encoding="utf-8")
    _persist_manifest(version, manifest)
    return version


def set_status(version: SkillVersion, status: str) -> SkillVersion:
    if version.status == "approved":
        raise SkillError("approved versions are immutable; create a new version")
    version.status = status
    version.save(update_fields=["status"])
    return version


def resolve(slug: str, spec: str | int | None = None, *, allow_draft: bool = False) -> SkillVersion:
    """spec: None/'latest' -> newest approved; 2 or '2' or 'v2' -> that exact version."""
    skill = Skill.objects.filter(slug=slug).first()
    if not skill:
        raise SkillError(f"unknown skill {slug!r}")
    if spec in (None, "", "latest"):
        v = skill.current()
        if not v:
            raise SkillError(f"{slug} has no approved version yet")
        return v
    n = int(str(spec).lstrip("v"))
    v = skill.versions.filter(number=n).first()
    if not v or (v.status != "approved" and not allow_draft):
        raise SkillError(f"{slug}@{n} does not exist or is not approved")
    return v


@transaction.atomic
def _new_version(skill: Skill, ops: list[dict], note: str) -> SkillVersion:
    """Copy the newest version and apply operations. The result is a DRAFT: the user must approve it.

    ops: add_asset{key,filename,bytes,label} | remove_asset{key} | set_data{template,path,value} |
         append_data{template,path,value} | edit_template{template,old,new}
    """
    if skill.kind != Skill.Kind.TEMPLATE:
        raise SkillError("اسکیل راهنما را دوباره آپلود کن")
    base = skill.versions.order_by("-number").first()
    if base is None:
        raise SkillError("skill has no version")
    n = base.number + 1
    src, dst = version_dir(skill.slug, base.number), version_dir(skill.slug, n)
    shutil.copytree(src, dst)
    version = SkillVersion.objects.create(
        skill=skill, number=n, changelog=note, source_run=base.source_run
    )
    manifest = json.loads(json.dumps(base.manifest))
    for op in ops:
        kind = op["op"]
        if kind == "add_asset":
            data, ext = prepare_asset(op["filename"], op["bytes"])
            rel = f"assets/{op['key']}.{ext}"
            (dst / "assets").mkdir(exist_ok=True)
            (dst / rel).write_bytes(data)
            manifest["assets"][op["key"]] = {
                "file": rel,
                "label": op.get("label", op["key"]),
                "kind": ext,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        elif kind == "remove_asset":
            a = manifest["assets"].pop(op["key"], None)
            if a:
                (dst / a["file"]).unlink(missing_ok=True)
        elif kind in ("set_data", "append_data"):
            path = dst / "data" / f"{op['template']}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            if kind == "set_data":
                data[op["path"]] = op["value"]
            else:
                data.setdefault(op["path"], []).append(op["value"])
            _write_json(path, data)
        elif kind == "edit_template":
            path = dst / "templates" / f"{op['template']}.html"
            html = path.read_text(encoding="utf-8")
            if html.count(op["old"]) != 1:
                raise SkillError("edit_template: old text must occur exactly once")
            path.write_text(html.replace(op["old"], op["new"], 1), encoding="utf-8")
        else:
            raise SkillError(f"unknown op {kind!r}")
    (dst / "CHANGELOG.md").write_text(
        (src / "CHANGELOG.md").read_text(encoding="utf-8") + f"- v{n}: {note}\n", encoding="utf-8"
    )
    _persist_manifest(version, manifest)
    return version


def new_version(skill: Skill, ops: list[dict], note: str) -> SkillVersion:
    """See _new_version. A failed upgrade removes its half-built directory (the DB part rolls back)."""
    if skill.kind != Skill.Kind.TEMPLATE:
        raise SkillError("اسکیل راهنما را دوباره آپلود کن")
    base = skill.versions.order_by("-number").first()
    n = (base.number + 1) if base else 1
    try:
        return _new_version(skill, ops, note)
    except Exception:
        shutil.rmtree(version_dir(skill.slug, n), ignore_errors=True)
        raise


# ----------------------------------------------------------------------------- use it
def _asset_brief_for(
    run_id, root: Path, slug: str, number: int, key: str, a: dict, src: Path
) -> tuple[str, str]:
    data = src.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    asset_id = f"img_{digest[:8]}"
    rel = f"assets/{asset_id}.{a['kind']}"
    (Path(root) / "assets").mkdir(parents=True, exist_ok=True)
    (Path(root) / rel).write_bytes(data)
    if a["kind"] == "svg":
        w = h = 512
        m = re.search(
            r'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"',
            data.decode("utf-8", "ignore"),
        )
        if m:
            w, h = int(float(m.group(1))), int(float(m.group(2)))
        mime = "image/svg+xml"
    else:
        w, h = Image.open(io.BytesIO(data)).size
        mime = "image/png" if a["kind"] == "png" else "image/jpeg"
    Asset.objects.get_or_create(
        run_id=run_id,
        asset_id=asset_id,
        defaults=dict(
            path=rel,
            sha256=digest,
            mime=mime,
            width=w,
            height=h,
            size_bytes=len(data),
            source_url=f"https://skill.local/{slug}@{number}/{key}",
            caption=a["label"],
            found_by="skill",
        ),
    )
    return asset_id, f"../../{rel}"


def instantiate(
    run_id,
    root: Path,
    version: SkillVersion,
    template: str,
    scene_id: str,
    *,
    data: dict | None = None,
    deck: str = "main",
) -> dict:
    """Skill template + data -> slides/<deck>/<scene>.html inside the run's workspace.

    The skill's assets are copied in and registered as Assets, so the normal lint/render/edit pipeline works.
    """
    d = version_dir(version.skill.slug, version.number)
    if not (d / "templates" / f"{template}.html").exists():
        raise SkillError(f"{version.skill.slug}@{version.number} has no template {template!r}")
    defaults = json.loads((d / "data" / f"{template}.json").read_text(encoding="utf-8"))
    asset_map, ids = {}, []
    for key, a in version.manifest["assets"].items():
        aid, path = _asset_brief_for(
            run_id, root, version.skill.slug, version.number, key, a, d / a["file"]
        )
        asset_map[key], _ = path, ids.append(aid)
    html = (
        _engine(d / "templates")
        .get_template(f"{template}.html")
        .render(Context({**defaults, **(data or {}), "assets": asset_map}))
    )
    rel = f"slides/{deck}/{scene_id}.html"
    out = Path(root) / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    return {
        "path": rel,
        "skill": f"{version.skill.slug}@{version.number}",
        "asset_ids": ids,
        "bytes": len(html),
    }


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


# ----------------------------------------------------------------------- manual playbooks
def read_package(filename: str, data: bytes) -> tuple[dict[str, bytes], list[str]]:
    """zip or single SKILL.md -> ({relative posix path: bytes}, oversized_skipped). Checks zip-slip, size, file count."""
    if not filename.lower().endswith(".zip"):
        if not filename.lower().endswith(".md") or len(data) > MAX_FILE:
            raise SkillError("یک فایل zip یا SKILL.md بده (حداکثر ۱ مگابایت برای فایل تکی)")
        return {"SKILL.md": data}, []
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise SkillError("فایل zip خراب است") from exc
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > MAX_FILES:
        raise SkillError(f"بیش از {MAX_FILES} فایل")
    files: dict[str, bytes] = {}
    oversized: list[str] = []
    total = 0
    for i in infos:
        raw_name = i.filename.replace("\\", "/")
        p = PurePosixPath(raw_name)
        if p.is_absolute() or ".." in p.parts or raw_name.startswith("/"):
            raise SkillError(f"مسیر نامعتبر در zip: {i.filename}")
        if p.parts and p.parts[0] == "__MACOSX":
            continue
        norm = p.as_posix().lstrip("./")
        if not norm or norm == ".":
            continue
        with zf.open(i) as fh:
            raw = fh.read(MAX_FILE + 1)  # actual decompressed size, not header claim
        if len(raw) > MAX_FILE:
            oversized.append(f"{norm} (بزرگ‌تر از ۱ مگابایت)")
            continue
        total += len(raw)
        if total > MAX_TOTAL:
            raise SkillError("حجم کل بیش از ۱۰ مگابایت است")
        files[norm] = raw
    tops = {PurePosixPath(k).parts[0] for k in files if PurePosixPath(k).parts}
    if len(tops) == 1:
        top = next(iter(tops))
        if f"{top}/SKILL.md" in files:
            files = {k[len(top) + 1 :]: v for k, v in files.items() if k.startswith(f"{top}/")}
            oversized = [s[len(top) + 1 :] if s.startswith(f"{top}/") else s for s in oversized]
    return files, oversized


def parse_skill_md(raw: bytes) -> tuple[dict, str]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SkillError("فایل SKILL.md باید UTF-8 باشد") from exc
    m = FRONT_RE.match(text)
    if not m:
        raise SkillError("SKILL.md باید با front-matter (--- name و description ---) شروع شود")
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as exc:
        raise SkillError(f"front-matter نامعتبر است: {exc}") from exc
    if not isinstance(meta, dict) or not meta.get("name") or not meta.get("description"):
        raise SkillError("front-matter باید name و description داشته باشد")
    slug = str(meta["name"]).strip()
    if not SLUG_RE.fullmatch(slug):
        raise SkillError("name فقط حروف کوچک انگلیسی، عدد، - و _ (حداکثر ۴۱ نویسه)")
    desc = str(meta["description"]).strip()
    if len(desc) > 1024:
        raise SkillError("description بیش از ۱۰۲۴ نویسه است")
    meta = {**meta, "name": slug, "description": desc}
    return meta, text[m.end() :]


@transaction.atomic
def _ingest_playbook(filename: str, data: bytes) -> tuple[SkillVersion, dict]:
    files, oversized = read_package(filename, data)
    if "SKILL.md" not in files:
        raise SkillError("SKILL.md در ریشه‌ی بسته نیست")
    meta, body = parse_skill_md(files["SKILL.md"])
    slug = meta["name"]
    skill = Skill.objects.filter(slug=slug).first()
    if skill and skill.kind != Skill.Kind.PLAYBOOK:
        raise SkillError(f"اسکیل قالبی با نام {slug} وجود دارد؛ نام دیگری بگذار")
    if not skill:
        skill = Skill.objects.create(
            slug=slug,
            name=str(meta.get("title") or slug),
            description=meta["description"],
            kind=Skill.Kind.PLAYBOOK,
            source="uploaded",
        )
    else:
        Skill.objects.filter(pk=skill.pk).update(description=meta["description"])
    n = (skill.versions.order_by("-number").values_list("number", flat=True).first() or 0) + 1
    d = version_dir(slug, n)
    kept, skipped = [], list(oversized)
    try:
        for path, raw in sorted(files.items()):
            p = PurePosixPath(path)
            ext = p.suffix.lower()
            if p.parts[0] in SKIP_DIRS:
                skipped.append(f"{path} (اجرا نمی‌شود)")
                continue
            if ext in TEXT_EXT:
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError:
                    skipped.append(f"{path} (utf-8 نیست)")
                    continue
                if ext == ".svg":
                    try:
                        raw = sanitize_svg(raw)
                    except SkillError:
                        skipped.append(f"{path} (SVG نامعتبر)")
                        continue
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
            "approx_tokens": max(1, len(body) // 3) if body.strip() else 0,
        }
        version = SkillVersion.objects.create(
            skill=skill,
            number=n,
            manifest=manifest,
            changelog=f"v{n}: آپلود دستی ({len(kept)} فایل)",
        )
        _write_json(d / "manifest.json", manifest)
        return version, manifest
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise


def ingest_playbook(filename: str, data: bytes) -> tuple[SkillVersion, dict]:
    """Ingest a playbook zip/md into a new DRAFT SkillVersion. Cleans up directory on failure."""
    return _ingest_playbook(filename, data)
