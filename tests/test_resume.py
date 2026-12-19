import io
import json
import re
import threading

import pytest
from django.contrib.auth import get_user_model
from PIL import Image
from pypdf import PdfWriter

from apps.llm.types import ChatResult, ToolCall
from apps.resume import kit, service
from apps.resume.models import ResumeImage, ResumeVersion
from apps.workflows import runner
from apps.workflows.models import Asset, Run

pytestmark = pytest.mark.django_db
COVER = "img_aaaaaaaa"
FRONT = f'---\ntitle: "عنوان"\nsubtitle: "زیرعنوان"\ncover_image: {COVER}\n---\n'


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def cover():
    return ResumeImage.objects.create(
        asset_id=COVER,
        file="resume/images/x.jpg",
        sha256="0" * 64,
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
    )


def doc(n: str) -> str:
    return FRONT + f"\n## بخش\n\nمتن {n}\n"


def scripted(*steps):
    it = iter(steps)

    def generate(profile, messages, **kw):
        calls_spec, text = next(it)
        calls = [
            ToolCall(id=f"c{n}", name=name, arguments=args)
            for n, (name, args) in enumerate(calls_spec)
        ]
        msg = {"role": "assistant", "content": text or None}
        if calls:
            msg["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                }
                for c in calls
            ]
        return ChatResult(text=text, tool_calls=calls, assistant_message=msg)

    return generate


def blank_pdf() -> bytes:
    w = PdfWriter()
    w.add_blank_page(width=595, height=842)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_sample_profile_passes_lint_and_print_breakers_are_caught():
    ids = {
        f"assets/images/{p.name}": f"img_{i:08x}"
        for i, p in enumerate(sorted((kit.KIT / "images").glob("*.jpg")))
    }
    text = (kit.KIT / "profile.md").read_text(encoding="utf-8")
    for path, asset_id in ids.items():
        text = text.replace(path, asset_id)
    assert kit.lint(text, set(ids.values())) == []

    rows = "\n".join(["| a | b |", "| --- | --- |", *["| 1 | 2 |"] * 20])
    pictures = "\n".join(f"![x]({COVER})" for _ in range(7))
    bad = f"{FRONT}# عنوان\n\n<script>x</script>\n\n![a](img_bbbbbbbb)\n{pictures}\n\n{rows}\n"
    issues = " ".join(kit.lint(bad, {COVER}))
    for fragment in (
        "عنوان سطح ۱",
        "HTML خام",
        "img_bbbbbbbb",
        "بیش از 6 تصویر",
        "جدول بیش از 16 ردیف",
    ):
        assert fragment in issues


def test_picture_groups_follow_the_documented_layout(tmp_path):
    imgs = {}
    for i in range(6):
        p = tmp_path / f"p{i}.jpg"
        p.write_bytes(b"x")
        imgs[f"img_{i:08x}"] = p

    def layout(n: int) -> list[str]:
        body = "\n".join(f"![c{i}](img_{i:08x})" for i in range(n))
        page, *_ = kit.build_html(FRONT + body + "\n", "architectural-navy", imgs)
        return re.findall(r'class="(img-single|img-grid cols-\d|img-grid-row cols-\d)"', page)

    assert layout(1) == ["img-single"]
    assert layout(2) == ["img-grid cols-2"]
    assert layout(3) == ["img-grid cols-3"]
    assert layout(4) == ["img-grid-row cols-2"] * 2
    assert layout(5) == ["img-grid-row cols-3", "img-grid-row cols-2"]
    assert layout(6) == ["img-grid-row cols-3"] * 2
    page, *_ = kit.build_html(FRONT + "<script>alert(1)</script>\n", "modern-split", imgs)
    assert "<script" not in page and "&lt;script&gt;" in page


def test_version_lifecycle_never_changes_old_versions(cover):
    v1 = service.create_draft(doc("یک"), source="import")
    service.publish(v1.number)
    v2 = service.create_draft(doc("دو"), source="agent", base_number=v1.number)
    v3 = service.create_draft(
        doc("سه"), source="user", base_number=v2.number
    )  # replaces the waiting draft
    assert ResumeVersion.objects.get(number=2).status == "superseded"
    assert (v3.status, service.published().number) == ("draft", 1)
    service.reject(v3.number, "کوتاه‌تر")
    assert service.draft() is None and service.latest().number == 1
    v4 = service.restore(2)
    assert (
        v4.number == 4
        and v4.source == "restore"
        and v4.body == ResumeVersion.objects.get(number=2).body
    )
    service.publish(4)
    got = [(v.number, v.status) for v in ResumeVersion.objects.order_by("number")]
    assert got == [(1, "superseded"), (2, "superseded"), (3, "rejected"), (4, "published")]
    assert ResumeVersion.objects.get(number=1).body == service.normalize(doc("یک"))
    with pytest.raises(service.ResumeError):  # the base is not the newest version any more
        service.create_draft(doc("پنج"), source="user", base_number=1)
    with pytest.raises(service.ResumeError):  # nothing changed
        service.create_draft(service.published().body, source="user")


