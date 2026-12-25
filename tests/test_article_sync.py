import io
import json

import httpx
import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory
from PIL import Image

from apps.sync import article_push, tasks
from apps.sync import articles as sync_articles
from apps.sync.client import FarabakhshClient, SyncError
from apps.sync.models import SyncRecord
from apps.workflows import articles as wf_articles
from apps.workflows import runner
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db

GOOD = """# راهنمای **کانال**
**مقدمه:** متن شروع.

<figure>
  <img src="../assets/a.jpg" alt="عکس">
  <figcaption>زیرنویس</figcaption>
</figure>

<figure>
  <video controls preload="metadata" src="../assets/v.mp4"></video>
  <figcaption>ویدیو</figcaption>
</figure>

##### ریزتیتر

نشانی https://example.com/a، فایل main.md

3. سه

| a | b |
|--:|:-:|
| 1 | 2 |
"""


@pytest.fixture
def art(tmp_path, settings, monkeypatch):
    settings.MEDIA_ROOT = tmp_path
    settings.FARABAKHSH_BASE_URL = "https://fb.test"
    settings.FARABAKHSH_SYNC_TOKEN = "t"
    monkeypatch.setattr(runner, "workspace_root", lambda run_id: tmp_path / "jobs" / str(run_id))
    run = Run.objects.create(workflow="test")
    root = runner.workspace_root(run.pk)
    (root / "article").mkdir(parents=True)
    (root / "assets").mkdir()
    Image.new("RGB", (1600, 900), (10, 20, 30)).save(root / "assets" / "a.jpg")
    (root / "assets" / "v.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"0" * 100)
    (root / "assets" / "logo.svg").write_text("<svg/>", encoding="utf-8")
    (root / "article" / "main.md").write_text(GOOD, encoding="utf-8")
    return run, root


def make_record(run):
    st = sync_articles.state(run, "article/main.md")
    return tasks.enqueue(
        SyncRecord.Kind.ARTICLE,
        st["external_id"],
        st["content_sha"],
        {"run_id": str(run.pk), "path": "article/main.md"},
        dispatch=False,
    )


@pytest.mark.parametrize(
    "rel",
    ["../../.env", "article/../../x.md", "notes/a.md", "/etc/hosts", "article/a.txt", ""],
)
def test_only_files_directly_inside_article_are_readable(art, rel):
    run, root = art
    (root / "notes").mkdir()
    (root / "notes" / "a.md").write_text("# x", encoding="utf-8")
    (root / "article" / "a.txt").write_text("# x", encoding="utf-8")
    assert sync_articles.state(run, rel)["exists"] is False


def test_agent_format_converts_cleanly(art):
    run, _ = art
    st = sync_articles.state(run, "article/main.md")
    html = st["body_html"]
    assert st["problems"] == []
    assert st["title"] == "راهنمای کانال"
    assert st["excerpt"] == "مقدمه: متن شروع."
    assert html.count("media/") == 2 and st["cover"]["variants"]
    assert "<h4>ریزتیتر</h4>" in html
    assert 'href="https://example.com/a"' in html and "</a>،" in html
    assert "http://main.md" not in html
    assert '<ol start="3">' in html and 'style="text-align:right"' in html


@pytest.mark.parametrize(
    "snippet",
    [
        '<img src="../assets/missing.jpg" alt="x">',
        '<img src="../assets/logo.svg" alt="x">',
        '<img src="../assets/a.jpg">',
        '<img src="https://x.test/a.jpg" alt="x">',
        '<img src="data:image/png;base64,AAAA" alt="x">',
        '<img src="../assets/v.mp4" alt="x">',
        '<video controls src="../assets/clip.mov"></video>',
        "<video controls></video>",
        '<video controls src="../assets/v.mp4" poster="data:image/png;base64,AA"></video>',
        "![](../assets/a.jpg)",
        "[فایل](../assets/a.pdf)",
    ],
)
def test_anything_unsendable_blocks_publishing(art, snippet):
    run, root = art
    (root / "assets" / "clip.mov").write_bytes(b"x")
    (root / "article" / "main.md").write_text(f"# t\n\n{snippet}\n", encoding="utf-8")
    assert sync_articles.state(run, "article/main.md")["problems"]


def test_corrupt_image_is_reported_not_swallowed(art):
    run, root = art
    (root / "assets" / "a.jpg").write_bytes(b"not an image")
    assert any("ناموفق" in p for p in sync_articles.state(run, "article/main.md")["problems"])


def test_hash_follows_media_bytes_not_mtime(art):
    _, root = art
    first = sync_articles.content_hash(root, "article/main.md")
    picture = root / "assets" / "a.jpg"
    picture.write_bytes(picture.read_bytes())  # identical re-render
    assert sync_articles.content_hash(root, "article/main.md") == first
    Image.new("RGB", (800, 600), (200, 0, 0)).save(picture)
    assert sync_articles.content_hash(root, "article/main.md") != first


def test_edited_article_is_never_pushed_without_approval(art):
    run, root = art
    rec = make_record(run)
    (root / "article" / "main.md").write_text(GOOD + "\nویرایش", encoding="utf-8")
    with pytest.raises(SyncError) as err:
        article_push.push_article(rec)
    assert err.value.kind == "stale" and err.value.is_fatal
    out = io.StringIO()
    call_command("site_sync_all", stdout=out)
    assert "skipped (changed or missing): 1" in out.getvalue()


def test_publish_during_push_is_not_lost(art, monkeypatch):
    run, _ = art
    rec = make_record(run)

    def slow_push(r):
        tasks.enqueue(r.kind, r.key, "b" * 64, r.meta, dispatch=False)
        return {"url": "https://fb.test/articles/x/"}

    monkeypatch.setattr(tasks, "_dispatch", slow_push)
    assert tasks.run_record(rec.pk) == "done"
    old = rec.wanted_sha
    rec.refresh_from_db()
    assert (rec.status, rec.wanted_sha) == (SyncRecord.Status.PENDING, "b" * 64)
    assert rec.content_sha == old and rec.remote_url  # the first version is live


def client_answering(status, body):
    transport = httpx.MockTransport(lambda request: httpx.Response(status, json=body))
    return FarabakhshClient("https://fb.test", "t", transport=transport)


def test_unpublish_of_a_queued_article_cancels_it(art):
    run, _ = art
    rec = make_record(run)
    client = client_answering(404, {"ok": False, "code": "not_found"})
    article_push.unpublish_article(rec.key, client=client)
    rec.refresh_from_db()
    assert rec.status == SyncRecord.Status.IDLE and rec.remote_url == ""
    assert tasks.run_record(rec.pk) == "skipped"


def test_failed_unpublish_keeps_the_queue(art):
    run, _ = art
    rec = make_record(run)
    with pytest.raises(SyncError):
        article_push.unpublish_article(rec.key, client=client_answering(500, {}))
    rec.refresh_from_db()
    assert rec.status == SyncRecord.Status.PENDING


def test_unpublish_while_sending_is_refused(art):
    run, _ = art
    rec = make_record(run)
    SyncRecord.objects.filter(pk=rec.pk).update(status=SyncRecord.Status.RUNNING)
    with pytest.raises(SyncError) as err:
        article_push.unpublish_article(rec.key, client=client_answering(200, {"ok": True}))
    assert err.value.kind == "busy"


def test_publish_without_configuration_says_so(art, settings):
    from apps.panel import views_site

    run, _ = art
    settings.FARABAKHSH_SYNC_TOKEN = ""
    request = RequestFactory().post("/", {"path": "article/main.md"})
    request.user = get_user_model().objects.create_user(
        "s", password="p", is_staff=True, is_superuser=True
    )
    response = views_site.article_publish(request, pk=run.pk)
    assert response.status_code == 422
    assert json.loads(response["HX-Trigger"])["toast"]["kind"] == "error"
    assert not SyncRecord.objects.exists()


def test_lint_rejects_unpublishable_formats(tmp_path):
    text = '# t\n\n<video src="../assets/a.mov"></video>\n<img src="../assets/l.svg">'
    issues = wf_articles.lint_article(text, {"assets/a.mov", "assets/l.svg"}, tmp_path)
    assert len(issues) == 2


@pytest.mark.parametrize(
    "text,expected",
    [
        ("# t\nlead right after title", "lead right after title"),
        ("# t\n\n**lead** bold", "lead bold"),
        ("# t\n\n- item\n\n---\n\n```\ncode\n\nmore\n```\n\nreal", "real"),
    ],
)
def test_excerpt(text, expected):
    assert wf_articles._excerpt(text) == expected


def test_status_signature_follows_queryset_updates(art):
    run, _ = art
    rec = make_record(run)
    before = sync_articles.status_signature(run.pk)
    SyncRecord.objects.filter(pk=rec.pk).update(status=SyncRecord.Status.DONE)
    assert before and sync_articles.status_signature(run.pk) != before
