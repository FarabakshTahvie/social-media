import json

import pytest
from PIL import Image

from apps.llm.errors import LLMError
from apps.llm.types import ChatResult
from apps.services import clients
from apps.services.keys import NoKeyAvailable
from apps.workflows import image_finder as f
from apps.workflows import runner
from apps.workflows.assets import AssetError
from apps.workflows.models import Asset, Run

C = clients.ImageCandidate


def test_rank_filters_small_dedupes_and_prefers_fit():
    cands = [
        C("tiny", "u1", 300, 200, "p"),
        C("ok-wide", "u2", 1600, 900, "p"),
        C("ok-43", "u3", 1600, 1200, "p"),
        C("dup", "u3", 1600, 1200, "p"),
        C("unknown", "u4", None, None, "p"),
        C("panorama", "u5", 3000, 700, "p"),
    ]
    out = f.rank(cands, "hero", None, limit=4)
    assert [c.title for c in out][:2] == ["ok-43", "ok-wide"]  # closest to 1.5:1 first
    assert "tiny" not in [c.title for c in out] and [c.title for c in out].count("dup") == 0
    assert out[-1].title in ("unknown", "panorama")  # allowed, but last
    portrait = f.rank(
        [C("land", "a", 1600, 900, "p"), C("port", "b", 1080, 1350, "p")],
        "background",
        {"width": 1080, "height": 1350},
    )
    assert portrait[0].title == "port"  # backgrounds follow the canvas aspect


def test_numbered_sheet(tmp_path):
    paths = []
    for i, color in enumerate(["red", "green", "blue"]):
        p = tmp_path / f"{i}.jpg"
        Image.new("RGB", (800, 600), color).save(p)
        paths.append(p)
    out = f.numbered_sheet(paths, tmp_path / "r" / "sheet.jpg")
    assert out.exists() and Image.open(out).width > 800


def test_merge_asset_maps_appends_without_duplicates():
    assert f.merge_asset_maps({"s1": ["a"]}, {"s1": ["a", "b"], "s2": []}) == {
        "s1": ["a", "b"],
        "s2": [],
    }


# ---------------------------------------------------------------- fakes
class Env:
    def __init__(self, monkeypatch, tmp_path):
        self.root = tmp_path / "job"
        self.llm_calls, self.search_calls = [], []
        self.plan = {"queries": ["Milad Tower Tehran", "برج میلاد"]}
        self.pick = {"best": 1, "reason": "clear"}
        self.llm_error = None
        self.cands = [
            C("a", "http://i/a.jpg", 1600, 1200, "http://p/a"),
            C("b", "http://i/b.jpg", 1800, 1000, "http://p/b"),
        ]
        self.bad_urls = set()
        monkeypatch.setattr("apps.llm.router.generate", self.generate)
        monkeypatch.setattr(clients, "firecrawl_image_search", self.search)
        monkeypatch.setattr(f, "register_image", self.register)

    def generate(self, profile, messages, **kw):
        last = messages[-1]["content"]
        n_img = sum(
            1
            for m in messages
            if isinstance(m["content"], list)
            for p in m["content"]
            if p["type"] == "image_url"
        )
        self.llm_calls.append((profile, n_img))
        if self.llm_error and profile == self.llm_error[0]:
            raise self.llm_error[1]
        body = self.plan if "QueryPlan" in last else self.pick
        return ChatResult(text=json.dumps(body))

    def search(self, q, limit=8):
        self.search_calls.append(q)
        return list(self.cands)

    def register(self, run_id, root, url, **kw):
        if url in self.bad_urls:
            raise AssetError("not an image")
        name = "img_" + url.rsplit("/", 1)[1].split(".")[0] * 4
        (root / "assets").mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (160, 120), "#445566").save(root / "assets" / f"{name}.jpg")
        a, _ = Asset.objects.get_or_create(
            run_id=run_id,
            asset_id=name,
            defaults=dict(
                path=f"assets/{name}.jpg",
                sha256=name,
                mime="image/jpeg",
                width=1600,
                height=1200,
                size_bytes=1,
                source_url=url,
                page_url=kw.get("page_url", ""),
                meta={"luminance": 0.4},
            ),
        )
        return a


@pytest.fixture
def env(monkeypatch, tmp_path):
    return Env(monkeypatch, tmp_path)


def need(**kw):
    return f.Need(key="s1", query="برج میلاد تهران", purpose="hero", **kw)


@pytest.mark.django_db
def test_happy_path_one_text_call_one_vision_call_with_one_sheet(env):
    run = Run.objects.create(workflow="t")
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["status"] == "ok" and rep["verified"] and rep["asset_id"].startswith("img_")
    assert len(rep["alternates"]) == 1 and rep["downloaded"] == 2
    # original wording is searched too (FA + EN + the expanded ones)
    assert env.search_calls[0] == "برج میلاد تهران" and "Milad Tower Tehran" in env.search_calls
    # pixels reach a model exactly once: ONE numbered sheet inside the vision call, nowhere else
    assert env.llm_calls == [("image_query", 0), ("vision", 1)]
    assert (env.root / "renders" / "finder" / "s1.jpg").exists()


