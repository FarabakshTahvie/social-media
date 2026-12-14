import itertools
import json
import re

from PIL import Image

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


HTML = (
    '<!doctype html><html lang="fa" dir="rtl"><head>'
    '<link rel="stylesheet" href="../../slide-kit/base.css">'
    '<link rel="stylesheet" href="../../slide-kit/design.css"></head>'
    '<body><div class="slide layout-hero-top"><h1>سلام</h1></div></body></html>'
)


def fake_renderer(root, html_rel, out_rel, *, width, height, **kw):
    from apps.workflows.render import RenderReport

    out = root / out_rel
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width // 8, height // 8), "#123456").save(out)
    return RenderReport(out_rel, width, height, out.stat().st_size, "x", [], [])


class ByAgent:
    """A fake router.generate: every agent has its own Script (matched by the exact agent name).

    Calls with the `vision` profile (notes, look, blind_qa) get the fixed text `vision`.
    """

    def __init__(self, scripts: dict, vision: str = "a short visual note"):
        self.scripts, self.vision, self.calls = scripts, vision, []

    def __call__(self, profile, messages, **kw):
        agent = kw.get("agent", "")
        self.calls.append((profile, agent))
        if profile == "vision" and agent.endswith((":look", ":compare")):
            return fake_vision()(profile, messages, **kw)
        if profile == "vision":
            return say(self.vision)
        return self.scripts[agent](profile, messages, **kw)


def make_deck(n: int = 2, logos=(), approval: str = "approved", mode: str = ""):
    """A DONE slides run with a saved plan (n scenes), its workspace and design files."""
    from apps.workflows import runner
    from apps.workflows.contracts import ScenarioPackage
    from apps.workflows.models import Run
    from apps.workflows.tools_slides import init_workspace, write_design

    pkg = ScenarioPackage(
        title="t",
        scenes=[
            {"id": f"s{i}", "role": "hook" if i == 1 else "body", "text": f"متن {i}"}
            for i in range(1, n + 1)
        ],
    )
    pkg.design.logo_asset_ids = list(logos)
    data = pkg.model_dump()
    run = Run.objects.create(
        workflow="slides",
        status=Run.Status.DONE,
        input={"topic": "x", **({"agent_mode": mode} if mode else {})},
        output={"scenario": data, "approval": {"status": approval, "feedback": ""}},
    )
    root = runner.workspace_root(run.id)
    init_workspace(root, data["canvas"])
    write_design(root, data["design"], data["canvas"])
    return run


def make_asset(
    run,
    asset_id: str = "img_aaaa0001",
    color: str = "#336699",
    alt: str = "",
    found_by="image_agent",
):
    from apps.workflows import runner
    from apps.workflows.models import Asset

    root = runner.workspace_root(run.id)
    rel = f"assets/{asset_id}.jpg"
    (root / "assets").mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (1600, 1000), color).save(root / rel)
    return Asset.objects.create(
        run=run,
        asset_id=asset_id,
        path=rel,
        sha256=asset_id,
        mime="image/jpeg",
        width=1600,
        height=1000,
        size_bytes=1000,
        source_url=f"https://x/{asset_id}",
        alt=alt,
        found_by=found_by,
        meta={"luminance": 0.4, "lum_top": 0.4, "lum_bottom": 0.4},
    )


ID_LINE = re.compile(r"^image \d+ of \d+ - ID: (.+)$")


def vision_ids(messages: list[dict]) -> list[str]:
    """The ids a multi-image vision request announced, in order (what a model reads before each picture)."""
    out: list[str] = []
    for m in messages:
        if m["role"] == "user" and isinstance(m["content"], list):
            for p in m["content"]:
                if p.get("type") == "text":
                    hit = ID_LINE.match(p["text"])
                    if hit:
                        out.append(hit.group(1))
    return out


def fake_vision(yes=(), raw=None, seen=None):
    """A `generate` for the vision profile that answers the multi-image schemas.

    yes  - ids that get verdict "yes" in `each` mode (everything else "no")
    raw  - raw replies to return first, one per call (to test repair and failure)
    seen - a list that receives {"messages": ..., **kw} of every call
    """
    script = list(raw or [])

    def generate(profile, messages, **kw):
        assert profile == "vision"
        if seen is not None:
            seen.append({"messages": messages, **kw})
        if script:
            text = script.pop(0)
        else:
            ids = vision_ids(messages)
            ask = next(
                m["content"]
                for m in messages
                if isinstance(m["content"], str) and "JSON Schema" in m["content"]
            )
            if '"differences"' in ask:
                text = json.dumps(
                    {
                        "same": ["canvas size"],
                        "differences": [
                            {
                                "aspect": "divider line",
                                "values": [{"id": i, "value": f"line of {i}"} for i in ids],
                            }
                        ],
                        "summary": "they differ",
                    }
                )
            else:
                text = json.dumps(
                    {
                        "answers": [
                            {
                                "id": i,
                                "verdict": "yes" if i in yes else "no",
                                "detail": f"detail for {i}",
                            }
                            for i in ids
                        ]
                    }
                )
        return ChatResult(text=text, usage=Usage(10, 5), finish_reason="stop")

    return generate
