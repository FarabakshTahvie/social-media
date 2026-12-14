"""Many images, ONE question, an answer for EVERY image addressed by its ID.

A vision model that sees several pictures easily mixes up "which picture is which". Four defenses:
  1. a text line `image 2 of 3 - ID: img_b` before every picture;
  2. the ID is BURNED INTO THE PIXELS: a dark bar above every picture prints `#2  img_b`, so the label
     travels with the picture even if the provider reorders the message (the bar is ADDED above the
     picture, nothing of the picture is covered);
  3. the answer is JSON over the CLOSED set of IDs we sent;
  4. the JSON is validated in code (unknown ids rejected, missing ids asked again once by generate_model),
     and the text the calling agent reads is BUILT HERE from that JSON, never copied from the model.

Pixels live only inside one call; the agent keeps the returned TEXT (rules 4 and 28 of CLAUDE.md).
This module has no ORM and no Ctx on purpose: the caller passes `generate` (router.generate or a test hook).
"""

import base64
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel, ConfigDict, Field, model_validator

from apps.llm.structured import generate_model

MAX_IMAGES = 8
SIDE_BY_COUNT = ((2, 1280), (4, 1024), (8, 768))  # (up to n images, longest side in px)
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
BAR_BG, BAR_FG = "#111111", "#ffffff"
MAX_LABEL = 40
NOT_STATED = "(not stated)"
DEFAULT_QUESTION = {
    "each": "Describe what is visible in each image.",
    "compare": "What differs between these images?",
}

SYSTEM_EACH = (
    "You look at several images and answer ONE question about them. Every image has a dark bar on top that "
    "prints its ID (for example '#2  img_ab12cd34'), and a text line before the image says the same ID. "
    "Always address an image by its ID exactly as written in that text line, never by position or by your own "
    "description. Answer for EVERY image, once each. "
    "verdict: for a yes/no question use yes, no or unclear; for an open question use n/a. "
    "detail: the answer for this image in one to three short concrete sentences (what, where, color, size, "
    "readable text). Describe only what is visible; if the thing asked about is not there, say it is absent. "
    "Never guess and never judge taste. The dark ID bar is NOT part of the image: ignore it."
)
SYSTEM_COMPARE = (
    "You compare several images with each other. Every image has a dark bar on top that prints its ID (for "
    "example '#2  s5'), and a text line before the image says the same ID. Address an image only by its ID. "
    "Report only concrete, visible differences (place, size, thickness, color, presence or absence, readable "
    "text). For each difference give the aspect in plain words and its value in EVERY image. List aspects that "
    "are the same in all images under 'same'. If the question names details, compare exactly those; if it is "
    "general, list every visible difference. No opinions and no advice. The dark ID bar is NOT part of the "
    "image: ignore it."
)


@dataclass(frozen=True)
class Item:
    id: str  # exactly what the calling agent used to name the picture
    path: Path


# ---------------------------------------------------------------- pictures
def side_for(n: int) -> int:
    for upto, side in SIDE_BY_COUNT:
        if n <= upto:
            return side
    return SIDE_BY_COUNT[-1][1]


def split_readable(items: list[Item]) -> tuple[list[Item], dict[str, str]]:
    """Pictures a vision model can take, and {id: reason} for the rest (SVG logos, missing files)."""
    readable: list[Item] = []
    skipped: dict[str, str] = {}
    for it in items:
        ext = it.path.suffix.lower()
        if ext == ".svg":
            skipped[it.id] = (
                "SVG logo cannot be viewed here; use list_assets or slide_card for its facts"
            )
        elif ext not in RASTER_EXT:
            skipped[it.id] = f"not a picture ({ext or 'no extension'})"
        elif not it.path.is_file():
            skipped[it.id] = "file not found"
        else:
            readable.append(it)
    return readable, skipped


def bar_label(n: int, ident: str) -> str:
    prefix = f"#{n}  "
    room = MAX_LABEL - len(prefix)
    short = ident if len(ident) <= room else ".." + ident[-(room - 2) :]
    return prefix + short


