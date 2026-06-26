"""FastMCP file server with a workspace security boundary.

``create_server`` is re-exported lazily so that lightweight, dependency-free
submodules (``security``, ``files``) can be imported without pulling in the
full FastMCP/transport stack.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .app import create_server

__all__ = ["create_server"]


def __getattr__(name: str):
    if name == "create_server":
        from .app import create_server

        return create_server
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
