"""Workspace filesystem tools exposed to LLM agents."""

from pydantic import BaseModel, Field

from apps.workflows.agent_loop import Ctx, ToolOutput, ToolSpec


class FsListArgs(BaseModel):
    path: str = Field("", description="Relative directory path inside workspace")
    depth: int = Field(3, ge=1, le=6)


class FsReadArgs(BaseModel):
    path: str = Field(description="Relative file path inside workspace")
    start: int = Field(1, ge=1)
    end: int | None = Field(None, ge=1)


class FsWriteArgs(BaseModel):
    path: str = Field(description="Relative file path to create/write")
    content: str
    overwrite: bool = False


class FsEditArgs(BaseModel):
    path: str = Field(description="Relative file path to edit")
    old_str: str
    new_str: str


def fs_list(ctx: Ctx, a: FsListArgs) -> ToolOutput:
    entries = ctx.workspace.list(a.path, depth=a.depth)
    return ToolOutput("\n".join(entries) or "(empty)")


def fs_read(ctx: Ctx, a: FsReadArgs) -> ToolOutput:
    return ToolOutput(ctx.workspace.read(a.path, start=a.start, end=a.end))


def fs_write(ctx: Ctx, a: FsWriteArgs) -> ToolOutput:
    return ToolOutput(
        ctx.workspace.write(
            a.path,
            a.content,
            overwrite=a.overwrite,
            run_id=ctx.run_id,
            agent=ctx.agent,
        )
    )


def fs_edit(ctx: Ctx, a: FsEditArgs) -> ToolOutput:
    return ToolOutput(
        ctx.workspace.edit(
            a.path,
            a.old_str,
            a.new_str,
            run_id=ctx.run_id,
            agent=ctx.agent,
        )
    )


FS_TOOLS = [
    ToolSpec(
        "fs_list", "List files and directories inside your workspace scope.", FsListArgs, fs_list
    ),
    ToolSpec(
        "fs_read",
        "Read a text file with line numbers (max 400 lines per call).",
        FsReadArgs,
        fs_read,
    ),
    ToolSpec(
        "fs_write",
        "Write a new text file. Fails if it already exists unless overwrite=true.",
        FsWriteArgs,
        fs_write,
    ),
    ToolSpec(
        "fs_edit",
        "Replace one unique exact snippet in an existing text file.",
        FsEditArgs,
        fs_edit,
    ),
]
