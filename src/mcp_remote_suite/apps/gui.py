"""Manual GUI client: discover and exercise server tools/resources/prompts."""

from __future__ import annotations

import json
import logging

import gradio as gr

from .._content import (
    prompt_result_to_messages,
    resource_result_to_text,
    tool_result_to_text,
)
from ..client import MCPHTTPClient
from ..config import get_settings
from ..logging_config import configure_logging

logger = logging.getLogger(__name__)


class MCPHTTPClientApp(MCPHTTPClient):
    """Extends the base client with a Gradio interface for manual interaction."""

    async def gui_list_tools(self):
        await self.connect()
        tools = await self.list_tools()
        output = "\n".join(f"• {t.name}: {t.description}" for t in tools)
        return output or "No tools available", gr.update(choices=[t.name for t in tools])

    async def gui_call_tool(self, tool_name, arguments_json):
        await self.connect()
        if not tool_name:
            return "Error: Please select a tool from the dropdown first"
        try:
            args = json.loads(arguments_json) if arguments_json else {}
        except json.JSONDecodeError:
            return "Error: Invalid JSON format"
        try:
            result = await self.call_tool(tool_name, args)
        except Exception as exc:  # noqa: BLE001 - surface any protocol error to the UI
            logger.exception("Tool call failed")
            return f"Error: {exc}"
        return tool_result_to_text(result) or "No response"

    async def gui_list_resources(self):
        await self.connect()
        resources = await self.list_resources()
        if not resources:
            return "No resources available"
        lines = []
        for r in resources:
            name = getattr(r, "name", None) or getattr(r, "description", "Unnamed resource")
            uri_template = getattr(r, "uriTemplate", getattr(r, "uri", "N/A"))
            lines.append(f"• {name}\n  URI template: {uri_template}")
        return "\n\n".join(lines)

    async def gui_read_resource(self, uri):
        await self.connect()
        if not uri:
            return "Error: Please enter a resource URI"
        try:
            result = await self.read_resource(uri)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Resource read failed")
            return f"Error: {exc}"
        return resource_result_to_text(result) or "No content"

    async def gui_list_prompts(self):
        await self.connect()
        prompts = await self.list_prompts()
        lines, choices = [], []
        for p in prompts:
            args_info = ""
            if p.arguments:
                args_info = f" (args: {', '.join(a.name for a in p.arguments)})"
            lines.append(f"• {p.name}: {p.description}{args_info}")
            choices.append(p.name)
        return ("\n".join(lines) or "No prompts available"), gr.update(choices=choices)

    async def gui_get_prompt(self, prompt_name, arguments_json):
        await self.connect()
        if not prompt_name:
            return "Error: Please select a prompt from the dropdown first"
        try:
            args = json.loads(arguments_json) if arguments_json else {}
        except json.JSONDecodeError:
            return "Error: Invalid JSON format"
        try:
            result = await self.get_prompt(prompt_name, args)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Get prompt failed")
            return f"Error: {exc}"
        header = f"--- Prompt: {getattr(result, 'description', prompt_name)} ---\n\n"
        body = "\n".join(f"{m['role']}: {m['text']}" for m in prompt_result_to_messages(result))
        return header + body

    def create_interface(self) -> gr.Blocks:
        with gr.Blocks(title="MCP HTTP Client") as interface:
            gr.Markdown("# MCP HTTP Client - Remote Server Access")
            gr.Markdown(
                f"**Server:** {self.server_url}\n\n"
                f"**Workspace Roots:** {self.roots_dir}\n\n"
                "This client connects to a remote MCP server via HTTP transport. "
                "All file operations are restricted to the workspace roots directory."
            )

            with gr.Tabs():
                with gr.Tab("Tools"):
                    gr.Markdown("### Discover and Execute Server Tools")
                    with gr.Row():
                        with gr.Column():
                            list_tools_btn = gr.Button("List Tools", variant="primary")
                            tools_output = gr.Textbox(label="Available Tools", lines=5)
                        with gr.Column():
                            tool_dropdown = gr.Dropdown(
                                label="Select Tool", choices=[], interactive=True
                            )
                            tool_args = gr.Textbox(
                                label="Arguments (JSON)",
                                placeholder='{"filepath": "test.txt"}',
                                lines=3,
                            )
                            call_tool_btn = gr.Button("Call Tool", variant="primary")
                            tool_result = gr.Textbox(label="Tool Result", lines=8)

                    list_tools_btn.click(
                        fn=self.gui_list_tools, outputs=[tools_output, tool_dropdown]
                    )
                    call_tool_btn.click(
                        fn=self.gui_call_tool,
                        inputs=[tool_dropdown, tool_args],
                        outputs=tool_result,
                    )

                with gr.Tab("Resources"):
                    gr.Markdown("### Access Server Resources")
                    with gr.Row():
                        with gr.Column():
                            list_resources_btn = gr.Button(
                                "List Resource Templates", variant="primary"
                            )
                            resources_output = gr.Textbox(label="Available Resources", lines=5)
                        with gr.Column():
                            resource_uri = gr.Textbox(
                                label="Resource URI",
                                placeholder="file://workspace/README.md",
                                lines=1,
                            )
                            read_resource_btn = gr.Button("Read Resource", variant="primary")
                            resource_content = gr.Textbox(label="Resource Content", lines=10)

                    list_resources_btn.click(fn=self.gui_list_resources, outputs=resources_output)
                    read_resource_btn.click(
                        fn=self.gui_read_resource, inputs=resource_uri, outputs=resource_content
                    )

                with gr.Tab("Prompts"):
                    gr.Markdown("### List and Get Prompts")
                    with gr.Row():
                        with gr.Column():
                            list_prompts_btn = gr.Button("List Prompts", variant="primary")
                            prompts_output = gr.Textbox(label="Available Prompts", lines=5)
                        with gr.Column():
                            prompt_dropdown = gr.Dropdown(
                                label="Select Prompt", choices=[], interactive=True
                            )
                            prompt_args = gr.Textbox(
                                label="Arguments (JSON)",
                                placeholder='{"filename": "example.py"}',
                                lines=2,
                            )
                            get_prompt_btn = gr.Button("Get Prompt", variant="primary")
                            prompt_result = gr.Textbox(label="Prompt Messages", lines=10)

                    list_prompts_btn.click(
                        fn=self.gui_list_prompts, outputs=[prompts_output, prompt_dropdown]
                    )
                    get_prompt_btn.click(
                        fn=self.gui_get_prompt,
                        inputs=[prompt_dropdown, prompt_args],
                        outputs=prompt_result,
                    )

        return interface


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = MCPHTTPClientApp(
        settings.server_url, str(settings.workspace_path), timeout=settings.http_timeout
    )
    interface = app.create_interface()
    interface.queue().launch(server_name=settings.gui_host, server_port=settings.gui_port)


if __name__ == "__main__":
    main()
