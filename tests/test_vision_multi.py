import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from apps.llm.structured import StructuredOutputError
from apps.panel import labels
from apps.workflows import vision_multi as vm
from tests.agent_fakes import fake_vision, vision_ids

IDS = ["img_a", "img_b", "img_c"]


def png(path: Path, color, size=(300, 200)) -> Path:
    Image.new("RGB", size, color).save(path)
    return path


def three(tmp_path):
    colors = [(255, 0, 0), (0, 255, 0), (0, 0, 255)]
    return [vm.Item(i, png(tmp_path / f"{i}.png", c)) for i, c in zip(IDS, colors, strict=True)]


def test_stamp_puts_the_id_in_a_bar_above_the_picture_and_covers_nothing(tmp_path):
    out = vm.stamp(png(tmp_path / "a.png", (200, 0, 0)), "#1  img_a", 1280)
    bar = out.height - 200
    assert out.width == 300 and bar >= 40
    assert out.getpixel((299, 2)) == (17, 17, 17)  # the dark bar, far from the text
    assert out.getpixel((150, bar + 100)) == (200, 0, 0)  # the whole picture sits below the bar
    assert any(
        sum(out.getpixel((x, y))) > 600 for x in range(200) for y in range(bar)
    )  # white label pixels


def test_side_shrinks_as_images_are_added():
    assert [vm.side_for(n) for n in (1, 2, 3, 4, 5, 8)] == [1280, 1280, 1024, 1024, 768, 768]


def test_bar_label_keeps_the_number_and_the_end_of_a_long_id():
    assert vm.bar_label(2, "img_b") == "#2  img_b"
    long = vm.bar_label(3, "renders/some/very/long/deck/name/s2.png")
    assert long.startswith("#3  ..") and long.endswith("s2.png") and len(long) <= vm.MAX_LABEL


def test_every_id_is_announced_right_before_its_picture(tmp_path):
    items = three(tmp_path)
    msgs = vm.build_messages(items, "which has a tree?", "each")
    assert msgs[0]["role"] == "system" and "ID" in msgs[0]["content"]
    parts = msgs[1]["content"]
    assert parts[0]["text"].startswith("QUESTION: which has a tree?")
    for n, it in enumerate(items):
        label, pic = parts[1 + 2 * n], parts[2 + 2 * n]
        assert label["text"] == f"image {n + 1} of 3 - ID: {it.id}"
        assert pic["type"] == "image_url" and pic["image_url"]["url"].startswith(
            "data:image/jpeg;base64,"
        )
    assert (
        parts[-1]["text"].startswith("END OF IMAGES") and "img_a, img_b, img_c" in parts[-1]["text"]
    )
    assert vision_ids(msgs) == IDS


@pytest.mark.parametrize(
    "raw,want",
    [
        ("img_b", "img_b"),
        ("IMG_B", "img_b"),
        ("image: img_b", "img_b"),
        ("ID: img_b", "img_b"),
        ("#2  img_b", "img_b"),
        ("#2", "img_b"),
        ("2", "img_b"),
        ("image 3", "img_c"),
        ("img_zzz", None),
        ("7", None),
        ("", None),
    ],
)
def test_resolve_id_is_tolerant_but_closed(raw, want):
    assert vm.resolve_id(raw, IDS) == want


def test_each_schema_is_closed_complete_and_ordered():
    S = vm.each_schema(IDS)
    ok = S.model_validate(
        {
            "answers": [
                {"id": "#3", "verdict": "no"},
                {"id": "img_a", "verdict": "yes", "detail": "oak"},
                {"id": "image: img_b", "verdict": "no"},
                {"id": "img_a", "verdict": "no"},  # a second answer for the same id is ignored
            ]
        }
    )
    assert [a.id for a in ok.answers] == IDS
    assert ok.answers[0].verdict == "yes"
    with pytest.raises(ValidationError, match="unknown ids"):
        S.model_validate({"answers": [{"id": "img_x", "verdict": "yes"}]})
    with pytest.raises(ValidationError, match="no answer for"):
        S.model_validate({"answers": [{"id": "img_a"}, {"id": "img_b"}]})


def test_compare_schema_fills_gaps_and_rejects_strangers():
    S = vm.compare_schema(["s2", "s5"])
    r = S.model_validate(
        {"differences": [{"aspect": "divider", "values": [{"id": "#1", "value": "thin"}]}]}
    )
    assert [v.id for v in r.differences[0].values] == ["s2", "s5"]
    assert r.differences[0].values[1].value == vm.NOT_STATED
    with pytest.raises(ValidationError, match="unknown ids"):
        S.model_validate({"differences": [{"aspect": "x", "values": [{"id": "s9", "value": "y"}]}]})


def test_format_each_lists_yes_no_unclear_and_skipped():
    S = vm.each_schema(["img_a", "img_b", "img_c"])
    rep = S.model_validate(
        {
            "answers": [
                {"id": "img_a", "verdict": "no"},
                {"id": "img_b", "verdict": "yes", "detail": "big oak,\n left third"},
                {"id": "img_c", "verdict": "unclear", "detail": "blurry tree-like shape"},
            ]
        }
    )
    text = vm.format_each(
        "which has a tree?",
        ["img_a", "img_b", "img_c", "img_d"],
        rep,
        {"img_d": "SVG logo cannot be viewed here"},
    )
    assert text.splitlines() == [
        "QUESTION: which has a tree?",
        "img_a: NO",
        "img_b: YES - big oak, left third",
        "img_c: UNCLEAR - blurry tree-like shape",
        "img_d: SKIPPED - SVG logo cannot be viewed here",
        "YES: img_b",
        "NO: img_a",
        "UNCLEAR: img_c",
    ]
    open_q = vm.each_schema(["a"]).model_validate(
        {"answers": [{"id": "a", "detail": "a red wall"}]}
    )
    out = vm.format_each("what is it?", ["a"], open_q, {})
    assert out.splitlines() == [
        "QUESTION: what is it?",
        "a: a red wall",
    ]  # no verdict lines for an open question


