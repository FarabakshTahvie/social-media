"""Phase 34: social accounts (Telegram) and publishing slides only after the user's approval."""

import json
from types import SimpleNamespace

import httpx
import pytest
from cryptography.fernet import Fernet
from django.contrib.auth.models import User
from django.db import connection
from PIL import Image

from apps.social import publish, telegram
from apps.social.models import SocialAccount, SocialPost
from apps.workflows import guards, orchestrate, prompts, runner
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Run, RunMessage
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db

TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"
SAVE = "/panel/social/telegram/save/"


@pytest.fixture
def env(settings, tmp_path):
    settings.FIELD_ENCRYPTION_KEY = Fernet.generate_key().decode()
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"
    return tmp_path


@pytest.fixture
def owner(client, env):
    user = User.objects.create_user("owner", password="***", is_staff=True)
    client.force_login(user)
    return client


@pytest.fixture
def acc(env):
    return SocialAccount.objects.create(
        platform="telegram", token=TOKEN, channel_id="@mychannel", base_url="https://tg.example.com"
    )


def make_run(env, scenes=("s1", "s2")):
    run = Run.objects.create(
        workflow="slides", title="t", status=Run.Status.DONE, input={}, output={}
    )
    d = runner.workspace_root(run.id) / "renders" / "main"
    d.mkdir(parents=True)
    for i, sid in enumerate(scenes):
        Image.new("RGB", (108, 135), (10 * i, 40, 80)).save(d / f"{sid}.png")
    return run


class FakeTg:
    def __init__(self):
        self.calls = []

    def __call__(self, account, method, data=None, files=None, timeout=60.0):
        self.calls.append({"method": method, "data": data, "files": files})
        return {"message_id": 77, "chat": {"id": -100, "username": "mychannel"}}


@pytest.fixture
def chat_calls(monkeypatch):
    started = []
    monkeypatch.setattr(
        runner,
        "start_chat",
        lambda run_id, text, user_message_id=None: started.append((run_id, text)),
    )
    return started


# ------------------------------------------------------------------ settings page
def test_save_encrypts_token_and_never_renders_it(owner):
    r = owner.post(
        SAVE, {"token": TOKEN, "channel_id": "@mychannel", "base_url": "https://tg.example.com/"}
    )
    assert r.status_code == 200 and TOKEN not in r.content.decode()
    acc = SocialAccount.objects.get(platform="telegram")
    assert acc.token == TOKEN and acc.base_url == "https://tg.example.com"
    with connection.cursor() as cur:
        cur.execute("select token from social_socialaccount")
        assert TOKEN not in cur.fetchone()[0]
    # a blank token keeps the stored one
    owner.post(SAVE, {"token": "", "channel_id": "-1001234567890", "base_url": ""})
    acc.refresh_from_db()
    assert acc.token == TOKEN and acc.channel_id == "-1001234567890" and acc.base_url == ""
    assert TOKEN not in owner.get("/panel/social/").content.decode()


def test_form_rejects_bad_values(owner):
    r = owner.post(
        SAVE,
        {
            "token": "abc",
            "channel_id": "mychannel",
            "base_url": "https://x.example.com/bot123456:AAAA",
        },
    )
    assert set(r.context["form"].errors) == {"token", "channel_id", "base_url"}
    assert SocialAccount.objects.count() == 0
    r = owner.post(SAVE, {"token": "", "channel_id": "@mychannel", "base_url": ""})
    assert set(r.context["form"].errors) == {"token"}


def test_connection_ok_and_bot_not_admin(acc, monkeypatch):
    member = {"status": "administrator", "can_post_messages": True}

    def fake(account, method, data=None, files=None, timeout=60.0):
        return {
            "getMe": {"id": 5, "username": "mybot"},
            "getChat": {"title": "Chan", "type": "channel"},
            "getChatMember": member,
        }[method]

    monkeypatch.setattr(telegram, "call", fake)
    ok = telegram.test_connection(acc)
    assert ok["ok"] and ok["bot"] == "mybot" and ok["channel"] == "Chan"
    member["can_post_messages"] = False
    bad = telegram.test_connection(acc)
    assert not bad["ok"] and bad["kind"] == "not_admin"


