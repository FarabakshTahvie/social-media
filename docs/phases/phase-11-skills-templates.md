# فاز ۱۱ — اسکیل و قالب: ساختن از اسلاید خوب، نسخه‌دار، قابل‌ارتقا

**هدف:** وقتی اسلایدهایی خوب شدند، بشود «همان را» بعداً دوباره ساخت. دو لایه: **قالب** (HTML با slot، بازتولید قطعی وقتی ساختار ثابت است، مثل لیست شرکای همکار) و **اسکیل** (بسته‌ی کامل: قوانین، توکن‌های طراحی، قالب‌ها، داده، لوگوها، نمونه‌ی مرجع) برای ساخت اسلاید جدیدِ هم‌سبک.
**پیش‌نیاز:** فازهای ۸ تا ۱۰.

## شکل یک اسکیل
```text
media/skills/<slug>/v<N>/
  SKILL.md            چه موقع استفاده شود؛ چه چیزی ثابت است؛ چه چیزی متغیر؛ چه چیزی اجباری؛ حالت strict/flexible
  design.json         DesignSpec مبدأ
  templates/<name>.html   قالب Django (auto-escape) با {{ slot }} و {% for %}
  data/<name>.json    داده‌ی پیش‌فرض (متن‌ها، **فهرست لوگوها**)
  assets/<key>.<ext>  لوگو/تصویر (نرمال‌شده؛ SVG پاک‌سازی‌شده)
  examples/<name>.png نمونه‌ی مرجع
  CHANGELOG.md, manifest.json
```
نسخه‌ی تاییدشده **تغییرناپذیر** است. هر تغییر = نسخه‌ی بعدی به‌صورت **draft** که کاربر تایید می‌کند. هر اجرا می‌تواند به نسخه پین شود (`skill@2`) یا آخرین تاییدشده را دنبال کند.

## جریان ساخت (مصاحبه ← بازتولید ← تایید ← ذخیره)
1. **مصاحبه (توسط Orchestrator، در چت):** قبل از `create_skill` اجباری است. می‌گوید چه می‌بیند و می‌پرسد: چه چیزی را دوست داشتی؟ چه چیزی باید ثابت بماند؟ چه چیزی هر بار عوض می‌شود؟ عنصر اجباری (لوگو، فوتر، رنگ برند)؟ لوگو را خودت می‌فرستی یا خودش پیدا کند؟ دقیق (strict) یا الهام‌گرفته (flexible)؟ پاسخ‌ها در `SkillInterview` می‌روند و pydantic بدون `keep` یا `vary` رد می‌کند («اول از کاربر بپرس»). همین داده در `SKILL.md` می‌ماند تا ایجنت بعدی چیز مهم را از بی‌اهمیت تشخیص دهد.
2. **`skill_author` (workflow جدا، ورودی `{"request": {...}}`):** برای هر اسلاید (موازی): LLM (پروفایل `skill_author`) HTML را به قالب + داده تبدیل می‌کند؛ ما قالب را با همان داده رندر می‌کنیم و با تصویر اصلی **مقایسه‌ی پیکسلی** می‌کنیم (`image_distance` ≤ `0.02`). نشد؟ اختلاف اندازه‌گیری‌شده به LLM برمی‌گردد (حداکثر ۳ تلاش). قالبی که اسلاید را بازتولید نکند **ذخیره نمی‌شود**.
3. **تایید شما:** نمایش «اصلی» کنار «بازتولیدشده» برای هر اسلاید با فاصله‌ی عددی. رد = هیچ چیز ذخیره نمی‌شود.
4. **ذخیره:** قالب‌ها، داده، assetهای استفاده‌شده، لوگوهایی که گفتی (فایل آپلود‌شده یا asset پیدا‌شده)، `SKILL.md`، نمونه‌ها ← v1 تاییدشده.

## استفاده
`list_skills` ← `read_skill` ← `use_template(scene, skill, template, data)`: قالب + داده ← `slides/main/<scene>.html`، assetهای اسکیل در workspace اجرا ثبت می‌شوند (پس lint/رندر/ویرایش همان لوله‌ی عادی است)، سپس رندر و بررسی. Orchestrator بعدش اسلاید را می‌بیند.

## ارتقا (مثلاً یک لوگوی جدید)
داده از قالب جدا است: لیست لوگوها در `data/<name>.json` و قالب روی آن حلقه می‌زند، پس «افزودن لوگو» یعنی یک asset + یک خط داده، **نه بازنویسی HTML** (تست ثابت می‌کند HTML دو نسخه بایت‌به‌بایت یکی است). مسیرها:
- **چت:** `propose_skill_upgrade(slug, note, ops)` (`add_logo_from_asset`، `append_data`، `set_data`، `remove_asset`، `edit_template`) ← draft جدید؛ با `use_template(..., version=2, preview=true)` پیش‌نمایش.
- **پنل (صفحه‌ی «اسکیل‌ها»):** آپلود لوگو (SVG/PNG/JPG، تا ۵MB) ← draft؛ دکمه‌ی تایید/رد. نسخه‌ی تاییدشده را نمی‌شود رد کرد.
- تا تایید نشود، `latest` همان نسخه‌ی قبلی است و کارهای در حال انجام عوض نمی‌شوند. ارتقای نیمه‌کاره (خطا وسط کار) هیچ پوشه‌ی ناقصی باقی نمی‌گذارد.

## لوگو و امنیت
- لوگو بهتر است آپلود خودت باشد؛ لوگوی پیداشده با Firecrawl معمولاً کیفیت پایین یا اسکرین‌شات است و باید با ذکر منبع تایید شود.
- **SVG پاک‌سازی می‌شود** (allow-list): بدون script/foreignObject/style/image/انیمیشن، بدون handlerهای `on*`، بدون هر ارجاع خارجی (فقط `#fragment`)، بدون DOCTYPE/ENTITY. المان‌های بی‌خطرِ دورپیچ (مثل `<a>`) باز می‌شوند ولی محتوایشان می‌ماند. فایل‌های اسکیل با CSP محدود و `nosniff` سرو می‌شوند.
- قالب‌ها با موتور Django (auto-escape) رندر می‌شوند؛ مقدار HTML در داده escape می‌شود.
- slug و مسیرها اعتبارسنجی می‌شوند؛ فرار از پوشه ممکن نیست.

## وظایف
1. مدل‌های `Skill` و `SkillVersion`؛ پروفایل `skill_author` در سید؛ فیلتر قالب `get`.
2. `skills.py` (ذخیره، نسخه، ارتقا، instantiate، sanitize، فاصله‌ی پیکسلی).
3. `skill_author.py` (workflow) و import آن در `graphs/__init__.py`.
4. ابزارهای Orchestrator (`list_skills`، `read_skill`، `use_template`، `create_skill`، `propose_skill_upgrade`) و بند مصاحبه در prompt.
5. صفحه‌ی «اسکیل‌ها» در پنل + نمایش تصاویر اصلی/بازتولیدشده در کارت تایید.
6. تست‌ها.

## کد مرجع
**`apps/workflows/skill_filters.py`**

```python
from django import template

register = template.Library()


@register.filter
def get(mapping, key):
    """{{ assets|get:logo.key }}: look up a dict by a variable key inside a skill template."""
    try:
        return mapping.get(key, "")
    except AttributeError:
        return ""
```

**`apps/workflows/skills.py`**

```python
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
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.template import Context, Engine
from PIL import Image, ImageOps

from apps.workflows.models import Asset, Skill, SkillVersion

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
```

**`apps/workflows/skill_author.py`**

