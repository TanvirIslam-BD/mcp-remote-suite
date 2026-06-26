"""AI host app: an LLM drives the MCP server's tools, resources, and prompts.

Improvements over a naive single-shot implementation:

- A proper multi-round tool loop (the model can chain tool calls, e.g.
  list files -> read one of them -> answer) up to ``MAX_TOOL_ROUNDS``.
- Correct unwrapping of MCP result objects via the shared ``_content`` helpers.
- Malformed tool arguments are fed back to the model instead of crashing.
- Configuration (model, key, base URL) flows from settings.
"""

from __future__ import annotations

import json
import logging

import gradio as gr
from openai import OpenAI

from .._content import (
    prompt_result_to_messages,
    resource_result_to_text,
    tool_result_to_text,
)
from ..client import MCPHTTPClient
from ..config import Settings, get_settings
from ..logging_config import configure_logging

logger = logging.getLogger(__name__)

MAX_TOOL_ROUNDS = 8

# Synthetic tools that expose MCP resources/prompts (which are not natively
# "callable") to the LLM as ordinary function tools.
_SYNTHETIC_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "mcp_list_resources",
            "description": "List all available resources from the MCP server",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mcp_read_resource",
            "description": "Read a specific resource by URI from the MCP server",
            "parameters": {
                "type": "object",
                "properties": {
                    "uri": {
                        "type": "string",
                        "description": "Resource URI, e.g. 'file://workspace/example.txt'",
                    }
                },
                "required": ["uri"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mcp_list_prompts",
            "description": "List all available prompt templates from the MCP server",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mcp_get_prompt",
            "description": "Get a rendered prompt template from the MCP server",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Prompt template name"},
                    "arguments": {"type": "object", "description": "Template arguments"},
                },
                "required": ["name"],
            },
        },
    },
]


