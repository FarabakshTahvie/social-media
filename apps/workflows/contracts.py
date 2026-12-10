"""Typed contracts between agents. Small JSON only: images travel as asset_ids."""

import math
import re
from typing import Literal

from pydantic import BaseModel, Field, model_validator


class Fact(BaseModel):
    text: str
    source_url: str = ""


class ResearchBrief(BaseModel):
    topic: str
    key_points: list[str] = Field(min_length=1)
    facts: list[Fact] = []
    sources: list[str] = []
    open_questions: list[str] = []


class Canvas(BaseModel):
    width: int = Field(1080, ge=320, le=4000)
    height: int = Field(1350, ge=320, le=4000)  # 4:5 carousel by default


CANVAS_PRESETS = {
    "4:5": (1080, 1350),
    "1:1": (1080, 1080),
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
}


def snap_canvas(c: "Canvas") -> "Canvas":
    """نزدیک‌ترین پیش‌تنظیم به نسبت ابعاد داده‌شده (مدل ممکن است عدد دلخواه بدهد)."""
    ratio = c.width / c.height
    w, h = min(CANVAS_PRESETS.values(), key=lambda wh: abs(math.log(ratio / (wh[0] / wh[1]))))
    return Canvas(width=w, height=h)


HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
LAYOUTS = ("hero-top", "text-center", "split", "full-bleed", "quote", "cta")
DEFAULT_LAYOUTS = {
    "hook": "hero-top",
    "body": "text-center",
    "data": "split",
    "quote": "quote",
    "cta": "cta",
}


class DesignSpec(BaseModel):
    """ONE visual contract for the whole deck. Every builder gets the same one, so slides built
    in parallel still look like one deck. Approved by the user together with the scenario."""

    name: str = "default"
    palette: dict[str, str] = Field(
        default_factory=lambda: {
            "bg": "#0f172a",
            "fg": "#f8fafc",
            "muted": "#94a3b8",
            "accent": "#38bdf8",
            "accent_2": "#a78bfa",
        }
    )
    font_heading: str = "Vazirmatn"
    font_body: str = "Vazirmatn"
    font_h1: int = Field(84, ge=40, le=160)
    font_h2: int = Field(56, ge=28, le=120)
    font_body_size: int = Field(40, ge=24, le=72)
    safe: int = Field(72, ge=24, le=160)
    gap: int = Field(32, ge=8, le=96)
    radius: int = Field(28, ge=0, le=80)
    layouts: dict[str, str] = Field(default_factory=lambda: dict(DEFAULT_LAYOUTS))  # role -> layout
    logo_asset_ids: list[str] = []  # logos that must appear (registry ids); builders place them
    notes: str = ""  # free-text art direction ("calm, lots of whitespace, photo on top")

    @model_validator(mode="after")
    def _valid(self):
        for k, v in self.palette.items():
            if not HEX.match(v):
                raise ValueError(f"palette.{k} must be #rrggbb, got {v!r}")
        for role, layout in self.layouts.items():
            if layout not in LAYOUTS:
                raise ValueError(f"layout {layout!r} for {role!r} is unknown; use one of {LAYOUTS}")
        return self

    def layout_for(self, role: str) -> str:
        return self.layouts.get(role) or DEFAULT_LAYOUTS.get(role, "text-center")


class AssetNeed(BaseModel):
    scene_id: str
    query: str = Field(description="Concrete visual subject for Firecrawl image search")
    purpose: Literal["hero", "background", "inline"] = "hero"


class SceneSpec(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{1,24}$")
    role: Literal["hook", "body", "data", "quote", "cta"] = "body"
    title: str = ""
    text: str
    asset_ids: list[str] = []  # filled after the assets agent ran
    layout_hint: str = ""


class ScenarioPackage(BaseModel):
    title: str
    language: str = "fa"
    canvas: Canvas = Canvas()
    design: DesignSpec = Field(default_factory=DesignSpec)
    scenes: list[SceneSpec] = Field(min_length=1, max_length=12)
    asset_needs: list[AssetNeed] = []

    @model_validator(mode="after")
    def _consistent(self):
        ids = [s.id for s in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("scene ids must be unique")
        for need in self.asset_needs:
            if need.scene_id not in ids:
                raise ValueError(f"asset_need references unknown scene {need.scene_id!r}")
        return self

    def check_assets(self, known_asset_ids: set[str]) -> list[str]:
        """Scenes may only reference asset_ids that exist in the registry."""
        return [
            f"{s.id}: unknown asset {a}"
            for s in self.scenes
            for a in s.asset_ids
            if a not in known_asset_ids
        ]
