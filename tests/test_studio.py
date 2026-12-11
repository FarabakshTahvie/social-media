"""Tests for phase 14: studio, uploads, transcript/text source, user assets, gallery, download, and scenario form."""

import io
import json
import re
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
from apps.workflows import image_finder, orchestrate, runner, tools_inputs
from apps.workflows import orchestrator_chat as oc
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Asset, Run, Upload
from apps.workflows.render import RenderReport
from apps.workflows.transcript import Segment, TranscriptDoc

pytestmark = pytest.mark.django_db(transaction=True)
HX = {"HTTP_HX_REQUEST": "true"}

BRIEF = {
    "topic": "برج میلاد",
    "key_points": ["بلندترین برج ایران"],
    "facts": [{"text": "۴۳۵ متر", "source_url": ""}],
    "sources": [],
}

SCENARIO = {
    "title": "برج میلاد",
    "language": "fa",
    "canvas": {"width": 1080, "height": 1350},
    "design": {
        "name": "default",
        "palette": {
            "bg": "#0f172a",
            "fg": "#f8fafc",
            "muted": "#94a3b8",
            "accent": "#38bdf8",
            "accent_2": "#a78bfa",
        },
        "font_heading": "Vazirmatn",
        "font_body": "Vazirmatn",
        "font_h1": 84,
        "font_h2": 56,
        "font_body_size": 40,
        "safe": 72,
        "gap": 32,
        "radius": 28,
        "layouts": {
            "hook": "hero-top",
            "body": "text-center",
            "data": "split",
            "quote": "quote",
            "cta": "cta",
        },
        "logo_asset_ids": [],
        "notes": "آرام و مرتب",
    },
    "scenes": [
        {"id": "s1", "role": "hook", "title": "برج میلاد", "text": "نماد تهران"},
        {"id": "s2", "role": "body", "title": "ارتفاع", "text": "۴۳۵ متر ارتفاع"},
        {"id": "s3", "role": "cta", "title": "پایان", "text": "بیشتر بخوانید"},
    ],
    "asset_needs": [
        {"scene_id": "s1", "query": "برج میلاد تهران", "purpose": "hero"},
        {"scene_id": "s2", "query": "نمای شب برج", "purpose": "inline"},
    ],
}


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
def c(settings, tmp_path, monkeypatch, e2e):
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


@pytest.fixture
def e2e(settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    settings.QA_ENABLED = False
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(runner, "start", lambda rid, resume=None: runner.execute(rid, resume))
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: oc.run_turn(
            rid, text, user_message_id=user_message_id
        ),
    )
    call_command("seed_models")

    state = {"scenario_override": None, "planned": False, "asked": False}

    class FakeLLM:
        def __init__(self):
            self.n, self.lock, self.log = defaultdict(int), threading.Lock(), []

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
                self.log.append((profile, agent, [m.get("content") for m in messages]))
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    sc = (
                        state["scenario_override"](messages)
                        if state["scenario_override"]
                        else SCENARIO
                    )
                    return _reply(json.dumps(sc, ensure_ascii=False))
                if "QueryPlan" in last:
                    return _reply(json.dumps({"queries": ["Milad Tower"]}))
                if "Pick" in last:
                    return _reply(json.dumps({"best": 1, "reason": "clear"}))
                if "QAReport" in last:
                    return _reply(json.dumps({"consistent": True, "findings": [], "summary": "ok"}))
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator":
                if n == 0:
                    m = re.search(r"id=([0-9a-f-]+)\s+kind=audio", last)
                    if m:
                        return _reply(
                            calls=[ToolCall("p1", "transcribe_audio", {"id": m.group(1)})]
                        )
                if not state.get("planned"):
                    state["planned"] = True
                    sc = (
                        state["scenario_override"](messages)
                        if state["scenario_override"]
                        else SCENARIO
                    )
                    return _reply(calls=[ToolCall("p2", "set_plan", sc)])
                if not state.get("asked"):
                    state["asked"] = True
                    return _reply(
                        calls=[ToolCall("p3", "request_approval", {"message": "طرح آماده است."})]
                    )
                return _reply("طرح آماده است؛ در کارت بررسی کن.")
            if agent == "research":
                return (
                    _reply(calls=[ToolCall("r1", "web_search", {"query": "برج میلاد"})])
                    if n == 0
                    else _reply("notes")
                )
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    task = messages[1]["content"]
                    img = re.search(r"(img_\w+)", task)
                    body = f'<img src="../../assets/{img.group(1)}.jpg">' if img else ""
                    html = (
                        '<html lang="fa" dir="rtl"><head><link rel="stylesheet" '
                        f'href="../../slide-kit/base.css"></head><body>{body}<h1>{sid}</h1></body></html>'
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
                if n == 1:
                    return _reply(
                        calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                    )
                return _reply(f"slides/main/{sid}.html")
            if agent == "orchestrator:review":
                return _reply("بازبینی شد.")
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    monkeypatch.setattr(
        clients,
        "tavily_search",
        lambda q, max_results=5, **kw: [
            {"title": "x", "url": "http://src", "snippet": "s", "score": 1}
        ],
    )
    monkeypatch.setattr(
        clients,
        "firecrawl_image_search",
        lambda q, limit=8: [
            clients.ImageCandidate("Milad", "http://img/1.jpg", 1600, 1200, "http://page")
        ],
    )

    def fake_register(run_id, root, url, **kw):
        (root / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 120), "#aa8844").save(root / "assets" / "img_cafe0001.jpg")
        asset, _ = Asset.objects.get_or_create(
            run_id=run_id,
            asset_id="img_cafe0001",
            defaults=dict(
                path="assets/img_cafe0001.jpg",
                sha256="s",
                mime="image/jpeg",
                width=1600,
                height=1200,
                size_bytes=9,
                source_url=url,
                meta={"luminance": 0.5, "dominant_hex": "#aa8844"},
            ),
        )
        return asset

    monkeypatch.setattr(image_finder, "register_image", fake_register)
    monkeypatch.setattr(slides_graph, "RENDERER", _fake_renderer)
    return llm, state