class MCPHTTPHostApp(MCPHTTPClient):
    """AI host that uses an OpenAI model with the MCP server's capabilities."""

    def __init__(self, settings: Settings):
        super().__init__(
            settings.server_url, str(settings.workspace_path), timeout=settings.http_timeout
        )
        self.settings = settings
        self.model = settings.openai_model
        self.conversation_history: list[dict] = []
        self._llm: OpenAI | None = None

    @property
    def llm(self) -> OpenAI:
        """Lazily construct the OpenAI client from settings/environment."""
        if self._llm is None:
            kwargs = {}
            if self.settings.openai_api_key:
                kwargs["api_key"] = self.settings.openai_api_key
            if self.settings.openai_base_url:
                kwargs["base_url"] = self.settings.openai_base_url
            self._llm = OpenAI(**kwargs)
        return self._llm

    async def get_available_tools(self) -> list[dict]:
        """Return MCP tools plus synthetic resource/prompt tools as OpenAI schemas."""
        await self.connect()
        mcp_tools = await self.list_tools()

        tools: list[dict] = []
        for tool in mcp_tools:
            parameters = {"type": "object", "properties": {}}
            schema = getattr(tool, "inputSchema", None)
            if isinstance(schema, dict):
                parameters["properties"] = schema.get("properties", {})
                if schema.get("required"):
                    parameters["required"] = schema["required"]
            tools.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description or f"Execute {tool.name}",
                        "parameters": parameters,
                    },
                }
            )

        tools.extend(_SYNTHETIC_TOOLS)
        return tools

    async def execute_tool(self, tool_name: str, arguments: dict) -> str:
        """Run a tool call (real MCP tool or synthetic resource/prompt helper)."""
        await self.connect()

        if tool_name == "mcp_list_resources":
            resources = await self.list_resources()
            lines = ["Available resources:"]
            for r in resources:
                uri = getattr(r, "uriTemplate", getattr(r, "uri", "N/A"))
                suffix = f": {r.description}" if getattr(r, "description", None) else ""
                lines.append(f"- {uri}{suffix}")
            return "\n".join(lines)

        if tool_name == "mcp_read_resource":
            uri = arguments.get("uri")
            if not uri:
                return "Error: URI is required"
            try:
                result = await self.read_resource(uri)
            except Exception as exc:  # noqa: BLE001
                return f"Error reading resource: {exc}"
            return resource_result_to_text(result) or "(empty resource)"

        if tool_name == "mcp_list_prompts":
            prompts = await self.list_prompts()
            lines = ["Available prompts:"]
            for p in prompts:
                args = ""
                if getattr(p, "arguments", None):
                    args = f" (args: {', '.join(a.name for a in p.arguments)})"
                desc = f": {p.description}" if p.description else ""
                lines.append(f"- {p.name}{desc}{args}")
            return "\n".join(lines)

        if tool_name == "mcp_get_prompt":
            name = arguments.get("name")
            if not name:
                return "Error: Prompt name is required"
            try:
                result = await self.get_prompt(name, arguments.get("arguments", {}))
            except Exception as exc:  # noqa: BLE001
                return f"Error getting prompt: {exc}"
            messages = prompt_result_to_messages(result)
            return f"Prompt: {name}\n\n" + "\n\n".join(
                f"[{m['role']}]: {m['text']}" for m in messages
            )

        # Regular MCP tool.
        try:
            result = await self.call_tool(tool_name, arguments)
        except Exception as exc:  # noqa: BLE001
            return f"Error executing tool: {exc}"
        return tool_result_to_text(result) or "(no output)"

    def _complete(self, tools: list[dict] | None):
        """One OpenAI chat completion against the running conversation."""
        kwargs = {"model": self.model, "messages": self.conversation_history}
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        return self.llm.chat.completions.create(**kwargs)

    async def chat(self, user_message: str) -> str:
        """Run a full multi-round tool-use turn and return the final answer."""
        await self.connect()
        self.conversation_history.append({"role": "user", "content": user_message})
        tools = await self.get_available_tools()

        for _ in range(MAX_TOOL_ROUNDS):
            response = self._complete(tools)
            if not response or not response.choices:
                return "Error: No response from LLM"

            message = response.choices[0].message

            if not message.tool_calls:
                self.conversation_history.append(
                    {"role": "assistant", "content": message.content or ""}
                )
                return message.content or ""

            # Record the assistant's tool-call request.
            self.conversation_history.append(
                {
                    "role": "assistant",
                    "content": message.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in message.tool_calls
                    ],
                }
            )

            # Execute each requested tool and feed results back.
            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError as exc:
                    result = f"Error: invalid JSON arguments ({exc})"
                else:
                    result = await self.execute_tool(tc.function.name, args)
                self.conversation_history.append(
                    {"role": "tool", "tool_call_id": tc.id, "content": str(result)}
                )

        # Tool-round budget exhausted: force a final answer with no more tools.
        logger.warning("Reached MAX_TOOL_ROUNDS=%s; forcing final answer", MAX_TOOL_ROUNDS)
        response = self._complete(tools=None)
        final = response.choices[0].message.content if response and response.choices else None
        final = final or "Error: could not produce a final answer within the tool-round limit"
        self.conversation_history.append({"role": "assistant", "content": final})
        return final

    def reset(self) -> None:
        self.conversation_history = []

    def create_interface(self) -> gr.Blocks:
        async def chat_wrapper(message, history):
            if not message.strip():
                return history
            try:
                response = await self.chat(message)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Chat turn failed")
                response = f"Error: {exc}"
            return history + [
                {"role": "user", "content": message},
                {"role": "assistant", "content": response},
            ]

        async def reset_conversation():
            self.reset()
            return []

        with gr.Blocks(title="MCP HTTP AI Host") as interface:
            gr.Markdown(
                f"# MCP HTTP AI Host\n"
                f"Chat with **{self.model}** using tools from the MCP HTTP server.\n\n"
                f"**Server:** {self.server_url}\n\n"
                f"**Workspace Roots:** {self.roots_dir}\n\n"
                "The AI can use all available MCP tools, resources, and prompts."
            )

            chatbot = gr.Chatbot(label="Conversation", height=500)
            with gr.Row():
                msg = gr.Textbox(
                    label="Your message",
                    placeholder="Ask me to use MCP tools...",
                    scale=4,
                )
                clear = gr.Button("Clear", scale=1)

            msg.submit(fn=chat_wrapper, inputs=[msg, chatbot], outputs=chatbot).then(
                lambda: "", outputs=msg
            )
            clear.click(fn=reset_conversation, outputs=chatbot)

        return interface


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = MCPHTTPHostApp(settings)
    interface = app.create_interface()
    interface.queue().launch(server_name=settings.gui_host, server_port=settings.host_port)


if __name__ == "__main__":
    main()
