"""Isolated per-run filesystem for agents. No absolute paths, no '..', per-agent scopes."""

import difflib
import hashlib
from pathlib import Path

from apps.workflows.events import emit
from apps.workflows.models import FileRevision

TEXT_EXT = {".html", ".css", ".json", ".md", ".txt", ".svg"}
DEFAULT_MAX_BYTES = 200_000
SCOPES = {
    "research": {"read": ["research/", "notes/"], "write": ["research/", "notes/"]},
    "assets": {"read": ["research/", "notes/", "assets/"], "write": ["notes/"]},
    "builder": {
        "read": ["slide-kit/", "assets/", "slides/", "notes/", "research/"],
        "write": ["slides/", "notes/"],
    },
    "orchestrator": {
        "read": ["slide-kit/", "assets/", "slides/", "renders/", "notes/", "research/", "article/"],
        "write": [],
    },
    "solo": {
        "read": ["slide-kit/", "assets/", "slides/", "renders/", "notes/", "research/"],
        "write": ["slides/", "notes/"],
    },
    "writer": {
        "read": ["slide-kit/", "assets/", "slides/", "renders/", "notes/", "research/", "article/"],
        "write": ["article/", "notes/"],
    },
    "resume": {"read": ["assets/", "resume/", "notes/"], "write": ["resume/"]},
    "landing": {"read": ["assets/", "landing/", "notes/"], "write": ["landing/"]},
}


class WorkspaceError(Exception):
    """Returned to the LLM as tool text, never crashed on."""


def _under(rel: str, prefixes: list[str]) -> bool:
    return any(rel == p.rstrip("/") or rel.startswith(p) for p in prefixes)


class Workspace:
    def __init__(self, root: Path, scope: dict, max_bytes: int = DEFAULT_MAX_BYTES):
        self.root = Path(root).resolve()
        self.scope = scope
        self.max_bytes = max_bytes

    def resolve(self, rel: str) -> tuple[Path, str]:
        rel = (rel or ".").strip().lstrip("/")
        if rel in ("", "."):
            return self.root, ""
        p = Path(rel)
        if p.is_absolute() or ".." in p.parts:
            raise WorkspaceError(f"invalid path: {rel}")
        real = (self.root / p).resolve()
        if not real.is_relative_to(self.root):
            raise WorkspaceError(f"path escapes workspace: {rel}")
        return real, p.as_posix()

    def list(self, rel: str = "", depth: int = 3) -> list[str]:
        base, prefix = self.resolve(rel)
        if not base.exists():
            return []
        out = []
        for p in sorted(base.rglob("*")):
            rp = p.relative_to(self.root).as_posix()
            if len(p.relative_to(base).parts) > depth:
                continue
            if not _under(rp + ("/" if p.is_dir() else ""), self.scope["read"]):
                continue
            out.append(rp + ("/" if p.is_dir() else f" ({p.stat().st_size} B)"))
        return out

    def read(self, rel: str, start: int = 1, end: int | None = None) -> str:
        path, norm = self.resolve(rel)
        if not _under(norm, self.scope["read"]):
            raise WorkspaceError(f"read not allowed: {norm}")
        if not path.is_file():
            raise WorkspaceError(f"not found: {norm}")
        if path.suffix.lower() not in TEXT_EXT:
            raise WorkspaceError(f"binary/non-text file cannot be read as text: {norm}")
        if path.stat().st_size > self.max_bytes:
            raise WorkspaceError(f"file too large ({path.stat().st_size} B > {self.max_bytes} B)")
        lines = path.read_text(encoding="utf-8").splitlines()
        s = max(1, start)
        e = min(len(lines), end if end is not None else s + 399)
        body = "\n".join(f"{i:>4} | {lines[i - 1]}" for i in range(s, e + 1))
        if e < len(lines):
            body += f"\n... ({len(lines) - e} more lines; call fs_read with start={e + 1})"
        return body or "(empty file)"

    def _record(self, run_id, agent: str, norm: str, before: str | None, after: str) -> str:
        diff = "".join(
            difflib.unified_diff(
                (before or "").splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{norm}",
                tofile=f"b/{norm}",
            )
        )
        b_sha = hashlib.sha256(before.encode()).hexdigest() if before is not None else ""
        a_sha = hashlib.sha256(after.encode()).hexdigest()
        FileRevision.objects.create(
            run_id=run_id,
            path=norm,
            agent=agent,
            before_sha=b_sha,
            after_sha=a_sha,
            content=after,
            diff=diff,
        )
        emit(
            run_id,
            "file",
            agent=agent,
            path=norm,
            kind="edit" if before is not None else "write",
            bytes=len(after.encode()),
            diff=diff[:4000],
        )
        return diff

    def write(
        self, rel: str, content: str, *, overwrite: bool = False, run_id=None, agent: str = ""
    ) -> str:
        path, norm = self.resolve(rel)
        if not _under(norm, self.scope["write"]):
            raise WorkspaceError(f"write not allowed: {norm}")
        if path.suffix.lower() not in TEXT_EXT:
            raise WorkspaceError(f"extension {path.suffix!r} not allowed")
        if len(content.encode("utf-8")) > self.max_bytes:
            raise WorkspaceError(f"content exceeds {self.max_bytes} B")
        before = path.read_text(encoding="utf-8") if path.exists() else None
        if before is not None and not overwrite:
            raise WorkspaceError(f"{norm} already exists; use fs_edit or pass overwrite=true")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if run_id:
            self._record(run_id, agent, norm, before, content)
        return f"wrote {norm} ({len(content.encode())} B)"

    def edit(self, rel: str, old_str: str, new_str: str, *, run_id=None, agent: str = "") -> str:
        path, norm = self.resolve(rel)
        if not _under(norm, self.scope["write"]):
            raise WorkspaceError(f"write not allowed: {norm}")
        if not path.is_file():
            raise WorkspaceError(f"not found: {norm}")
        before = path.read_text(encoding="utf-8")
        hits = before.count(old_str)
        if hits == 0:
            raise WorkspaceError(f"old_str not found in {norm}; call fs_read first")
        if hits > 1:
            raise WorkspaceError(
                f"old_str matches {hits} places in {norm}; include more surrounding lines"
            )
        after = before.replace(old_str, new_str, 1)
        if len(after.encode("utf-8")) > self.max_bytes:
            raise WorkspaceError(f"result exceeds {self.max_bytes} B")
        path.write_text(after, encoding="utf-8")
        diff = self._record(run_id, agent, norm, before, after) if run_id else ""
        return f"edited {norm}\n{diff[:2000]}"