def test_test_endpoint_renders_result(owner, acc, monkeypatch):
    monkeypatch.setattr(
        telegram,
        "test_connection",
        lambda a: {"ok": False, "kind": "network", "error": "ConnectError"},
    )
    r = owner.post("/panel/social/telegram/test/")
    assert r.status_code == 200 and r.context["result"]["fa_error"]


# --------------------------------------------------------------------- telegram client
def test_call_uses_proxy_base_and_scrubs_token(acc, monkeypatch):
    seen = {}

    def fake_post(url, data=None, files=None, timeout=None):
        seen["url"] = url
        return SimpleNamespace(
            status_code=401,
            text="",
            json=lambda: {"ok": False, "description": f"Unauthorized {TOKEN}"},
        )

    monkeypatch.setattr(telegram.httpx, "post", fake_post)
    with pytest.raises(telegram.TelegramError) as e:
        telegram.call(acc, "getMe")
    assert seen["url"] == f"https://tg.example.com/bot{TOKEN}/getMe"
    assert e.value.kind == "auth" and TOKEN not in e.value.message and "***" in e.value.message


def test_network_error_message_has_no_token(acc, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError(f"failed {TOKEN}")

    monkeypatch.setattr(telegram.httpx, "post", boom)
    with pytest.raises(telegram.TelegramError) as e:
        telegram.call(acc, "getMe")
    assert e.value.kind == "network" and TOKEN not in str(e.value)


def test_build_rich_message_and_escape():
    one = telegram.build_rich_message(["s1"], "cap")
    assert one["markdown"] == "![](tg://photo?id=s1)\n\ncap"
    many = telegram.build_rich_message(["s1", "s2"], "cap")
    assert many["markdown"].startswith("<tg-slideshow>")
    assert many["markdown"].index("id=s1") < many["markdown"].index("id=s2")
    assert [m["id"] for m in many["media"]] == ["s1", "s2"]
    assert many["media"][0]["media"] == {"type": "photo", "media": "attach://s1"}
    assert telegram._escape("قیمت $5\n#تگ") == "قیمت \\$5\n\\#تگ"


# -------------------------------------------------------------------- propose and tool
def test_propose_validations_and_superseding(env, acc):
    run = make_run(env)
    for scenes, caption in [
        (["s9"], "x"),
        (["s1"], "<b>x</b>"),
        (["s1"], "![](tg://photo?id=s1)"),
        (["s1"], "  "),
        (["s1"], "x" * (publish.MAX_CAPTION + 1)),
        ([], "x"),
    ]:
        with pytest.raises(publish.PublishError):
            publish.propose(run.id, scenes, caption)
    first = publish.propose(run.id, ["s1", "s2"], "one")
    second = publish.propose(run.id, ["s2"], "two")
    first.refresh_from_db()
    assert first.status == "superseded" and second.status == "pending"
    assert [s["scene"] for s in second.slides] == ["s2"] and len(second.slides[0]["sha256"]) == 64
    SocialAccount.objects.all().delete()
    with pytest.raises(publish.PublishError):
        publish.propose(run.id, ["s1"], "x")


def test_tool_pauses_and_only_prepares(env, acc, monkeypatch):
    run = make_run(env)
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    spec = next(t for t in orchestrate.tools() if t.name == "publish_social")
    assert spec.pauses
    ctx = Ctx(
        run.id, "orchestrator", Workspace(runner.workspace_root(run.id), SCOPES["orchestrator"]), {}
    )
    out = spec.fn(
        ctx, spec.args(slides=["s1", "s2"], posts=[{"platform": "telegram", "caption": "متن"}])
    )
    assert not out.text.startswith("ERROR") and fake.calls == []
    assert SocialPost.objects.get(run=run).status == "pending"
    assert spec.fn(
        ctx, spec.args(slides=["s7"], posts=[{"platform": "telegram", "caption": "x"}])
    ).text.startswith("ERROR:")


def test_orchestrator_prompt_has_publish_rules_in_both_modes():
    for one_builder in (False, True):
        text = prompts.orchestrator_prompt(one_builder)
        assert "publish_social" in text and "Ask first" in text


# ---------------------------------------------------------------- approve / reject
def test_approve_sends_once_and_tells_the_orchestrator(owner, env, acc, monkeypatch, chat_calls):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "کپشن **تست**")
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    url = f"/panel/runs/{run.id}/publish/{post.id}/approve/"
    assert owner.post(url).status_code == 200
    post.refresh_from_db()
    assert post.status == "sent" and post.remote_id == "77"
    assert post.remote_url == "https://t.me/mychannel/77"
    sent = fake.calls[0]
    assert sent["method"] == "sendRichMessage" and sent["data"]["chat_id"] == "@mychannel"
    assert set(sent["files"]) == {"s1", "s2"}
    assert "<tg-slideshow>" in json.loads(sent["data"]["rich_message"])["markdown"]
    assert len(chat_calls) == 1 and "منتشر شد" in chat_calls[0][1]
    assert RunMessage.objects.filter(run=run, role="user").count() == 1
    assert owner.post(url).status_code == 409  # a second click sends nothing
    assert len(fake.calls) == 1 and len(chat_calls) == 1