```python
"""Workflow `skill_author`: slides the user liked -> a reusable, VERIFIED, versioned skill.

  collect  read the chosen slides (HTML + render + the assets they use) from the source run
  author   per slide (parallel): LLM turns the HTML into a Django template + data, we render it
           and compare with the original picture; wrong? the difference goes back to the LLM
           (max 3 tries). A template that cannot reproduce the slide is NOT saved.
  approval the user sees original vs reproduced for every slide, and approves or rejects
  save     templates + data + assets (+ logos the user asked for) + SKILL.md + examples -> v1

The interview (what to keep, what varies, required elements, logos) is validated BEFORE this runs
(SkillInterview), so the author never has to guess what is important.
"""

import json
import operator
import re
import uuid
from functools import wraps
from typing import Annotated, Literal, TypedDict

from django.conf import settings
from django.db import close_old_connections
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt
from pydantic import BaseModel, Field, field_validator, model_validator

from apps.llm.structured import StructuredOutputError, generate_model
from apps.workflows import render, runner, skills
from apps.workflows.events import emit
from apps.workflows.models import Asset
from apps.workflows.registry import register
from apps.workflows.slide_lint import lint_slide
from apps.workflows.workspace import SCOPES, Workspace

RENDERER = render.render_html  # tests swap this for a fake
MAX_TRIES = 3

PROMPT = """You turn ONE finished slide (HTML) into a reusable Django template.
Rules:
- The layout, CSS, classes and structure stay IDENTICAL. Change only what is listed as VARIABLE.
- Everything listed as KEEP must stay byte-for-byte; REQUIRED elements must remain present.
- Variable text becomes {{ slot }}; repeated items become {% for item in items %}; a per-item image becomes
  {{ assets|get:item.key }}; a fixed image becomes {{ assets.<key> }} using ONLY the asset keys listed.
- `data` must hold the ORIGINAL slide's values so that rendering template+data reproduces the original picture.
- Auto-escaping is on. No scripts, no hot-linked images. Return template_html, data, slots, description."""


class Slot(BaseModel):
    key: str
    description: str = ""


class TemplateDraft(BaseModel):
    template_html: str
    data: dict = {}
    slots: list[Slot] = []
    description: str = ""


class LogoInput(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{1,30}$")
    name: str
    asset_id: str | None = None  # a registry asset of the source run (e.g. found by image_finder)
    upload: str | None = (
        None  # a file the user uploaded in the panel (name inside MEDIA_ROOT/uploads)
    )

    @model_validator(mode="after")
    def _one_source(self):
        if bool(self.asset_id) == bool(self.upload):
            raise ValueError("give exactly one of asset_id / upload for a logo")
        return self


class SkillInterview(BaseModel):
    """What the Orchestrator must learn from the user BEFORE a skill is made."""

    liked: str = Field(
        min_length=3, description="What they liked about these slides, in their words"
    )
    keep: list[str] = []
    vary: list[str] = []
    must_include: list[str] = []
    logos: list[LogoInput] = []
    mode: Literal["strict", "flexible"] = "flexible"
    notes: str = ""

    @model_validator(mode="after")
    def _asked(self):
        if not self.keep and not self.vary:
            raise ValueError(
                "ask the user what must stay fixed and what changes before creating a skill"
            )
        return self


class AuthorInput(BaseModel):
    source_run_id: uuid.UUID
    scenes: list[str] = Field(min_length=1)
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    name: str
    description: str
    interview: SkillInterview

    @field_validator("scenes")
    @classmethod
    def _ids(cls, v):
        if any(not re.fullmatch(r"[a-z0-9_-]{1,24}", s) for s in v):
            raise ValueError("invalid scene id")
        return v


class State(TypedDict, total=False):
    request: dict
    items: list[dict]
    drafts: Annotated[list[dict], operator.add]
    result: dict


def _node(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        close_old_connections()
        try:
            return fn(*a, **kw)
        finally:
            close_old_connections()

    return wrapper


def _src(req: dict) -> Workspace:
    return Workspace(
        runner.workspace_root(req["source_run_id"]),
        SCOPES["builder"],
        settings.WORKSPACE_MAX_TEXT_BYTES,
    )


def collect_items(req: dict) -> list[dict]:
    ws = _src(req)
    items = []
    for sid in req["scenes"]:
        html_rel, png_rel = f"slides/main/{sid}.html", f"renders/main/{sid}.png"
        html_p, png_p = ws.root / html_rel, ws.root / png_rel
        if not html_p.exists() or not png_p.exists():
            raise ValueError(f"scene {sid!r} needs both slides/main/{sid}.html and its render")
        html = html_p.read_text(encoding="utf-8")
        ids = sorted(set(re.findall(r"img_\w+", html)))
        assets = {
            a.asset_id: a.path
            for a in Asset.objects.filter(run_id=req["source_run_id"], asset_id__in=ids)
        }
        items.append({"scene": sid, "html": html, "png": png_rel, "assets": assets})
    return items


def verify_draft(
    draft: TemplateDraft, *, item: dict, req: dict, canvas: dict, renderer
) -> tuple[float, list[str]]:
    """Render template+data into slides/_verify/ (same folder depth as the original) and compare."""
    ws = _src(req)
    asset_map = {
        k: f"../../{path}" for k, path in item["assets"].items()
    }  # asset_id -> same relative path
    problems: list[str] = []
    try:
        html = skills.render_text(draft.template_html, draft.data, asset_map)
    except Exception as exc:  # noqa: BLE001  (template syntax errors etc. go back to the LLM)
        return 1.0, [f"template error: {type(exc).__name__}: {str(exc)[:200]}"]
    problems += lint_slide(
        html,
        set(item["assets"].values()),
        allowed_hosts=settings.RENDER_ALLOWED_HOSTS,
        network=settings.RENDER_NETWORK,
    )
    rel = f"slides/_verify/{item['scene']}.html"
    ws.write(rel, html, overwrite=True)
    out_rel = f"renders/_verify/{item['scene']}.png"
    rep = renderer(ws.root, rel, out_rel, width=canvas["width"], height=canvas["height"])
    problems += list(rep.issues)
    return skills.image_distance(ws.root / item["png"], ws.root / out_rel), problems


def draft_for(item: dict, req: dict, run_id, canvas: dict, renderer=None, generate=None) -> dict:
    renderer = renderer or RENDERER
    iv = req["interview"]
    brief = (
        f"VARIABLE: {iv['vary']}\nKEEP (verbatim): {iv['keep']}\nREQUIRED: {iv['must_include']}\n"
        f"MODE: {iv['mode']}\nNOTES: {iv['notes']}\nASSET KEYS (use exactly these): {sorted(item['assets'])}\n\n"
        f"SLIDE HTML:\n{item['html']}"
    )
    messages = [{"role": "system", "content": PROMPT}, {"role": "user", "content": brief}]
    best = {
        "scene": item["scene"],
        "ok": False,
        "distance": 1.0,
        "problems": ["no attempt succeeded"],
        "draft": None,
        "tries": 0,
    }
    attempts = 0
    for attempt in range(1, MAX_TRIES + 1):
        attempts = attempt
        try:
            draft = generate_model(
                "skill_author",
                messages,
                TemplateDraft,
                run_id=run_id,
                agent=f"skill_author:{item['scene']}",
                generate=generate,
            )
        except StructuredOutputError as exc:
            best["problems"], best["tries"] = [str(exc)[:200]], attempt
            break
        dist, problems = verify_draft(draft, item=item, req=req, canvas=canvas, renderer=renderer)
        ok = dist <= skills.DISTANCE_OK and not problems
        if ok or dist < best["distance"]:
            best = {
                "scene": item["scene"],
                "ok": ok,
                "distance": round(dist, 4),
                "problems": problems,
                "draft": draft.model_dump(),
                "tries": attempt,
            }
        emit(
            run_id,
            "skill_try",
            agent=f"skill_author:{item['scene']}",
            scene=item["scene"],
            attempt=attempt,
            distance=round(dist, 4),
            ok=ok,
            problems=problems[:5],
        )
        if ok:
            break
        messages += [
            {"role": "assistant", "content": json.dumps(draft.model_dump(), ensure_ascii=False)},
            {
                "role": "user",
                "content": f"Rendering your template reproduced the slide with difference {dist:.3f} "
                f"(must be <= {skills.DISTANCE_OK}). Problems: {problems or 'none listed'}. "
                "Fix the template/data so it renders the ORIGINAL slide exactly. Reply with JSON only.",
            },
        ]
    best["tries"] = attempts  # how many tries were actually spent (not which one scored best)
    return best


def _canvas(req: dict) -> dict:
    p = runner.workspace_root(req["source_run_id"]) / "canvas.json"
    return json.loads(p.read_text()) if p.exists() else {"width": 1080, "height": 1350}


@_node
def collect(state: State, config):
    req = AuthorInput.model_validate(state["request"]).model_dump(mode="json")
    return {"request": req, "items": collect_items(req)}


def fan(state: State):
    return [Send("author_scene", {"item": i, "request": state["request"]}) for i in state["items"]]


@_node
def author_scene(payload: dict, config):
    run_id = config["configurable"]["run_id"]
    req = payload["request"]
    return {"drafts": [draft_for(payload["item"], req, run_id, _canvas(req))]}


def approval(state: State):
    req = state["request"]
    drafts = sorted(state.get("drafts", []), key=lambda d: d["scene"])
    images = []
    for d in drafts:
        images += [
            {
                "run_id": req["source_run_id"],
                "path": f"renders/main/{d['scene']}.png",
                "caption": f"{d['scene']}: original",
            },
            {
                "run_id": req["source_run_id"],
                "path": f"renders/_verify/{d['scene']}.png",
                "caption": f"{d['scene']}: reproduced from the template (difference {d['distance']})",
            },
        ]
    decision = interrupt(
        {
            "kind": "approve_skill",
            "name": req["name"],
            "slug": req["slug"],
            "images": images,
            "scenes": [
                {k: d[k] for k in ("scene", "ok", "distance", "problems", "tries")} for d in drafts
            ],
        }
    )
    if not decision.get("approved"):
        return Command(
            goto=END,
            update={"result": {"status": "rejected", "reason": decision.get("reason", "")}},
        )
    return Command(goto="save")


def _logo_bytes(req: dict, logo: dict) -> tuple[str, bytes]:
    if logo.get("asset_id"):
        a = Asset.objects.get(run_id=req["source_run_id"], asset_id=logo["asset_id"])
        return a.path, (runner.workspace_root(req["source_run_id"]) / a.path).read_bytes()
    p = (settings.MEDIA_ROOT / "uploads" / logo["upload"]).resolve()
    if not p.is_relative_to((settings.MEDIA_ROOT / "uploads").resolve()) or not p.is_file():
        raise skills.SkillError(f"upload {logo['upload']!r} not found")
    return p.name, p.read_bytes()


@_node
def save(state: State, config):
    req = state["request"]
    root = runner.workspace_root(req["source_run_id"])
    good = [d for d in state.get("drafts", []) if d["ok"]]
    bad = [d["scene"] for d in state.get("drafts", []) if not d["ok"]]
    if not good:
        return {
            "result": {
                "status": "failed",
                "excluded": bad,
                "reason": "no slide could be reproduced",
            }
        }
    items = {i["scene"]: i for i in state["items"]}
    assets, templates, examples = {}, {}, {}
    for d in good:
        item = items[d["scene"]]
        for aid, path in item["assets"].items():
            fname = path.rsplit("/", 1)[-1]
            assets[aid] = {"filename": fname, "bytes": (root / path).read_bytes(), "label": aid}
        draft = TemplateDraft.model_validate(d["draft"])
        templates[d["scene"]] = {
            "html": draft.template_html,
            "data": draft.data,
            "description": draft.description,
            "slots": [s.model_dump() for s in draft.slots],
        }
        examples[d["scene"]] = root / item["png"]
    for logo in req["interview"]["logos"]:
        fname, data = _logo_bytes(req, logo)
        assets[logo["key"]] = {"filename": fname, "bytes": data, "label": logo["name"]}
    design_p = root / "slide-kit" / "design.json"
    version = skills.create_skill(
        req["slug"],
        req["name"],
        req["description"],
        templates=templates,
        assets=assets,
        design=json.loads(design_p.read_text()) if design_p.exists() else {},
        interview=req["interview"],
        source_run=req["source_run_id"],
        examples=examples,
    )
    skills.set_status(version, "approved")  # the user already approved it in the interrupt above
    emit(
        config["configurable"]["run_id"],
        "skill_saved",
        slug=req["slug"],
        version=1,
        templates=sorted(templates),
    )
    return {
        "result": {
            "status": "saved",
            "skill": req["slug"],
            "version": 1,
            "templates": sorted(templates),
            "excluded": bad,
        }
    }


def build_graph(checkpointer=None):
    g = StateGraph(State)
    g.add_node("collect", collect)
    g.add_node("author_scene", author_scene)
    g.add_node("approval", approval, destinations=("save", END))
    g.add_node("save", save)
    g.add_edge(START, "collect")
    g.add_conditional_edges("collect", fan, ["author_scene"])
    g.add_edge("author_scene", "approval")
    g.add_edge("save", END)
    return g.compile(checkpointer=checkpointer)


register("skill_author")(build_graph)
```

