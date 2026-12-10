"""End-to-end tests for the blind visual QA + review loop on the slides graph."""

import json
import threading
from collections import defaultdict

import pytest
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.services import clients
from apps.workflows import image_finder, runner
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import FileRevision, Run, RunEvent, RunMessage
from apps.workflows.render import RenderReport

pytestmark = pytest.mark.django_db(transaction=True)

SCENARIO = {
    "title": "تست بازبینی بصری",
    "language": "fa",
    "canvas": {"width": 1080, "height": 1350},
    "scenes": [
        {"id": "s1", "role": "hook", "title": "تیتر یک", "text": "متن یک"},
        {"id": "s2", "role": "body", "title": "تیتر دو", "text": "متن دو"},
        {"id": "s3", "role": "cta", "title": "تیتر سه", "text": "متن سه"},
    ],
    "asset_needs": [],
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


def _fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#223344").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "sha", issues=[])


def _setup_env(settings, tmp_path, monkeypatch, fake_llm):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    settings.QA_ENABLED = True
    settings.QA_MAX_ROUNDS = 2
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr("apps.llm.router.generate", fake_llm)
    monkeypatch.setattr(clients, "tavily_search", lambda *a, **kw: [])
    monkeypatch.setattr(clients, "firecrawl_image_search", lambda *a, **kw: [])
    monkeypatch.setattr(image_finder, "register_image", lambda *a, **kw: None)
    monkeypatch.setattr(slides_graph, "RENDERER", _fake_renderer)


def _slide_html(sid: str, h1_size: str = "84px") -> str:
    return (
        '<html lang="fa" dir="rtl"><head>'
        '<link rel="stylesheet" href="../../slide-kit/base.css">'
        '<link rel="stylesheet" href="../../slide-kit/design.css">'
        f'</head><body><h1 style="font-size: {h1_size}">{sid}</h1></body></html>'
    )


def test_qa_clean_first_round_skips_review_and_posts_report(settings, tmp_path, monkeypatch):
    class FakeLLM:
        def __init__(self):
            self.n = defaultdict(int)
            self.lock = threading.Lock()
            self.log = []

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            n_images = sum(
                1
                for m in messages
                if isinstance(m["content"], list)
                for p in m["content"]
                if p.get("type") == "image_url"
            )
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
                self.log.append((profile, agent, n_images))
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    return reply(json.dumps(SCENARIO, ensure_ascii=False))
                if "QAReport" in last:
                    return reply(
                        json.dumps(
                            {"consistent": True, "findings": [], "summary": "همه چیز یکدست است"}
                        )
                    )
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator:plan":
                return reply("notes: clean deck")
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "b1",
                                "fs_write",
                                {"path": f"slides/main/{sid}.html", "content": _slide_html(sid)},
                            )
                        ]
                    )
                if n == 1:
                    return reply(
                        calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                    )
                return reply(f"slides/main/{sid}.html")
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    _setup_env(settings, tmp_path, monkeypatch, llm)

    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error

    # No review agent call was made
    assert [a for _, a, _ in llm.log if a == "orchestrator:review"] == []
    assert [a for _, a, _ in llm.log if a == "qa"] == ["qa"]
    # Images sent ONLY in that single qa call, equal to the 3 slides
    with_images = [(p, a, n) for p, a, n in llm.log if n]
    assert with_images == [("vision", "qa", 3)]

    msg = RunMessage.objects.get(run=run, role="assistant")
    assert "بازبینی یکدستی بدون مشکل بود" in msg.content
    assert run.output["report"] == msg.content
    assert RunEvent.objects.filter(run=run, type="qa", payload__consistent=True).exists()


