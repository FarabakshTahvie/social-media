"""Pure unit tests for blind visual QA helpers (no DB)."""

import json

from PIL import Image

from apps.workflows import qa


def test_build_messages_order_labels_and_blindness(tmp_path):
    design = {
        "name": "test-deck",
        "palette": {"bg": "#0f172a", "fg": "#f8fafc", "accent": "#38bdf8"},
        "font_heading": "Vazirmatn",
        "font_body": "Vazirmatn",
        "font_h1": 84,
        "safe": 72,
    }
    canvas = {"width": 1080, "height": 1350}
    slides = []
    for sid, layout in [
        ("s1", "layout-hero-top"),
        ("s2", "layout-text-center"),
        ("s3", "layout-cta"),
    ]:
        png = tmp_path / f"{sid}.png"
        Image.new("RGB", (108, 135), "#112233").save(png)
        slides.append({"id": sid, "layout": layout, "png": png})

    msgs = qa.build_messages(design, canvas, slides)
    assert len(msgs) == 2
    assert msgs[0]["role"] == "system" and msgs[0]["content"] == qa.QA_PROMPT
    assert msgs[1]["role"] == "user"
    parts = msgs[1]["content"]

    img_indices = [i for i, p in enumerate(parts) if p["type"] == "image_url"]
    assert len(img_indices) == 3

    for idx, (sid, layout) in zip(
        img_indices,
        [("s1", "layout-hero-top"), ("s2", "layout-text-center"), ("s3", "layout-cta")],
        strict=True,
    ):
        prev_part = parts[idx - 1]
        assert prev_part["type"] == "text"
        assert prev_part["text"] == f"scene_id: {sid} | layout: {layout}"
        assert parts[idx]["image_url"]["url"].startswith("data:image/jpeg;base64,")

    # Blindness: only design contract, canvas, scene_id and layout appear in text parts (no slide title/text/topic)
    text_blob = json.dumps([p["text"] for p in parts if p["type"] == "text"], ensure_ascii=False)
    assert "test-deck" in text_blob
    assert "1080x1350" in text_blob
    for forbidden in ("title", "topic", "برج میلاد", "notes"):
        assert forbidden not in text_blob


def test_blockers_filters_only_blocker_plus_auto():
    rep = qa.QAReport(
        consistent=False,
        findings=[
            qa.QAFinding(scene_id="s1", severity="minor", issue="tiny margin"),
            qa.QAFinding(scene_id="s2", severity="blocker", issue="wrong bg", fix="set --bg"),
        ],
    )
    auto = [qa.QAFinding(scene_id="s3", severity="blocker", issue="automatic: needs_attention")]
    res = qa.blockers(rep, auto)
    assert [(f.scene_id, f.severity) for f in res] == [("s2", "blocker"), ("s3", "blocker")]


def test_final_report_variants_and_sentence_cap():
    clean = qa.final_report(
        n_slides=5,
        qa_rounds=1,
        first_clean=True,
        edited=[],
        unresolved=[],
        attention=[],
        no_image=0,
    )
    assert clean == "5 اسلاید ساخته شد. بازبینی یکدستی بدون مشکل بود."

    fixed = qa.final_report(
        n_slides=5,
        qa_rounds=2,
        first_clean=False,
        edited=["s3", "s1", "s3"],
        unresolved=[],
        attention=[],
        no_image=0,
        review_note="تیترها هم‌اندازه شدند.",
    )
    assert "5 اسلاید ساخته شد." in fixed
    assert "بعد از بازبینی، اسلاید s1، s3 اصلاح شد." in fixed
    assert "تیترها هم‌اندازه شدند." in fixed

    mixed = qa.final_report(
        n_slides=4,
        qa_rounds=2,
        first_clean=False,
        edited=["s2"],
        unresolved=["s3"],
        attention=["s4", "s3"],
        no_image=1,
        review_note="اسلاید ۲ اصلاح شد.",
    )
    assert "این اسلایدها هنوز به نگاه شما نیاز دارند: s3، s4." in mixed
    assert "برای 1 اسلاید تصویر مناسب پیدا نشد." not in mixed  # capped at 4 sentences
    assert len([s for s in mixed.split(".") if s.strip()]) <= 4

    no_img_only = qa.final_report(
        n_slides=3,
        qa_rounds=1,
        first_clean=True,
        edited=[],
        unresolved=[],
        attention=[],
        no_image=2,
    )
    assert "برای 2 اسلاید تصویر مناسب پیدا نشد." in no_img_only