### ابزارهای چت (بخشی از `orchestrator_chat.py`)
**`apps/workflows/orchestrator_chat.py`** (بخشی از فایل)

```python
class SkillArgs(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    version: str = Field(
        "latest", description="'latest' (newest approved) or a number to pin, e.g. 2"
    )


class UseTemplateArgs(SkillArgs):
    scene: str = SCENE_ID
    template: str
    data: dict = Field(
        default_factory=dict, description="Slot values; anything omitted uses the skill's defaults"
    )
    preview: bool = Field(
        False, description="Allow a DRAFT (unapproved) version, only to show the user"
    )


class CreateSkillArgs(BaseModel):
    scenes: list[str] = Field(min_length=1, description="Scene ids of the slides the user liked")
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    name: str
    description: str = Field(description="WHEN to use this skill (what future requests it fits)")
    interview: SkillInterview


class UpgradeOp(BaseModel):
    op: str = Field(
        pattern="^(add_logo_from_asset|append_data|set_data|remove_asset|edit_template)$"
    )
    key: str = ""
    name: str = ""
    asset_id: str = ""
    template: str = ""
    path: str = "logos"
    value: object = None
    old: str = ""
    new: str = ""


class UpgradeArgs(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,40}$")
    note: str = Field(description="One line for the changelog, e.g. 'added Gamma as a partner'")
    ops: list[UpgradeOp] = Field(min_length=1)


def list_skills(ctx: Ctx, a: NoArgs) -> ToolOutput:
    rows = []
    for sk in Skill.objects.all():
        v = sk.current()
        drafts = list(sk.versions.filter(status="draft").values_list("number", flat=True))
        rows.append(
            {
                "slug": sk.slug,
                "name": sk.name,
                "use_when": sk.description,
                "current_version": v.number if v else None,
                "pending_drafts": drafts,
                "templates": [
                    {
                        "name": t["name"],
                        "description": t.get("description", ""),
                        "slots": [x["key"] for x in t.get("slots", [])],
                    }
                    for t in (v.manifest["templates"] if v else [])
                ],
                "assets": sorted(v.manifest["assets"]) if v else [],
            }
        )
    return ToolOutput(json.dumps(rows, ensure_ascii=False, indent=1) if rows else "no skills yet")


def read_skill(ctx: Ctx, a: SkillArgs) -> ToolOutput:
    try:
        v = skills.resolve(a.slug, a.version)
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    d = skills.version_dir(a.slug, v.number)
    data = {
        t["name"]: json.loads((d / "data" / f"{t['name']}.json").read_text(encoding="utf-8"))
        for t in v.manifest["templates"]
    }
    return ToolOutput(
        f"{a.slug}@{v.number}\n\n{(d / 'SKILL.md').read_text(encoding='utf-8')}\nDEFAULT DATA:\n"
        + json.dumps(data, ensure_ascii=False, indent=1)
    )


def use_template(ctx: Ctx, a: UseTemplateArgs) -> ToolOutput:
    """Skill template -> slides/main/<scene>.html, then the normal render + checks."""
    from apps.workflows.tools_slides import RenderArgs, render_slide

    try:
        v = skills.resolve(a.slug, a.version, allow_draft=a.preview)
        out = skills.instantiate(
            ctx.run_id, ctx.workspace.root, v, a.template, a.scene, data=a.data
        )
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    rendered = render_slide(ctx, RenderArgs(path=out["path"]))
    return ToolOutput(f"wrote {out['path']} from {out['skill']}\n{rendered.text}")


def create_skill_tool(ctx: Ctx, a: CreateSkillArgs) -> ToolOutput:
    """Start the skill_author workflow. The interview is validated by SkillInterview: no interview, no skill."""
    run = Run.objects.get(pk=ctx.run_id)
    missing = [s for s in a.scenes if s not in _scenes(run)]
    if missing:
        return ToolOutput(f"ERROR: unknown scenes {missing}")
    if skills.Skill.objects.filter(slug=a.slug).exists():
        return ToolOutput(f"ERROR: skill {a.slug!r} exists; use propose_skill_upgrade")
    req = {
        "source_run_id": str(ctx.run_id),
        "scenes": a.scenes,
        "slug": a.slug,
        "name": a.name,
        "description": a.description,
        "interview": a.interview.model_dump(),
    }
    job = Run.objects.create(
        workflow="skill_author", title=f"skill: {a.name}", input={"request": req}
    )
    runner.start(job.id)
    return ToolOutput(
        f"started the skill author (run {job.id}). It will rebuild each slide from a template and compare "
        "it with the original; the user approves the result in the panel (Runs)."
    )


def propose_skill_upgrade(ctx: Ctx, a: UpgradeArgs) -> ToolOutput:
    skill = Skill.objects.filter(slug=a.slug).first()
    if not skill:
        return ToolOutput(f"ERROR: unknown skill {a.slug!r}")
    ops: list[dict] = []
    root = runner.workspace_root(ctx.run_id)
    for o in a.ops:
        if o.op == "add_logo_from_asset":
            asset = Asset.objects.filter(run_id=ctx.run_id, asset_id=o.asset_id).first()
            if not asset or not o.key or not o.template:
                return ToolOutput(
                    "ERROR: add_logo_from_asset needs key, template and an asset_id from this run"
                )
            ops += [
                {
                    "op": "add_asset",
                    "key": o.key,
                    "filename": asset.path,
                    "bytes": (root / asset.path).read_bytes(),
                    "label": o.name or o.key,
                },
                {
                    "op": "append_data",
                    "template": o.template,
                    "path": o.path,
                    "value": {"key": o.key, "name": o.name or o.key},
                },
            ]
        elif o.op in ("append_data", "set_data"):
            ops.append({"op": o.op, "template": o.template, "path": o.path, "value": o.value})
        elif o.op == "remove_asset":
            ops.append({"op": "remove_asset", "key": o.key})
        else:
            ops.append({"op": "edit_template", "template": o.template, "old": o.old, "new": o.new})
    try:
        v = skills.new_version(skill, ops, a.note)
    except skills.SkillError as exc:
        return ToolOutput(f"ERROR: {exc}")
    return ToolOutput(
        f"created DRAFT {a.slug}@{v.number}: {a.note}. It changes nothing until the user approves it in the "
        f"panel (Skills). To show them first, call use_template with version={v.number} and preview=true."
    )
```

