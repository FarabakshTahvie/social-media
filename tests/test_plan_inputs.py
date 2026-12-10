"""Tests for phase 20: orchestrator-first planning, input tools, auto canvas, and step events."""

import json
import re
import threading
from collections import defaultdict

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.services import clients
from apps.workflows import image_finder, runner, tools_inputs, uploads
from apps.workflows.agent_loop import Ctx
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Run, RunEvent
from apps.workflows.render import RenderReport
from apps.workflows.transcript import Segment, TranscriptDoc
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db(transaction=True)

SCENARIO_ODD_CANVAS = {
    "title": "گزارش مستند",
    "language": "fa",
    "canvas": {"width": 1000, "height": 1300},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "شروع", "text": "نکته‌ی اول سند"},
        {"id": "s2", "role": "cta", "title": "پایان", "text": "جمع‌بندی"},
    ],
    "asset_needs": [],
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


def test_plan_reads_document_without_web_research_snaps_canvas_and_emits_steps(
    settings, tmp_path, monkeypatch
):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    settings.QA_ENABLED = False
    monkeypatch.setattr(runner, "_checkpointer", None)

    doc_text = "این یک سند مرجع درباره برج میلاد با ارتفاع ۴۳۵ متر در تهران است."
    up = uploads.store_upload(SimpleUploadedFile("brief.txt", doc_text.encode("utf-8")))

    web_called = []
    monkeypatch.setattr(
        clients,
        "tavily_search",
        lambda *a, **kw: web_called.append(a) or [],
    )
    monkeypatch.setattr(slides_graph, "RENDERER", _fake_renderer)
    monkeypatch.setattr(image_finder, "register_image", lambda *a, **kw: None)

    class FakeLLM:
        def __init__(self):
            self.n = defaultdict(int)
            self.lock = threading.Lock()
            self.builder_canvases = []
            self.plan_tools_called = []
            self.doc_read_output = ""

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    return _reply(json.dumps(SCENARIO_ODD_CANVAS, ensure_ascii=False))
                if "QAReport" in last:
                    return _reply(json.dumps({"consistent": True, "findings": [], "summary": "ok"}))
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator:plan":
                if n == 0:
                    m = re.search(r"id=([0-9a-f-]+)\s+kind=document", last)
                    assert m, f"expected document id in plan_task: {last}"
                    self.plan_tools_called.append("read_document")
                    return _reply(
                        calls=[ToolCall("p1", "read_document", {"id": m.group(1), "offset": 0})]
                    )
                if n == 1:
                    self.doc_read_output = last
                    return _reply("NOTES: ارتفاع ۴۳۵ متر (brief.txt)")
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    task = messages[1]["content"]
                    m = re.search(r"Canvas (\d+x\d+)", task)
                    if m:
                        self.builder_canvases.append(m.group(1))
                    html = (
                        '<html lang="fa" dir="rtl"><head><link rel="stylesheet" '
                        'href="../../slide-kit/base.css"></head>'
                        f"<body><h1>{sid}</h1></body></html>"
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
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    monkeypatch.setattr("apps.llm.router.generate", llm)

    run = Run.objects.create(
        workflow="slides",
        input={
            "topic": "",
            "canvas_mode": "auto",
            "files": [{"upload": str(up.pk), "kind": "document", "name": "brief.txt"}],
            "refs": [],
        },
    )
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == Run.Status.WAITING
    assert llm.plan_tools_called == ["read_document"]
    assert doc_text in llm.doc_read_output
    assert web_called == []

    tool_names = list(
        RunEvent.objects.filter(run=run, type="tool_call").values_list("payload__tool", flat=True)
    )
    assert "read_document" in tool_names
    assert "web_research" not in tool_names
    assert "web_search" not in tool_names

    # 1000x1300 must snap to 4:5 (1080x1350)
    ev = RunEvent.objects.filter(run=run, type="interrupt").last().payload["payload"][0]
    assert ev["scenario"]["canvas"] == {"width": 1080, "height": 1350}

    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == Run.Status.DONE, run.error

    root = runner.workspace_root(run.id)
    assert json.loads((root / "canvas.json").read_text()) == {"width": 1080, "height": 1350}
    assert llm.builder_canvases == ["1080x1350", "1080x1350"]

    steps = list(
        RunEvent.objects.filter(run=run, type="step")
        .order_by("id")
        .values_list("payload__label", flat=True)
    )
    assert steps == [
        "آماده‌سازی ورودی‌ها",
        "خواندن ورودی‌ها و برنامه‌ریزی",
        "نوشتن سناریو",
        "پیدا کردن تصاویر",
        "ساخت اسلایدها",
        "جمع‌بندی و گزارش",
    ]


def test_input_tools_transcribe_unknown_id_and_web_research_cap(settings, tmp_path, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    up_audio = uploads.store_upload(SimpleUploadedFile("clip.mp3", b"ID3audio"))

    monkeypatch.setattr(
        tools_inputs,
        "transcribe_audio",
        lambda path, *, run_id=None, language_hint="fa": TranscriptDoc(
            language=language_hint,
            segments=[Segment(text="متن تبدیل‌شده از صوت")],
        ),
    )

    run = Run.objects.create(workflow="slides")
    root = runner.workspace_root(run.id)
    ws = Workspace(root, SCOPES["orchestrator"])
    ctx = Ctx(
        run.id,
        "orchestrator:plan",
        ws,
        {"inputs": {str(up_audio.pk): "audio"}},
    )

    out_tr = tools_inputs.transcribe_tool(
        ctx, tools_inputs.TranscribeArgs(id=str(up_audio.pk), language="fa")
    )
    assert "متن تبدیل‌شده از صوت" in out_tr.text
    assert (tools_inputs.inputs_dir(run.id) / f"{up_audio.pk}.txt").exists()

    out_rd = tools_inputs.read_document(ctx, tools_inputs.ReadDocArgs(id=str(up_audio.pk)))
    assert "متن تبدیل‌شده از صوت" in out_rd.text

    out_missing = tools_inputs.read_document(ctx, tools_inputs.ReadDocArgs(id="does-not-exist"))
    assert out_missing.text.startswith("ERROR:")

    monkeypatch.setattr(tools_inputs, "run_research", lambda rid, goal: f"notes for {goal}")
    for i in range(3):
        r = tools_inputs.research_tool(ctx, tools_inputs.ResearchArgs(goal=f"goal {i}"))
        assert r.text == f"notes for goal {i}"
    r4 = tools_inputs.research_tool(ctx, tools_inputs.ResearchArgs(goal="goal 4"))
    assert r4.text.startswith("ERROR:")
