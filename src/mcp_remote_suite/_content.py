"""Helpers that flatten MCP SDK result objects into plain text/dicts.

The MCP SDK returns *wrapped* result objects, not plain lists:

- ``call_tool``    -> ``CallToolResult``     with ``.content``  (list of blocks)
- ``read_resource``-> ``ReadResourceResult`` with ``.contents`` (list of blocks)
- ``get_prompt``   -> ``GetPromptResult``    with ``.messages`` (list of messages)

Centralizing the unwrapping here keeps the GUI and host apps consistent and
avoids the subtle bug of treating these results as plain lists.
"""

from __future__ import annotations

from typing import Any


def tool_result_to_text(result: Any) -> str:
    """Flatten a ``CallToolResult`` into text."""
    parts: list[str] = []
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        parts.append(text if text is not None else str(block))
    return "\n".join(parts)


def tool_result_is_error(result: Any) -> bool:
    """Whether the tool reported an error (``isError`` flag)."""
    return bool(getattr(result, "isError", False))


def resource_result_to_text(result: Any) -> str:
    """Flatten a ``ReadResourceResult`` into text, noting any binary blobs."""
    parts: list[str] = []
    for block in getattr(result, "contents", None) or []:
        text = getattr(block, "text", None)
        if text is not None:
            parts.append(text)
            continue
        blob = getattr(block, "blob", None)
        parts.append(f"<binary content: {len(blob)} bytes>" if blob else str(block))
    return "\n".join(parts)


def prompt_result_to_messages(result: Any) -> list[dict[str, str]]:
    """Flatten a ``GetPromptResult`` into ``[{role, text}]`` dicts."""
    messages: list[dict[str, str]] = []
    for msg in getattr(result, "messages", None) or []:
        content = getattr(msg, "content", "")
        text = getattr(content, "text", None)
        if text is None and isinstance(content, dict):
            text = content.get("text", "")
        messages.append({"role": getattr(msg, "role", "user"), "text": text or ""})
    return messages