def test_decisions_are_refused_while_a_resume_chat_is_busy(cover):
    v = service.create_draft(doc("یک"), source="user")
    chat = Run.objects.create(workflow="resume", status="done", busy=True)
    gate = threading.Event()
    t = threading.Thread(target=gate.wait, daemon=True)
    t.start()
    runner._chat_threads[str(chat.pk)] = t
    try:
        with pytest.raises(service.ResumeError):
            service.publish(v.number)
        with pytest.raises(service.ResumeError):
            service.reject(v.number, "")
        with pytest.raises(service.ResumeError):
            service.save_manual(doc("دو"), v.number)
    finally:
        gate.set()
        t.join()
        runner._chat_threads.pop(str(chat.pk), None)
    assert (
        service.publish(v.number).status == "published"
    )  # the dead chat thread no longer locks anything


def test_a_chat_turn_makes_one_draft_and_only_from_resume_md():
    from apps.resume import agent

    run = service.new_chat()  # seeds: draft v1 + the library
    edit = (
        "fs_edit",
        {"path": "resume/resume.md", "old_str": "## معرفی شرکت", "new_str": "## درباره‌ی شرکت"},
    )
    stray = ("fs_write", {"path": "slides/x.html", "content": "x"})
    res = agent.turn(
        run, "عنوان بخش اول را عوض کن", generate=scripted(([edit, stray], ""), ([], "انجام شد"))
    )
    assert res.stopped == "final" and "2 ساخته شد" in res.text
    v1, v2 = ResumeVersion.objects.order_by("number")
    assert (v1.status, v2.status, v2.source, v2.base_id) == ("superseded", "draft", "agent", v1.pk)
    assert "## معرفی شرکت" in v1.body and "## درباره‌ی شرکت" in v2.body
    assert not (runner.workspace_root(run.pk) / "slides").exists()
    agent.turn(run, "فقط بخوان", generate=scripted(([], "چیزی عوض نشد")))
    assert ResumeVersion.objects.count() == 2


def png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (700, 500), "#336699").save(buf, "PNG")
    return buf.getvalue()


def test_delete_version_rules(cover):
    service.create_draft(doc("یک"), source="import")
    service.publish(1)
    service.create_draft(doc("دو"), source="agent")
    with pytest.raises(service.ResumeError):  # the published version is never deleted
        service.delete_version(1)
    service.delete_version(2)  # a draft is
    v3 = service.create_draft(doc("سه"), source="user")
    assert v3.number == 3  # numbers are never reused
    service.publish(3)
    service.delete_version(1)  # superseded now
    assert [v.number for v in ResumeVersion.objects.all()] == [3]
    assert kit.lint(service.starter(), service.library_ids()) == []


def test_unused_images_and_chats_can_be_deleted_and_nothing_is_reseeded():
    service.ensure_seed()
    extra = service.add_image(png_bytes(), "extra")
    run = service.new_chat()
    service.prepare(run.pk)
    root = runner.workspace_root(run.pk)
    copy = Asset.objects.get(run_id=run.pk, asset_id=extra.asset_id)
    assert (root / copy.path).is_file()

    rows = service.image_rows()
    used_id = next(r["im"].asset_id for r in rows if r["used"])
    unused = sum(1 for r in rows if not r["used"])
    with pytest.raises(service.ResumeError):  # v1 uses it
        service.delete_image(used_id)
    assert service.delete_unused_images() == unused
    assert not Asset.objects.filter(run_id=run.pk, asset_id=extra.asset_id).exists()
    assert not (root / copy.path).exists()  # the chat's own copy went too

    service.delete_version(1)
    assert service.delete_unused_images() == len(rows) - unused
    service.ensure_seed()  # deleting everything must not bring the sample back
    assert (ResumeVersion.objects.count(), ResumeImage.objects.count()) == (0, 0)

    service.delete_chat(run.pk)
    assert not Run.objects.filter(pk=run.pk).exists() and not root.exists()


def test_preview_is_page_pictures_built_once_and_pdf_is_only_a_download(client, monkeypatch):
    calls = []

    def fake(html_file, head, foot):
        calls.append(1)
        return blank_pdf(), blank_pdf()

    monkeypatch.setattr(kit, "PDF_RENDERER", fake)
    client.force_login(get_user_model().objects.create_user("u", password="x", is_staff=True))
    page = client.get("/panel/resume/")
    assert page.status_code == 200 and b"<iframe" not in page.content and not calls

    r = client.get("/panel/resume/preview/?theme=modern-split")
    urls = re.findall(rb"/panel/resume/page/[0-9a-f]{24}/\d+\.jpg", r.content)
    assert len(urls) == 2  # blank cover + blank body
    img = client.get(urls[0].decode())
    assert img["Content-Type"] == "image/jpeg"
    assert b"".join(img.streaming_content).startswith(b"\xff\xd8\xff")

    thumb = client.get("/panel/resume/thumb/?theme=modern-split")
    assert thumb.status_code == 200 and thumb["Content-Type"] == "image/jpeg"
    pdf = client.get("/panel/resume/pdf/?theme=modern-split")
    assert "attachment" in pdf["Content-Disposition"]
    assert len(calls) == 1  # preview, thumbnail and download share ONE build
