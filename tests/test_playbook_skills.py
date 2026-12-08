"""Tests for phase 16: manual playbook skills, per-agent bindings, run snapshots, skill_* tools, and panel UI."""

import io
import json
import threading
import zipfile
from collections import defaultdict

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.services import clients
from apps.workflows import (
    image_finder,
    runner,
    skill_author,
    skill_runtime,
    skills,
    tools_slides,
)
from apps.workflows import (
    orchestrator_chat as oc,
)
from apps.workflows.agent_loop import Ctx
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Run, Skill, SkillBinding
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db(transaction=True)
HX = {"HTTP_HX_REQUEST": "true"}

UNSLOP_MD = (
    "---\n"
    "name: unslop\n"
    "description: Avoid generic AI aesthetics and follow bold typography and layout discipline.\n"
    "license: MIT\n"
    "---\n\n"
    "# Unslop Playbook\n\n"
    "Use sharp contrast and deliberate negative space.\n"
    "Always inspect references/tokens.md before styling.\n"
)


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _png_bytes(color="red", size=(40, 40)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


def _webp_bytes():
    b = io.BytesIO()
    Image.new("RGB", (32, 32), "#225588").save(b, "WEBP")
    return b.getvalue()


def _reply(text="", calls=None):
    am = {"role": "assistant", "content": text or None}
    if calls:
        am["tool_calls"] = [
            {
                "id": c.id,
                "type": "function",
                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
            }
            for c in calls
        ]
    return ChatResult(
        text=text,
        tool_calls=calls or [],
        usage=Usage(input_tokens=10, output_tokens=5),
        assistant_message=am,
    )


def _fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#334455").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "sha", issues=[])


@pytest.fixture
def c(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))
    call_command("seed_models")
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


@pytest.fixture
def e2e(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))
    call_command("seed_models")

    scenario = {
        "title": "تایپوگرافی مدرن",
        "language": "fa",
        "canvas": {"width": 1080, "height": 1350},
        "scenes": [
            {"id": "s1", "role": "hook", "title": "شروع", "text": "تیتر کوتاه"},
            {"id": "s2", "role": "cta", "title": "پایان", "text": "ادامه بده"},
        ],
        "asset_needs": [],
    }
    brief = {
        "topic": "تایپوگرافی مدرن",
        "key_points": ["کنتراست بالا"],
        "facts": [{"text": "فضای منفی مهم است", "source_url": "http://src"}],
        "sources": ["http://src"],
    }

    class FakeLLM:
        def __init__(self):
            self.n, self.lock = defaultdict(int), threading.Lock()
            self.calls = []  # (profile, agent, system, messages)
            self.tools_seen = {}  # agent -> list[str]
            self.read_ref_output = None

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
                self.calls.append((profile, agent, messages[0]["content"], messages))
                if tools is not None:
                    self.tools_seen[agent] = [t["function"]["name"] for t in tools]
            last = messages[-1]["content"]
            if tools is None:
                if "ResearchBrief" in last:
                    return _reply(json.dumps(brief, ensure_ascii=False))
                if "ScenarioPackage" in last:
                    return _reply(json.dumps(scenario, ensure_ascii=False))
                if "QueryPlan" in last:
                    return _reply(json.dumps({"queries": ["q"]}))
                if "Pick" in last:
                    return _reply(json.dumps({"best": 1, "reason": "ok"}))
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "research":
                return _reply("notes with source http://src")
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0 and sid == "s1" and "skill_read" in (self.tools_seen.get(agent) or []):
                    return _reply(
                        calls=[
                            ToolCall(
                                "sr1",
                                "skill_read",
                                {"slug": "unslop", "path": "references/tokens.md"},
                            )
                        ]
                    )
                if n == 1 and sid == "s1" and messages[-1].get("role") == "tool":
                    self.read_ref_output = messages[-1]["content"]
                    html = (
                        '<html lang="fa" dir="rtl"><head><link rel="stylesheet" '
                        'href="../../slide-kit/base.css"></head><body><h1>s1</h1></body></html>'
                    )
                    return _reply(
                        calls=[
                            ToolCall(
                                "b1",
                                "fs_write",
                                {"path": f"slides/main/{sid}.html", "content": html},
                            )
                        ]
                    )
                if (n == 0 and sid != "s1") or (
                    n == 0 and "skill_read" not in (self.tools_seen.get(agent) or [])
                ):
                    html = (
                        '<html lang="fa" dir="rtl"><head><link rel="stylesheet" '
                        'href="../../slide-kit/base.css"></head><body><h1>slide</h1></body></html>'
                    )
                    return _reply(
                        calls=[
                            ToolCall(
                                "b1",
                                "fs_write",
                                {"path": f"slides/main/{sid}.html", "content": html},
                            )
                        ]
                    )
                if (
                    (sid == "s1" and n == 2)
                    or (sid != "s1" and n == 1)
                    or ("skill_read" not in (self.tools_seen.get(agent) or []) and n == 1)
                ):
                    return _reply(
                        calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                    )
                return _reply(f"slides/main/{sid}.html")
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    monkeypatch.setattr(clients, "tavily_search", lambda q, max_results=5, **kw: [])
    monkeypatch.setattr(slides_graph, "RENDERER", _fake_renderer)
    monkeypatch.setattr(image_finder, "register_image", lambda *a, **kw: None)
    return llm


