"""Phase 36: multi-network publishing, linear approve/reject reporting, and Instagram."""

import io
from types import SimpleNamespace

import httpx
import pytest
from PIL import Image

from apps.social import instagram, media, publish
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import orchestrate, runner, threads
from apps.workflows.agent_loop import Ctx
from apps.workflows.workspace import SCOPES, Workspace
from tests.test_social import (
    TOKEN,
    make_run,
)
from tests.test_social import (
    acc as acc_fixture,
)
from tests.test_social import (
    chat_calls as chat_calls_fixture,
)
from tests.test_social import (
    env as env_fixture,
)
from tests.test_social import (
    owner as owner_fixture,
)

acc = acc_fixture
chat_calls = chat_calls_fixture
env = env_fixture
owner = owner_fixture

pytestmark = pytest.mark.django_db

IG_TOKEN = "EAAB1234567890_SECRET_IG_TOKEN"
IG_ID = "17841400000000000"


def _make_bale():
    return SocialAccount.objects.create(
        platform="bale", token=TOKEN, channel_id="@balechan", base_url="https://tapi.bale.ai"
    )


def _make_ig(base_url="https://graph.facebook.com"):
    return SocialAccount.objects.create(
        platform="instagram", token=IG_TOKEN, channel_id=IG_ID, base_url=base_url
    )


def _make_run_size(env, size, scenes=("s1", "s2")):
    run = make_run(env, scenes=())
    d = runner.workspace_root(run.id) / "renders" / "main"
    d.mkdir(parents=True, exist_ok=True)
    for i, sid in enumerate(scenes):
        Image.new("RGB", size, (20 * i, 60, 100)).save(d / f"{sid}.png")
    return run


def test_each_network_has_its_own_pending_post(env, acc):
    _make_bale()
    run = make_run(env)
    tg1 = publish.propose(run.id, ["s1", "s2"], "tg 1", "telegram")
    b1 = publish.propose(run.id, ["s1", "s2"], "bale 1", "bale")
    assert tg1.status == "pending" and b1.status == "pending"

    tg2 = publish.propose(run.id, ["s1"], "tg 2", "telegram")
    tg1.refresh_from_db()
    b1.refresh_from_db()
    assert tg1.status == "superseded"
    assert tg2.status == "pending"
    assert b1.status == "pending"

    ctx = publish.card_ctx(run)
    assert len(ctx["publish_posts"]) == 2
    assert ctx["publish_sig"]


def test_publish_social_tool(env, acc):
    run = make_run(env)
    spec = next(t for t in orchestrate.tools() if t.name == "publish_social")
    assert spec.pauses
    ctx = Ctx(
        run.id, "orchestrator", Workspace(runner.workspace_root(run.id), SCOPES["orchestrator"]), {}
    )

    out = spec.fn(
        ctx,
        spec.args(
            slides=["s1", "s2"],
            posts=[
                {"platform": "telegram", "caption": "تلگرام"},
                {"platform": "instagram", "caption": "اینستا"},
            ],
        ),
    )
    assert not out.text.startswith("ERROR")
    assert "تلگرام" in out.text and "اینستاگرام" in out.text
    assert SocialPost.objects.filter(run=run, status="pending").count() == 1

    only_ig = spec.fn(
        ctx,
        spec.args(
            slides=["s1"],
            posts=[{"platform": "instagram", "caption": "اینستا"}],
        ),
    )
    assert only_ig.text.startswith("ERROR:")

    dup = spec.fn(
        ctx,
        spec.args(
            slides=["s1"],
            posts=[
                {"platform": "telegram", "caption": "a"},
                {"platform": "telegram", "caption": "b"},
            ],
        ),
    )
    assert dup.text.startswith("ERROR")


def test_report_waits_for_the_last_decision_and_comes_once(env, acc):
    _make_bale()
    run = make_run(env)
    tg = publish.propose(run.id, ["s1"], "tg", "telegram")
    bl = publish.propose(run.id, ["s1"], "bale", "bale")
    assert publish.take_report(run.id) == ""

    tg.status = SocialPost.Status.SENT
    tg.remote_url = "https://t.me/mychannel/10"
    tg.save(update_fields=["status", "remote_url"])
    assert publish.take_report(run.id) == ""

    # wait_for_all=False returns already decided posts while another still waits
    note = publish.take_report(run.id, wait_for_all=False)
    assert "تلگرام" in note and "منتشر شد" in note and "بله" not in note

    bl.status = SocialPost.Status.REJECTED
    bl.feedback = "کپشن کوتاه‌تر"
    bl.save(update_fields=["status", "feedback"])
    report = publish.take_report(run.id)
    assert "بله" in report and "کپشن کوتاه‌تر" in report
    assert publish.take_report(run.id) == ""

    # fresh pair: one report covering both networks once both are decided
    tg2 = publish.propose(run.id, ["s1"], "tg2", "telegram")
    bl2 = publish.propose(run.id, ["s1"], "bl2", "bale")
    tg2.status = SocialPost.Status.SENT
    tg2.remote_url = "https://t.me/mychannel/11"
    tg2.save(update_fields=["status", "remote_url"])
    assert publish.take_report(run.id) == ""
    bl2.status = SocialPost.Status.REJECTED
    bl2.feedback = "اسلاید ۲ حذف شود"
    bl2.save(update_fields=["status", "feedback"])
    combined = publish.take_report(run.id)
    assert "تلگرام" in combined and "بله" in combined and "اسلاید ۲ حذف شود" in combined
    assert publish.take_report(run.id) == ""