### پنل
**`apps/panel/views.py`** (بخشی از فایل)

```python
@staff
def skills_page(request):
    return render(
        request,
        "panel/skills.html",
        {"page": "skills", "items": [_skill_ctx(s) for s in Skill.objects.all()]},
    )


@staff
@require_POST
def skill_version_action(request, slug, number, action):
    version = get_object_or_404(SkillVersion, skill__slug=slug, number=number)
    error = ""
    try:
        if action not in ("approved", "rejected"):
            raise Http404
        skills.set_status(version, action)
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(version.skill, error=error))


@staff
@require_POST
def skill_logo_upload(request, slug):
    skill = get_object_or_404(Skill, slug=slug)
    f, error = request.FILES.get("file"), ""
    key, name, template = (
        request.POST.get("key", "").strip(),
        request.POST.get("name", "").strip(),
        request.POST.get("template", ""),
    )
    try:
        if not f or not re.fullmatch(r"[a-z0-9_]{1,30}", key) or not name:
            raise skills.SkillError(
                "file, a key like acme_corp (a-z 0-9 _) and a name are required"
            )
        if f.size > 5_000_000:
            raise skills.SkillError("logo is larger than 5 MB")
        ops = [
            {"op": "add_asset", "key": key, "filename": f.name, "bytes": f.read(), "label": name}
        ]
        if template:
            ops.append(
                {
                    "op": "append_data",
                    "template": template,
                    "path": "logos",
                    "value": {"key": key, "name": name},
                }
            )
        skills.new_version(skill, ops, f"logo added in the panel: {name}")
    except skills.SkillError as exc:
        error = str(exc)
    return render(request, "panel/_skill.html", _skill_ctx(skill, error=error))


@staff
def skill_file(request, slug, number, path):
    try:
        real = skills.safe_file(slug, number, path)
    except skills.SkillError as exc:
        raise Http404 from exc
    resp = FileResponse(
        open(real, "rb"),
        content_type=mimetypes.guess_type(real.name)[0] or "application/octet-stream",
    )
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = (
        "default-src 'none'; style-src 'unsafe-inline'; sandbox"  # an SVG opened directly runs nothing
    )
    return resp
```

**`apps/panel/templates/panel/skills.html`**

```html
{% extends "panel/base.html" %}
{% block title %}اسکیل‌ها{% endblock %}
{% block content %}
<div class="alert alert-info mb-4 text-sm">اسکیل = قالب و سبکی که از اسلایدهای خوب ساخته شده (قالب HTML + داده + لوگوها + نمونه‌ی مرجع). برای ساختن، در صفحه‌ی یک اجرای تمام‌شده به Orchestrator بگویید «این اسلایدها را به‌عنوان قالب ذخیره کن»؛ اول چند سؤال می‌پرسد. نسخه‌ی تاییدشده تغییر نمی‌کند؛ هر تغییر یک <b>پیش‌نویس</b> جدید است که شما تایید می‌کنید.</div>
{% for it in items %}{% include "panel/_skill.html" with sk=it.sk versions=it.versions templates=it.templates error="" %}{% empty %}<div class="opacity-70">هنوز اسکیلی نیست.</div>{% endfor %}
{% endblock %}
```

**`apps/panel/templates/panel/_skill.html`**

