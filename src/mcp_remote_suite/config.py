"""Centralized, environment-driven configuration.

Settings are read from environment variables (and an optional ``.env`` file).
Nothing in the codebase hardcodes ports, hosts, URLs, or model names — they
all flow from here, which is what makes the suite deployable across
environments without code changes.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, populated from the environment / ``.env``."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Server ---
    server_host: str = "127.0.0.1"
    server_port: int = 8000
    workspace_dir: Path = Path("workspace")
    log_level: str = "INFO"

    # --- Client / apps ---
    server_url: str = "http://127.0.0.1:8000"
    gui_host: str = "127.0.0.1"
    gui_port: int = 7861
    host_port: int = 7862
    http_timeout: float = 30.0

    # --- OpenAI (AI host app) ---
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"

    @property
    def workspace_path(self) -> Path:
        """Absolute, expanded path to the workspace sandbox root."""
        return self.workspace_dir.expanduser().resolve()


@lru_cache
def get_settings() -> Settings:
    """Return a cached, process-wide ``Settings`` instance."""
    return Settings()