def test_new_run_from_topic_builds_input_and_redirects(c):
    r = c.post(
        "/panel/new/",
        {"topic": "برج میلاد", "canvas": "1:1", "budget": "300k"},
        **HX,
    )
    assert r.status_code == 204 and r["HX-Redirect"].startswith("/panel/runs/")
    run = Run.objects.get()
    assert run.workflow == "slides"
    assert run.input == {
        "topic": "برج میلاد",
        "files": [],
        "refs": [],
        "canvas": {"width": 1080, "height": 1080},
        "canvas_mode": "fixed",
    }
    assert run.token_budget == 300_000


def test_new_run_rejects_empty_and_supports_auto_canvas_and_mixed_attach(c):
    bad = c.post("/panel/new/", {"topic": "   ", "canvas": "auto"}, **HX)
    assert bad.status_code == 200 and "موضوع را بنویس یا فایلی پیوست کن" in bad.content.decode()

    buf = io.BytesIO()
    Image.new("RGB", (80, 60), "#112233").save(buf, "PNG")
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>'
    u_img = c.post("/panel/uploads/", {"file": SimpleUploadedFile("p.png", buf.getvalue())}, **HX)
    u_svg = c.post("/panel/uploads/", {"file": SimpleUploadedFile("l.svg", svg)}, **HX)
    u_aud = c.post("/panel/uploads/", {"file": SimpleUploadedFile("a.mp3", b"ID3x")}, **HX)
    u_doc = c.post(
        "/panel/uploads/",
        {"file": SimpleUploadedFile("d.txt", "متن کامل سند تستی".encode())},
        **HX,
    )
    assert all(x.status_code == 200 for x in (u_img, u_svg, u_aud, u_doc))
    ids = [str(u.pk) for u in Upload.objects.all()]
    r = c.post("/panel/new/", {"attach": ids, "canvas": "auto"}, **HX)
    assert r.status_code == 204
    run = Run.objects.get()
    assert run.input["canvas_mode"] == "auto"
    assert "canvas" not in run.input
    assert {x["role"] for x in run.input["refs"]} == {"photo", "logo"}
    assert {x["kind"] for x in run.input["files"]} == {"audio", "document"}


