"""Slide tools: lint-aware writes, render, contact sheet, manifest."""

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image
from pydantic import BaseModel, Field

from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.events import emit
from apps.workflows.models import Asset
from apps.workflows.render_config import get_policy
from apps.workflows.slide_lint import lint_slide
from apps.workflows.tools_fs import FS_TOOLS

KIT_DIR = Path(__file__).parent / "slide_kit"


def init_workspace(root: Path, canvas: dict) -> None:
    """Called once per run: copy the kit and write the canvas so slides can use it."""
    shutil.copytree(KIT_DIR, Path(root) / "slide-kit", dirs_exist_ok=True)  # base.css + fonts/
    (Path(root) / "canvas.json").write_text(json.dumps(canvas), encoding="utf-8")


def design_css(design: dict, canvas: dict) -> str:
    """Approved DesignSpec -> CSS variables that override slide-kit/base.css."""
    pal = design["palette"]
    v = {
        "--w": f"{canvas['width']}px",
        "--h": f"{canvas['height']}px",
        "--bg": pal.get("bg"),
        "--fg": pal.get("fg"),
        "--muted": pal.get("muted"),
        "--accent": pal.get("accent"),
        "--accent-2": pal.get("accent_2"),
        "--font-heading": f"{design['font_heading']}, Vazirmatn, sans-serif",
        "--font-body": f"{design['font_body']}, Vazirmatn, sans-serif",
        "--fs-h1": f"{design['font_h1']}px",
        "--fs-h2": f"{design['font_h2']}px",
        "--fs-body": f"{design['font_body_size']}px",
        "--safe": f"{design['safe']}px",
        "--gap": f"{design['gap']}px",
        "--radius": f"{design['radius']}px",
    }
    body = "\n".join(f"  {k}: {val};" for k, val in v.items() if val)
    return f"/* generated from the approved DesignSpec: do not edit */\n:root {{\n{body}\n}}\n"


