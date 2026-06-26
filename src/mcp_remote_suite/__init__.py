"""Production-ready MCP suite over Streamable HTTP.

Components
---------
- ``server``  : a FastMCP file server with a workspace security boundary.
- ``client``  : a transport-only base client (no UI/LLM dependencies).
- ``apps.gui``: a Gradio app for manual tool/resource/prompt interaction.
- ``apps.host``: a Gradio app where an LLM drives the MCP tools.
"""

__version__ = "0.1.0"
