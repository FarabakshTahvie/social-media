import pytest

from apps.services.clients import ImageCandidate
from apps.workflows import image_agent, runner
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.workspace import SCOPES, Workspace
from tests.agent_fakes import ByAgent, Script, make_asset, make_deck, say, tool

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def web(monkeypatch):
    cands = [
        ImageCandidate(f"t{i}", f"https://x/{i}.jpg", 1600, 1000, f"https://p/{i}")
        for i in range(5)
    ]
    monkeypatch.setattr("apps.services.clients.firecrawl_image_search", lambda q, limit=8: cands)
    made = iter(range(1, 99))

    def fake_register(run_id, root, url, **kw):
        return make_asset(Run.objects.get(pk=run_id), f"img_aaaa{next(made):04d}")

    monkeypatch.setattr("apps.workflows.image_agent.register_image", fake_register)


def test_search_images_returns_asset_ids_with_facts_and_no_pixels(web):
    run = make_deck(1)
    ctx = Ctx(run.id, "image", Workspace(runner.workspace_root(run.id), SCOPES["orchestrator"]), {})
    out = image_agent.search_images(ctx, image_agent.SearchArgs(query="desk", count=2))
    assert out.images == [] and len(out.text.splitlines()) == 2
    assert out.text.startswith("img_aaaa0001") and "aspect=1.6" in out.text


def test_the_image_agent_remembers_earlier_requests_and_its_notes_reach_the_asset(web):
    run = make_deck(1)
    first = Script(
        tool("search_images", query="desk", count=2),
        tool("describe_asset", asset_id="img_aaaa0001", note="میز کار، جای خالی سمت چپ"),
        say("img_aaaa0001: میز کار؛ جای خالی چپ."),
    )
    image_agent.run_image_agent(run.id, "عکس برای s1", generate=ByAgent({"image": first}))
    assert Asset.objects.get(run=run, asset_id="img_aaaa0001").alt == "میز کار، جای خالی سمت چپ"
    second = Script(say("تیره‌ترش را پیدا نکردم."))
    image_agent.run_image_agent(run.id, "تیره‌تر", generate=ByAgent({"image": second}))
    assert [m["content"] for m in second.seen[0] if m["role"] == "user"][0] == "عکس برای s1"
    assert second.seen[0][-1]["content"] == "تیره‌تر"
