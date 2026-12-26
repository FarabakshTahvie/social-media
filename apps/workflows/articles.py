"""Articles: Markdown files under article/. Pure helpers (no model calls): lint, panel metadata, report block."""

import posixpath
import re
from pathlib import Path

DIR = "article"
IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
PUBLISHABLE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm"}
MD_IMG = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)")
TAG = re.compile(r"<(img|video|source)\b([^>]*)>", re.I)
ATTR = re.compile(r"\b(src|poster)\s*=\s*[\"']([^\"']+)[\"']", re.I)
FORBIDDEN = re.compile(r"<\s*(script|iframe|object|embed|style|link)\b|\son[a-z]+\s*=", re.I)


def refs(text: str) -> list[str]:
    """Every media reference: ![alt](path), <img src>, <video src poster>, <source src>."""
    out = [m.group(1) for m in MD_IMG.finditer(text)]
    for tag in TAG.finditer(text):
        out += [value for _, value in ATTR.findall(tag.group(2))]
    return out


def local(ref: str) -> str | None:
    """'../assets/x.jpg' written inside article/ -> 'assets/x.jpg'; None when it leaves the workspace."""
    path = posixpath.normpath(posixpath.join(DIR, ref))
    return None if path.startswith(("..", "/")) else path


def lint_article(text: str, known_assets: set[str], root: Path) -> list[str]:
    issues: list[str] = []
    if not re.search(r"(?m)^#\s+\S", text):
        issues.append("the article has no '# title' line")
    if FORBIDDEN.search(text):
        issues.append("scripts, styles, iframes, embeds and on* handlers are not allowed")
    for ref in dict.fromkeys(refs(text)):
        if ref.startswith("data:"):
            issues.append("data: URIs are not published; use a local file: ../assets/<file>")
            continue
        if re.match(r"(?i)^(https?:)?//", ref):
            issues.append(
                f"{ref[:80]!r}: media must be local files (ask the image agent), never URLs"
            )
            continue
        rel = local(ref)
        if rel is None or not rel.startswith(("assets/", "renders/")):
            issues.append(f"{ref!r}: use ../assets/<file> or ../renders/<deck>/<scene>.png")
        elif Path(rel).suffix.lower() not in PUBLISHABLE_EXT:
            issues.append(
                f"{ref!r}: this format cannot be published (no SVG logos, no .mov); "
                "use jpg, png, webp, mp4 or webm"
            )
        elif rel.startswith("assets/") and rel not in known_assets:
            issues.append(f"{ref!r}: no such asset. Known: {sorted(known_assets)[:8]}")
        elif rel.startswith("renders/") and not (root / rel).is_file():
            issues.append(f"{ref!r}: that render does not exist")
    return issues


def _plain(text: str) -> str:
    """Inline Markdown to plain text (links keep their label, emphasis markers go away)."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return " ".join(re.sub(r"[*`]|__", "", text).split())


def _excerpt(text: str, limit: int = 170) -> str:
    body = re.sub(r"(?ms)^(```|~~~).*?^\1[^\n]*$", "", text)  # fenced code
    body = re.sub(r"(?m)^#{1,6}[ \t].*$", "", body)  # headings, even with no blank line after
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if (
            not b
            or b[0] in "#<!|>`~"
            or re.match(r"([-*+]|\d+[.)])\s", b)  # list item (needs the space: '**bold' is a lead)
            or re.fullmatch(r"([-*_][ \t]*){3,}", b)  # horizontal rule
        ):
            continue
        b = _plain(b)
        return b if len(b) <= limit else b[: limit - 1].rstrip() + "…"
    return ""


def _cover(root: Path, text: str) -> str:
    for ref in refs(text):
        rel = local(ref)
        if rel and rel.startswith(("assets/", "renders/")) and Path(rel).suffix.lower() in IMG_EXT:
            if (root / rel).is_file():
                return rel
    return ""


def meta(root: Path, rel: str) -> dict:
    """What the panel shows for one article: title, excerpt, cover picture (workspace path) and word count."""
    text = (root / rel).read_text(encoding="utf-8")
    heading = next((m.group(1) for m in re.finditer(r"(?m)^#\s+(.+)$", text)), "")
    return {
        "path": rel,
        "title": _plain(heading) or Path(rel).stem,
        "excerpt": _excerpt(text),
        "cover": _cover(root, text),
        "words": len(text.split()),
    }


def report_block(root: Path, limit: int = 30_000) -> str:
    """The article code appended to the writer's report, so the Orchestrator can read it."""
    adir = root / DIR
    files = sorted(adir.glob("*.md")) if adir.exists() else []
    if not files:
        return "\n\nNO ARTICLE FILE EXISTS YET."
    parts, left = [], limit
    for p in files:
        text = p.read_text(encoding="utf-8")
        rel = p.relative_to(root).as_posix()
        shown = text[: max(left, 0)]
        left -= len(shown)
        cut = ""
        if len(shown) < len(text):
            cut = f"\n...(cut here; read the rest with read_article path={rel} start={shown.count(chr(10)) + 1})"
        parts.append(f"<<<ARTICLE {rel} ({len(text.split())} words)>>>\n{shown}{cut}\n<<<END>>>")
    return "\n\n" + "\n\n".join(parts)