```html
<div id="skill-{{ sk.slug }}" class="card bg-base-100 shadow mb-4"><div class="card-body gap-3">
  <div class="flex items-baseline gap-3 flex-wrap"><h2 class="card-title">{{ sk.name }}</h2><span class="badge badge-outline ltr">{{ sk.slug }}</span></div>
  <p class="text-sm">{{ sk.description }}</p>
  {% if error %}<div class="alert alert-error text-sm">{{ error }}</div>{% endif %}
  {% for v in versions %}
  <div class="border border-base-300 rounded-box p-3 grid gap-2">
    <div class="flex items-center gap-2 flex-wrap">
      <b class="ltr">v{{ v.number }}</b>
      <span class="badge {% if v.status == 'approved' %}badge-success{% elif v.status == 'draft' %}badge-warning{% else %}badge-error{% endif %}">{{ v.status }}</span>
      <span class="text-xs opacity-70">{{ v.changelog }}</span>
      {% if v.status == 'draft' %}<span class="mr-auto"></span>
        <button class="btn btn-xs btn-success" hx-post="{% url 'panel-skill-action' sk.slug v.number 'approved' %}" hx-target="#skill-{{ sk.slug }}" hx-swap="outerHTML">تایید</button>
        <button class="btn btn-xs btn-outline" hx-post="{% url 'panel-skill-action' sk.slug v.number 'rejected' %}" hx-target="#skill-{{ sk.slug }}" hx-swap="outerHTML">رد</button>{% endif %}
    </div>
    <div class="flex gap-3 flex-wrap">
      {% for t in v.manifest.templates %}{% if t.example %}<figure><img class="h-40 rounded border" src="{% url 'panel-skill-file' sk.slug v.number t.example %}" alt="{{ t.name }}"><figcaption class="text-xs ltr">{{ t.name }}</figcaption></figure>{% endif %}{% endfor %}
      {% for key, a in v.manifest.assets.items %}<figure class="text-center"><img class="h-12 rounded border bg-white p-1" src="{% url 'panel-skill-file' sk.slug v.number a.file %}" alt="{{ a.label }}"><figcaption class="text-xs ltr">{{ key }}</figcaption></figure>{% endfor %}
    </div>
  </div>
  {% endfor %}
  <form class="grid md:grid-cols-5 gap-2 items-end" hx-post="{% url 'panel-skill-logo' sk.slug %}" hx-target="#skill-{{ sk.slug }}" hx-swap="outerHTML" hx-encoding="multipart/form-data" hx-disabled-elt="find button">
    <input type="file" name="file" accept=".svg,.png,.jpg,.jpeg,.webp" class="file-input file-input-bordered file-input-sm md:col-span-2" required>
    <input name="key" class="input input-sm input-bordered ltr" placeholder="key (acme_corp)" required>
    <input name="name" class="input input-sm input-bordered" placeholder="نام شرکت" required>
    <select name="template" class="select select-sm select-bordered ltr"><option value="">(فقط فایل)</option>{% for t in templates %}<option value="{{ t.name }}">{{ t.name }}</option>{% endfor %}</select>
    <button class="btn btn-sm btn-primary md:col-span-5">افزودن لوگو (نسخه‌ی جدید به‌صورت پیش‌نویس)</button>
  </form>
</div></div>
```

### تست‌ها
**`tests/test_skills.py`**

```python
import io
import json

import pytest
from PIL import Image

from apps.workflows import skills
from apps.workflows.models import Asset, Run, Skill
from apps.workflows.skills import SkillError

pytestmark = pytest.mark.django_db

GOOD_SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="100" height="50" fill="#f80"/></svg>'
EVIL_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10" onload="alert(1)">'
    b"<script>alert(1)</script><foreignObject><div>x</div></foreignObject>"
    b'<a href="https://evil.example"><rect width="5" height="5" onclick="x()" fill="red"/></a>'
    b'<use xlink:href="https://evil.example/x.svg#a" href="https://evil.example/y.svg"/>'
    b'<circle r="3" style="fill:url(https://evil.example/p)" fill="blue"/></svg>'
)


def png(color="red", size=(60, 30), alpha=False):
    b = io.BytesIO()
    Image.new("RGBA" if alpha else "RGB", size, color).save(b, "PNG")
    return b.getvalue()


def test_svg_sanitizer_removes_scripts_handlers_and_external_refs():
    clean = skills.sanitize_svg(EVIL_SVG).decode()
    for bad in ("script", "foreignObject", "onload", "onclick", "evil.example", "alert", "<a "):
        assert bad.lower() not in clean.lower(), bad
    assert (
        "<rect" in clean and "<circle" in clean and 'fill="blue"' in clean
    )  # <a> is unwrapped, not the logo
    import xml.etree.ElementTree as ET

    root = ET.fromstring(clean)  # the result is well-formed XML (no duplicate xmlns, etc.)
    assert root.tag.endswith("svg")
    plain = skills.sanitize_svg(
        b'<svg viewBox="0 0 4 4"><rect width="4" height="4"/></svg>'
    ).decode()
    assert plain.count("xmlns=") == 1
    assert b"<rect" in skills.sanitize_svg(GOOD_SVG)
    with pytest.raises(SkillError):
        skills.sanitize_svg(
            b'<!DOCTYPE svg [<!ENTITY x "y">]><svg xmlns="http://www.w3.org/2000/svg"/>'
        )
    with pytest.raises(SkillError):
        skills.sanitize_svg(b"<html/>")


def test_prepare_asset_normalises_rasters_and_refuses_junk():
    data, ext = skills.prepare_asset("logo.png", png(alpha=True))
    assert ext == "png"
    data, ext = skills.prepare_asset("photo.jpeg", png())
    assert ext == "jpg"
    with pytest.raises(SkillError):
        skills.prepare_asset("x.png", b"not an image")


def test_image_distance(tmp_path):
    a, b, c = tmp_path / "a.png", tmp_path / "b.png", tmp_path / "c.png"
    Image.new("RGB", (100, 130), "#222222").save(a)
    Image.new("RGB", (100, 130), "#222222").save(b)
    Image.new("RGB", (100, 130), "#dddddd").save(c)
    assert skills.image_distance(a, b) == 0
    assert skills.image_distance(a, c) > 0.5 > skills.DISTANCE_OK


TEMPLATE = """<html lang="fa" dir="rtl"><head><link rel="stylesheet" href="../../slide-kit/base.css"></head><body>
<div class="slide layout-text-center"><h1>{{ title }}</h1>
{% for l in logos %}<img class="logo" src="{{ assets|get:l.key }}" alt="{{ l.name }}">{% endfor %}</div></body></html>"""


@pytest.fixture
def skill(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v = skills.create_skill(
        "partners",
        "Partner logos",
        "Slide listing the partner companies with their logos",
        templates={
            "partners": {
                "html": TEMPLATE,
                "description": "logo grid",
                "slots": [
                    {"key": "title", "description": "slide title"},
                    {"key": "logos", "description": "list of {key,name}"},
                ],
                "data": {
                    "title": "شرکای ما",
                    "logos": [{"key": "acme", "name": "Acme"}, {"key": "beta", "name": "Beta"}],
                },
            }
        },
        assets={
            "acme": {"filename": "acme.svg", "bytes": GOOD_SVG, "label": "Acme logo"},
            "beta": {
                "filename": "beta.png",
                "bytes": png("blue", alpha=True),
                "label": "Beta logo",
            },
        },
        design={"name": "calm"},
        interview={
            "liked": "clean grid",
            "keep": ["layout", "logo sizes"],
            "vary": ["title"],
            "must_include": ["all partner logos"],
            "mode": "strict",
        },
    )
    return v


def test_create_skill_writes_the_whole_package_as_a_draft(skill):
    d = skills.version_dir("partners", 1)
    for f in [
        "SKILL.md",
        "design.json",
        "manifest.json",
        "CHANGELOG.md",
        "templates/partners.html",
        "data/partners.json",
        "assets/acme.svg",
        "assets/beta.png",
    ]:
        assert (d / f).exists(), f
    md = (d / "SKILL.md").read_text()
    assert (
        "Fixed (never change)" in md
        and "- logo sizes" in md
        and "`title` (slide title)" in md
        and "Mode: strict" in md
    )
    assert skill.status == "draft"
    with pytest.raises(SkillError, match="no approved version"):
        skills.resolve("partners")
    skills.set_status(skill, "approved")
    assert skills.resolve("partners").number == 1 and skills.resolve("partners", "v1").number == 1
    with pytest.raises(SkillError, match="already exists"):
        skills.create_skill("partners", "x", "x", templates={}, assets={}, design={}, interview={})
    with pytest.raises(SkillError, match="immutable"):
        skills.set_status(skill, "rejected")


def test_instantiate_registers_assets_so_the_normal_pipeline_works(skill, tmp_path):
    skills.set_status(skill, "approved")
    run = Run.objects.create(workflow="slides")
    root = tmp_path / "job"
    out = skills.instantiate(run.id, root, skills.resolve("partners"), "partners", "s4")
    html = (root / out["path"]).read_text()
    assert "شرکای ما" in html and html.count('class="logo"') == 2
    assert out["path"] == "slides/main/s4.html" and len(out["asset_ids"]) == 2
    ids = set(Asset.objects.filter(run=run).values_list("path", flat=True))
    assert all(p in ids or f"assets/{p.split('/')[-1]}" in ids for p in ids) and len(ids) == 2
    from apps.workflows.slide_lint import lint_slide

    assert lint_slide(html, ids) == []  # the instantiated slide passes the normal lint
    # user data overrides defaults; HTML in data is escaped (templates are auto-escaped)
    out2 = skills.instantiate(
        run.id, root, skills.resolve("partners"), "partners", "s5", data={"title": "<b>x</b>"}
    )
    assert "&lt;b&gt;x&lt;/b&gt;" in (root / out2["path"]).read_text()


def test_upgrade_adding_a_logo_changes_data_not_html_and_needs_approval(skill, tmp_path):
    skills.set_status(skill, "approved")
    sk = Skill.objects.get(slug="partners")
    v2 = skills.new_version(
        sk,
        [
            {
                "op": "add_asset",
                "key": "gamma",
                "filename": "gamma.svg",
                "bytes": GOOD_SVG,
                "label": "Gamma logo",
            },
            {
                "op": "append_data",
                "template": "partners",
                "path": "logos",
                "value": {"key": "gamma", "name": "Gamma"},
            },
        ],
        "added Gamma as a partner",
    )
    assert v2.number == 2 and v2.status == "draft" and "gamma" in v2.manifest["assets"]
    # the HTML template is byte-identical; only data + assets changed
    t1 = (skills.version_dir("partners", 1) / "templates/partners.html").read_text()
    assert t1 == (skills.version_dir("partners", 2) / "templates/partners.html").read_text()
    changelog = (skills.version_dir("partners", 2) / "CHANGELOG.md").read_text()
    assert "v1:" in changelog and "v2: added Gamma" in changelog
    # until approved, 'latest' is still v1 and v1 is untouched
    assert skills.resolve("partners").number == 1
    assert (
        "gamma"
        not in json.loads((skills.version_dir("partners", 1) / "manifest.json").read_text())[
            "assets"
        ]
    )
    with pytest.raises(SkillError, match="not approved"):
        skills.resolve("partners", 2)
    run = Run.objects.create(workflow="slides")
    old = skills.instantiate(run.id, tmp_path / "j1", skills.resolve("partners"), "partners", "a")
    assert open(tmp_path / "j1" / old["path"]).read().count('class="logo"') == 2
    skills.set_status(v2, "approved")
    new = skills.instantiate(run.id, tmp_path / "j2", skills.resolve("partners"), "partners", "a")
    assert (
        open(tmp_path / "j2" / new["path"]).read().count('class="logo"') == 3
    )  # latest follows the approval
    pinned = skills.instantiate(
        run.id, tmp_path / "j3", skills.resolve("partners", 1), "partners", "a"
    )
    assert (
        open(tmp_path / "j3" / pinned["path"]).read().count('class="logo"') == 2
    )  # pinned to v1 stays v1


def test_upgrade_ops_validate(skill):
    skills.set_status(skill, "approved")
    sk = Skill.objects.get(slug="partners")
    with pytest.raises(SkillError, match="exactly once"):
        skills.new_version(
            sk, [{"op": "edit_template", "template": "partners", "old": "NOPE", "new": "x"}], "bad"
        )
    with pytest.raises(SkillError, match="unknown op"):
        skills.new_version(sk, [{"op": "explode"}], "bad")
    with pytest.raises(SkillError):
        skills.new_version(
            sk,
            [{"op": "add_asset", "key": "evil", "filename": "e.svg", "bytes": b"<html/>"}],
            "bad",
        )
    v = skills.new_version(
        sk,
        [
            {"op": "remove_asset", "key": "beta"},
            {"op": "edit_template", "template": "partners", "old": "<h1>", "new": "<h1 class='t'>"},
        ],
        "tidy",
    )
    assert (
        "beta" not in v.manifest["assets"]
        and not (skills.version_dir("partners", v.number) / "assets/beta.png").exists()
    )
    assert (
        "class='t'"
        in (skills.version_dir("partners", v.number) / "templates/partners.html").read_text()
    )


def test_slug_and_path_safety(skill):
    with pytest.raises(SkillError):
        skills.version_dir("../etc", 1)
    with pytest.raises(SkillError):
        skills.safe_file("partners", 1, "../../../../etc/passwd")
    assert skills.safe_file("partners", 1, "SKILL.md").exists()
```

