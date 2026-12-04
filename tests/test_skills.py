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
