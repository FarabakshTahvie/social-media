"""Seeing images: `look` (text answer from a vision model) and `view_image` (pixels, one turn)."""

from pydantic import BaseModel, Field

from apps.llm import router
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.assets import image_data_url
from apps.workflows.models import Asset
from apps.workflows.workspace import WorkspaceError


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


def look(ctx: Ctx, a: LookArgs):
    img = resolve_image(ctx, a.target)
    generate = ctx.extra.get("generate", router.generate)
    res = generate(
        "vision",
        [
            {"role": "system", "content": "Answer about the image briefly and concretely."},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": a.question},
                    {"type": "image_url", "image_url": {"url": image_data_url(img)}},
                ],
            },
        ],
        run_id=ctx.run_id,
        agent=f"{ctx.agent}:look",
    )
    return ToolOutput(res.text)


def view_image(ctx: Ctx, a: ViewArgs):
    return ToolOutput(f"showing {a.target}", [resolve_image(ctx, a.target)])


LOOK_TOOL = ToolSpec(
    "look", "Ask a vision model a question about an image. Cheap, text only.", LookArgs, look
)
VIEW_TOOL = ToolSpec(
    "view_image",
    "See an image yourself (only if your model has vision). It stays in context for ONE turn.",
    ViewArgs,
    view_image,
)
