"""End-to-end: the real graph, tools, files, DB, subgraph and threads. Only the LLM, Tavily/Firecrawl and
Chromium are faked."""

import json
import re
import threading
from collections import defaultdict

import pytest
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.services import clients
from apps.workflows import image_finder, runner
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Asset, FileRevision, Run, RunEvent
from apps.workflows.render import RenderReport

pytestmark = pytest.mark.django_db(transaction=True)  # builders run in threads: need real commits

SCENARIO = {
    "title": "برج میلاد",
    "language": "fa",
    "canvas": {"width": 1080, "height": 1350},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "برج میلاد", "text": "نماد تهران"},
        {"id": "s2", "role": "body", "text": "۴۳۵ متر ارتفاع"},
        {"id": "s3", "role": "cta", "text": "بیشتر بخوانید"},
    ],
    "asset_needs": [{"scene_id": "s1", "query": "برج میلاد تهران", "purpose": "hero"}],
}
BRIEF = {
    "topic": "برج میلاد",
    "key_points": ["بلندترین برج ایران"],
    "facts": [{"text": "۴۳۵ متر", "source_url": "http://src"}],
    "sources": ["http://src"],
}


def reply(text="", calls=None):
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


class FakeLLM:
    def __init__(self):
        self.n, self.lock, self.log = defaultdict(int), threading.Lock(), []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        n_images = sum(
            1
            for m in messages
            if isinstance(m["content"], list)
            for p in m["content"]
            if p["type"] == "image_url"
        )
        with self.lock:
            n = self.n[agent]
            self.n[agent] += 1
            self.log.append((profile, agent, n_images))
        last = messages[-1]["content"]
        if tools is None:  # structured-output calls
            for name, body in [
                ("ScenarioPackage", SCENARIO),
                ("QueryPlan", {"queries": ["Milad Tower Tehran", "برج میلاد تهران"]}),
                ("Pick", {"best": 1, "reason": "clear photo of the tower"}),
                ("QAReport", {"consistent": True, "findings": [], "summary": "ok"}),
            ]:
                if name in last:
                    return reply(json.dumps(body))
            raise AssertionError(f"unexpected structured call: {last[:80]}")
        if agent == "orchestrator:plan":
            return (
                reply(calls=[ToolCall("p1", "web_research", {"goal": "برج میلاد"})])
                if n == 0
                else reply("notes: 435m, source http://src")
            )
        if agent == "research":
            return (
                reply(calls=[ToolCall("r1", "web_search", {"query": "برج میلاد"})])
                if n == 0
                else reply("notes: 435m, source http://src")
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
                return reply(
                    calls=[
                        ToolCall(
                            "b1", "fs_write", {"path": f"slides/main/{sid}.html", "content": html}
                        )
                    ]
                )
            if n == 1:
                return reply(
                    calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                )
            return reply(f"slides/main/{sid}.html")
        raise AssertionError(f"unexpected agent {agent}")


ISSUES_FOR: set = set()  # scene ids whose render reports a problem


def fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#334455").save(out)
    problems = (
        [f"outside canvas: h1 ({html_rel})"]
        if any(f"/{sid}." in html_rel for sid in ISSUES_FOR)
        else []
    )
    return RenderReport(out_rel, width, height, out.stat().st_size, "sha", issues=problems)


@pytest.fixture
def env(settings, tmp_path, monkeypatch):
    ISSUES_FOR.clear()
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)
    monkeypatch.setattr(
        clients,
        "tavily_search",
        lambda q, max_results=5, **kw: [
            {"title": "منبع", "url": "http://src", "snippet": "۴۳۵ متر", "score": 1}
        ],
    )
    monkeypatch.setattr(
        clients,
        "firecrawl_image_search",
        lambda q, limit=8: [
            clients.ImageCandidate("Milad", "http://img/1.jpg", 1600, 1200, "http://page")
        ],
    )

    def fake_register(run_id, root, url, **kw):  # no network: a real file + a real registry row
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
                page_url=kw.get("page_url", ""),
                caption=kw.get("caption", ""),
                found_by=kw.get("found_by", ""),
                meta={"luminance": 0.5, "dominant_hex": "#aa8844"},
            ),
        )
        return asset

    monkeypatch.setattr(image_finder, "register_image", fake_register)
    monkeypatch.setattr(slides_graph, "RENDERER", fake_renderer)
    return llm