def test_format_compare():
    rep = vm.compare_schema(["s2", "s5"]).model_validate(
        {
            "same": ["canvas size"],
            "differences": [
                {
                    "aspect": "divider line",
                    "values": [
                        {"id": "s2", "value": "2px gold"},
                        {"id": "s5", "value": "4px white"},
                    ],
                }
            ],
            "summary": "dividers differ",
        }
    )
    assert vm.format_compare("dividers", ["s2", "s5"], rep, {}).splitlines() == [
        "QUESTION: dividers",
        "COMPARED: s2, s5",
        "SAME: canvas size",
        "DIFFERENCES:",
        "- divider line: s2 = 2px gold | s5 = 4px white",
        "SUMMARY: dividers differ",
    ]


def test_ask_images_end_to_end_names_the_image_with_the_tree(tmp_path):
    seen = []
    text = vm.ask_images(
        fake_vision(yes={"img_b"}, seen=seen),
        "run-1",
        "image:look",
        three(tmp_path),
        "which has a tree?",
    )
    assert "img_b: YES" in text and "YES: img_b" in text and "NO: img_a, img_c" in text
    call = seen[0]
    assert call["run_id"] == "run-1" and call["agent"] == "image:look"
    assert vision_ids(call["messages"]) == IDS
    assert sum(1 for p in call["messages"][1]["content"] if p.get("type") == "image_url") == 3


def test_the_answer_does_not_depend_on_the_order_the_images_are_sent(tmp_path):
    items = three(tmp_path)
    a = vm.ask_images(fake_vision(yes={"img_b"}), None, "x", items, "tree?")
    b = vm.ask_images(fake_vision(yes={"img_b"}), None, "x", list(reversed(items)), "tree?")
    assert "YES: img_b" in a and "YES: img_b" in b


def test_a_missing_id_is_asked_again_once(tmp_path):
    bad = json.dumps(
        {"answers": [{"id": "img_a", "verdict": "no"}, {"id": "img_b", "verdict": "yes"}]}
    )
    good = json.dumps(
        {"answers": [{"id": i, "verdict": "yes" if i == "img_c" else "no"} for i in IDS]}
    )
    seen = []
    text = vm.ask_images(
        fake_vision(raw=[bad, good], seen=seen), None, "x", three(tmp_path), "tree?"
    )
    assert len(seen) == 2 and "YES: img_c" in text
    assert "no answer for" in seen[1]["messages"][-1]["content"]


def test_a_model_that_never_answers_validly_raises_structured_output_error(tmp_path):
    with pytest.raises(StructuredOutputError):
        vm.ask_images(fake_vision(raw=["nope", "nope"]), None, "x", three(tmp_path), "tree?")


def test_svg_is_skipped_and_compare_needs_two_viewable(tmp_path):
    svg = tmp_path / "logo.svg"
    svg.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    a = vm.Item("img_a", png(tmp_path / "a.png", (9, 9, 9)))
    items = [a, vm.Item("img_logo", svg)]
    text = vm.ask_images(fake_vision(yes={"img_a"}), None, "x", items, "tree?")
    assert "img_logo: SKIPPED" in text and "img_a: YES" in text
    assert vm.ask_images(
        fake_vision(), None, "x", items, "differences?", mode="compare"
    ).startswith("ERROR: compare needs at least 2")
    assert vm.ask_images(fake_vision(), None, "x", [items[1]], "q").startswith(
        "ERROR: none of the images can be viewed"
    )


def test_compare_two_slides(tmp_path):
    seen = []
    items = [
        vm.Item("s2", png(tmp_path / "s2.png", (1, 1, 1))),
        vm.Item("s5", png(tmp_path / "s5.png", (2, 2, 2))),
    ]
    text = vm.ask_images(
        fake_vision(seen=seen), None, "orchestrator:compare", items, "divider line", mode="compare"
    )
    assert text.splitlines()[:2] == ["QUESTION: divider line", "COMPARED: s2, s5"]
    assert "s2 = line of s2" in text and "s5 = line of s5" in text
    assert "compare" in seen[0]["messages"][0]["content"].lower()


def test_limits_and_duplicates(tmp_path):
    one = vm.Item("a", png(tmp_path / "a.png", (1, 1, 1)))
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [], "q")
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [one] * 2, "q")
    with pytest.raises(ValueError):
        vm.ask_images(fake_vision(), None, "x", [vm.Item(f"i{n}", one.path) for n in range(9)], "q")


def test_action_title_joins_a_list_of_targets():
    assert (
        labels.action_title("look", {"targets": ["img_a", "img_b"]}, "")
        == "پرسش بصری از تصویرها: img_a، img_b"
    )
    assert labels.action_title("look_slide", {"scenes": ["s2", "s5"]}, "") == (
        "پرسش یا مقایسه‌ی اسلایدها با مدل بینایی: s2، s5"
    )
    assert (
        labels.action_title("look", {"targets": ["img_a"]}, "برای انتخاب عکس درخت‌دار")
        == "برای انتخاب عکس درخت‌دار"
    )
    assert labels.agent_label("orchestrator:compare") == "ارکستراتور · مقایسه‌ی بصری"
