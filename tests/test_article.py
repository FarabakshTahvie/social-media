import itertools
import json

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.llm.types import ChatResult, ToolCall, Usage
from apps.workflows import articles, orchestrate, runner, threads, uploads, writer
from apps.workflows.agent_loop import Ctx
from apps.workflows.assets import register_upload
from apps.workflows.models import Asset, Run
from apps.workflows.tools_media import asset_line
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db
_ids = itertools.count(1)
GOOD = (
    '# چای\n\nمقدمه‌ی مقاله.\n\n<figure>\n  <img src="../assets/img_ab12cd34.jpg" alt="x">\n'
    "  <figcaption>c</figcaption>\n</figure>\n"
)


def call(name, **args):
    cid = f"c{next(_ids)}"
    msg = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": cid,
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
        ],
    }
    return ChatResult(
        tool_calls=[ToolCall(cid, name, args)], assistant_message=msg, usage=Usage(1, 1)
    )


def say(text):
    return ChatResult(
        text=text, assistant_message={"role": "assistant", "content": text}, usage=Usage(1, 1)
    )


@pytest.fixture
def world(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, input={}, output={})
    root = runner.workspace_root(run.id)
    (root / "assets").mkdir(parents=True)
    Image.new("RGB", (300, 200), (200, 0, 0)).save(root / "assets" / "img_ab12cd34.jpg")
    Asset.objects.create(
        run=run,
        asset_id="img_ab12cd34",
        path="assets/img_ab12cd34.jpg",
        sha256="a" * 64,
        mime="image/jpeg",
        width=300,
        height=200,
        size_bytes=10,
        source_url="https://upload.local/x",
        found_by="user",
    )
    return run, root


def test_lint_and_meta(world):
    _, root = world
    known = {"assets/img_ab12cd34.jpg"}
    assert articles.lint_article(GOOD, known, root) == []
    bad = '# t\n\n![x](https://a.test/x.png)\n<img src="../assets/nope.jpg">\n<img src="../../etc/passwd">\n<script>1</script>\n'
    issues = " | ".join(articles.lint_article(bad, known, root))
    assert "never URLs" in issues and "no such asset" in issues
    assert "use ../assets" in issues and "scripts" in issues
    (root / "article").mkdir()
    (root / "article" / "main.md").write_text(GOOD, encoding="utf-8")
    m = articles.meta(root, "article/main.md")
    assert (m["title"], m["excerpt"], m["cover"]) == (
        "چای",
        "مقدمه‌ی مقاله.",
        "assets/img_ab12cd34.jpg",
    )


def test_ask_writer_wakes_the_persistent_writer_and_returns_the_article_code(world):
    run, root = world
    script = [
        call("fs_write", path="article/main.md", content="# t\n\n![x](../assets/nope.jpg)\n"),
        call("fs_write", path="article/main.md", content=GOOD, overwrite=True),
        say("Wrote article/main.md: lead and one figure (img_ab12cd34)."),
    ]
    seen = []

    def generate(profile, messages, **kw):
        seen.append((profile, kw.get("agent"), [dict(m) for m in messages]))
        return script.pop(0)

    ctx = Ctx(
        run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {"generate": generate}
    )
    out = orchestrate.ask_writer(
        ctx,
        orchestrate.AskWriterArgs(
            request="یک مقاله درباره‌ی چای بنویس", attachments=["img_ab12cd34"]
        ),
    )
    assert [(p, a) for p, a, _ in seen] == [("writer", "writer")] * 3
    task = seen[0][2][-1]["content"]
    assert "img_ab12cd34" in task and "[image]" in task and "ARTICLE FILES NOW: none yet" in task
    assert "no such asset" in json.dumps(
        seen[1][2], ensure_ascii=False
    )  # the lint answered the first write
    assert out.text.startswith("Wrote article/main.md")
    assert "<<<ARTICLE article/main.md" in out.text and "# چای" in out.text
    assert threads.exists(run.id, "writer")
    assert (root / "article" / "main.md").read_text(encoding="utf-8") == GOOD


def test_video_upload_is_registered_and_the_writer_sees_it(world):
    run, root = world
    up = uploads.store_upload(
        SimpleUploadedFile("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 64)
    )
    assert up.kind == "video" and up.mime == "video/mp4"
    a = register_upload(run.id, root, up)
    assert a.asset_id.startswith("vid_") and (root / a.path).is_file() and a.brief()["aspect"] == 0
    assert "VIDEO" in asset_line(a) and a.path in asset_line(a)
    assert any(
        r["id"] == a.asset_id and r["kind"] == "video" for r in writer.attachment_index(run.id)
    )
    with pytest.raises(uploads.UploadError):
        uploads.store_upload(SimpleUploadedFile("x.mp4", b"this is not a video at all"))
