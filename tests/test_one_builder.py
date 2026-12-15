import threading

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from apps.workflows import builders, orchestrate, prompts, runner
from apps.workflows.models import AgentThread, Run
from tests.agent_fakes import HTML, ByAgent, Script, fake_renderer, make_deck, say, tool

pytestmark = pytest.mark.django_db(transaction=True)

HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture(autouse=True)
def media(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path


def slide(sid):
    path = f"slides/main/{sid}.html"
    return [
        tool("fs_write", path=path, content=HTML.replace("سلام", f"عنوان {sid}")),
        tool("render_slide", path=path),
        say(f"{sid} ساخته شد؛ چک‌ها سبز."),
    ]


def build(run, scenes, scripts, reference=""):
    """Run build_many and remember which threads the model was called from."""
    names, inner = set(), ByAgent(scripts)

    def fake(profile, messages, **kw):
        names.add(threading.current_thread().name)
        return inner(profile, messages, **kw)

    pkg = builders.plan_of(run.id)
    items = [builders.BuildItem(scene=s) for s in scenes]
    reports = builders.build_many(
        run.id, pkg, items, reference=reference, renderer=fake_renderer, generate=fake
    )
    return reports, names


def keys(run):
    return set(AgentThread.objects.filter(run=run).values_list("key", flat=True))


def test_the_mode_is_read_from_the_run_input():
    assert make_deck(1).agent_mode == "team"
    assert make_deck(1, mode="team").agent_mode == "team"
    assert make_deck(1, mode="whatever").agent_mode == "team"
    assert make_deck(1, mode="solo").agent_mode == "solo"
    run = make_deck(1, mode="one_builder")
    assert run.agent_mode == "one_builder" and run.one_builder and not run.is_solo
    assert builders.single(run.id) and not builders.single(make_deck(1).id)


def test_one_builder_builds_every_slide_in_order_in_one_conversation():
    run = make_deck(3, mode="one_builder")
    script = Script(*slide("s1"), *slide("s2"), *slide("s3"))
    reports, names = build(run, ["s1", "s2", "s3"], {"builder:deck": script}, reference="s1")
    assert [r["scene"] for r in reports] == ["s1", "s2", "s3"]
    assert {r["status"] for r in reports} == {"ok"}
    assert keys(run) == {"builder:deck"}
    assert names == {threading.current_thread().name}  # no worker threads: one slide after another
    first, second, third = (script.seen[i] for i in (0, 3, 6))  # the first model call of each slide
    assert "BUILD slides/main/s1.html" in first[-1]["content"]
    assert "BUILD slides/main/s2.html" in second[-1]["content"]
    for task in (first[-1]["content"], second[-1]["content"], third[-1]["content"]):
        assert "DECK CONSISTENCY" in task and "REFERENCE:" not in task  # `reference` is ignored
    blob = " ".join(str(m.get("content")) + str(m.get("tool_calls", "")) for m in third)
    assert (
        "slides/main/s1.html" in blob and "slides/main/s2.html" in blob
    )  # it still has both earlier slides
    assert (
        "ONE slide only" not in script.seen[0][0]["content"]
    )  # the deck rules, not the one-slide rules


def test_a_failing_slide_does_not_stop_the_next_one_and_is_retried_in_the_same_thread():
    run = make_deck(2, mode="one_builder")
    broken = Script(RuntimeError("provider down"), *slide("s2"))
    reports, _ = build(run, ["s1", "s2"], {"builder:deck": broken})
    assert "error" in reports[0] and reports[0]["retry"] and reports[1]["status"] == "ok"
    assert builders.has_thread(run.id, "s1")  # its task was saved, so the retry says RE-BUILD
    again = Script(*slide("s1"))
    reports, _ = build(run, ["s1"], {"builder:deck": again})
    assert reports[0]["status"] == "ok" and again.seen[0][-1]["content"].startswith("RE-BUILD")


def test_team_mode_is_unchanged_parallel_with_one_thread_per_slide():
    run = make_deck(2, mode="team")
    scripts = {"builder:s1": Script(*slide("s1")), "builder:s2": Script(*slide("s2"))}
    _, names = build(run, ["s1", "s2"], scripts, reference="s1")
    assert keys(run) == {"builder:s1", "builder:s2"}
    assert threading.current_thread().name not in names  # worker threads
    task = scripts["builder:s2"].seen[0][-1]["content"]
    assert "DECK CONSISTENCY" not in task and "REFERENCE: slides/main/s1.html" in task


def test_the_deck_builder_answers_about_any_slide_it_built_and_admits_the_ones_it_did_not():
    run = make_deck(3, mode="one_builder")
    build(run, ["s1", "s2"], {"builder:deck": Script(*slide("s1"), *slide("s2"))})
    assert builders.has_thread(run.id, "s1") and builders.has_thread(run.id, "s2")
    assert not builders.has_thread(
        run.id, "s3"
    )  # the deck thread exists, but s3 was never part of it
    asker = Script(say("عنوان بالا راست است."))
    answer = builders.ask(run.id, "s1", "عنوان کجاست؟", generate=ByAgent({"builder:deck": asker}))
    assert "بالا راست" in answer
    task = asker.seen[0][-1]["content"]
    assert "QUESTION about slides/main/s1.html" in task
    assert builders.ask(run.id, "s3", "?").startswith("ERROR")


def test_an_instruction_continues_the_deck_conversation_and_a_template_slide_has_no_memory():
    run = make_deck(3, mode="one_builder")
    build(run, ["s1", "s2"], {"builder:deck": Script(*slide("s1"), *slide("s2"))})
    fix = Script(say("عنوان s2 بزرگ‌تر شد. s1 هم همین عنوان را دارد."))
    out = builders.instruct(
        run.id,
        "s2",
        "عنوان اصلی بزرگ‌تر شود",
        [],
        renderer=fake_renderer,
        generate=ByAgent({"builder:deck": fix}),
    )
    sent = fix.seen[0]
    assert "INSTRUCTION for slides/main/s2.html" in sent[-1]["content"]
    assert "no memory" not in sent[-1]["content"]
    assert any(
        "slides/main/s1.html" in str(m.get("tool_calls", "")) for m in sent
    )  # the WHOLE deck is there
    assert out.startswith("s2:")
    root = runner.workspace_root(run.id)  # s3 comes from a template: the builder never saw it
    (root / "slides/main/s3.html").write_text(HTML, encoding="utf-8")
    tpl = Script(say("فایل را خواندم."))
    builders.instruct(
        run.id, "s3", "x", [], renderer=fake_renderer, generate=ByAgent({"builder:deck": tpl})
    )
    assert "no memory" in tpl.seen[0][-1]["content"]


def test_the_orchestrator_prompt_changes_only_where_the_builders_differ():
    team, one = prompts.orchestrator_prompt(False), prompts.orchestrator_prompt(True)
    assert team == prompts.ORCHESTRATOR + prompts.ARTICLE_RULES + prompts.PUBLISH_RULES
    for old in (
        prompts.TEAM_LINE,
        prompts.STEP5_LINE,
    ):  # guards against drift of the two replaced lines
        assert old in prompts.ORCHESTRATOR and old not in one
    assert "ONE builder for the whole deck" in one and "do NOT use `reference`" in one
    assert "ONE BUILDER MODE" in one
    assert "WHAT BUILDERS KNOW ABOUT IMAGES" in one and "NEEDS IMAGE" in one  # the image rules stay
    assert "read_slide" not in one
    for p in (prompts.BUILDER_THREAD, prompts.BUILDER_DECK_THREAD):
        assert "NO image search" in p and "NEEDS IMAGE" in p
    assert "ONE DESIGN SYSTEM" in prompts.BUILDER_DECK_THREAD
    assert "ONE slide only" not in prompts.BUILDER_DECK_THREAD


@pytest.mark.parametrize(
    "mode,needle",
    [
        ("one_builder", "ONE builder for the whole deck"),
        ("team", "Builders, one per slide"),
        ("", "Builders, one per slide"),
    ],
)
def test_the_orchestrator_gets_the_prompt_of_its_projects_mode(mode, needle):
    run = make_deck(1, mode=mode)
    orch = Script(say("سلام"))
    orchestrate.turn(run, "سلام", renderer=fake_renderer, generate=ByAgent({"orchestrator": orch}))
    assert needle in orch.seen[0][0]["content"]


@pytest.fixture
def c(client, monkeypatch):
    client.force_login(User.objects.create_user("owner", password="x", is_staff=True))
    monkeypatch.setattr(runner, "start", lambda *a, **k: None)
    return client


def test_new_projects_default_to_one_builder_and_the_choice_is_stored(c):
    html = c.get(reverse("panel-home")).content.decode()
    assert 'value="one_builder" selected' in html and 'value="team" selected' not in html
    assert 'value="solo"' in html
    url = reverse("panel-run-create")
    for mode in ("one_builder", "team"):
        assert c.post(url, {"topic": mode, "agent_mode": mode}, **HX).status_code == 204
        assert Run.objects.get(title=mode).input["agent_mode"] == mode
    c.post(url, {"topic": "junk", "agent_mode": "parallel-universe"}, **HX)
    c.post(url, {"topic": "bare"}, **HX)  # an old client without the field keeps the old meaning
    assert "agent_mode" not in Run.objects.get(title="junk").input
    assert Run.objects.get(title="bare").agent_mode == "team"


def test_the_pages_show_a_badge_only_for_the_one_builder_mode(c):
    one, plain = make_deck(1, mode="one_builder"), make_deck(1)
    assert "سازنده‌ی واحد" in c.get(reverse("panel-run", args=[one.pk])).content.decode()
    assert "سازنده‌ی واحد" not in c.get(reverse("panel-run", args=[plain.pk])).content.decode()
    assert c.get(reverse("panel-runs")).content.decode().count("سازنده‌ی واحد") == 1
