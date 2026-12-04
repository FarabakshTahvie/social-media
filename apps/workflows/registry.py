"""workflow slug -> function(checkpointer) returning a compiled graph."""

from collections.abc import Callable

WORKFLOWS: dict[str, Callable] = {}


def register(slug: str):
    def deco(fn):
        WORKFLOWS[slug] = fn
        return fn

    return deco


def build(slug: str, checkpointer):
    from apps.workflows import graphs  # noqa: F401  (importing registers the graphs)

    if slug not in WORKFLOWS:
        raise KeyError(f"unknown workflow {slug!r}; known: {sorted(WORKFLOWS)}")
    return WORKFLOWS[slug](checkpointer)
