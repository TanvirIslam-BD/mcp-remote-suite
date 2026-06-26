"""Filesystem roots / sandbox enforcement.

Every path the server touches is resolved through :class:`WorkspaceGuard`,
which guarantees the result stays within the configured root and rejects
path-traversal attempts (``..``, absolute paths, symlink escapes).
"""

from __future__ import annotations

from pathlib import Path


class WorkspaceError(Exception):
    """Base class for workspace access violations."""


class AccessDeniedError(WorkspaceError):
    """Raised when a requested path resolves outside the workspace root."""


class WorkspaceGuard:
    """Resolve and validate paths against a fixed workspace root."""

    def __init__(self, root: Path):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative: str) -> Path:
        """Resolve ``relative`` against the root, ensuring it stays inside.

        Raises :class:`AccessDeniedError` if the resolved path escapes the
        workspace (including via ``..`` or an absolute path).
        """
        candidate = (self.root / relative).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise AccessDeniedError(
                f"Access denied: '{relative}' is outside the workspace root"
            ) from exc
        return candidate

    def relativize(self, path: Path) -> Path:
        """Return ``path`` expressed relative to the workspace root."""
        return Path(path).resolve().relative_to(self.root)
