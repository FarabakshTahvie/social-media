"""Persistent conversations of agents. Text only: pixels are never stored."""

from apps.workflows.models import AgentThread

IMAGE_PLACEHOLDER = (
    "[picture removed from memory; your own notes about it stay above. "
    "Call the viewing tool again to see it]"
)
INTERRUPTED = (
    "ERROR: interrupted before this tool finished; check the current state before you repeat it."
)


def strip_images(messages: list[dict]) -> list[dict]:
    """Copy of the messages where every picture is the fixed placeholder (what is saved)."""
    out = []
    for m in messages:
        c = m.get("content")
        if isinstance(c, list) and any(
            isinstance(p, dict) and p.get("type") == "image_url" for p in c
        ):
            m = {
                **m,
                "content": [
                    {"type": "text", "text": IMAGE_PLACEHOLDER}
                    if isinstance(p, dict) and p.get("type") == "image_url"
                    else p
                    for p in c
                ],
            }
        out.append(m)
    return out


def _interrupted(call_id: str, name: str) -> dict:
    return {"role": "tool", "tool_call_id": call_id, "name": name, "content": INTERRUPTED}


def repair(messages: list[dict]) -> list[dict]:
    """Every assistant tool_call must have its tool message, or most providers reject the history."""
    out: list[dict] = []
    pending: list[tuple[str, str]] = []  # (tool_call_id, name) still waiting for a result
    for m in messages:
        if pending and m.get("role") != "tool":
            out += [_interrupted(i, n) for i, n in pending]
            pending = []
        out.append(m)
        if m.get("role") == "assistant" and m.get("tool_calls"):
            pending = [(tc["id"], tc["function"]["name"]) for tc in m["tool_calls"]]
        elif m.get("role") == "tool":
            pending = [(i, n) for i, n in pending if i != m.get("tool_call_id")]
    out += [_interrupted(i, n) for i, n in pending]
    return out


def load(run_id, key: str) -> list[dict]:
    row = AgentThread.objects.filter(run_id=run_id, key=key).first()
    return repair(list(row.messages)) if row else []


def save(run_id, key: str, messages: list[dict]) -> None:
    AgentThread.objects.update_or_create(
        run_id=run_id, key=key, defaults={"messages": strip_images(messages)}
    )


def exists(run_id, key: str) -> bool:
    return AgentThread.objects.filter(run_id=run_id, key=key).exists()