@pytest.mark.django_db
def test_vision_picks_second_and_can_reject_all(env):
    run = Run.objects.create(workflow="t")
    env.pick = {"best": 2, "reason": "sharper"}
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    first = f.find_one(
        need(), run_id=run.id, root=env.root
    )  # same run, same images: ids are stable
    assert rep["asset_id"] == first["asset_id"] and rep["alternates"] != [rep["asset_id"]]
    env.pick = {"best": 0, "reason": "watermarks"}
    rej = f.find_one(need(), run_id=run.id, root=env.root)
    assert rej["status"] == "rejected" and rej["asset_id"] is None and "watermarks" in rej["reason"]


@pytest.mark.django_db
def test_degrades_gracefully(env):
    run = Run.objects.create(workflow="t")
    env.llm_error = ("image_query", LLMError("overloaded", "x", status=503))
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert (
        rep["queries"] == ["برج میلاد تهران"] and rep["status"] == "ok"
    )  # still searches the original query
    env.llm_error = ("vision", LLMError("overloaded", "x", status=503))
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert (
        rep["status"] == "ok" and rep["verified"] is False and "vision unavailable" in rep["reason"]
    )
    env.bad_urls = {"http://i/a.jpg"}
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["downloaded"] == 1 and any("not an image" in p for p in rep["problems"])
    env.bad_urls = {"http://i/a.jpg", "http://i/b.jpg"}
    assert f.find_one(need(), run_id=run.id, root=env.root)["status"] == "download_failed"
    env.cands = []
    assert f.find_one(need(), run_id=run.id, root=env.root)["status"] == "none_found"


@pytest.mark.django_db
def test_search_key_exhaustion_is_reported_not_raised(env, monkeypatch):
    run = Run.objects.create(workflow="t")

    def boom(q, limit=8):
        raise NoKeyAvailable("no usable firecrawl key (tried: a:quota)")

    monkeypatch.setattr(clients, "firecrawl_image_search", boom)
    rep = f.find_one(need(), run_id=run.id, root=env.root)
    assert rep["status"] == "none_found" and "no usable firecrawl key" in rep["problems"][0]


@pytest.mark.django_db(transaction=True)
def test_standalone_workflow_parallel_needs(env, settings, tmp_path, monkeypatch):
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    settings.MEDIA_ROOT = tmp_path
    monkeypatch.setattr(runner, "_checkpointer", None)
    run = Run.objects.create(
        workflow="image_finder",
        input={
            "needs": [
                {"key": "s1", "query": "tower", "purpose": "hero"},
                {"key": "s2", "query": "bridge", "purpose": "inline"},
            ]
        },
    )
    runner.execute(run.id)
    run.refresh_from_db()
    assert run.status == "done", run.error
    assert set(run.output["assets"]) == {"s1", "s2"} and all(
        len(v) == 1 for v in run.output["assets"].values()
    )
    assert {r["key"] for r in run.output["reports"]} == {"s1", "s2"}
    empty = Run.objects.create(workflow="image_finder", input={"needs": []})
    runner.execute(empty.id)
    empty.refresh_from_db()
    assert empty.status == "done", empty.error


@pytest.mark.django_db
def test_rank_drops_blocked_hosts_and_find_one_fills_quota(env):
    cands = [
        C("ig", "https://lookaside.instagram.com/seo/a.jpg", 1600, 1200, "p"),
        C("fb", "https://lookaside.fbsbx.com/a.jpg", 1600, 1200, "p"),
        C("alamy", "https://www.alamy.com/photo.jpg", 1600, 1200, "https://alamy.com/p"),
        *[C(f"ok{i}", f"http://i/{i}.jpg", 1600, 1200, "http://p") for i in range(6)],
    ]
    ranked = f.rank(cands, "hero", None, limit=10)
    assert len(ranked) == 6
    assert all("instagram" not in c.image_url and "alamy" not in c.image_url for c in ranked)

    run = Run.objects.create(workflow="t")
    env.cands = cands
    env.bad_urls = {"http://i/0.jpg"}
    rep = f.find_one(need(), run_id=run.id, root=env.root, max_candidates=4)
    assert rep["status"] == "ok" and rep["downloaded"] == 4


def test_fetch_image_bytes_wraps_httpx_errors():
    from apps.workflows.assets import fetch_image_bytes

    with pytest.raises(AssetError, match="network error:"):
        fetch_image_bytes("http://127.0.0.1:1/x.png", allow_private=True)
