import ast
from pathlib import Path

import pytest

from apps.workflows.models import Asset, Run
from apps.workflows.tools_slides import build_manifest

ROOT = Path(__file__).resolve().parent.parent
SCANNED = ("apps", "config")


def _flag(call: ast.Call) -> str | None:
    f, kw = call.func, {k.arg for k in call.keywords}
    if isinstance(f, ast.Attribute):
        if f.attr == "write_text" and "encoding" not in kw and len(call.args) < 2:
            return "write_text() without encoding"
        if f.attr == "read_text" and "encoding" not in kw and not call.args:
            return "read_text() without encoding"
    if isinstance(f, ast.Name) and f.id == "open":
        mode = next(
            (
                k.value.value
                for k in call.keywords
                if k.arg == "mode" and isinstance(k.value, ast.Constant)
            ),
            None,
        )
        if mode is None and len(call.args) > 1 and isinstance(call.args[1], ast.Constant):
            mode = call.args[1].value
        if "b" not in (mode or "") and "encoding" not in kw and len(call.args) < 4:
            return "text-mode open() without encoding"
    return None


def test_every_text_file_access_names_its_encoding():
    """Windows opens text files as cp1252 unless told otherwise: one missing encoding loses a finished turn."""
    bad = []
    for top in SCANNED:
        for path in (ROOT / top).rglob("*.py"):
            if "migrations" in path.parts:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and (why := _flag(node)):
                    bad.append(f"{path.relative_to(ROOT).as_posix()}:{node.lineno} {why}")
    assert not bad, "\n".join(bad)


@pytest.mark.django_db
def test_manifest_keeps_characters_outside_cp1252(tmp_path):
    run = Run.objects.create(workflow="slides")
    Asset.objects.create(
        run=run,
        asset_id="img_aaaa0001",
        path="assets/x.jpg",
        sha256="x",
        mime="image/jpeg",
        width=10,
        height=10,
        size_bytes=1,
        source_url="https://x/y",
        caption="\u1405 عکس برج",
    )
    build_manifest(run.id, tmp_path)
    raw = (tmp_path / "manifest.json").read_bytes().decode("utf-8")
    assert "\u1405" in raw and "عکس برج" in raw
