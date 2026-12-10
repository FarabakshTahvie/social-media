"""End-to-end studio test covering text source, SVG logo upload, playbook skill,
scenario form editing, gallery/ZIP download, project chat attachment + stale cache modal,
and zero secret leakage across DB and HTTP responses.
"""

import io
import json
import re
import threading
import zipfile
from collections import defaultdict
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from PIL import Image

from apps.llm.models import ApiKey, LLMCall, Provider
from apps.llm.types import ChatResult, ToolCall, Usage
from apps.panel.models import ChatMessage
from apps.services import clients
from apps.services.models import ServiceKey
from apps.workflows import image_finder, runner, skills
from apps.workflows import orchestrator_chat as oc
from apps.workflows.graphs import slides as slides_graph
from apps.workflows.models import Asset, Run, RunEvent, RunMessage, SkillBinding
from apps.workflows.render import RenderReport
from apps.workflows.slide_lint import lint_slide

pytestmark = pytest.mark.django_db(transaction=True)
HX = {"HTTP_HX_REQUEST": "true"}

SECRET_API_KEY = "AIzaSTUDIOSECRET123456789"
SECRET_SVC_KEY = "fc-STUDIOSECRET987654321"

PLAYBOOK_MD = (
    "---\n"
    "name: brand-voice\n"
    "description: Crisp Persian carousel copywriting and layout discipline.\n"
    "---\n\n"
    "# Brand Voice Guide\n\n"
    "Keep headlines under six words and leave generous margin around the brand logo.\n"
)

BRIEF = {
    "topic": "معماری مدرن ایران",
    "key_points": ["تلفیق آجر و نور", "مقیاس انسانی"],
    "facts": [{"text": "تاق‌های آجری نور را می‌شکنند", "source_url": ""}],
    "sources": [],
}

SCENARIO = {
    "title": "معماری مدرن",
    "language": "fa",
    "canvas": {"width": 1080, "height": 1350},
    "design": {
        "name": "modern-brick",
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
        "notes": "مینیمال و متوازن",
    },
    "scenes": [
        {"id": "s1", "role": "hook", "title": "معماری مدرن", "text": "تلفیق آجر و نور"},
        {"id": "s2", "role": "body", "title": "میانی", "text": "این صحنه در فرم حذف می‌شود"},
        {"id": "s3", "role": "cta", "title": "جمع‌بندی", "text": "ادامه را ببینید"},
    ],
    "asset_needs": [
        {"scene_id": "s2", "query": "معماری آجری", "purpose": "inline"},
        {"scene_id": "s3", "query": "نورپردازی آجر تهران", "purpose": "hero"},
    ],
}


def _reply(text="", calls=None, *, usage=None):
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
        usage=usage or Usage(input_tokens=10, output_tokens=5),
        assistant_message=am,
    )


def _make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for k, v in files.items():
            zf.writestr(k, v)
    return buf.getvalue()


