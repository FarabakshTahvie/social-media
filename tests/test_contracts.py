import pytest
from pydantic import ValidationError

from apps.workflows.contracts import AssetNeed, ScenarioPackage, SceneSpec


def test_scenario_contract_rules():
    ok = ScenarioPackage(
        title="t",
        scenes=[SceneSpec(id="s1", text="x", asset_ids=["img_1"]), SceneSpec(id="s2", text="y")],
        asset_needs=[AssetNeed(scene_id="s2", query="tower")],
    )
    assert ok.check_assets({"img_1"}) == [] and ok.check_assets(set()) == [
        "s1: unknown asset img_1"
    ]
    with pytest.raises(ValidationError):
        ScenarioPackage(
            title="t", scenes=[SceneSpec(id="a", text="x"), SceneSpec(id="a", text="y")]
        )
    with pytest.raises(ValidationError):
        ScenarioPackage(
            title="t",
            scenes=[SceneSpec(id="a", text="x")],
            asset_needs=[AssetNeed(scene_id="zzz", query="q")],
        )
    with pytest.raises(ValidationError):
        SceneSpec(id="Bad ID", text="x")


def test_design_spec_is_validated_and_shared():
    from apps.workflows.contracts import DesignSpec

    d = DesignSpec()
    assert d.layout_for("hook") == "hero-top" and d.layout_for("unknown-role") == "text-center"
    with pytest.raises(ValidationError, match="#rrggbb"):
        DesignSpec(palette={"bg": "blue"})
    with pytest.raises(ValidationError, match="unknown"):
        DesignSpec(layouts={"hook": "parallax"})
    with pytest.raises(ValidationError):
        DesignSpec(font_h1=400)
    pkg = ScenarioPackage(
        title="t", scenes=[SceneSpec(id="a", text="x")], design={"name": "calm", "notes": "n"}
    )
    assert (
        pkg.design.name == "calm" and pkg.model_dump()["design"]["palette"]["accent"] == "#38bdf8"
    )