def test_only_the_last_decision_starts_the_agent(owner, env, acc, monkeypatch, chat_calls):
    _make_bale()
    run = make_run(env)
    tg = publish.propose(run.id, ["s1"], "tg", "telegram")
    bl = publish.propose(run.id, ["s1"], "bale", "bale")

    def fake_send(post):
        post.status = SocialPost.Status.SENT
        post.remote_url = f"https://example.com/{post.platform}/1"
        post.save(update_fields=["status", "remote_url"])
        return post

    monkeypatch.setattr(publish, "send", fake_send)
    assert owner.post(f"/panel/runs/{run.id}/publish/{tg.id}/approve/").status_code == 200
    assert chat_calls == []
    assert owner.post(f"/panel/runs/{run.id}/publish/{bl.id}/approve/").status_code == 200
    assert len(chat_calls) == 1
    assert "تلگرام" in chat_calls[0][1] and "بله" in chat_calls[0][1]


def test_instagram_carousel_and_container_reuse(env, monkeypatch):
    ig_acc = _make_ig()
    monkeypatch.setattr(instagram, "sleep", lambda _s: None)

    calls = []
    status_seq = []
    seen_containers = []

    def fake_call(account, method, path, params=None, timeout=60.0):
        calls.append((method, path, params))
        if method == "POST" and path.endswith("/media"):
            if params.get("is_carousel_item") == "true":
                return {"id": f"child_{len(calls)}"}
            if params.get("media_type") == "CAROUSEL":
                return {"id": "parent_99"}
            return {"id": "single_1"}
        if method == "GET" and path.startswith(("child_", "parent_", "single_", "old_")):
            st = status_seq.pop(0) if status_seq else "FINISHED"
            return {"status_code": st, "status": st}
        if method == "POST" and path.endswith("/media_publish"):
            return {"id": "media_777"}
        if method == "GET" and path == "media_777":
            return {"permalink": "https://www.instagram.com/p/ABC/"}
        if method == "GET" and path.endswith("/media"):
            return {
                "data": [{"id": "latest_888", "permalink": "https://www.instagram.com/p/LATEST/"}]
            }
        raise AssertionError((method, path, params))

    monkeypatch.setattr(instagram, "call", fake_call)

    # 3-slide carousel
    res = instagram.publish(
        ig_acc,
        ["https://pub/1.jpg", "https://pub/2.jpg", "https://pub/3.jpg"],
        "caption",
        on_container=lambda cid: seen_containers.append(cid),
    )
    child_calls = [
        c for c in calls if c[0] == "POST" and (c[2] or {}).get("is_carousel_item") == "true"
    ]
    assert len(child_calls) == 3
    carousel_call = next(
        c for c in calls if c[0] == "POST" and (c[2] or {}).get("media_type") == "CAROUSEL"
    )
    assert len(carousel_call[2]["children"].split(",")) == 3
    assert seen_containers == ["parent_99"]
    pub_call = next(c for c in calls if c[0] == "POST" and c[1].endswith("/media_publish"))
    assert pub_call[2]["creation_id"] == "parent_99"
    assert res == {"id": "media_777", "permalink": "https://www.instagram.com/p/ABC/"}

    # 1-slide photo
    calls.clear()
    res1 = instagram.publish(ig_acc, ["https://pub/1.jpg"], "hello")
    assert calls[0][0] == "POST" and calls[0][2] == {
        "image_url": "https://pub/1.jpg",
        "caption": "hello",
    }
    assert res1["id"] == "media_777"

    # Existing FINISHED container: no new creation
    calls.clear()
    status_seq[:] = ["FINISHED"]
    res2 = instagram.publish(ig_acc, ["https://pub/1.jpg"], "hello", container="old_fin")
    assert not any(c[0] == "POST" and c[1].endswith("/media") for c in calls)
    assert res2["id"] == "media_777"

    # Existing PUBLISHED container: media_publish not called
    calls.clear()
    status_seq[:] = ["PUBLISHED"]
    res3 = instagram.publish(ig_acc, ["https://pub/1.jpg"], "hello", container="old_pub")
    assert not any(c[1].endswith("/media_publish") for c in calls)
    assert res3 == {"id": "latest_888", "permalink": "https://www.instagram.com/p/LATEST/"}

    # Existing EXPIRED container: recreate from scratch
    calls.clear()
    status_seq[:] = ["EXPIRED", "FINISHED"]
    res4 = instagram.publish(ig_acc, ["https://pub/1.jpg"], "hello", container="old_exp")
    assert any(c[0] == "POST" and c[1].endswith("/media") for c in calls)
    assert res4["id"] == "media_777"