def test_unslop_like_package_is_ingested_as_draft_and_scripts_are_skipped(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    z = make_zip(
        {
            "SKILL.md": UNSLOP_MD.encode(),
            "references/tokens.md": b"# Tokens\n--accent: #ff5500;\n",
            "references/refs/a.webp": _webp_bytes(),
            "scripts/story.mjs": b"console.log('should not run');",
            "assets/logo.svg": b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>x()</script><rect width="10" height="10"/></svg>',
        }
    )
    v, manifest = skills.ingest_playbook("unslop.zip", z)
    assert v.status == "draft" and v.number == 1
    assert v.skill.kind == Skill.Kind.PLAYBOOK and v.skill.source == "uploaded"
    kept_paths = [f["path"] for f in manifest["files"]]
    assert "SKILL.md" in kept_paths
    assert "references/tokens.md" in kept_paths
    assert "references/refs/a.webp" in kept_paths
    assert "assets/logo.svg" in kept_paths
    assert "scripts/story.mjs" not in kept_paths
    assert any("scripts/story.mjs" in s for s in manifest["skipped"])
    d = skills.version_dir("unslop", 1)
    assert not (d / "scripts").exists()
    assert b"<script" not in (d / "assets/logo.svg").read_bytes()
    assert manifest["approx_tokens"] > 0


def test_zip_slip_and_absolute_paths_are_rejected(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with pytest.raises(skills.SkillError, match="مسیر نامعتبر"):
        skills.ingest_playbook(
            "bad.zip", make_zip({"../../etc/passwd": b"root", "SKILL.md": UNSLOP_MD.encode()})
        )
    with pytest.raises(skills.SkillError, match="مسیر نامعتبر"):
        skills.ingest_playbook(
            "abs.zip", make_zip({"/etc/passwd": b"root", "SKILL.md": UNSLOP_MD.encode()})
        )
    assert not Skill.objects.exists()


def test_missing_or_bad_frontmatter_is_rejected_with_a_clear_message(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with pytest.raises(skills.SkillError, match="SKILL.md"):
        skills.ingest_playbook("no_skill.zip", make_zip({"readme.md": b"hi"}))
    with pytest.raises(skills.SkillError, match="front-matter"):
        skills.ingest_playbook("SKILL.md", b"# No frontmatter here\n")
    with pytest.raises(skills.SkillError, match="name و description"):
        skills.ingest_playbook("SKILL.md", b"---\nname: ok\n---\nbody\n")
    with pytest.raises(skills.SkillError, match="حروف کوچک"):
        skills.ingest_playbook("SKILL.md", b"---\nname: Bad Slug!\ndescription: x\n---\nbody\n")


def test_top_level_folder_is_stripped(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    z = make_zip(
        {
            "__MACOSX/._SKILL.md": b"junk",
            "unslop-main/SKILL.md": UNSLOP_MD.encode(),
            "unslop-main/references/guide.md": b"# Guide\n",
        }
    )
    v, manifest = skills.ingest_playbook("unslop-main.zip", z)
    paths = [f["path"] for f in manifest["files"]]
    assert paths == ["SKILL.md", "references/guide.md"]
    assert (skills.version_dir("unslop", 1) / "SKILL.md").exists()


def test_new_upload_of_same_slug_makes_next_draft_and_does_not_touch_approved(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v1, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v1, "approved")
    updated = UNSLOP_MD + "\nNew v2 rule.\n"
    v2, _ = skills.ingest_playbook("SKILL.md", updated.encode())
    assert v2.number == 2 and v2.status == "draft"
    assert skills.resolve("unslop").number == 1
    assert "New v2 rule" not in (skills.version_dir("unslop", 1) / "SKILL.md").read_text()
    assert "New v2 rule" in (skills.version_dir("unslop", 2) / "SKILL.md").read_text()


def test_template_skill_name_collision_is_rejected(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    skills.create_skill(
        "unslop",
        "Unslop Template",
        "template",
        templates={},
        assets={},
        design={},
        interview={"liked": "x", "keep": ["a"]},
    )
    with pytest.raises(skills.SkillError, match="قالبی"):
        skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    # Also ensure new_version/propose_skill_upgrade reject playbooks cleanly
    pb_md = UNSLOP_MD.replace("name: unslop", "name: my-guide")
    v, _ = skills.ingest_playbook("SKILL.md", pb_md.encode())
    with pytest.raises(skills.SkillError, match="دوباره آپلود"):
        skills.new_version(v.skill, [], "x")


def test_existing_chat_tools_do_not_crash_with_a_playbook_present(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v, "approved")
    run = Run.objects.create(workflow="slides", status="done", output={"scenario": {"scenes": []}})
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(root, {"width": 1080, "height": 1350})
    ctx = Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {})
    assert oc.list_skills(ctx, oc.NoArgs()).text == "no skills yet"
    assert "راهنماست" in oc.read_skill(ctx, oc.SkillArgs(slug="unslop")).text
    assert (
        "راهنماست"
        in oc.use_template(ctx, oc.UseTemplateArgs(slug="unslop", scene="s1", template="x")).text
    )


def test_snapshot_only_contains_enabled_bindings_with_an_approved_version(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v1, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    SkillBinding.objects.create(skill=v1.skill, agent="builder", delivery="index", enabled=True)
    # Still draft -> excluded from snapshot
    assert skill_runtime.snapshot() == []
    skills.set_status(v1, "approved")
    assert skill_runtime.snapshot() == [
        {"slug": "unslop", "version": 1, "agent": "builder", "delivery": "index"}
    ]
    # Disabled binding or disabled skill -> excluded
    SkillBinding.objects.filter(skill=v1.skill).update(enabled=False)
    assert skill_runtime.snapshot() == []
    SkillBinding.objects.filter(skill=v1.skill).update(enabled=True)
    Skill.objects.filter(pk=v1.skill.pk).update(is_enabled=False)
    assert skill_runtime.snapshot() == []
    Skill.objects.filter(pk=v1.skill.pk).update(is_enabled=True)
    assert skill_runtime.snapshot(selected=["other"]) == []
    assert len(skill_runtime.snapshot(selected=["unslop"])) == 1


def test_default_is_no_binding(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v, "approved")
    assert SkillBinding.objects.count() == 0
    assert skill_runtime.snapshot() == []


def test_bundle_inline_for_no_tool_role_and_index_for_tool_role(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v, "approved")
    # Even if delivery is accidentally "index" for a no-tool role, bundle delivers inline + no tools
    SkillBinding.objects.create(skill=v.skill, agent="scenario", delivery="index", enabled=True)
    SkillBinding.objects.create(skill=v.skill, agent="builder", delivery="index", enabled=True)
    run = Run.objects.create(workflow="slides", skills=skill_runtime.snapshot())

    b_scen = skill_runtime.for_run(run.id, "scenario")
    assert b_scen.tools == []
    assert "Use sharp contrast" in b_scen.system
    assert b_scen.allowed == {"unslop": 1}

    b_build = skill_runtime.for_run(run.id, "builder")
    assert [t.name for t in b_build.tools] == ["skill_list", "skill_read", "skill_view_image"]
    assert "Use sharp contrast" not in b_build.system
    assert "skill_read" in b_build.system and "`unslop`" in b_build.system
    assert b_build.allowed == {"unslop": 1}


def test_bundle_is_frozen_by_run_snapshot_even_if_binding_changes_later(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    v1, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v1, "approved")
    SkillBinding.objects.create(skill=v1.skill, agent="scenario", delivery="inline", enabled=True)
    run = Run.objects.create(workflow="slides", skills=skill_runtime.snapshot())

    # Upload & approve v2, then disable binding altogether
    v2, _ = skills.ingest_playbook("SKILL.md", (UNSLOP_MD + "\nV2 ONLY\n").encode())
    skills.set_status(v2, "approved")
    SkillBinding.objects.filter(skill=v1.skill).update(enabled=False)

    b = skill_runtime.for_run(run.id, "scenario")
    assert b.allowed == {"unslop": 1}
    assert "Use sharp contrast" in b.system
    assert "V2 ONLY" not in b.system


def test_skill_tools_only_see_the_agents_own_skills_and_block_traversal(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    z = make_zip(
        {
            "SKILL.md": UNSLOP_MD.encode(),
            "references/tokens.md": b"line one\nline two\n",
            "references/shot.png": _png_bytes(),
        }
    )
    v, _ = skills.ingest_playbook("unslop.zip", z)
    skills.set_status(v, "approved")
    v_other, _ = skills.ingest_playbook(
        "SKILL.md", UNSLOP_MD.replace("name: unslop", "name: secret-skill").encode()
    )
    skills.set_status(v_other, "approved")

    ctx = Ctx(
        "r1",
        "builder:s1",
        Workspace(tmp_path / "job", SCOPES["builder"]),
        {"skills": {"unslop": 1}},
    )
    with pytest.raises(WorkspaceError, match="not available"):
        skill_runtime.skill_list(ctx, skill_runtime.SkillListArgs(slug="secret-skill"))
    with pytest.raises(WorkspaceError, match="not found"):
        skill_runtime.skill_read(
            ctx, skill_runtime.SkillReadArgs(slug="unslop", path="../../etc/passwd")
        )
    with pytest.raises(WorkspaceError, match="not a text file"):
        skill_runtime.skill_read(
            ctx, skill_runtime.SkillReadArgs(slug="unslop", path="references/shot.png")
        )
    img_out = skill_runtime.skill_view_image(
        ctx, skill_runtime.SkillImageArgs(slug="unslop", path="references/shot.png")
    )
    assert len(img_out.images) == 1 and img_out.images[0].name == "shot.png"


def test_skill_read_is_text_only_and_line_numbered(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    z = make_zip({"SKILL.md": UNSLOP_MD.encode(), "references/tokens.md": b"alpha\nbeta\ngamma\n"})
    v, _ = skills.ingest_playbook("unslop.zip", z)
    skills.set_status(v, "approved")
    ctx = Ctx(
        "r1",
        "builder:s1",
        Workspace(tmp_path / "job", SCOPES["builder"]),
        {"skills": {"unslop": 1}},
    )
    out = skill_runtime.skill_read(
        ctx, skill_runtime.SkillReadArgs(slug="unslop", path="references/tokens.md", start=2, end=3)
    ).text
    assert "   2 | beta" in out and "   3 | gamma" in out and "alpha" not in out


def test_scenario_system_prompt_contains_inline_skill_text(e2e):
    llm = e2e
    v, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v, "approved")
    SkillBinding.objects.create(skill=v.skill, agent="scenario", delivery="inline", enabled=True)

    run = Run.objects.create(
        workflow="slides", input={"topic": "x"}, skills=skill_runtime.snapshot()
    )
    runner.execute(run.id)
    orch_systems = [sys for _p, ag, sys, _m in llm.calls if ag == "orchestrator"]
    assert orch_systems and "Use sharp contrast" in orch_systems[0]
    assert "autonomous step in a pipeline" in orch_systems[0]


def test_builder_gets_skill_tools_and_can_read_a_reference(e2e):
    llm = e2e
    z = make_zip(
        {
            "SKILL.md": UNSLOP_MD.encode(),
            "references/tokens.md": b"--brand-ink: #101010;\n--brand-paper: #faf9f6;\n",
        }
    )
    v, _ = skills.ingest_playbook("unslop.zip", z)
    skills.set_status(v, "approved")
    SkillBinding.objects.create(skill=v.skill, agent="builder", delivery="index", enabled=True)

    run = Run.objects.create(
        workflow="slides", input={"topic": "x"}, skills=skill_runtime.snapshot()
    )
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert "skill_read" in llm.tools_seen.get("builder:s1", [])
    assert "--brand-ink: #101010" in (llm.read_ref_output or "")
    # Research wasn't bound, so it does NOT get skill_tools
    assert "skill_read" not in llm.tools_seen.get("research", [])


def test_orchestrator_chat_and_delegate_edit_and_skill_author_receive_bound_skills(
    settings, tmp_path, monkeypatch
):
    settings.MEDIA_ROOT = tmp_path
    z = make_zip({"SKILL.md": UNSLOP_MD.encode(), "references/tokens.md": b"--accent: #123;\n"})
    v, _ = skills.ingest_playbook("unslop.zip", z)
    skills.set_status(v, "approved")
    SkillBinding.objects.create(
        skill=v.skill, agent="orchestrator_chat", delivery="index", enabled=True
    )
    SkillBinding.objects.create(skill=v.skill, agent="editor", delivery="index", enabled=True)
    SkillBinding.objects.create(
        skill=v.skill, agent="skill_author", delivery="inline", enabled=True
    )

    run = Run.objects.create(
        workflow="slides",
        status="done",
        skills=skill_runtime.snapshot(),
        output={
            "scenario": {
                "canvas": {"width": 1080, "height": 1350},
                "scenes": [{"id": "s1", "role": "hook", "title": "t", "text": "b"}],
                "design": {},
            }
        },
    )
    root = runner.workspace_root(run.id)
    tools_slides.init_workspace(root, {"width": 1080, "height": 1350})
    (root / "slides/main").mkdir(parents=True, exist_ok=True)
    (root / "slides/main/s1.html").write_text(
        '<html lang="fa" dir="rtl"><body><h1>hi</h1></body></html>'
    )
    (root / "renders/main").mkdir(parents=True, exist_ok=True)
    _fake_renderer(root, "slides/main/s1.html", "renders/main/s1.png", width=1080, height=1350)

    seen = []

    def fake_gen(profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""):
        seen.append((agent, messages[0]["content"], [t["function"]["name"] for t in (tools or [])]))
        if agent == "orchestrator" and len([x for x in seen if x[0] == "orchestrator"]) == 1:
            return _reply(
                calls=[ToolCall("e1", "delegate_edit", {"scene": "s1", "instruction": "تغییر بده"})]
            )
        return _reply("انجام شد")

    monkeypatch.setattr("apps.llm.router.generate", fake_gen)
    reply = oc.run_turn(run.id, "ویرایش کن", renderer=_fake_renderer, generate=fake_gen)
    assert reply == "انجام شد"
    orch_entry = next(x for x in seen if x[0] == "orchestrator")
    edit_entry = next(x for x in seen if x[0] == "editor:s1")
    assert "skill_read" in orch_entry[2] and "`unslop`" in orch_entry[1]
    assert "skill_read" in edit_entry[2] and "`unslop`" in edit_entry[1]

    # skill_author inherits run.skills and receives inline skill text
    sa_seen = []
    monkeypatch.setattr(runner, "start", lambda *a, **kw: None)
    oc.create_skill_tool(
        Ctx(run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {}),
        oc.CreateSkillArgs(
            scenes=["s1"],
            slug="copied-style",
            name="Copied",
            description="d",
            interview={"liked": "good", "keep": ["layout"], "vary": ["title"]},
        ),
    )
    job = Run.objects.get(workflow="skill_author")
    assert job.skills == run.skills

    def fake_sa(profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""):
        sa_seen.append(messages[0]["content"])
        return ChatResult(
            text=json.dumps(
                {
                    "template_html": "<h1>{{ t }}</h1>",
                    "data": {"t": "hi"},
                    "slots": [],
                    "description": "d",
                }
            )
        )

    skill_author.draft_for(
        {"scene": "s1", "html": "<h1>hi</h1>", "png": "renders/main/s1.png", "assets": {}},
        {
            "source_run_id": str(run.id),
            "interview": {
                "vary": ["t"],
                "keep": ["h1"],
                "must_include": [],
                "mode": "strict",
                "notes": "",
            },
        },
        job.id,
        {"width": 1080, "height": 1350},
        renderer=_fake_renderer,
        generate=fake_sa,
    )
    assert sa_seen and "Use sharp contrast" in sa_seen[0]


def test_matrix_toggle_and_delivery_persist(c):
    v, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v, "approved")

    r = c.post(
        "/panel/skills/unslop/bind/",
        {"agent": "builder", "enabled": "1", "delivery": "inline"},
        **HX,
    )
    assert r.status_code == 200
    b = SkillBinding.objects.get(skill=v.skill, agent="builder")
    assert b.enabled is True and b.delivery == "inline"

    # For a no-tool role, delivery is forced to inline
    r2 = c.post(
        "/panel/skills/unslop/bind/",
        {"agent": "scenario", "enabled": "1", "delivery": "index"},
        **HX,
    )
    assert r2.status_code == 200
    b_scen = SkillBinding.objects.get(skill=v.skill, agent="scenario")
    assert b_scen.enabled is True and b_scen.delivery == "inline"

    # Unchecked checkbox omits 'enabled' -> disables binding
    r3 = c.post(
        "/panel/skills/unslop/bind/",
        {"agent": "builder", "delivery": "index"},
        **HX,
    )
    assert r3.status_code == 200
    b.refresh_from_db()
    assert b.enabled is False and b.delivery == "index"

    # Matrix endpoint renders فارسی role labels
    mat = c.get("/panel/skills/matrix/", **HX).content.decode()
    assert "پژوهشگر" in mat and "سازنده‌ی اسلاید" in mat


def test_upload_view_returns_draft_card_and_toast_on_error(c):
    z = make_zip(
        {
            "SKILL.md": UNSLOP_MD.encode(),
            "references/tokens.md": b"# Tokens",
            "scripts/story.mjs": b"console.log(1)",
        }
    )
    r = c.post(
        "/panel/skills/upload/",
        {"file": SimpleUploadedFile("unslop.zip", z, content_type="application/zip")},
        **HX,
    )
    assert r.status_code == 200
    html = r.content.decode()
    assert "unslop" in html and "پیش‌نویس" in html and "scripts/story.mjs" in html
    assert "HX-Trigger" in r and "toast" in r["HX-Trigger"]

    # File modal renders markdown in data-md
    modal = c.get("/panel/skills/unslop/v1/files/references/tokens.md?modal=1", **HX)
    assert modal.status_code == 200 and "data-md" in modal.content.decode()

    # Delete draft version
    d = c.post("/panel/skills/unslop/v1/delete/", **HX)
    assert d.status_code == 200 and not Skill.objects.filter(slug="unslop").exists()

    # Error returns 422 + toast
    bad = c.post(
        "/panel/skills/upload/",
        {"file": SimpleUploadedFile("bad.md", b"no frontmatter")},
        **HX,
    )
    assert bad.status_code == 422 and "toast" in bad["HX-Trigger"]


def test_studio_shows_active_playbooks_and_run_new_snapshots_selection(c):
    v1, _ = skills.ingest_playbook("SKILL.md", UNSLOP_MD.encode())
    skills.set_status(v1, "approved")
    v2, _ = skills.ingest_playbook(
        "SKILL.md", UNSLOP_MD.replace("name: unslop", "name: copy-guide").encode()
    )
    skills.set_status(v2, "approved")
    SkillBinding.objects.create(skill=v1.skill, agent="builder", delivery="index", enabled=True)
    SkillBinding.objects.create(skill=v2.skill, agent="scenario", delivery="inline", enabled=True)

    page = c.get("/panel/").content.decode()
    assert "اسکیل‌های این اجرا" in page and "unslop" in page and "copy-guide" in page

    # User unchecks copy-guide and runs only with unslop
    r = c.post(
        "/panel/new/",
        {"mode": "topic", "topic": "تست", "skill_present": "1", "skill": ["unslop"]},
        **HX,
    )
    assert r.status_code == 204
    run = Run.objects.get()
    assert run.skills == [{"slug": "unslop", "version": 1, "agent": "builder", "delivery": "index"}]
