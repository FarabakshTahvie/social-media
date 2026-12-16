"""Phase 35 rules (AST): httpx only in fetcher, no direct LLM SDKs, sync only, runner stays independent."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEADS = ROOT / "apps" / "leads"


def _trees():
    for path in sorted(LEADS.rglob("*.py")):
        if "migrations" in path.parts:
            continue
        yield path, ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            yield node.module or ""


def test_only_fetcher_imports_httpx():
    offenders = [
        path.name
        for path, tree in _trees()
        if any(m.split(".")[0] == "httpx" for m in _imports(tree)) and path.name != "fetcher.py"
    ]
    assert offenders == []


def test_no_direct_llm_sdk_imports():
    for path, tree in _trees():
        for mod in _imports(tree):
            assert not mod.startswith("openai"), path.name
            assert not mod.startswith("google.genai"), path.name
            assert not mod.startswith("google"), path.name


def test_no_async_def():
    for path, tree in _trees():
        for node in ast.walk(tree):
            assert not isinstance(node, (ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith)), (
                path.name
            )


def test_runner_does_not_import_leads():
    tree = ast.parse(
        (ROOT / "apps" / "workflows" / "runner.py").read_text(encoding="utf-8"),
        filename="runner.py",
    )
    for mod in _imports(tree):
        assert not mod.startswith("apps.leads"), mod
