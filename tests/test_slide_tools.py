import pytest
from PIL import Image

from apps.workflows import tools_slides
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.render import RenderReport
from apps.workflows.workspace import SCOPES, Workspace

pytestmark = pytest.mark.django_db


def fake_renderer(root, html_rel, out_rel, *, width, height):
    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 4, height // 4), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", issues=[])


def test_slide_tools_lint_render_sheet_manifest(tmp_path):
    run = Run.objects.create(workflow="t")
    ws = Workspace(tmp_path / "job", SCOPES["builder"])
    tools_slides.init_workspace(ws.root, {"width": 1080, "height": 1350})
    assert (ws.root / "slide-kit" / "base.css").exists()
    ctx = Ctx(run.id, "builder", ws, {"renderer": fake_renderer})
    tools = {t.name: t for t in tools_slides.SLIDE_TOOLS}

    bad = tools["fs_write"].fn(
        ctx,
        tools["fs_write"].args(
            path="slides/d1/s1.html",
            content='<html lang="fa" dir="rtl"><iframe src="x"></iframe></html>',
        ),
    )
    assert "LINT" in bad.text and "iframe" in bad.text
    refused = tools["render_slide"].fn(ctx, tools["render_slide"].args(path="slides/d1/s1.html"))
    assert refused.text.startswith("ERROR: not rendered")

    Asset.objects.create(
        run=run,
        asset_id="img_1",
        path="assets/img_1.jpg",
        sha256="s",
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
        source_url="http://x",
    )
    tools["fs_edit"].fn(
        ctx,
        tools["fs_edit"].args(
            path="slides/d1/s1.html",
            old_str='<iframe src="x"></iframe>',
            new_str='<link rel="x" href="../../slide-kit/base.css"><img src="../../assets/img_1.jpg">',
        ),
    )
    ok = tools["render_slide"].fn(
        ctx, tools["render_slide"].args(path="slides/d1/s1.html", show=True)
    )
    assert "all automatic checks passed" in ok.text and ok.images[0].name == "s1.png"
    tools["fs_write"].fn(
        ctx,
        tools["fs_write"].args(
            path="slides/d1/s2.html", content='<html lang="fa" dir="rtl"></html>'
        ),
    )
    tools["render_slide"].fn(ctx, tools["render_slide"].args(path="slides/d1/s2.html"))
    sheet = tools["contact_sheet"].fn(ctx, tools["contact_sheet"].args(deck="d1"))
    assert "2 slides" in sheet.text and sheet.images[0].name == "_sheet.jpg"
    m = tools_slides.build_manifest(run.id, ws.root)
    assert [r["file"] for r in m["renders"]] == ["renders/d1/s1.png", "renders/d1/s2.png"]
    assert m["assets"][0]["asset_id"] == "img_1" and (ws.root / "manifest.json").exists()


def test_design_css_and_slide_status(tmp_path):
    import os

    from apps.workflows.contracts import DesignSpec

    spec = DesignSpec(
        palette={
            "bg": "#112233",
            "fg": "#ffffff",
            "muted": "#999999",
            "accent": "#ff8800",
            "accent_2": "#00ff88",
        },
        font_heading="Cairo",
        font_h1=72,
    ).model_dump()
    css = tools_slides.design_css(spec, {"width": 1080, "height": 1350})
    assert "--bg: #112233;" in css and "--font-heading: Cairo, Vazirmatn, sans-serif;" in css
    assert "--fs-h1: 72px;" in css and "--w: 1080px;" in css and "--h: 1350px;" in css
    tools_slides.write_design(tmp_path, spec, {"width": 1080, "height": 1350})
    assert (tmp_path / "slide-kit" / "design.css").exists() and (
        tmp_path / "slide-kit" / "design.json"
    ).exists()

    html, png = tmp_path / "s.html", tmp_path / "s.png"
    html.write_text("x")
    status = tools_slides.slide_status
    assert status(png=None, html=html, stopped="final", last_render=None)[0] == "failed"
    png.write_bytes(b"p")
    now = os.stat(png).st_mtime_ns
    os.utime(
        html, ns=(now - 10_000_000, now - 10_000_000)
    )  # html older than the png -> rendered after the last edit
    clean = RenderReport("r", 1, 1, 1, "x", issues=[])
    assert status(png=png, html=html, stopped="final", last_render=clean) == ("ok", [])
    dirty = RenderReport(
        "r", 1, 1, 1, "x", issues=["outside canvas: h1"], blocked_requests=["http://x (no)"]
    )
    st, problems = status(png=png, html=html, stopped="final", last_render=dirty)
    assert (
        st == "needs_attention"
        and any("outside canvas" in p for p in problems)
        and any("blocked" in p for p in problems)
    )
    st, problems = status(png=png, html=html, stopped="max_steps", last_render=clean)
    assert st == "needs_attention" and "stopped early" in problems[0]
    os.utime(html, ns=(now + 10_000_000, now + 10_000_000))  # edited AFTER the last render
    assert "edited after" in status(png=png, html=html, stopped="final", last_render=clean)[1][0]