def stamp(path: Path, label: str, side: int) -> Image.Image:
    """The picture (scaled to `side`) under a dark bar that prints `label`. Nothing of the picture is covered."""
    im = Image.open(path).convert("RGB")
    im.thumbnail((side, side))
    bar_h = max(40, min(72, round(im.width / 22)))
    font = max(20, bar_h - 18)
    out = Image.new("RGB", (im.width, im.height + bar_h), BAR_BG)
    out.paste(im, (0, bar_h))
    ImageDraw.Draw(out).text((12, (bar_h - font) // 2), label, fill=BAR_FG, font_size=font)
    return out


def to_data_url(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def build_messages(items: list[Item], question: str, mode: str) -> list[dict]:
    """[system, user]; the user message pairs every ID line with its stamped picture, then closes the ID set."""
    side, ids = side_for(len(items)), [it.id for it in items]
    parts: list[dict] = [
        {
            "type": "text",
            "text": f"QUESTION: {question}\nYou get {len(items)} images. IDs in order: {', '.join(ids)}",
        }
    ]
    for n, it in enumerate(items, 1):
        parts.append({"type": "text", "text": f"image {n} of {len(items)} - ID: {it.id}"})
        parts.append(
            {
                "type": "image_url",
                "image_url": {"url": to_data_url(stamp(it.path, bar_label(n, it.id), side))},
            }
        )
    parts.append({"type": "text", "text": "END OF IMAGES. Closed set of IDs: " + ", ".join(ids)})
    system = SYSTEM_COMPARE if mode == "compare" else SYSTEM_EACH
    return [{"role": "system", "content": system}, {"role": "user", "content": parts}]


# ---------------------------------------------------------------- addressing
_PREFIX = re.compile(r"^(?:image|id)\s*[:\-]\s*", re.I)
_BAR = re.compile(r"^#\d{1,2}\s+")
_NUM = re.compile(r"^(?:image\s*)?#?(\d{1,2})$", re.I)


def resolve_id(raw: str, ids: list[str]) -> str | None:
    """Map what the model wrote to one of OUR ids: exact, '#2  id', 'image: id', '2', 'image 2', any case."""
    s = _PREFIX.sub("", (raw or "").strip())
    s = _BAR.sub("", s).strip()
    if s in ids:
        return s
    m = _NUM.match(s)
    if m and 1 <= int(m.group(1)) <= len(ids):
        return ids[int(m.group(1)) - 1]
    return {i.lower(): i for i in ids}.get(s.lower())


# ---------------------------------------------------------------- schemas
class ImageAnswer(BaseModel):
    id: str = Field(description="The ID of the image, exactly as printed on it")
    verdict: Literal["yes", "no", "unclear", "n/a"] = Field(
        "n/a", description="yes/no/unclear for a yes/no question, n/a for an open question"
    )
    detail: str = Field(
        "", description="The answer for this image: one to three short concrete sentences"
    )


class EachReport(BaseModel):
    answers: list[ImageAnswer] = Field(min_length=1, description="ONE entry for EVERY image")


class IdValue(BaseModel):
    id: str
    value: str


class Difference(BaseModel):
    aspect: str = Field(description="The detail, in plain words (e.g. 'divider line')")
    values: list[IdValue] = Field(min_length=1, description="Its value in EVERY image, by ID")


class CompareReport(BaseModel):
    same: list[str] = Field(default_factory=list, description="Aspects identical in all images")
    differences: list[Difference] = Field(default_factory=list)
    summary: str = ""


def each_schema(ids: list[str]) -> type[EachReport]:
    """EachReport over THIS closed set of ids: unknown ids are rejected, missing ids are asked again."""
    expected = list(ids)

    class _Each(EachReport):
        model_config = ConfigDict(title="EachReport")

        @model_validator(mode="after")
        def _closed_and_complete(self):
            seen: dict[str, ImageAnswer] = {}
            unknown: list[str] = []
            for a in self.answers:
                rid = resolve_id(a.id, expected)
                if rid is None:
                    unknown.append(a.id)
                    continue
                a.id = rid
                seen.setdefault(rid, a)  # the FIRST answer for an id wins
            if unknown:
                raise ValueError(f"unknown ids {unknown}; the only ids are {expected}")
            missing = [i for i in expected if i not in seen]
            if missing:
                raise ValueError(
                    f"no answer for {missing}; answer EVERY image exactly once, by its ID"
                )
            self.answers = [seen[i] for i in expected]
            return self

    return _Each


def compare_schema(ids: list[str]) -> type[CompareReport]:
    """CompareReport over THIS closed set of ids; a value the model forgot becomes '(not stated)'."""
    expected = list(ids)

    class _Compare(CompareReport):
        model_config = ConfigDict(title="CompareReport")

        @model_validator(mode="after")
        def _closed(self):
            unknown: list[str] = []
            for d in self.differences:
                by: dict[str, IdValue] = {}
                for v in d.values:
                    rid = resolve_id(v.id, expected)
                    if rid is None:
                        unknown.append(v.id)
                        continue
                    v.id = rid
                    by.setdefault(rid, v)
                d.values = [by.get(i) or IdValue(id=i, value=NOT_STATED) for i in expected]
            if unknown:
                raise ValueError(f"unknown ids {unknown}; the only ids are {expected}")
            return self

    return _Compare


# ---------------------------------------------------------------- text for the agent
def _one_line(s: str) -> str:
    return " ".join((s or "").split())


def format_each(
    question: str, order: list[str], report: EachReport, skipped: dict[str, str]
) -> str:
    by = {a.id: a for a in report.answers}
    groups: dict[str, list[str]] = {"yes": [], "no": [], "unclear": []}
    tag = {"yes": "YES", "no": "NO", "unclear": "UNCLEAR"}
    lines = [f"QUESTION: {question}"]
    for i in order:
        if i in skipped:
            lines.append(f"{i}: SKIPPED - {skipped[i]}")
            continue
        a = by[i]
        if a.verdict in groups:
            groups[a.verdict].append(i)
        body = " - ".join(x for x in (tag.get(a.verdict, ""), _one_line(a.detail)) if x)
        lines.append(f"{i}: {body or '(no detail)'}")
    if any(groups.values()):  # a yes/no question: the code, not the model, adds up the verdicts
        lines.append("YES: " + (", ".join(groups["yes"]) or "none"))
        lines.append("NO: " + (", ".join(groups["no"]) or "none"))
        if groups["unclear"]:
            lines.append("UNCLEAR: " + ", ".join(groups["unclear"]))
    return "\n".join(lines)


def format_compare(
    question: str, order: list[str], report: CompareReport, skipped: dict[str, str]
) -> str:
    ids = [i for i in order if i not in skipped]
    lines = [f"QUESTION: {question}", "COMPARED: " + ", ".join(ids)]
    if report.same:
        lines.append("SAME: " + "; ".join(_one_line(s) for s in report.same))
    if report.differences:
        lines.append("DIFFERENCES:")
        for d in report.differences:
            by = {v.id: _one_line(v.value) for v in d.values}
            cells = " | ".join(f"{i} = {by.get(i, NOT_STATED)}" for i in ids)
            lines.append(f"- {_one_line(d.aspect)}: {cells}")
    else:
        lines.append("DIFFERENCES: none seen")
    if report.summary:
        lines.append("SUMMARY: " + _one_line(report.summary))
    lines += [f"{i}: SKIPPED - {why}" for i, why in skipped.items()]
    return "\n".join(lines)


# ---------------------------------------------------------------- entry point
def ask_images(
    generate,
    run_id,
    agent: str,
    items: list[Item],
    question: str,
    *,
    mode: Literal["each", "compare"] = "each",
) -> str:
    """ONE vision call about 1..MAX_IMAGES pictures; returns the TEXT for the agent (it may start with 'ERROR:').

    Raises StructuredOutputError when the model cannot give a valid answer after one repair; provider errors
    (LLMError, AllAttemptsFailed) propagate so the agent loop can count them as system faults.
    """
    if not 1 <= len(items) <= MAX_IMAGES:
        raise ValueError(f"1 to {MAX_IMAGES} images per call, got {len(items)}")
    order = [it.id for it in items]
    if len(set(order)) != len(order):
        raise ValueError("duplicate image ids")
    question = _one_line(question) or DEFAULT_QUESTION[mode]
    readable, skipped = split_readable(items)
    why = "; ".join(f"{i} ({r})" for i, r in skipped.items())
    if not readable:
        return f"ERROR: none of the images can be viewed: {why}"
    if mode == "compare" and len(readable) < 2:
        return f"ERROR: compare needs at least 2 viewable images ({why or 'only one was given'})"
    ids = [it.id for it in readable]
    schema = compare_schema(ids) if mode == "compare" else each_schema(ids)
    report = generate_model(
        "vision",
        build_messages(readable, question, mode),
        schema,
        retries=1,  # every retry resends all the pictures
        generate=generate,
        run_id=run_id,
        agent=agent,
    )
    return (format_compare if mode == "compare" else format_each)(question, order, report, skipped)