def _png_bytes(color="#226688"):
    buf = io.BytesIO()
    Image.new("RGB", (100, 80), color).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def tmp_media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def fake_renderer(monkeypatch):
    def _render(root, html_rel, out_rel, *, width, height):
        out = root / out_rel
        out.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (width // 8, height // 8), "#223344").save(out)
        return RenderReport(out_rel, width, height, out.stat().st_size, "sha", issues=[])

    monkeypatch.setattr(slides_graph, "RENDERER", _render)
    return _render


@pytest.fixture
def fake_llm(monkeypatch):
    class FakeLLM:
        def __init__(self):
            self.n, self.lock = defaultdict(int), threading.Lock()
            self.calls = []  # (profile, agent, system, messages)
            self.chat_messages = []

        def __call__(
            self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
        ):
            with self.lock:
                n = self.n[agent]
                self.n[agent] += 1
                self.calls.append((profile, agent, messages[0]["content"], messages))
            last = messages[-1]["content"]
            if tools is None:
                if "ScenarioPackage" in last:
                    user_msg = messages[-2]["content"]
                    m = re.search(r"img_[0-9a-f]{8}", user_msg)
                    assert m, f"expected user logo asset_id in scenario prompt, got: {user_msg}"
                    aid = m.group(0)
                    sc = json.loads(json.dumps(SCENARIO))
                    sc["scenes"][0]["asset_ids"] = [aid]
                    sc["design"]["logo_asset_ids"] = [aid]
                    return _reply(json.dumps(sc, ensure_ascii=False))
                if "QueryPlan" in last:
                    return _reply(json.dumps({"queries": ["Brick Architecture"]}))
                if "Pick" in last:
                    return _reply(json.dumps({"best": 1, "reason": "clear brick photo"}))
                if "QAReport" in last:
                    return _reply(json.dumps({"consistent": True, "findings": [], "summary": "ok"}))
                raise AssertionError(f"unexpected structured call: {last[:80]}")
            if agent == "orchestrator:plan":
                return _reply("معماری مدرن ایران آجر و نور را کنار هم می‌نشاند.")
            if agent == "orchestrator":
                self.chat_messages.append(messages)
                return _reply(
                    "تصویر پیوست‌شده ثبت شد.",
                    usage=Usage(input_tokens=4000, output_tokens=150),
                )
            if agent.startswith("builder:"):
                sid = agent.split(":")[1]
                if n == 0:
                    task = messages[1]["content"]
                    # Only embed assets explicitly attached to THIS scene (in ASSETS section), not design.logo_asset_ids.
                    assets_part = (
                        task.split("ASSETS:", 1)[1].split("DESIGN", 1)[0]
                        if "ASSETS:" in task
                        else ""
                    )
                    imgs = re.findall(r"(img_[0-9a-f]{8})", assets_part)
                    # Wire assets using actual file extension in assets/ (svg for logo, jpg for photo)
                    tags = []
                    for aid in dict.fromkeys(imgs):
                        ext = "svg" if f"{aid}.svg" in assets_part else "jpg"
                        cls = ' class="logo"' if ext == "svg" else ""
                        tags.append(f'<img{cls} src="../../assets/{aid}.{ext}">')
                    html = (
                        '<html lang="fa" dir="rtl"><head>'
                        '<link rel="stylesheet" href="../../slide-kit/base.css">'
                        '<link rel="stylesheet" href="../../slide-kit/design.css">'
                        f'</head><body><div class="slide">{"".join(tags)}<h1>{sid}</h1></div></body></html>'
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
            clients.ImageCandidate("Brick", "http://img/brick.jpg", 1600, 1200, "http://page")
        ],
    )

    def fake_register(run_id, root, url, **kw):
        (root / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 120), "#aa8844").save(root / "assets" / "img_cafe0002.jpg")
        asset, _ = Asset.objects.get_or_create(
            run_id=run_id,
            asset_id="img_cafe0002",
            defaults=dict(
                path="assets/img_cafe0002.jpg",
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
    return llm


@pytest.fixture
def c(settings, tmp_media, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.CACHE_WARN_MIN_TOKENS = 3000
    monkeypatch.setattr(runner, "_checkpointer", None)
    monkeypatch.setattr(
        runner,
        "start",
        lambda rid, resume=None, continue_=False: runner.execute(
            rid, resume=resume, continue_=continue_
        ),
    )
    call_command("seed_models")
    ApiKey.objects.create(
        provider=Provider.objects.get(slug="gemini"),
        label="g-secret",
        secret=SECRET_API_KEY,
    )
    ServiceKey.objects.create(
        service="firecrawl",
        label="f-secret",
        secret=SECRET_SVC_KEY,
    )
    u = get_user_model().objects.create_user("admin", password="x", is_staff=True)
    client = Client()
    client.force_login(u)
    return client


def test_text_source_with_logo_and_playbook_skill_end_to_end(
    c, fake_llm, fake_renderer, tmp_media, monkeypatch
):
    # 1) Upload SVG logo and playbook zip (ingest + approve + bind to scenario with delivery=inline)
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40"><rect width="120" height="40"/></svg>'
    up_logo = c.post("/panel/uploads/", {"file": SimpleUploadedFile("brand.svg", svg)}, **HX)
    assert up_logo.status_code == 200
    logo_id = str(up_logo.content.decode().split('value="')[1].split('"')[0])

    pb_zip = _make_zip({"SKILL.md": PLAYBOOK_MD.encode("utf-8")})
    v1, _ = skills.ingest_playbook("brand-voice.zip", pb_zip)
    skills.set_status(v1, "approved")
    SkillBinding.objects.create(skill=v1.skill, agent="scenario", delivery="inline", enabled=True)

    # 2) POST /panel/new/ with topic, attach=<logo>, skill=brand-voice
    new_resp = c.post(
        "/panel/new/",
        {
            "topic": "معماری مدرن ایران آجر و نور را کنار هم می‌نشاند.",
            "attach": [logo_id],
            "skill_present": "1",
            "skill": ["brand-voice"],
            "canvas": "4:5",
        },
        **HX,
    )
    assert new_resp.status_code == 204
    run = Run.objects.get()
    run.refresh_from_db()

    # 3) Up to interrupt: scenario system prompt has skill text; research never called; USER ASSETS has logo
    assert run.status == Run.Status.WAITING
    agents = {ag for _p, ag, _sys, _msgs in fake_llm.calls}
    assert "research" not in agents and "orchestrator:plan" in agents
    orch_call = next(x for x in fake_llm.calls if x[1] == "orchestrator")
    assert "Keep headlines under six words" in orch_call[2]
    assert "USER ASSETS" in orch_call[3][-2]["content"]

    # 4) Approve with form edit: delete s2, change palette bg -> run done; gallery & zip only main PNGs
    frag = c.get(f"/panel/runs/{run.pk}/events/?after=0", **HX).content.decode()
    after = frag.split('name="after" value="')[1].split('"')[0]
    res_resp = c.post(
        f"/panel/runs/{run.pk}/resume/",
        {
            "decision": "approve",
            "after": after,
            "pal-bg": "#1e293b",
            "title-s1": "تیتر ویرایش‌شده",
            "text-s1": "تلفیق آجر و نور",
            "del-s2": "1",
            "title-s3": "جمع‌بندی",
            "text-s3": "ادامه را ببینید",
        },
        **HX,
    )
    assert res_resp.status_code == 200
    run.refresh_from_db()
    assert run.status == Run.Status.DONE, run.error
    assert run.output["failed"] == [], run.output
    assert run.output["slides"] == ["renders/main/s1.png", "renders/main/s3.png"], run.output

    gal = c.get(f"/panel/runs/{run.pk}/gallery/", **HX).content.decode()
    assert "s1.png?v=" in gal and "s3.png?v=" in gal and "s2.png" not in gal
    zresp = c.get(f"/panel/runs/{run.pk}/download/")
    assert zresp.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(b"".join(zresp.streaming_content)))
    assert sorted(zf.namelist()) == ["manifest.json", "s1.png", "s3.png"]

    # 5) Logo src in s1 HTML points to assets/ and lint is clean
    root = runner.workspace_root(run.id)
    s1_html = (root / "slides" / "main" / "s1.html").read_text(encoding="utf-8")
    assert re.search(r'src="../../assets/img_[0-9a-f]{8}\.svg"', s1_html)
    known = set(Asset.objects.filter(run=run).values_list("path", flat=True))
    assert lint_slide(s1_html, known_assets=known) == []

    # 6) Project chat: attach photo -> Asset(found_by="user"), text-only history, stale modal after aging last LLMCall
    up_photo = c.post(
        "/panel/uploads/",
        {"file": SimpleUploadedFile("facade.png", _png_bytes(), content_type="image/png")},
        **HX,
    )
    assert up_photo.status_code == 200
    photo_uid = str(up_photo.content.decode().split('value="')[1].split('"')[0])

    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda rid, text, user_message_id=None: oc.run_turn(
            rid,
            text,
            renderer=fake_renderer,
            generate=fake_llm,
            user_message_id=user_message_id,
        ),
    )

    chat_r = c.post(
        f"/panel/runs/{run.pk}/chat/",
        {"message": "این عکس نما را بررسی کن", "upload": [photo_uid]},
        **HX,
    )
    assert chat_r.status_code == 200
    user_asset = Asset.objects.get(run=run, found_by="user", mime="image/jpeg")
    user_msg = RunMessage.objects.get(run=run, role="user")
    assert user_msg.attachments == [user_asset.asset_id]
    assert f"ATTACHED: {user_asset.asset_id}" in fake_llm.chat_messages[0][-1]["content"]
    assert "data:image" not in json.dumps(fake_llm.chat_messages)

    # Note: RunMessage also includes the automatic QA report assistant message from assemble()
    assert RunMessage.objects.filter(run=run, role="assistant").count() == 2

    # Create a successful LLMCall for orchestrator and age it beyond TTL -> next chat opens stale modal
    m = ApiKey.objects.get().provider.models.first()
    old_call = LLMCall.objects.create(
        run_id=run.pk,
        agent="orchestrator",
        profile="orchestrator",
        model=m,
        ok=True,
        input_tokens=4000,
        output_tokens=150,
    )
    LLMCall.objects.filter(pk=old_call.pk).update(
        created_at=timezone.now() - timedelta(seconds=1000)
    )
    stale_r = c.post(f"/panel/runs/{run.pk}/chat/", {"message": "اسلاید ۱ چطور شد؟"}, **HX)
    assert stale_r.status_code == 200
    assert stale_r["HX-Retarget"] == "#modal-slot"
    assert "stale-modal" in stale_r.content.decode()

    # 7) Secrets never appear anywhere in DB logs or HTTP responses
    db_blob = (
        json.dumps(list(LLMCall.objects.values()), default=str)
        + json.dumps(list(RunEvent.objects.values()), default=str)
        + json.dumps(list(RunMessage.objects.values()), default=str)
        + json.dumps(list(ChatMessage.objects.values()), default=str)
    )
    http_blob = (
        new_resp.content.decode()
        + frag
        + res_resp.content.decode()
        + gal
        + chat_r.content.decode()
        + stale_r.content.decode()
        + c.get(f"/panel/runs/{run.pk}/").content.decode()
    )
    for secret in (SECRET_API_KEY, SECRET_SVC_KEY):
        assert secret not in db_blob
        assert secret not in http_blob
