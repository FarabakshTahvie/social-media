import json
from types import SimpleNamespace

import pytest
from PIL import Image

from apps.llm.structured import StructuredOutputError, extract_json, generate_model
from apps.llm.types import ChatResult
from apps.services import clients
from apps.services.keys import NoKeyAvailable
from apps.services.models import ServiceKey
from apps.workflows import tools_media, tools_web
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError

pytestmark = pytest.mark.django_db


def fake_gen(*outputs):
    seq = list(outputs)
    return lambda profile, messages, **kw: ChatResult(text=seq.pop(0))


def test_extract_json_and_repair_loop():
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Sure! {"a": 2} hope it helps') == {"a": 2}
    out = generate_model(
        "x",
        [{"role": "user", "content": "hi"}],
        tools_web.PageDigest,
        generate=fake_gen("not json", '{"relevant": true, "summary": "s"}'),
    )
    assert out.relevant and out.facts == []
    with pytest.raises(StructuredOutputError):
        generate_model("x", [], tools_web.PageDigest, retries=1, generate=fake_gen("no", "no"))


def test_firecrawl_image_search_rotates_keys(monkeypatch):
    ServiceKey.objects.create(service="firecrawl", label="a", secret="sa", priority=1)
    ServiceKey.objects.create(service="firecrawl", label="b", secret="sb", priority=2)
    from firecrawl.v2.utils import error_handler as fe

    class FakeFC:
        def __init__(self, api_key, api_url=None):
            self.key = api_key

        def search(self, query, sources=None, limit=None):
            if self.key == "sa":
                raise fe.PaymentRequiredError("no credits", 402)
            img = SimpleNamespace(
                title="Tower",
                image_url="http://i/x.jpg",
                image_width=1920,
                image_height=1080,
                url="http://page",
            )
            return SimpleNamespace(images=[img], web=None)

    monkeypatch.setattr(clients, "Firecrawl", FakeFC)
    c = clients.firecrawl_image_search("milad tower", limit=3)
    assert c[0].image_url == "http://i/x.jpg" and c[0].width == 1920
    assert ServiceKey.objects.get(label="a").status == "cooldown"
    ServiceKey.objects.update(status="disabled")
    with pytest.raises(NoKeyAvailable):
        clients.firecrawl_image_search("x")


def make_ctx(tmp_path):
    run = Run.objects.create(workflow="t")
    return Ctx(run.id, "assets", Workspace(tmp_path / "job", SCOPES["assets"]))


def test_image_search_then_download_returns_ids_not_bytes(monkeypatch, tmp_path):
    ctx = make_ctx(tmp_path)
    cand = clients.ImageCandidate("Tower", "http://i/x.jpg", 1920, 1080, "http://page")
    monkeypatch.setattr(clients, "firecrawl_image_search", lambda q, limit: [cand])
    out = tools_web.image_search(ctx, tools_web.ImageSearchArgs(query="tower"))
    assert out.text.startswith("c1:") and "http" in out.text and not out.images
    bad = tools_web.asset_download(ctx, tools_web.AssetDownloadArgs(candidate_id="c9"))
    assert bad.text.startswith("ERROR")

    def fake_register(run_id, root, url, **kw):
        return Asset.objects.create(
            run_id=run_id,
            asset_id="img_deadbeef",
            path="assets/img_deadbeef.jpg",
            sha256="x",
            mime="image/jpeg",
            width=1920,
            height=1080,
            size_bytes=1,
            source_url=url,
            meta={"luminance": 0.4},
        )

    monkeypatch.setattr(tools_web, "register_image", fake_register)
    out = tools_web.asset_download(ctx, tools_web.AssetDownloadArgs(candidate_id="c1", alt="tower"))
    brief = json.loads(out.text)
    assert (
        brief["asset_id"] == "img_deadbeef"
        and brief["aspect"] == 1.778
        and brief["luminance"] == 0.4
    )


def test_look_and_view(tmp_path):
    ctx = make_ctx(tmp_path)
    p = ctx.workspace.root / "assets" / "img_1.jpg"
    p.parent.mkdir(parents=True)
    Image.new("RGB", (64, 64), "blue").save(p)
    Asset.objects.create(
        run_id=ctx.run_id,
        asset_id="img_1",
        path="assets/img_1.jpg",
        sha256="s",
        mime="image/jpeg",
        width=64,
        height=64,
        size_bytes=1,
        source_url="http://x",
    )
    seen = {}

    def gen(profile, messages, **kw):
        seen["profile"], seen["messages"] = profile, messages
        return ChatResult(text="a blue square")

    ctx.extra["generate"] = gen
    out = tools_media.look(ctx, tools_media.LookArgs(target="img_1", question="what color?"))
    assert out.text == "a blue square" and seen["profile"] == "vision"
    assert seen["messages"][1]["content"][1]["image_url"]["url"].startswith("data:image/jpeg")
    assert tools_media.view_image(ctx, tools_media.ViewArgs(target="img_1")).images == [p]
    with pytest.raises(WorkspaceError):
        tools_media.resolve_image(ctx, "../../etc/passwd")
