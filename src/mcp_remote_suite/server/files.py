"""Workspace file operations, decoupled from the MCP transport.

Keeping file logic here (rather than inline in the tool callbacks) makes it
unit-testable without spinning up an MCP server, and keeps the FastMCP layer
a thin adapter.
"""

from __future__ import annotations

from dataclasses import dataclass

from .security import WorkspaceGuard


@dataclass
class FileEntry:
    """A single directory listing entry."""

    relative_path: str
    is_dir: bool
    size: int

    def render(self) -> str:
        kind = "DIR" if self.is_dir else "FILE"
        return f"{kind}: {self.relative_path} ({self.size} bytes)"


class WorkspaceFiles:
    """Read/write/list operations confined to a guarded workspace root."""

    def __init__(self, guard: WorkspaceGuard):
        self.guard = guard

    def read(self, filepath: str) -> str:
        path = self.guard.resolve(filepath)
        if not path.exists():
            raise FileNotFoundError(filepath)
        if path.is_dir():
            raise IsADirectoryError(filepath)
        return path.read_text(encoding="utf-8")

    def write(self, filepath: str, content: str) -> int:
        path = self.guard.resolve(filepath)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return len(content)

    def list(self, directory: str = ".") -> list[FileEntry]:
        path = self.guard.resolve(directory)
        if not path.exists():
            raise FileNotFoundError(directory)
        if not path.is_dir():
            raise NotADirectoryError(directory)

        entries: list[FileEntry] = []
        for item in sorted(path.iterdir()):
            rel = self.guard.relativize(item)
            is_dir = item.is_dir()
            size = item.stat().st_size if item.is_file() else 0
            entries.append(FileEntry(str(rel), is_dir, size))
        return entries