**`tests/test_skill_author.py`**

```python
import hashlib
import json
import threading
import uuid
from collections import defaultdict

import pytest
from PIL import Image
from pydantic import ValidationError

from apps.llm.types import ChatResult
from apps.workflows import runner, skill_author, skills, tools_slides
from apps.workflows.models import Asset, Run, RunEvent, Skill
from apps.workflows.render import RenderReport
from apps.workflows.skill_author import AuthorInput, LogoInput, SkillInterview

pytestmark = pytest.mark.django_db(transaction=True)

S1 = (
    '<html lang="fa" dir="rtl"><body><div class="slide"><h1>شرکای ما</h1>'
    '<img class="logo" src="../../assets/img_cafe0001.jpg"></div></body></html>'
)
GOOD_TEMPLATE = S1.replace("شرکای ما", "{{ title }}").replace(
    "../../assets/img_cafe0001.jpg", "{{ assets.img_cafe0001 }}"
)
BAD_TEMPLATE = "<html lang='fa' dir='rtl'><body><h1>{{ title }}</h1><p>no image, wrong layout</p></body></html>"


def fake_renderer(root, html_rel, out_rel, *, width, height):
    """Same HTML -> same picture; different HTML -> (almost surely) a different picture."""
    html = (root / html_rel).read_text()
    h = hashlib.sha256(html.encode()).digest()
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), (h[0], h[1], h[2])).save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


class FakeLLM:
    def __init__(self):
        self.n, self.lock, self.prompts = defaultdict(int), threading.Lock(), []

    def __call__(self, profile, messages, *, tools=None, params=None, run_id=None, agent=""):
        assert profile == "skill_author" and tools is None
        with self.lock:
            n = self.n[agent]
            self.n[agent] += 1
            self.prompts.append(
                (agent, " ".join(m["content"] for m in messages if isinstance(m["content"], str)))
            )
        if agent.endswith(
            ":s1"
        ):  # first try is wrong, the retry (after the difference is reported) is right
            tpl = BAD_TEMPLATE if n == 0 else GOOD_TEMPLATE
        else:  # s2 can never be reproduced
            tpl = BAD_TEMPLATE
        body = {
            "template_html": tpl,
            "data": {"title": "شرکای ما"},
            "description": "partner logos slide",
            "slots": [{"key": "title", "description": "slide title"}],
        }
        return ChatResult(text=json.dumps(body, ensure_ascii=False))


@pytest.fixture
def source(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    monkeypatch.setattr(runner, "_checkpointer", None)
    run = Run.objects.create(workflow="slides", status="done")
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(root, {"width": 1080, "height": 1350})
    tools_slides.write_design(
        root,
        {
            "palette": {
                "bg": "#111111",
                "fg": "#ffffff",
                "muted": "#999999",
                "accent": "#ff8800",
                "accent_2": "#00ff88",
            },
            "font_heading": "Vazirmatn",
            "font_body": "Vazirmatn",
            "font_h1": 84,
            "font_h2": 56,
            "font_body_size": 40,
            "safe": 72,
            "gap": 32,
            "radius": 28,
        },
        {"width": 1080, "height": 1350},
    )
    (root / "assets").mkdir()
    Image.new("RGB", (80, 40), "#aa8844").save(root / "assets" / "img_cafe0001.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_cafe0001",
        path="assets/img_cafe0001.jpg",
        sha256="s",
        mime="image/jpeg",
        width=80,
        height=40,
        size_bytes=1,
        source_url="http://x",
    )
    for sid in ("s1", "s2"):
        (root / "slides" / "main").mkdir(parents=True, exist_ok=True)
        (root / "slides" / "main" / f"{sid}.html").write_text(
            S1.replace("شرکای ما", f"شرکای ما {sid}") if sid == "s2" else S1
        )
        fake_renderer(
            root, f"slides/main/{sid}.html", f"renders/main/{sid}.png", width=1080, height=1350
        )
    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    monkeypatch.setattr(skill_author, "RENDERER", fake_renderer)
    return run, root, llm


def request(run, **kw):
    iv = {
        "liked": "تمیز و ساده",
        "keep": ["layout", "logo size"],
        "vary": ["title"],
        "must_include": ["logo"],
        "mode": "strict",
    }
    return {
        "source_run_id": str(run.id),
        "scenes": ["s1", "s2"],
        "slug": "partners",
        "name": "Partners",
        "description": "Slide listing partners",
        "interview": {**iv, **kw},
    }


def test_interview_must_be_done_before_a_skill_is_made():
    with pytest.raises(ValidationError, match="ask the user"):
        SkillInterview(liked="خوب بود")  # nothing about what is fixed/variable: refuse
    SkillInterview(liked="خوب بود", keep=["layout"])
    with pytest.raises(ValidationError, match="exactly one"):
        LogoInput(key="acme", name="Acme")
    with pytest.raises(ValidationError):
        LogoInput(key="Bad Key", name="x", asset_id="img_1")
    with pytest.raises(ValidationError):
        AuthorInput(
            source_run_id=uuid.uuid4(),
            scenes=["../x"],
            slug="a",
            name="n",
            description="d",
            interview={"liked": "abc", "keep": ["x"]},
        )


def test_reproduce_verify_approve_save_then_use(source, tmp_path):
    run, root, llm = source
    author = Run.objects.create(workflow="skill_author", input={"request": request(run)})
    runner.execute(author.id)
    author.refresh_from_db()
    assert author.status == "waiting_input", author.error
    ev = RunEvent.objects.filter(run=author, type="interrupt").last().payload["payload"][0]
    assert ev["kind"] == "approve_skill"
    by = {s["scene"]: s for s in ev["scenes"]}
    assert (
        by["s1"]["ok"] and by["s1"]["distance"] <= skills.DISTANCE_OK and by["s1"]["tries"] == 2
    )  # corrected after the difference
    assert (
        not by["s2"]["ok"] and by["s2"]["tries"] == skill_author.MAX_TRIES
    )  # never reproducible: flagged
    assert (
        len(ev["images"]) == 4 and ev["images"][1]["path"] == "renders/_verify/s1.png"
    )  # original vs reproduced
    tries = list(
        RunEvent.objects.filter(run=author, type="skill_try", payload__scene="s1").values_list(
            "payload__ok", flat=True
        )
    )
    assert tries == [False, True]
    # the second prompt for s1 contained the measured difference
    assert any("difference" in p and "0." in p for agent, p in llm.prompts if agent.endswith(":s1"))
    assert not Skill.objects.exists()  # nothing is saved before the user approves

    runner.execute(author.id, resume={"approved": True})
    author.refresh_from_db()
    assert author.status == "done", author.error
    assert author.output == {
        "status": "saved",
        "skill": "partners",
        "version": 1,
        "templates": ["s1"],
        "excluded": ["s2"],
    }
    v = skills.resolve("partners")
    d = skills.version_dir("partners", 1)
    assert (d / "examples" / "s1.png").exists() and "Fixed (never change)" in (
        d / "SKILL.md"
    ).read_text()
    assert (
        "logo size" in (d / "SKILL.md").read_text() and v.manifest["interview"]["mode"] == "strict"
    )

    # USING it in another run reproduces the same slide (the logo is registered like any other asset)
    new_run = Run.objects.create(workflow="slides")
    out = skills.instantiate(
        new_run.id, tmp_path / "new", v, "s1", "s9", data={"title": "شرکای جدید"}
    )
    html = (tmp_path / "new" / out["path"]).read_text()
    assert (
        "شرکای جدید" in html
        and 'class="logo"' in html
        and "{{" not in html
        and len(out["asset_ids"]) == 1
    )


def test_rejection_saves_nothing_and_logos_are_bundled(source):
    run, root, _ = source
    (root.parent.parent / "uploads").mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (50, 50), (255, 0, 0, 255)).save(root.parent.parent / "uploads" / "acme.png")
    author = Run.objects.create(
        workflow="skill_author",
        input={
            "request": request(
                run,
                logos=[
                    {"key": "acme", "name": "Acme", "upload": "acme.png"},
                    {"key": "found", "name": "Found", "asset_id": "img_cafe0001"},
                ],
            )
        },
    )
    runner.execute(author.id)
    runner.execute(author.id, resume={"approved": False, "reason": "not what I meant"})
    author.refresh_from_db()
    assert (
        author.status == "done"
        and author.output["status"] == "rejected"
        and not Skill.objects.exists()
    )

    author2 = Run.objects.create(
        workflow="skill_author",
        input={
            "request": request(
                run,
                logos=[
                    {"key": "acme", "name": "Acme", "upload": "acme.png"},
                    {"key": "found", "name": "Found", "asset_id": "img_cafe0001"},
                ],
            )
        },
    )
    runner.execute(author2.id)
    runner.execute(author2.id, resume={"approved": True})
    v = skills.resolve("partners")
    assert {"acme", "found", "img_cafe0001"} <= set(
        v.manifest["assets"]
    )  # user's logos travel with the skill
    assert (
        v.manifest["assets"]["acme"]["kind"] == "png"
        and v.manifest["assets"]["acme"]["label"] == "Acme"
    )
```