def test_instagram_rules(env, settings):
    _make_ig()
    settings.PUBLIC_BASE_URL = "https://pub.example.com"
    tall_run = _make_run_size(env, (108, 192), scenes=("s1",))
    with pytest.raises(publish.PublishError):
        publish.propose(tall_run.id, ["s1"], "hello", "instagram")

    run = make_run(env)
    with pytest.raises(publish.PublishError):
        publish.propose(run.id, ["s1"], "a" * (instagram.MAX_CAPTION + 1), "instagram")
    tags = " ".join(f"#t{i}" for i in range(instagram.MAX_HASHTAGS + 1))
    with pytest.raises(publish.PublishError):
        publish.propose(run.id, ["s1"], tags, "instagram")

    settings.PUBLIC_BASE_URL = ""
    with pytest.raises(publish.PublishError):
        publish.propose(run.id, ["s1"], "hello", "instagram")

    settings.PUBLIC_BASE_URL = "https://pub.example.com"
    post = publish.propose(run.id, ["s1"], "متن **پررنگ**", "instagram")
    assert post.caption == "متن پررنگ" and "**" not in post.caption


def test_instagram_call_keeps_the_token_out(env, monkeypatch):
    ig_acc = _make_ig()
    seen = {}

    def fake_get(url, params=None, headers=None, timeout=None):
        seen["url"] = url
        seen["headers"] = headers
        return SimpleNamespace(
            status_code=400,
            text="",
            json=lambda: {"error": {"code": 190, "message": f"Invalid {IG_TOKEN}"}},
        )

    monkeypatch.setattr(httpx, "get", fake_get)
    with pytest.raises(instagram.InstagramError) as e:
        instagram.call(ig_acc, "GET", IG_ID, {"fields": "username"})
    assert IG_TOKEN not in seen["url"]
    assert seen["headers"]["Authorization"] == f"Bearer {IG_TOKEN}"
    assert e.value.kind == "auth" and IG_TOKEN not in e.value.message and "***" in e.value.message

    assert instagram.classify(400, 190) == "auth"
    assert instagram.classify(400, 10) == "permission"
    assert instagram.classify(400, 4) == "rate_limit"
    assert instagram.classify(500, None) == "server"
    assert instagram.classify(400, 100) == "bad_request"


def test_public_slide_route(client, env, settings, monkeypatch):
    _make_ig()
    settings.PUBLIC_BASE_URL = "https://pub.example.com"
    run = make_run(env, scenes=("s1",))
    post = publish.propose(run.id, ["s1"], "hi", "instagram")
    sha = post.slides[0]["sha256"]
    full = media.public_url(run.id, "s1", sha)
    path = full.removeprefix(settings.PUBLIC_BASE_URL)

    r = client.get(path)
    assert r.status_code == 200 and r["Content-Type"] == "image/jpeg"
    assert Image.open(io.BytesIO(r.content)).format == "JPEG"

    # tampered token
    assert client.get(path.replace(".jpg", "x.jpg")).status_code == 404

    # expired token
    monkeypatch.setattr(media, "TTL_S", -1)
    assert client.get(path).status_code == 404
    monkeypatch.setattr(media, "TTL_S", 3600)

    # changed PNG invalidates old URL
    Image.new("RGB", (108, 135), (255, 0, 0)).save(
        runner.workspace_root(run.id) / "renders" / "main" / "s1.png"
    )
    assert client.get(path).status_code == 404


def test_instagram_account_form_and_page(owner):
    page = owner.get("/panel/social/").content.decode()
    assert 'id="social-instagram"' in page

    bad = owner.post(
        "/panel/social/instagram/save/",
        {"token": IG_TOKEN, "channel_id": "@myaccount", "base_url": "https://graph.facebook.com"},
    )
    assert "channel_id" in bad.context["form"].errors
    assert not SocialAccount.objects.filter(platform="instagram").exists()

    ok = owner.post(
        "/panel/social/instagram/save/",
        {"token": IG_TOKEN, "channel_id": IG_ID, "base_url": "https://graph.facebook.com"},
    )
    assert ok.status_code == 200
    body = ok.content.decode()
    assert IG_TOKEN not in body
    acc = SocialAccount.objects.get(platform="instagram")
    assert acc.masked in body


def test_note_merges_into_a_trailing_user_message(env):
    run = make_run(env)
    threads.save(
        run.id,
        "orchestrator",
        [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [{"id": "c1", "function": {"name": "x", "arguments": "{}"}}],
            },
            {"role": "tool", "tool_call_id": "c1", "name": "x", "content": "ok"},
        ],
    )
    threads.note(run.id, "orchestrator", "NOTE 1")
    msgs = threads.load(run.id, "orchestrator")
    assert len(msgs) == 3 and msgs[-1] == {"role": "user", "content": "NOTE 1"}

    threads.note(run.id, "orchestrator", "NOTE 2")
    msgs2 = threads.load(run.id, "orchestrator")
    assert len(msgs2) == 3 and msgs2[-1]["content"] == "NOTE 1\n\nNOTE 2"
