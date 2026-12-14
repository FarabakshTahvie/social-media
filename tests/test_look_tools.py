import pytest
from PIL import Image

from apps.workflows import orchestrator_chat as oc
from apps.workflows import runner
from apps.workflows import tools_media as tm
from apps.workflows.agent_loop import Ctx
from apps.workflows.models import Asset, Run
from apps.workflows.workspace import SCOPES, Workspace, WorkspaceError
from tests.agent_fakes import fake_vision, vision_ids

pytestmark = pytest.mark.django_db


@pytest.fixture
def world(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    run = Run.objects.create(workflow="slides", status=Run.Status.DONE, input={}, output={})
    root = runner.workspace_root(run.id)
    for d in ("assets", "slides/main", "renders/main"):
        (root / d).mkdir(parents=True)
    for aid, color in (("img_a", (200, 0, 0)), ("img_b", (0, 200, 0)), ("img_c", (0, 0, 200))):
        Image.new("RGB", (300, 200), color).save(root / "assets" / f"{aid}.png")
        Asset.objects.create(
            run=run,
            asset_id=aid,
            path=f"assets/{aid}.png",
            sha256=aid * 8,
            mime="image/png",
            width=300,
            height=200,
            size_bytes=10,
            source_url=f"https://x.test/{aid}",
        )
    for sid, color in (("s1", (10, 10, 10)), ("s2", (90, 90, 90)), ("s3", (200, 200, 200))):
        (root / "slides" / "main" / f"{sid}.html").write_text("<html></html>", encoding="utf-8")
        Image.new("RGB", (270, 338), color).save(root / "renders" / "main" / f"{sid}.png")
    return run, root


def ctx_for(run, root, generate):
    return Ctx(
        run.id, "orchestrator", Workspace(root, SCOPES["orchestrator"]), {"generate": generate}
    )


def test_look_answers_for_every_asset_by_id(world):
    run, root = world
    seen = []
    ctx = ctx_for(run, root, fake_vision(yes={"img_b"}, seen=seen))
    out = tm.look(
        ctx, tm.LookArgs(targets=["img_a", "img_b", "img_c"], question="which has a tree?")
    )
    assert out.text.splitlines()[1:4] == [
        "img_a: NO - detail for img_a",
        "img_b: YES - detail for img_b",
        "img_c: NO - detail for img_c",
    ]
    assert out.text.splitlines()[-2:] == ["YES: img_b", "NO: img_a, img_c"]
    assert out.images == []  # text only: pixels never reach the agent's conversation
    assert seen[0]["agent"] == "orchestrator:look" and seen[0]["run_id"] == run.id


def test_the_old_single_target_shape_still_works(world):
    run, root = world
    args = tm.LookArgs.model_validate({"target": "img_a", "question": "what is it?"})
    assert args.targets == ["img_a"] and args.mode == "each"
    out = tm.look(ctx_for(run, root, fake_vision()), args)
    assert out.text.startswith("QUESTION: what is it?") and "img_a:" in out.text


def test_look_works_on_render_paths_and_compares_them(world):
    run, root = world
    seen = []
    out = tm.look(
        ctx_for(run, root, fake_vision(seen=seen)),
        tm.LookArgs(
            targets=["renders/main/s1.png", "renders/main/s2.png"], question="same?", mode="compare"
        ),
    )
    assert "COMPARED: renders/main/s1.png, renders/main/s2.png" in out.text
    assert seen[0]["agent"] == "orchestrator:compare"


def test_look_errors_are_text_or_workspace_errors(world):
    run, root = world
    ctx = ctx_for(run, root, fake_vision())
    assert tm.look(
        ctx, tm.LookArgs(targets=["img_a", "img_a"], question="diff", mode="compare")
    ).text.startswith("ERROR: mode='compare' needs at least 2")
    with pytest.raises(WorkspaceError):
        tm.look(ctx, tm.LookArgs(targets=["img_zzz"], question="q"))
    with pytest.raises(WorkspaceError):
        tm.look(ctx, tm.LookArgs(targets=["../../etc/passwd"], question="q"))
    bad = tm.look(
        ctx_for(run, root, fake_vision(raw=["nope", "nope"])),
        tm.LookArgs(targets=["img_a"], question="q"),
    )
    assert bad.text.startswith("ERROR: the vision model gave no usable answer")


def test_look_schema_for_the_model():
    params = tm.LOOK_TOOL.schema()["function"]["parameters"]
    assert (
        params["properties"]["targets"]["type"] == "array" and "target" not in params["properties"]
    )
    assert params["properties"]["mode"]["enum"] == ["each", "compare"]
    assert (
        params["required"][0] == "why"
        and "targets" in params["required"]
        and "mode" not in params["required"]
    )


def test_look_slide_compares_two_slides_by_scene_id(world):
    run, root = world
    seen = []
    out = oc.look_slide(
        ctx_for(run, root, fake_vision(seen=seen)),
        oc.LookSlideArgs(scenes=["s1", "s3"], question="divider line", mode="compare"),
    )
    assert (
        "COMPARED: s1, s3" in out.text
        and "s1 = line of s1" in out.text
        and "s3 = line of s3" in out.text
    )
    assert seen[0]["agent"] == "orchestrator:compare"
    assert vision_ids(seen[0]["messages"]) == ["s1", "s3"]


def test_look_slide_each_finds_the_slides_that_have_something(world):
    run, root = world
    out = oc.look_slide(
        ctx_for(run, root, fake_vision(yes={"s2"})),
        oc.LookSlideArgs(scenes=["s1", "s2", "s3"], question="is there a gold line?"),
    )
    assert "s2: YES" in out.text and out.text.splitlines()[-2:] == ["YES: s2", "NO: s1, s3"]


def test_look_slide_compare_needs_two_renders_and_names_the_missing(world):
    run, root = world
    (root / "renders" / "main" / "s3.png").unlink()
    ctx = ctx_for(run, root, fake_vision())
    err = oc.look_slide(ctx, oc.LookSlideArgs(scenes=["s1", "s3"], question="diff", mode="compare"))
    assert (
        err.text.startswith("ERROR: mode='compare' needs at least 2")
        and "no render yet: s3" in err.text
    )
    each = oc.look_slide(ctx, oc.LookSlideArgs(scenes=["s1", "s3"], question="gold line?"))
    assert each.text.endswith("(no render yet: s3)") and "s1:" in each.text


def test_look_slide_old_shape_and_limits():
    assert oc.LookSlideArgs.model_validate({"scene": "s2", "question": "x"}).scenes == ["s2"]
    with pytest.raises(ValueError):
        oc.LookSlideArgs(scenes=[f"s{n}" for n in range(9)], question="x")
