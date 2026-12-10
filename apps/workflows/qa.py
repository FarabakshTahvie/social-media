"""Blind visual QA: pure helpers (no graph, no ORM writes except reading render state)."""

import json
from typing import Literal

from django.conf import settings
from pydantic import BaseModel

from apps.workflows.assets import image_data_url

QA_PROMPT = """You are a strict visual QA reviewer for a set of slides that must look like ONE deck.
You know NOTHING about the topic or the text; judge only what you see against the DESIGN CONTRACT.
Check, per slide and across slides:
- palette: backgrounds, text and accents use the contract colors (no foreign hues, no gradients unless in the contract);
- typography: the contract fonts; heading / body sizes comparable across slides of the same layout;
- spacing: content stays inside the safe margin; similar gaps; no clipped or overlapping text or images;
- layout: slides with the same layout class share structure; logos required by the contract are present;
- readability: sufficient contrast, text not on busy image areas;
- a slide that looks like it belongs to a different deck.
Do NOT judge the topic, copy, facts or translation. Report `blocker` only for a clear defect a viewer would notice;
use `minor` for taste. If everything is consistent, set consistent=true with no findings.
Each finding: the scene_id, what is visibly wrong, and an editor-ready fix that uses exact contract values
(e.g. "set h1 font-size to var(--fs-h1) = 84px, color var(--fg)")."""


class QAFinding(BaseModel):
    scene_id: str
    severity: Literal["blocker", "minor"] = "minor"
    issue: str
    fix: str = ""


class QAReport(BaseModel):
    consistent: bool
    findings: list[QAFinding] = []
    summary: str = ""


def blockers(report: QAReport, auto: list[QAFinding]) -> list[QAFinding]:
    return [f for f in report.findings if f.severity == "blocker"] + list(auto)


def build_messages(design: dict, canvas: dict, slides: list[dict]) -> list[dict]:
    """slides: [{id, layout, png: Path}] -> one multimodal user message; ids come BEFORE their images."""
    parts: list[dict] = [
        {
            "type": "text",
            "text": "DESIGN CONTRACT (json):\n"
            + json.dumps(design, ensure_ascii=False)
            + f"\nCanvas: {canvas['width']}x{canvas['height']}\nEach slide image is preceded by its id and layout class.",
        }
    ]
    for s in slides:
        parts.append({"type": "text", "text": f"scene_id: {s['id']} | layout: {s['layout']}"})
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": image_data_url(s["png"], max_side=settings.QA_IMAGE_SIDE)},
            }
        )
    return [{"role": "system", "content": QA_PROMPT}, {"role": "user", "content": parts}]


def final_report(
    *,
    n_slides: int,
    qa_rounds: int,
    first_clean: bool,
    edited: list[str],
    unresolved: list[str],
    attention: list[str],
    no_image: int,
    review_note: str = "",
) -> str:
    """Short, non-technical Persian report for the user (<= 4 sentences)."""
    out = [f"{n_slides} اسلاید ساخته شد."]
    if qa_rounds:
        if first_clean:
            out.append("بازبینی یکدستی بدون مشکل بود.")
        elif edited:
            out.append("بعد از بازبینی، اسلاید " + "، ".join(sorted(set(edited))) + " اصلاح شد.")
            if review_note:
                out.append(review_note.strip())
    rest = sorted(set(unresolved) | set(attention))
    if rest:
        out.append("این اسلایدها هنوز به نگاه شما نیاز دارند: " + "، ".join(rest) + ".")
    if no_image:
        out.append(f"برای {no_image} اسلاید تصویر مناسب پیدا نشد.")
    return " ".join(out[:4])
