"""Seeing images: `look` (text answer from a vision model) and `view_image` (pixels, one turn)."""

from pathlib import Path

from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError

LOOK_SIDE = 1280  # detail matters: a thin line must survive the downscale
LOOK_SYSTEM = "Answer about the image briefly and concretely."


class LookArgs(BaseModel):
    target: str = Field(description="asset_id (img_xxxx) or a render path (renders/...png)")
    question: str = Field(description="What you want to know about the image")


class ViewArgs(BaseModel):
    target: str


def resolve_image(ctx: Ctx, target: str):
    if target.startswith("img_"):
        asset = Asset.objects.filter(run_id=ctx.run_id, asset_id=target).first()
        if not asset:
            raise WorkspaceError(f"unknown asset {target}")
        return ctx.workspace.root / asset.path
    if not target.startswith(("renders/", "assets/")):
        raise WorkspaceError("target must be an asset_id or a path under renders/ or assets/")
    path = (ctx.workspace.root / target).resolve()
    if not path.is_relative_to(ctx.workspace.root) or not path.is_file():
        raise WorkspaceError(f"not found: {target}")
    return path


def generate_for(ctx: Ctx):
    """The generate function of this ctx.

    `ctx.extra["generate"]` is a test hook and the key can exist with the value None (the chat passes
    generate=None). `.get(key, default)` would then return None and crash with
    "'NoneType' object is not callable": always combine with `or`.
    """
    return ctx.extra.get("generate") or router.generate


def ask_vision(
    ctx: Ctx,
    images: list[tuple[str, Path]],
    question: str,
    *,
    system: str = LOOK_SYSTEM,
    suffix: str = "look",
    labels: bool | None = None,
) -> str:
    """ONE vision call over one or more images; returns the text answer.

    images: [(name, path)]. With several images (or labels=True) every image is announced by a text
    part `image: <name>`, so the answer can be tied to the right one. The pixels live only inside
    this call; the caller keeps the returned TEXT.
    """
    named = len(images) > 1 if labels is None else labels
    parts: list[dict] = [{"type": "text", "text": question}]
    for name, path in images:
        if named:
            parts.append({"type": "text", "text": f"image: {name}"})
        parts.append(
            {"type": "image_url", "image_url": {"url": image_data_url(path, max_side=LOOK_SIDE)}}
        )
    res = generate_for(ctx)(
        "vision",
        [{"role": "system", "content": system}, {"role": "user", "content": parts}],
        run_id=ctx.run_id,
        agent=f"{ctx.agent}:{suffix}",
    )
    return (res.text or "").strip()


IMAGES_SYSTEM = (
    "You look at images. Every image is announced by a line 'image: <name>'. Answer with one short "
    "block per image that starts with its name and a colon. Be concrete (place, color, size, "
    "readable text). Never judge taste."
)
DESCRIBE_IMAGES = (
    "Describe each image with FACTS only, two short lines: every visible element with its place "
    "(top/middle/bottom, left/right/center) and color, and any readable text. No opinions, no advice."
)


def describe_images(ctx: Ctx, paths: list[Path], hint: str = "") -> str:
    """The saved text memory of pictures a tool returned (used by run_agent for every image tool)."""
    images = [(p.stem, p) for p in dict.fromkeys(paths)]
    question = (hint[:300] + "\n" if hint else "") + DESCRIBE_IMAGES
    return ask_vision(ctx, images, question, system=IMAGES_SYSTEM, suffix="notes", labels=True)


def asset_line(a: Asset) -> str:
    m = a.meta or {}
    who = "user" if a.found_by == "user" else (a.found_by or "found")
    line = (
        f"{a.asset_id} [{who}] {a.width}x{a.height} aspect={round(a.width / (a.height or 1), 2)} "
        f"lum={m.get('luminance')} top={m.get('lum_top')} bottom={m.get('lum_bottom')} "
        f"caption={(a.caption or '')[:60]!r}"
    )
    return line + (f" note={a.alt!r}" if a.alt else "")


class NoArgs(BaseModel):
    pass


def list_assets(ctx: Ctx, a: NoArgs):
    rows = Asset.objects.filter(run_id=ctx.run_id).order_by("id")
    return ToolOutput("\n".join(asset_line(x) for x in rows) or "no images yet")


LIST_ASSETS_TOOL = ToolSpec(
    "list_assets",
    "All images of this project (user uploads and found photos) with size, brightness and notes.",
    NoArgs,
    list_assets,
)


def look(ctx: Ctx, a: LookArgs):
    img = resolve_image(ctx, a.target)
    text = ask_vision(ctx, [(a.target, img)], a.question)
    return ToolOutput(
        text
        or "ERROR: the vision model returned an empty answer; ask it more simply or use view_image"
    )


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look", "Ask a vision model a question about an image. Cheap, text only.", LookArgs, look
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays visible for a while, then is removed from memory.",
    ViewArgs,
    view_image,
)