**`tests/test_chat_skills.py`**

```python
import json

import pytest
from PIL import Image
from pydantic import ValidationError

from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner, skills, tools_slides
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db

SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 50"><rect width="100" height="50" fill="#f80"/></svg>'
TEMPLATE = (
    '<html lang="fa" dir="rtl"><head><link rel="stylesheet" href="../../slide-kit/base.css"></head><body>'
    '<div class="slide layout-text-center"><h1>{{ title }}</h1>'
    '{% for l in logos %}<img class="logo" src="{{ assets|get:l.key }}" alt="{{ l.name }}">{% endfor %}</div></body></html>'
)


def renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#445566").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


@pytest.fixture
def env(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": {"canvas": {"width": 1080, "height": 1350}, "scenes": []}},
    )
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(root, {"width": 1080, "height": 1350})
    v = skills.create_skill(
        "partners",
        "Partner logos",
        "Use for a slide that lists partner companies with logos",
        templates={
            "partners": {
                "html": TEMPLATE,
                "description": "logo grid",
                "slots": [
                    {"key": "title", "description": "title"},
                    {"key": "logos", "description": "list of {key,name}"},
                ],
                "data": {"title": "شرکای ما", "logos": [{"key": "acme", "name": "Acme"}]},
            }
        },
        assets={"acme": {"filename": "acme.svg", "bytes": SVG, "label": "Acme"}},
        design={},
        interview={
            "liked": "grid",
            "keep": ["layout"],
            "vary": ["logos"],
            "must_include": [],
            "mode": "strict",
        },
    )
    skills.set_status(v, "approved")
    ctx = Ctx(
        run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {"renderer": renderer}
    )
    return run, root, ctx


def test_list_and_read_skill(env):
    run, root, ctx = env
    rows = json.loads(oc.list_skills(ctx, oc.NoArgs()).text)
    assert rows[0]["slug"] == "partners" and rows[0]["use_when"].startswith("Use for a slide")
    assert rows[0]["templates"][0]["slots"] == ["title", "logos"] and rows[0]["assets"] == ["acme"]
    txt = oc.read_skill(ctx, oc.SkillArgs(slug="partners")).text
    assert (
        "partners@1" in txt
        and "Fixed (never change)" in txt
        and "DEFAULT DATA" in txt
        and "Acme" in txt
    )
    assert oc.read_skill(ctx, oc.SkillArgs(slug="nope")).text.startswith("ERROR")
    assert oc.read_skill(ctx, oc.SkillArgs(slug="partners", version="7")).text.startswith("ERROR")


def test_use_template_builds_renders_and_the_new_slide_is_visible_to_the_orchestrator(env):
    run, root, ctx = env
    out = oc.use_template(
        ctx,
        oc.UseTemplateArgs(
            slug="partners", scene="s9", template="partners", data={"title": "همکاران"}
        ),
    )
    assert (
        "wrote slides/main/s9.html from partners@1" in out.text
        and "all automatic checks passed" in out.text
    )
    assert (root / "renders/main/s9.png").exists() and "همکاران" in (
        root / "slides/main/s9.html"
    ).read_text()
    assert "s9 [extra]" in oc.list_slides(ctx, oc.NoArgs()).text  # not in the scenario, still known
    card = json.loads(oc.slide_card(ctx, oc.SceneArgs(scene="s9")).text)
    assert card["assets_used"][0]["caption"] == "Acme" and card["status"] == "ok"
    assert oc.use_template(
        ctx, oc.UseTemplateArgs(slug="partners", scene="s9", template="missing")
    ).text.startswith("ERROR")


def test_creating_a_skill_requires_the_interview(env, monkeypatch):
    run, root, ctx = env
    started = []
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: started.append(rid))
    with pytest.raises(ValidationError):  # no interview at all
        oc.CreateSkillArgs(scenes=["s1"], slug="x", name="X", description="d")
    with pytest.raises(ValidationError, match="ask the user"):  # interview without keep/vary
        oc.CreateSkillArgs(
            scenes=["s1"], slug="x", name="X", description="d", interview={"liked": "قشنگ بود"}
        )
    args = oc.CreateSkillArgs(
        scenes=["s9"],
        slug="new-style",
        name="New",
        description="d",
        interview={"liked": "ساده و تمیز", "keep": ["colors"], "vary": ["text"]},
    )
    oc.use_template(
        ctx, oc.UseTemplateArgs(slug="partners", scene="s9", template="partners")
    )  # make s9 exist
    out = oc.create_skill_tool(ctx, args)
    job = Run.objects.get(workflow="skill_author")
    assert "started the skill author" in out.text and started == [job.id]
    req = job.input["request"]
    assert (
        req["source_run_id"] == str(run.id)
        and req["scenes"] == ["s9"]
        and req["interview"]["keep"] == ["colors"]
    )
    assert oc.create_skill_tool(
        ctx,
        oc.CreateSkillArgs(
            scenes=["zz"],
            slug="q",
            name="Q",
            description="d",
            interview=args.interview.model_dump(),
        ),
    ).text.startswith("ERROR: unknown scenes")
    assert oc.create_skill_tool(
        ctx,
        oc.CreateSkillArgs(
            scenes=["s9"],
            slug="partners",
            name="P",
            description="d",
            interview=args.interview.model_dump(),
        ),
    ).text.startswith("ERROR: skill 'partners' exists")


def test_upgrade_adds_a_logo_as_a_draft_and_can_be_previewed_before_approval(env):
    run, root, ctx = env
    (root / "assets").mkdir(exist_ok=True)
    Image.new("RGBA", (60, 30), (0, 128, 255, 255)).save(
        root / "assets" / "img_beefbeef.png"
    )  # e.g. found by the image finder
    Asset.objects.create(
        run=run,
        asset_id="img_beefbeef",
        path="assets/img_beefbeef.png",
        sha256="s",
        mime="image/png",
        width=60,
        height=30,
        size_bytes=1,
        source_url="http://x",
    )
    out = oc.propose_skill_upgrade(
        ctx,
        oc.UpgradeArgs(
            slug="partners",
            note="added Gamma as a partner",
            ops=[
                {
                    "op": "add_logo_from_asset",
                    "key": "gamma",
                    "name": "Gamma",
                    "asset_id": "img_beefbeef",
                    "template": "partners",
                }
            ],
        ),
    )
    assert "created DRAFT partners@2" in out.text
    assert skills.resolve("partners").number == 1  # nothing changes for real work until approval
    assert oc.use_template(
        ctx, oc.UseTemplateArgs(slug="partners", scene="p1", template="partners", version="2")
    ).text.startswith("ERROR")
    prev = oc.use_template(
        ctx,
        oc.UseTemplateArgs(
            slug="partners", scene="p1", template="partners", version="2", preview=True
        ),
    )
    assert (
        "partners@2" in prev.text
        and (root / "slides/main/p1.html").read_text().count('class="logo"') == 2
    )
    assert oc.propose_skill_upgrade(
        ctx,
        oc.UpgradeArgs(
            slug="partners",
            note="x",
            ops=[
                {
                    "op": "add_logo_from_asset",
                    "key": "k",
                    "asset_id": "img_nope",
                    "template": "partners",
                }
            ],
        ),
    ).text.startswith("ERROR")
    assert oc.propose_skill_upgrade(
        ctx, oc.UpgradeArgs(slug="zzz", note="x", ops=[{"op": "remove_asset", "key": "k"}])
    ).text.startswith("ERROR: unknown skill")
```