def write_design(root: Path, design: dict, canvas: dict) -> None:
    """Called once, right after the user approves the scenario (so edits to the design count)."""
    kit = Path(root) / "slide-kit"
    kit.mkdir(parents=True, exist_ok=True)
    (kit / "design.css").write_text(design_css(design, canvas), encoding="utf-8")
    (kit / "design.json").write_text(
        json.dumps(design, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def slide_status(
    *, png: Path | None, html: Path, stopped: str, last_render
) -> tuple[str, list[str]]:
    """ok | needs_attention | failed. A slide that rendered but still has problems is NOT ok."""
    if png is None or not png.exists():
        return "failed", ["no render was produced"]
    problems: list[str] = []
    if last_render is not None:
        problems += list(last_render.issues) + [
            f"blocked: {b}" for b in last_render.blocked_requests
        ]
    if html.exists() and html.stat().st_mtime_ns > png.stat().st_mtime_ns:
        problems.append("the HTML was edited after the last render")
    if stopped != "final":
        problems.append(f"the builder stopped early ({stopped})")
    return ("needs_attention", problems) if problems else ("ok", [])


def _canvas(ctx: Ctx) -> dict:
    return json.loads((ctx.workspace.root / "canvas.json").read_text(encoding="utf-8"))


def _lint_path(ctx: Ctx, rel: str) -> list[str]:
    html = (ctx.workspace.root / rel).read_text(encoding="utf-8")
    known = set(Asset.objects.filter(run_id=ctx.run_id).values_list("path", flat=True))
    mode, allowed_hosts = get_policy()
    return lint_slide(html, known, allowed_hosts=allowed_hosts, network=mode)


def with_lint(spec: ToolSpec) -> ToolSpec:
    """Wrap fs_write/fs_edit: after a change to slides/*.html, append lint warnings."""

    def fn(ctx, a):
        out = spec.fn(ctx, a)
        if a.path.startswith("slides/") and a.path.endswith(".html"):
            issues = _lint_path(ctx, a.path)
            if issues:
                out.text += "\nLINT (fix before rendering):\n- " + "\n- ".join(issues)
        return out

    return ToolSpec(spec.name, spec.description, spec.args, fn)


class RenderArgs(BaseModel):
    path: str = Field(description="slides/<deck>/<slide>.html")
    show: bool = Field(False, description="Also attach the PNG (only if your model has vision)")


def render_slide(ctx: Ctx, a: RenderArgs) -> ToolOutput:
    issues = _lint_path(ctx, a.path)
    if issues:
        return ToolOutput("ERROR: not rendered, lint failed:\n- " + "\n- ".join(issues))
    c = _canvas(ctx)
    out_rel = "renders/" + a.path.removeprefix("slides/").removesuffix(".html") + ".png"
    renderer = ctx.extra["renderer"]  # injected: apps.workflows.render.render_html or a fake
    rep = renderer(ctx.workspace.root, a.path, out_rel, width=c["width"], height=c["height"])
    ctx.extra.setdefault("renders", {})[a.path] = (
        rep  # the LAST render of each slide (for its status)
    )
    emit(
        ctx.run_id,
        "render",
        agent=ctx.agent,
        path=rep.path,
        issues=rep.issues,
        blocked=rep.blocked_requests,
        bytes=rep.size_bytes,
    )
    text = f"rendered {rep.path} ({rep.width}x{rep.height}, {rep.size_bytes} B)"
    if rep.issues:
        text += "\nCHECK FAILED:\n- " + "\n- ".join(rep.issues)
    if rep.blocked_requests:
        text += "\nBLOCKED network requests: " + ", ".join(rep.blocked_requests[:3])
    if not rep.issues and not rep.blocked_requests:
        text += "\nall automatic checks passed"
    return ToolOutput(text, [ctx.workspace.root / rep.path] if a.show else [])


class SheetArgs(BaseModel):
    deck: str = Field(description="Deck folder name under renders/")


def contact_sheet(ctx: Ctx, a: SheetArgs) -> ToolOutput:
    files = sorted((ctx.workspace.root / "renders" / a.deck).glob("*.png"))
    files = [f for f in files if not f.name.startswith("_")]
    if not files:
        return ToolOutput(f"ERROR: no renders in renders/{a.deck}")
    thumbs = []
    for f in files:
        im = Image.open(f).convert("RGB")
        im.thumbnail((360, 480))
        thumbs.append(im)
    cols = min(4, len(thumbs))
    rows = -(-len(thumbs) // cols)
    cw, ch = max(t.width for t in thumbs), max(t.height for t in thumbs)
    sheet = Image.new("RGB", (cols * (cw + 12) + 12, rows * (ch + 12) + 12), "#222")
    for i, t in enumerate(thumbs):
        sheet.paste(t, (12 + (i % cols) * (cw + 12), 12 + (i // cols) * (ch + 12)))
    out = ctx.workspace.root / "renders" / a.deck / "_sheet.jpg"
    sheet.save(out, quality=82)
    return ToolOutput(
        f"contact sheet of {len(files)} slides: {', '.join(f.name for f in files)}", [out]
    )


def build_manifest(run_id, root: Path) -> dict:
    root = Path(root)
    items = []
    for png in sorted((root / "renders").rglob("*.png")):
        data = png.read_bytes()
        items.append(
            {
                "file": png.relative_to(root).as_posix(),
                "bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    assets = [a.brief() | {"source_url": a.source_url} for a in Asset.objects.filter(run_id=run_id)]
    manifest = {"run_id": str(run_id), "renders": items, "assets": assets}
    (root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return manifest


SLIDE_TOOLS = [
    *[with_lint(t) if t.name in ("fs_write", "fs_edit") else t for t in FS_TOOLS],
    ToolSpec(
        "render_slide",
        "Render one slide to PNG and run automatic checks (overflow, broken "
        "images, fonts, blocked network).",
        RenderArgs,
        render_slide,
    ),
    ToolSpec(
        "contact_sheet",
        "Make one overview image of every rendered slide in a deck.",
        SheetArgs,
        contact_sheet,
    ),
]