def test_audio_upload_then_run_uses_transcript_path(c, e2e, monkeypatch):
    llm, _ = e2e
    monkeypatch.setattr(
        tools_inputs,
        "transcribe_audio",
        lambda path, *, run_id=None, language_hint="fa": TranscriptDoc(
            language=language_hint, segments=[Segment(text="این متن از فایل صوتی است.")]
        ),
    )
    up = c.post("/panel/uploads/", {"file": SimpleUploadedFile("a.mp3", b"ID3x")}, **HX)
    assert up.status_code == 200 and b'name="attach"' in up.content
    upload_id = str(Upload.objects.get().pk)

    r = c.post(
        "/panel/new/",
        {"attach": [upload_id], "topic": "سخنرانی", "canvas": "4:5"},
        **HX,
    )
    assert r.status_code == 204
    run = Run.objects.get()
    assert run.input["files"] == [{"upload": upload_id, "name": "a.mp3", "kind": "audio"}]
    run.refresh_from_db()
    assert run.status == Run.Status.DONE  # the turn ends with the approval card, not a dead run
    assert orchestrate.approval(run.pk)["status"] == "pending"
    agents = {a for _, a, _ in llm.log}
    assert "research" not in agents and "orchestrator" in agents


def test_text_source_uses_transcript_path_without_research(c, e2e):
    llm, _ = e2e
    r = c.post(
        "/panel/new/",
        {"topic": "پاراگراف اول\n\nپاراگراف دوم", "canvas": "auto"},
        **HX,
    )
    assert r.status_code == 204
    run = Run.objects.get()
    assert run.status == Run.Status.DONE and orchestrate.approval(run.pk)["status"] == "pending"
    agents = {a for _, a, _ in llm.log}
    assert "research" not in agents and "orchestrator" in agents


def test_upload_rejects_fake_image_and_bad_extension(c, tmp_path):
    bad_img = c.post("/panel/uploads/", {"file": SimpleUploadedFile("x.png", b"not-a-png")}, **HX)
    assert bad_img.status_code == 422 and "HX-Trigger" in bad_img
    bad_ext = c.post("/panel/uploads/", {"file": SimpleUploadedFile("x.exe", b"MZ")}, **HX)
    assert bad_ext.status_code == 422 and "HX-Trigger" in bad_ext
    bad_svg = c.post(
        "/panel/uploads/",
        {"file": SimpleUploadedFile("x.svg", b"<svg><script>alert(1)</script></svg>")},
        **HX,
    )
    assert bad_svg.status_code == 200  # SVG is sanitized, script stripped
    u = Upload.objects.get(kind="logo")
    assert b"<script" not in u.abspath().read_bytes()
    served = c.get(f"/panel/uploads/{u.pk}/")
    assert served.status_code == 200 and "sandbox" in served["Content-Security-Policy"]
    assert Upload.objects.count() == 1


def test_user_logo_is_referenced_not_searched(c, e2e):
    llm, state = e2e
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40"><rect width="120" height="40"/></svg>'
    up = c.post("/panel/uploads/", {"file": SimpleUploadedFile("acme.svg", svg)}, **HX)
    assert up.status_code == 200
    uid = str(Upload.objects.get().pk)
    run = Run.objects.create(
        workflow="slides",
        input={"topic": "x", "refs": [{"upload": uid, "role": "logo", "name": "Acme"}]},
    )
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.DONE and orchestrate.approval(run.pk)["status"] == "pending"
    # the user's logo reached the Orchestrator as an asset_id, and no image was searched
    task = next(m for _, a, m in llm.log if a == "orchestrator")[-1]
    assert re.search(r"img_[0-9a-f]{8}", task)
    assert not Asset.objects.filter(run_id=run.pk, found_by__startswith="image_agent").exists()


def test_unknown_asset_ids_from_the_model_are_dropped(e2e):
    _, state = e2e

    def bad_sc(_messages):
        sc = json.loads(json.dumps(SCENARIO))
        sc["scenes"][0]["asset_ids"] = ["img_deadbeef"]
        sc["design"]["logo_asset_ids"] = ["img_nope0000"]
        return sc

    state["scenario_override"] = bad_sc
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.DONE
    sc = run.output["scenario"]
    assert sc["scenes"][0]["asset_ids"] == [] and sc["design"]["logo_asset_ids"] == []


