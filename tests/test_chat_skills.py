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