def test_full_flow_reject_edit_approve_build(env):
    run = Run.objects.create(workflow="slides", input={"topic": "برج میلاد"})
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == "waiting_input"
    ev = RunEvent.objects.filter(run=run, type="interrupt").last().payload["payload"][0]
    assert ev["kind"] == "approve_scenario" and len(ev["scenario"]["scenes"]) == 3
    assert not Asset.objects.exists()  # nothing expensive happens before the human says yes

    # 1) reject with feedback -> back to the orchestrator (scenario regenerated), pauses again
    runner.execute(run.id, resume={"approved": False, "feedback": "کوتاه‌تر"})
    run.refresh_from_db()
    assert run.status == "waiting_input" and env.n["orchestrator"] == 2

    # 2) approve with an edited scenario
    edited = json.loads(json.dumps(SCENARIO))
    edited["scenes"][1]["text"] = "۴۳۵ متر؛ بلندترین برج ایران"
    runner.execute(run.id, resume={"approved": True, "scenario": edited})
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert run.output["slides"] == [
        "renders/main/s1.png",
        "renders/main/s2.png",
        "renders/main/s3.png",
    ]
    assert run.output["failed"] == [] and run.output["attention"] == []
    assert all(r["status"] == "ok" for r in run.output["reports"])

    # the image finder ran as a subgraph: query expansion, Firecrawl, download, ONE vision pick
    img = run.output["images"]
    assert (
        len(img) == 1
        and img[0]["status"] == "ok"
        and img[0]["verified"]
        and img[0]["asset_id"] == "img_cafe0001"
    )
    assert "Milad Tower Tehran" in img[0]["queries"] and img[0]["queries"][0] == "برج میلاد تهران"

    root = runner.workspace_root(run.id)
    assert (root / "manifest.json").exists() and (root / "slide-kit" / "base.css").exists()
    # the approved DesignSpec became ONE shared css + json that every builder was told to use
    assert "--bg:" in (root / "slide-kit" / "design.css").read_text()
    assert (root / "slide-kit" / "design.json").exists()
    assert (root / "renders" / "finder" / "s1.jpg").exists()  # the numbered candidate sheet
    assert (
        "img_cafe0001" in (root / "slides/main/s1.html").read_text()
    )  # hero asset wired into scene 1
    assert "img_" not in (root / "slides/main/s2.html").read_text()  # no asset for scene 2
    assert FileRevision.objects.filter(run=run).count() == 3
    assert (
        json.loads((root / "manifest.json").read_text())["assets"][0]["asset_id"] == "img_cafe0001"
    )
    types = set(RunEvent.objects.filter(run=run).values_list("type", flat=True))
    assert {
        "tool_call",
        "tool_result",
        "file",
        "render",
        "asset",
        "find",
        "interrupt",
        "node_end",
    } <= types

    # QA_ENABLED=False keeps the exact phase-20 single-image behaviour; with QA enabled,
    # visual_qa also sends a single multimodal vision message with 3 slide renders.
    with_images = [(p, a, n) for p, a, n in env.log if n]
    assert with_images == [("vision", "image_finder:s1", 1), ("vision", "qa", 3)]


def test_slide_that_rendered_with_problems_is_flagged_for_attention(env, settings):
    settings.QA_ENABLED = False
    ISSUES_FOR.add("s2")
    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert run.output["failed"] == [] and run.output["attention"] == ["s2"]  # rendered, but NOT ok
    bad = next(r for r in run.output["reports"] if r["scene"] == "s2")
    assert bad["status"] == "needs_attention" and "outside canvas" in bad["problems"][0]
    assert all(r["status"] == "ok" for r in run.output["reports"] if r["scene"] != "s2")
    # every builder received the same shared design in its task
    tasks = [c for c in env.log if c[1].startswith("builder:")]
    assert len(tasks) >= 3
    assert [a for _, a, _ in env.log if a == "qa"] == []
