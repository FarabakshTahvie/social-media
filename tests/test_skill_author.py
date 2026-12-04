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

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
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
