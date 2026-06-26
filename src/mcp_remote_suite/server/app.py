"""FastMCP server factory and entry point.

Exposes the workspace file operations as MCP tools, the workspace files as
MCP resources, and two review prompts. All paths are validated through
:class:`WorkspaceGuard`; violations surface as ``ToolError`` so clients see a
clean, structured error instead of a stack trace.
"""

from __future__ import annotations

import logging

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError

from ..config import Settings, get_settings
from ..logging_config import configure_logging
from .files import WorkspaceFiles
from .security import AccessDeniedError, WorkspaceGuard

logger = logging.getLogger(__name__)


def create_server(settings: Settings | None = None) -> FastMCP:
    """Build and return a configured ``FastMCP`` server instance."""
    settings = settings or get_settings()
    guard = WorkspaceGuard(settings.workspace_path)
    files = WorkspaceFiles(guard)

    mcp = FastMCP("HTTP File Server")

    # ----- Tools -----

    @mcp.tool()
    def read_file(filepath: str) -> str:
        """Read a file from the workspace directory."""
        try:
            return files.read(filepath)
        except AccessDeniedError as exc:
            raise ToolError(str(exc)) from exc
        except FileNotFoundError:
            raise ToolError(f"File not found: {filepath}")
        except IsADirectoryError:
            raise ToolError(f"Not a file: {filepath}")
        except OSError as exc:
            raise ToolError(f"Error reading file: {exc}") from exc

    @mcp.tool()
    def write_file(filepath: str, content: str) -> str:
        """Write content to a file in the workspace directory."""
        try:
            written = files.write(filepath, content)
        except AccessDeniedError as exc:
            raise ToolError(str(exc)) from exc
        except OSError as exc:
            raise ToolError(f"Error writing file: {exc}") from exc
        return f"Successfully wrote {written} characters to {filepath}"

    @mcp.tool()
    def list_files(directory: str = ".") -> str:
        """List files in a directory within the workspace."""
        try:
            entries = files.list(directory)
        except AccessDeniedError as exc:
            raise ToolError(str(exc)) from exc
        except FileNotFoundError:
            raise ToolError(f"Directory not found: {directory}")
        except NotADirectoryError:
            raise ToolError(f"Not a directory: {directory}")
        except OSError as exc:
            raise ToolError(f"Error listing directory: {exc}") from exc
        return "\n".join(e.render() for e in entries) if entries else "Directory is empty"

    @mcp.tool()
    def analyze_code(code: str, focus: str = "quality") -> str:
        """Analyze code focusing on the specified aspect.

        A full bidirectional implementation would issue a
        ``sampling/createMessage`` request back to the client here; this build
        documents where that exchange would occur.
        """
        return (
            "[SAMPLING TRIGGER]\n"
            f"A sampling/createMessage request would ask the client's LLM to "
            f"'Analyze this code for {focus}'.\n\n"
            f"Code preview: {code[:50]}...\n\n"
            "Flow: client shows approval dialog -> (if approved) calls LLM -> "
            "returns completion to the server -> server finalizes the analysis."
        )

    # ----- Resources -----

    @mcp.resource("file://workspace/{filename}")
    def get_workspace_file(filename: str) -> str:
        """Read a file from the workspace as a resource."""
        try:
            return files.read(filename)
        except AccessDeniedError as exc:
            raise ValueError(str(exc)) from exc
        except FileNotFoundError:
            raise ValueError(f"File not found: {filename}")

    # ----- Prompts -----

    @mcp.prompt()
    def review_code(filename: str) -> str:
        """Generate a prompt to review code from a file."""
        return (
            f"Please review the code in file '{filename}' and provide:\n\n"
            "1. A summary of what the code does\n"
            "2. Potential bugs or issues\n"
            "3. Security concerns\n"
            "4. Suggestions for improvements\n"
            "5. Code quality assessment\n\n"
            "Focus on readability, maintainability, and best practices."
        )

    @mcp.prompt()
    def analyze_security(filename: str) -> str:
        """Generate a prompt to analyze the security of a file."""
        return (
            f"Perform a security analysis of '{filename}' focusing on:\n\n"
            "1. Input validation and sanitization\n"
            "2. Authentication and authorization checks\n"
            "3. Potential injection vulnerabilities\n"
            "4. Data exposure risks\n"
            "5. Error handling security\n\n"
            "Provide specific line numbers and remediation suggestions."
        )

    logger.info("MCP server configured with workspace root: %s", guard.root)
    return mcp


def main() -> None:
    """Console entry point: configure, build, and run the server over HTTP."""
    settings = get_settings()
    configure_logging(settings.log_level)

    mcp = create_server(settings)
    logger.info(
        "Starting HTTP MCP Server on http://%s:%s",
        settings.server_host,
        settings.server_port,
    )
    mcp.run(transport="http", host=settings.server_host, port=settings.server_port)


if __name__ == "__main__":
    main()