## معیار پذیرش
- [ ] سه فایل تست بالا و تست‌های پنل اسکیل در `test_panel_htmx.py` سبز.
- [ ] **روی ماشین خودت (Chromium + مدل واقعی):** از یک اسلاید خوب اسکیل بساز؛ «اصلی» و «بازتولیدشده» در صفحه‌ی تایید نزدیک باشند (فاصله ≤ ۰٫۰۲)؛ بعد با `use_template` یک اسلاید جدید با متن دیگر بساز و ظاهرش هم‌سبک باشد. آستانه‌ی ۰٫۰۲ را روی نمونه‌های واقعی خودت تنظیم کن.
- [ ] **روی ماشین خودت:** یک لوگوی جدید از پنل اضافه کن؛ draft ساخته شود، پیش‌نمایش درست باشد، بعد از تایید `latest` عوض شود و پروژه‌ی پین‌شده به v1 همان بماند.

## دام‌ها
- مقایسه‌ی پیکسلی به رندر قطعی نیاز دارد (CDN با نسخه‌ی pin‌شده + کش، وزیرمتن محلی)؛ وگرنه فاصله‌ی کاذب می‌دهد.
- اسلایدی که به محتوای خاص چسبیده باشد قالب خوبی نمی‌شود؛ مصاحبه (متغیر/ثابت) برای همین است. قالب‌های بیش‌ازحد مشابه انتخاب را سخت می‌کنند: `description` هر اسکیل را دقیق بنویس («چه موقع استفاده شود»).
- عکس JPEG داخل اسکیل دوباره‌کدگذاری می‌شود (کیفیت ۹۰)؛ لوگوی PNG بدون افت می‌ماند و SVG فقط پاک‌سازی می‌شود.
- مصاحبه یک رفتار prompt است، ولی **ساخت بدون مصاحبه را اعتبارسنجی pydantic رد می‌کند.**
