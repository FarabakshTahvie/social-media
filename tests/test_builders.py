import pytest

from apps.workflows import builders, runner
from apps.workflows.models import AgentThread
from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_asset, make_deck, say, tool

pytestmark = pytest.mark.django_db(transaction=True)

IMG_HTML = HTML.replace(
    "<h1>سلام</h1>", '<img class="hero" src="../../assets/img_aaaa0001.jpg"><h1>سلام</h1>'
)


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


def scripted(sid, html=HTML, final="ساخته شد؛ چک‌ها سبز."):
    path = f"slides/main/{sid}.html"
    return Script(
        tool("fs_write", path=path, content=html), tool("render_slide", path=path), say(final)
    )


def build(run, scripts, items, reference=""):
    pkg = builders.plan_of(run.id)
    fake = ByAgent(scripts)
    reports = builders.build_many(
        run.id, pkg, items, reference=reference, renderer=fake_renderer, generate=fake
    )
    return pkg, reports


def test_each_scene_gets_its_own_thread_and_only_the_assets_it_was_handed():
    run = make_deck(2)
    make_asset(run)
    b1, b2 = scripted("s1", IMG_HTML), scripted("s2")
    items = [
        builders.BuildItem(scene="s1", assets=["img_aaaa0001"], note="hero on top"),
        builders.BuildItem(scene="s2"),
    ]
    pkg, reports = build(run, {"builder:s1": b1, "builder:s2": b2}, items)
    assert [r["status"] for r in reports] == ["ok", "ok"] and reports[0]["used"] == ["img_aaaa0001"]
    assert set(AgentThread.objects.filter(run=run).values_list("key", flat=True)) == {
        "builder:s1",
        "builder:s2",
    }
    task1, task2 = b1.seen[0][-1]["content"], b2.seen[0][-1]["content"]
    assert "ASSETS (the ONLY images you may use)" in task1 and "hero on top" in task1
    assert "ASSETS: none" in task2 and "img_aaaa0001" not in task2
    text = builders.format_reports(reports, pkg, items)
    assert "BUILT WITHOUT ANY IMAGE FROM YOU: s2" in text


def test_the_plan_listing_an_image_that_was_not_handed_over_is_flagged():
    run = make_deck(1)
    make_asset(run)
    out = run.output
    out["scenario"]["scenes"][0]["asset_ids"] = ["img_aaaa0001"]
    type(run).objects.filter(pk=run.pk).update(output=out)
    items = [builders.BuildItem(scene="s1")]
    pkg, reports = build(run, {"builder:s1": scripted("s1")}, items)
    assert (
        "THE PLAN LISTS IMAGES YOU DID NOT HAND OVER: s1 (img_aaaa0001)"
        in builders.format_reports(reports, pkg, items)
    )


def test_design_logos_are_automatic_and_unknown_assets_never_reach_the_builder():
    run = make_deck(1, logos=["img_logo0001"])
    make_asset(run, "img_logo0001")
    b = scripted("s1")
    build(run, {"builder:s1": b}, [builders.BuildItem(scene="s1")])
    assert "img_logo0001" in b.seen[0][-1]["content"]
    idle = Script()
    _, reports = build(
        run, {"builder:s1": idle}, [builders.BuildItem(scene="s1", assets=["img_nope0000"])]
    )
    assert "unknown asset ids" in reports[0]["error"] and idle.seen == []


def test_a_builder_can_ask_for_an_image_and_the_orchestrator_sees_it():
    run = make_deck(1)
    items = [builders.BuildItem(scene="s1")]
    pkg, reports = build(
        run,
        {"builder:s1": scripted("s1", final="ساخته شد\nNEEDS IMAGE: میز کار، بالای اسلاید")},
        items,
    )
    assert reports[0]["needs_image"] == ["میز کار، بالای اسلاید"]
    assert "NEEDS IMAGE (the builders asked): s1: میز کار" in builders.format_reports(
        reports, pkg, items
    )


def test_a_failing_builder_is_reported_and_the_others_still_finish():
    run = make_deck(2)
    items = [builders.BuildItem(scene="s1"), builders.BuildItem(scene="s2")]
    pkg, reports = build(
        run,
        {"builder:s1": scripted("s1"), "builder:s2": Script(RuntimeError("provider down"))},
        items,
    )
    assert reports[0]["status"] == "ok" and reports[1]["retry"] is True
    text = builders.format_reports(reports, pkg, items)
    assert "s2: NOT BUILT" in text and "build_slides again" in text
    assert builders.has_thread(run.id, "s2")  # its task was saved before the failing call
    assert builders.build_task(pkg, "s2", [], "", "", rebuild=True).startswith("RE-BUILD")


def test_a_question_cannot_change_the_slide_and_keeps_the_same_tools():
    run = make_deck(1)
    build_script = scripted("s1")
    build(run, {"builder:s1": build_script}, [builders.BuildItem(scene="s1")])
    path = runner.workspace_root(run.id) / "slides/main/s1.html"
    before = path.read_text(encoding="utf-8")
    ask = Script(
        tool("fs_write", path="slides/main/s1.html", content="x", overwrite=True),
        tool("render_slide", path="slides/main/s1.html"),
        say("عنوان بالا راست است؛ ۸۴ پیکسل."),
    )
    answer = builders.ask(run.id, "s1", "عنوان کجاست؟", generate=ByAgent({"builder:s1": ask}))
    assert "۸۴" in answer and path.read_text(encoding="utf-8") == before
    assert (
        ask.tools[0] == build_script.tools[0]
    )  # same tools: the provider's prompt cache keeps hitting
    assert "QUESTION" in ask.seen[0][-1]["content"]
    assert all(
        "QUESTION" in m["content"] for m in [m for m in ask.seen[-1] if m["role"] == "tool"][-2:]
    )
    assert builders.ask(make_deck(1).id, "s1", "?").startswith("ERROR")  # no builder thread yet


def test_instructing_a_slide_without_a_thread_tells_the_builder_to_read_it_first():
    run = make_deck(1)
    root = runner.workspace_root(run.id)
    (root / "slides/main").mkdir(parents=True, exist_ok=True)
    (root / "slides/main/s1.html").write_text(HTML, encoding="utf-8")  # made from a template
    b = Script(tool("fs_read", path="slides/main/s1.html"), say("عنوان بزرگ‌تر شد."))
    out = builders.instruct(
        run.id,
        "s1",
        "عنوان اصلی بزرگ‌تر شود",
        [],
        renderer=fake_renderer,
        generate=ByAgent({"builder:s1": b}),
    )
    task = b.seen[0][-1]["content"]
    assert "no memory" in task and "fs_read it first" in task and "DESIGN:" in task
    assert out.startswith("s1:") and builders.has_thread(run.id, "s1")