def test_approve_refuses_when_a_slide_changed_after_the_preview(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1"], "x")
    Image.new("RGB", (108, 135), (250, 0, 0)).save(
        runner.workspace_root(run.id) / "renders" / "main" / "s1.png"
    )
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    owner.post(f"/panel/runs/{run.id}/publish/{post.id}/approve/")
    post.refresh_from_db()
    assert post.status == "pending" and "s1" in post.error
    assert fake.calls == [] and chat_calls == []


def test_telegram_failure_keeps_the_post_pending_and_retry_works(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1"], "x")
    url = f"/panel/runs/{run.id}/publish/{post.id}/approve/"

    def boom(*a, **k):
        raise telegram.TelegramError("network", "ConnectError")

    monkeypatch.setattr(telegram, "call", boom)
    owner.post(url)
    post.refresh_from_db()
    assert post.status == "pending" and "ConnectError" in post.error and chat_calls == []
    monkeypatch.setattr(telegram, "call", FakeTg())
    owner.post(url)
    post.refresh_from_db()
    assert post.status == "sent" and post.error == "" and len(chat_calls) == 1


def test_reject_records_feedback_and_tells_the_orchestrator(
    owner, env, acc, monkeypatch, chat_calls
):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "x")
    fake = FakeTg()
    monkeypatch.setattr(telegram, "call", fake)
    url = f"/panel/runs/{run.id}/publish/{post.id}/reject/"
    assert owner.post(url, {"feedback": "اسلاید ۲ حذف شود"}).status_code == 200
    post.refresh_from_db()
    assert post.status == "rejected" and post.feedback == "اسلاید ۲ حذف شود"
    assert "اسلاید ۲ حذف شود" in chat_calls[0][1] and fake.calls == []
    assert owner.post(url).status_code == 409


def test_run_page_and_flow_show_the_preview_card(owner, env, acc):
    run = make_run(env)
    post = publish.propose(run.id, ["s1", "s2"], "کپشن تست")
    html = owner.get(f"/panel/runs/{run.id}/").content.decode()
    assert 'id="publish-card"' in html and "کپشن تست" in html
    assert "renders/main/s1.png" in html and "renders/main/s2.png" in html
    assert f"/publish/{post.id}/approve/" in html
    flow = owner.get(f"/panel/runs/{run.id}/flow/").content.decode()
    assert 'id="publish-slot"' in flow and 'id="publish-card"' in flow
    sig = publish.card_ctx(run)["publish_sig"]
    publish.reject(post.id, run.id, "")
    gone = owner.get(f"/panel/runs/{run.id}/flow/", {"pp": sig}).content.decode()
    assert 'id="publish-slot"' in gone and 'id="publish-card"' not in gone


def test_social_token_is_scrubbed_from_errors(acc):
    assert guards.safe_error(RuntimeError(f"boom {TOKEN}")) == "RuntimeError: boom ***"