def test_reject_sends_feedback_to_the_orchestrator(c, e2e):
    llm, _ = e2e
    run = Run.objects.create(workflow="slides", input={"topic": "برج میلاد"})
    runner.execute(run.id)
    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert 'id="approval-card"' in page

    res = c.post(
        f"/panel/runs/{run.pk}/resume/",
        {"decision": "reject", "feedback": "کوتاه‌تر بنویس"},
        **HX,
    )
    assert res.status_code == 200
    run.refresh_from_db()
    assert orchestrate.approval(run.pk) == {"status": "rejected", "feedback": "کوتاه‌تر بنویس"}
    orch_prompts = [m[-1] for _, agent, m in llm.log if agent == "orchestrator"]
    assert "کوتاه‌تر بنویس" in orch_prompts[-1] and "عیناً" in orch_prompts[-1]


def test_scenario_form_edit_is_merged_and_validated(c, e2e):
    run = Run.objects.create(workflow="slides", input={"topic": "برج میلاد"})
    runner.execute(run.id)
    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert "قرارداد طراحی" in page and "pal-bg" in page and "title-s1" in page

    # Invalid hex rejected with 409 and the card stays pending
    bad = c.post(
        f"/panel/runs/{run.pk}/resume/",
        {
            "decision": "approve",
            "pal-bg": "not-a-hex",
            "title-s1": "t1",
            "text-s1": "body1",
            "title-s2": "t2",
            "text-s2": "body2",
            "title-s3": "t3",
            "text-s3": "body3",
        },
        **HX,
    )
    assert bad.status_code == 409 and bad["HX-Reswap"] == "none"
    assert orchestrate.approval(run.pk)["status"] == "pending"

    # Valid edit: delete s2, update title/text of s1, change bg color
    ok = c.post(
        f"/panel/runs/{run.pk}/resume/",
        {
            "decision": "approve",
            "pal-bg": "#112233",
            "title-s1": "تیتر تازه",
            "text-s1": "متن تازه",
            "del-s2": "1",
            "title-s3": "پایان",
            "text-s3": "بیشتر بخوانید",
        },
        **HX,
    )
    assert ok.status_code == 200
    run.refresh_from_db()
    assert orchestrate.approval(run.pk)["status"] == "approved"
    sc = run.output["scenario"]
    assert [s["id"] for s in sc["scenes"]] == ["s1", "s3"]
    assert sc["scenes"][0]["title"] == "تیتر تازه"
    assert sc["design"]["palette"]["bg"] == "#112233"
    assert [n["scene_id"] for n in sc["asset_needs"]] == ["s1"]


def test_gallery_and_zip_download_only_contain_renders(c, tmp_path):
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": SCENARIO, "slides": ["renders/main/s1.png", "renders/main/s2.png"]},
    )
    root = runner.workspace_root(run.id)
    (root / "renders" / "main").mkdir(parents=True)
    for sid in ("s1", "s2"):
        Image.new("RGB", (100, 120), "#223344").save(root / "renders" / "main" / f"{sid}.png")
    (root / "manifest.json").write_text('{"run_id": "x"}')

    page = c.get(f"/panel/runs/{run.pk}/").content.decode()
    assert "file:slides/main/s1.html" in page or "file:renders/main/s1.png" in page

    # Path traversal attempt in ?scenes= cannot leak files and 404s when no render matches
    assert c.get(f"/panel/runs/{run.pk}/download/?scenes=../../etc/passwd").status_code == 404

    zresp = c.get(f"/panel/runs/{run.pk}/download/?scenes=s1,../../etc/passwd")
    assert zresp.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(b"".join(zresp.streaming_content)))
    assert sorted(zf.namelist()) == ["manifest.json", "s1.png"]


def test_stage_mapping():
    from apps.panel.flow import composer_state

    r = Run.objects.create(workflow="slides", status="running")
    assert composer_state(r, orphan=False) == "running"
    r.status = "waiting_input"
    assert composer_state(r, orphan=False) == "waiting"
    r.status = "done"
    r.output = {"scenario": {"scenes": []}}
    assert composer_state(r, orphan=False) == "idle"
    r.output = {}
    assert composer_state(r, orphan=False) == "idle"
    r.status = "failed"
    assert composer_state(r, orphan=False) == "failed"
