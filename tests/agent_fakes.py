import itertools
import json

from apps.llm.types import ChatResult, ToolCall, Usage

_ids = itertools.count(1)


def tool(name, **args):
    cid = f"c{next(_ids)}"
    return ChatResult(
        text="",
        tool_calls=[ToolCall(id=cid, name=name, arguments=args)],
        usage=Usage(1, 1),
        finish_reason="tool_calls",
        assistant_message={
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": cid,
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }
            ],
        },
    )


def say(text):
    return ChatResult(
        text=text,
        usage=Usage(1, 1),
        finish_reason="stop",
        assistant_message={"role": "assistant", "content": text},
    )


class Script:
    """A fake `generate` that answers from a fixed list (an Exception item is raised)."""

    def __init__(self, *results):
        self.results, self.seen, self.tools = list(results), [], []

    def __call__(
        self, profile, messages, *, tools=None, params=None, run_id=None, agent="", effort=""
    ):
        self.seen.append([dict(m) for m in messages])
        self.tools.append({t["function"]["name"] for t in tools or []})
        item = self.results.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
