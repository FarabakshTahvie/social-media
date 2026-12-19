"""Social publishing tools of the Orchestrator and of the solo Chat agent (one definition, two users)."""

from typing import Literal

from pydantic import BaseModel, Field

from apps.social import publish
from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec
from apps.workflows.orchestrator_chat import NoArgs, SceneId


class PostTarget(BaseModel):
    platform: Literal[*publish.PLATFORMS]
    caption: str = Field(
        max_length=publish.MAX_CAPTION,
        description="Caption for THIS network only, in the deck's language: a hook first line, short paragraphs, a few "
        "hashtags at the end. Plain text; only Telegram may use **bold**. No HTML, tables, images or tg:// links. "
        "Respect the network's maximum length (see list_social_accounts).",
    )


class PublishSocialArgs(BaseModel):
    slides: list[SceneId] = Field(
        min_length=1,
        max_length=publish.MAX_SLIDES,
        description="Built slides to publish, in publishing order; the same slides go to every network of this call",
    )
    posts: list[PostTarget] = Field(
        min_length=1,
        max_length=len(publish.PLATFORMS),
        description="One entry per network you chose, each with its own caption",
    )


def list_social_accounts(ctx: Ctx, a: NoArgs) -> ToolOutput:
    return ToolOutput("\n".join(publish.describe_accounts()))


def publish_social(ctx: Ctx, a: PublishSocialArgs) -> ToolOutput:
    """Prepare the posts and stop: only the user's click on a network's own card sends that post."""
    platforms = [p.platform for p in a.posts]
    if len(set(platforms)) != len(platforms):
        return ToolOutput("ERROR: a network is listed twice")
    posts, errors = publish.propose_many(
        ctx.run_id, a.slides, [(p.platform, p.caption) for p in a.posts]
    )
    if not posts:
        return ToolOutput(
            "ERROR: " + "؛ ".join(f"{publish.platform_name(k)}: {v}" for k, v in errors.items())
        )
    names = "، ".join(p.get_platform_display() for p in posts)
    text = (
        f"پیش‌نمایش برای {names} آماده است ({len(posts[0].slides)} اسلاید). هر شبکه کارت جدا دارد: "
        "هرکدام را در کارت پایین تایید یا رد کن؛ تایید هر کارت فقط همان شبکه را منتشر می‌کند و "
        "تا تایید نکنی چیزی منتشر نمی‌شود."
    )
    if errors:
        text += "\nآماده نشد: " + "؛ ".join(
            f"{publish.platform_name(k)}: {v}" for k, v in errors.items()
        )
    return ToolOutput(text)


TOOLS = [
    ToolSpec(
        "list_social_accounts",
        "Which social networks are set up for publishing, with the rules of each (caption length, slide limits, "
        "format). Call it before publish_social.",
        NoArgs,
        list_social_accounts,
    ),
    ToolSpec(
        "publish_social",
        "Prepare posts for the user's social networks: the slides (built, in this order) plus ONE caption per "
        "network. It publishes NOTHING: it shows the user one preview card per network and ends your turn; each "
        "post is sent only when the user presses approve on ITS card. Call it only after the user asked to publish "
        "or said yes when you asked.",
        PublishSocialArgs,
        publish_social,
        pauses=True,
    ),
]