def test_qa_blocker_triggers_review_edit_and_second_qa_clean(settings, tmp_path, monkeypatch):
    class FakeLLM:
        def __init__(self):
            self.n = defaultdict(int)
            self.lock = threading.Lock()
            self.log = []
            self.qa_round = 0

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            n_images = sum(
                1
                for m in messages
                if isinstance(m["content"], list)
                for p in m["content"]
                if p.get("type") == "image_url"
            )
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
                self.log.append((profile, agent, n_images))
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    return reply(json.dumps(SCENARIO, ensure_ascii=False))
                if "QAReport" in last:
                    self.qa_round += 1
                    if self.qa_round == 1:
                        return reply(
                            json.dumps(
                                {
                                    "consistent": False,
                                    "findings": [
                                        {
                                            "scene_id": "s2",
                                            "severity": "blocker",
                                            "issue": "h1 too small",
                                            "fix": "set h1 font-size to 84px",
                                        }
                                    ],
                                    "summary": "اندازه تیتر اسلاید ۲ متفاوت است",
                                },
                                ensure_ascii=False,
                            )
                        )
                    return reply(
                        json.dumps(
                            {"consistent": True, "findings": [], "summary": "اصلاح شد"},
                            ensure_ascii=False,
                        )
                    )
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator:plan":
                return reply("notes")
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    size = "42px" if sid == "s2" else "84px"
                    return reply(
                        calls=[
                            ToolCall(
                                "b1",
                                "fs_write",
                                {
                                    "path": f"slides/main/{sid}.html",
                                    "content": _slide_html(sid, size),
                                },
                            )
                        ]
                    )
                if n == 1:
                    return reply(
                        calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                    )
                return reply(f"slides/main/{sid}.html")
            if agent == "orchestrator:review":
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "rv1",
                                "delegate_edit",
                                {
                                    "scene": "s2",
                                    "instruction": "Set h1 font-size to 84px, keep layout and copy.",
                                },
                            )
                        ]
                    )
                return reply("تیتر اسلاید دوم با بقیه اسلایدها هم‌اندازه شد.")
            if agent == "editor:s2":
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "ed1",
                                "fs_edit",
                                {
                                    "path": "slides/main/s2.html",
                                    "old_str": "font-size: 42px",
                                    "new_str": "font-size: 84px",
                                },
                            )
                        ]
                    )
                if n == 1:
                    return reply(
                        calls=[ToolCall("ed2", "render_slide", {"path": "slides/main/s2.html"})]
                    )
                return reply("updated s2.html and checks passed")
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    _setup_env(settings, tmp_path, monkeypatch, llm)

    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error

    # Verify 2 QA rounds and edited_all == ["s2"] in graph state
    cfg = {"configurable": {"thread_id": run.thread_id, "run_id": str(run.id)}}
    final_state = slides_graph.build(runner.get_checkpointer()).get_state(cfg).values
    assert final_state["qa_round"] == 2
    assert final_state["edited_all"] == ["s2"]

    assert FileRevision.objects.filter(run=run, agent="editor:s2").exists()
    msgs = list(RunMessage.objects.filter(run=run, role="assistant"))
    assert len(msgs) == 1
    assert "اسلاید s2 اصلاح شد" in msgs[0].content

    # Re-running assemble must NOT create a duplicate RunMessage
    slides_graph.assemble(final_state, cfg)
    assert RunMessage.objects.filter(run=run, role="assistant").count() == 1


def test_qa_unresolved_rule_when_max_rounds_hit_after_review(settings, tmp_path, monkeypatch):
    """If review did not touch a flagged slide (or QA_MAX_ROUNDS reached without a follow-up QA),
    only scenes from qa.need not in edited_all are reported as unresolved."""

    class FakeLLM:
        def __init__(self):
            self.n = defaultdict(int)
            self.lock = threading.Lock()

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    return reply(json.dumps(SCENARIO, ensure_ascii=False))
                if "QAReport" in last:
                    return reply(
                        json.dumps(
                            {
                                "consistent": False,
                                "findings": [
                                    {
                                        "scene_id": "s2",
                                        "severity": "blocker",
                                        "issue": "bad color",
                                        "fix": "use --bg",
                                    },
                                    {
                                        "scene_id": "s3",
                                        "severity": "blocker",
                                        "issue": "small title",
                                        "fix": "use 84px",
                                    },
                                ],
                                "summary": "نیاز به اصلاح",
                            },
                            ensure_ascii=False,
                        )
                    )
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator:plan":
                return reply("notes")
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "b1",
                                "fs_write",
                                {"path": f"slides/main/{sid}.html", "content": _slide_html(sid)},
                            )
                        ]
                    )
                if n == 1:
                    return reply(
                        calls=[ToolCall("b2", "render_slide", {"path": f"slides/main/{sid}.html"})]
                    )
                return reply(f"slides/main/{sid}.html")
            if agent == "orchestrator:review":
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "rv1", "delegate_edit", {"scene": "s2", "instruction": "fix color"}
                            )
                        ]
                    )
                return reply("اسلاید ۲ اصلاح شد.")
            if agent == "editor:s2":
                if n == 0:
                    return reply(
                        calls=[
                            ToolCall(
                                "ed1",
                                "fs_edit",
                                {
                                    "path": "slides/main/s2.html",
                                    "old_str": "font-size: 84px",
                                    "new_str": "font-size: 84px",
                                },
                            )
                        ]
                    )
                if n == 1:
                    return reply(
                        calls=[ToolCall("ed2", "render_slide", {"path": "slides/main/s2.html"})]
                    )
                return reply("ok")
            raise AssertionError(f"unexpected agent {agent}")

    llm = FakeLLM()
    _setup_env(settings, tmp_path, monkeypatch, llm)
    settings.QA_MAX_ROUNDS = 1  # No second QA runs after review_1

    run = Run.objects.create(workflow="slides", input={"topic": "x"})
    runner.execute(run.id)
    runner.execute(run.id, resume={"approved": True})
    run.refresh_from_db()
    assert run.status == "done", run.error

    msg = RunMessage.objects.get(run=run, role="assistant")
    assert "اسلاید s2 اصلاح شد" in msg.content
    assert "s3" in msg.content and "نگاه شما" in msg.content
