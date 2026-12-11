import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.panel import views
from apps.workflows import runner, uploads
from apps.workflows.contracts import ScenarioPackage, SceneSpec
from apps.workflows.events import emit, step
from apps.workflows.models import Asset, Run

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.LANGGRAPH_CHECKPOINTER = "memory"


@pytest.fixture
def staff(client, django_user_model):
    u = django_user_model.objects.create_user(
        "owner", password="x", is_staff=True, is_superuser=True
    )
    client.force_login(u)
    return client


def _png(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (108, 135), "#123456").save(path)


def _done_run(**kw):
    sc = {"scenes": [{"id": "s1", "role": "hook", "title": "", "text": "متن"}]}
    run = Run.objects.create(
        workflow="slides",
        status="done",
        output={"scenario": sc},
        input={"topic": "t", "files": [], "refs": []},
        **kw,
    )
    root = runner.workspace_root(run.id)
    (root / "slides" / "main").mkdir(parents=True)
    (root / "slides" / "main" / "s1.html").write_text("<html></html>", encoding="utf-8")
    _png(root / "renders" / "main" / "s1.png")
    return run


def test_page_has_three_regions_and_composer_only_when_chat_is_possible(staff):
    run = _done_run()
    html = staff.get(reverse("panel-run", args=[run.pk])).content.decode()
    assert 'id="flow-poll"' in html and 'id="tree"' in html and 'id="composer"' in html
    assert 'id="strip"' in html and 'data-state="idle"' in html
    failed = Run.objects.create(workflow="slides", status="failed", error="boom")
    html = staff.get(reverse("panel-run", args=[failed.pk])).content.decode()
    assert 'id="composer"' not in html and "اجرا ناموفق بود" in html


def test_poll_is_204_until_something_changes(staff):
    run = _done_run()
    url = reverse("panel-run-flow", args=[run.pk])
    q = {"v": views.flow_version(run, False), "tv": views.tree_version(run)}
    assert staff.get(url, q).status_code == 204
    step(run.id, "گفتگو با Orchestrator")
    r = staff.get(url, q)
    html = r.content.decode()
    assert r.status_code == 200 and 'id="flow"' in html and 'hx-swap-oob="true"' in html
    assert 'id="tree"' not in html and 'id="composer"' not in html


def test_approval_card_is_sent_only_when_it_appears(staff):
    sc = ScenarioPackage(title="t", scenes=[SceneSpec(id="s1", text="a")]).model_dump()
    run = Run.objects.create(
        workflow="slides",
        status="done",
        input={"topic": "x"},
        output={"scenario": sc, "approval": {"status": "pending", "feedback": ""}},
    )
    url = reverse("panel-run-flow", args=[run.pk])
    assert 'id="approval-card"' in staff.get(url, {"v": "0", "tv": "0", "ap": ""}).content.decode()
    assert (
        'id="approval-slot"'
        not in staff.get(url, {"v": "0", "tv": "0", "ap": "1"}).content.decode()
    )


def test_preview_tabs_and_path_rules(staff):
    run = _done_run()
    url = reverse("panel-run-preview", args=[run.pk])
    html = staff.get(url, {"ref": "file:slides/main/s1.html"}).content.decode()
    assert "language-html" in html and "renders/main/s1.png" in html
    assert staff.get(url, {"ref": "file:../../etc/passwd"}).status_code == 404
    other = uploads.store_upload(SimpleUploadedFile("o.txt", "متن دیگری برای پروژه‌ی دیگر".encode()))
    assert staff.get(url, {"ref": f"upload:{other.pk}"}).status_code == 404
    assert staff.get(url, {"ref": "nope:x"}).status_code == 404


def test_media_zip_has_inputs_and_found(staff):
    doc = uploads.store_upload(
        SimpleUploadedFile("brief.txt", "سند ورودی پروژه برای آزمون".encode())
    )
    run = _done_run()
    run.input = {
        "topic": "t",
        "files": [{"upload": str(doc.pk), "kind": "document", "name": "brief.txt"}],
        "refs": [],
    }
    run.save()
    root = runner.workspace_root(run.id)
    _png(root / "assets" / "img_aaaa0000.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_aaaa0000",
        path="assets/img_aaaa0000.jpg",
        sha256="x",
        mime="image/jpeg",
        width=108,
        height=135,
        size_bytes=1,
        source_url="https://e.x/a.jpg",
        found_by="image_finder:s1",
    )
    r = staff.get(reverse("panel-run-download", args=[run.pk]), {"what": "media"})
    names = zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content))).namelist()
    assert "inputs/brief.txt" in names and "found/img_aaaa0000.jpg" in names
    r = staff.get(reverse("panel-run-download", args=[run.pk]))
    assert "s1.png" in zipfile.ZipFile(io.BytesIO(b"".join(r.streaming_content))).namelist()


def test_lazy_phase_and_action(staff):
    run = _done_run()
    s = step(run.id, "خواندن ورودی‌ها و برنامه‌ریزی")
    c = emit(
        run.id,
        "tool_call",
        agent="orchestrator:plan",
        tool="read_document",
        why="خواندن سند",
        args={"id": "u1"},
    )
    emit(
        run.id,
        "tool_result",
        agent="orchestrator:plan",
        tool="read_document",
        ok=True,
        text="بخش اول",
    )
    step(run.id, "نوشتن سناریو")
    assert (
        "خواندن سند" in staff.get(reverse("panel-run-phase", args=[run.pk, s.id])).content.decode()
    )
    body = staff.get(reverse("panel-run-action", args=[run.pk, c.id])).content.decode()
    assert "u1" in body and "بخش اول" in body
