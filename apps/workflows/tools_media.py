"""Seeing images: `look` (text answers from a vision model, many images, addressed by id) and `view_image`."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from apps.llm import router
from apps.llm.structured import StructuredOutputError
from apps.workflows import vision_multi
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError

LOOK_SIDE = 1280  # detail matters: a thin line must survive the downscale
LOOK_SYSTEM = "Answer about the image briefly and concretely."
NO_ANSWER = (
    "ERROR: the vision model gave no usable answer; ask again more simply, with fewer images, "
    "or use view_image"
)


class LookArgs(BaseModel):
    """Also accepts the old single-image shape {"target": ...}: old thread histories still use it."""

    @model_validator(mode="before")
    @classmethod
    def _old_shape(cls, data):
        if isinstance(data, dict) and "targets" not in data and "target" in data:
            data = {**{k: v for k, v in data.items() if k != "target"}, "targets": [data["target"]]}
        return data

    targets: list[str] = Field(
        min_length=1,
        max_length=vision_multi.MAX_IMAGES,
        description="Images to ask about, at most 8: asset_ids (img_xxxx) or paths under renders/ or assets/",
    )
    question: str = Field(description="ONE question, asked about every listed image")
    mode: Literal["each", "compare"] = Field(
        "each",
        description=(
            "each = an answer for EVERY image (YES/NO/UNCLEAR for a yes/no question); "
            "compare = needs 2+ images: what is the same and what differs, with the value in each"
        ),
    )


class ViewArgs(BaseModel):
    target: str


def resolve_image(ctx: Ctx, target: str):
    if target.startswith("vid_"):
        raise WorkspaceError("videos cannot be viewed; they are only embedded in articles")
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
    """ONE vision call over one or more images; returns the text answer (free text; see ask_images_for).

    images: [(name, path)]. With several images (or labels=True) every image is announced by a text
    part `image: <name>`. The pixels live only inside this call; the caller keeps the returned TEXT.
    Used for the saved visual NOTES (describe_images, view_slide). Questions about several images, where
    the answer must be tied to each image, go through ask_images_for.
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


def ask_images_for(
    ctx: Ctx,
    items: list[vision_multi.Item],
    question: str,
    *,
    mode: Literal["each", "compare"] = "each",
    suffix: str | None = None,
) -> str:
    """ONE vision call about 1..8 pictures; each answer is tied to its id (see vision_multi)."""
    return vision_multi.ask_images(
        generate_for(ctx),
        ctx.run_id,
        f"{ctx.agent}:{suffix or ('compare' if mode == 'compare' else 'look')}",
        items,
        question,
        mode=mode,
    )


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
    if a.mime.startswith("video/"):
        return (
            f"{a.asset_id} [{who}] VIDEO {a.mime} {a.size_bytes // 1024} KB "
            f"name={(a.caption or '')[:60]!r} path={a.path}"
        )
    line = (
        f"{a.asset_id} [{who}] {a.width}x{a.height} aspect={round(a.width / (a.height or 1), 2)} "
        f"lum={m.get('luminance')} top={m.get('lum_top')} bottom={m.get('lum_bottom')} "
        f"caption={(a.caption or '')[:60]!r}"
    )
    line += f" note={a.alt!r}" if a.alt else ""
    return f"{line} path={a.path}"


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
    targets = list(dict.fromkeys(a.targets))  # the same target twice is one picture
    if a.mode == "compare" and len(targets) < 2:
        return ToolOutput("ERROR: mode='compare' needs at least 2 different targets")
    items = [vision_multi.Item(t, resolve_image(ctx, t)) for t in targets]
    try:
        return ToolOutput(ask_images_for(ctx, items, a.question, mode=a.mode))
    except StructuredOutputError:
        return ToolOutput(NO_ANSWER)


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look",
    "Ask a vision model ONE question about 1 to 8 images at once (targets: asset_ids img_xxxx or paths under "
    "renders/ or assets/). mode='each' (default): an answer for EVERY image, addressed by the exact target "
    "you passed, with YES/NO/UNCLEAR when the question is yes/no (use it to find which candidates contain "
    "something). mode='compare' (2+ images): what is the same and what differs, with the value in each image. "
    "Text only and saved: your memory of what the pictures show.",
    LookArgs,
    look,
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays visible for a while, then is removed from memory.",
    ViewArgs,
    view_image,
)
