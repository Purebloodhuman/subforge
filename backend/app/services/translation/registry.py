"""Provider factory connecting Settings + encrypted API keys to concrete providers."""

from __future__ import annotations

from app.config import ProviderSettings, get_api_key, load_settings
from app.models.schemas import ProviderType
from app.services.translation.base import TranslatorProvider
from app.services.translation.cli_providers import (
    ClaudeCodeCLIProvider,
    CodexCLIProvider,
    CustomCLIProvider,
    GeminiCLIProvider,
)
from app.services.translation.gemini_api import GeminiAPIProvider
from app.services.translation.openrouter_api import OpenRouterAPIProvider


def get_provider(
    provider_type: ProviderType,
    settings: ProviderSettings | None = None,
) -> TranslatorProvider:
    cfg = settings or load_settings()

    if provider_type == "gemini_api":
        return GeminiAPIProvider(api_key=get_api_key("gemini_api"), model=cfg.gemini_model)
    if provider_type == "openrouter_api":
        return OpenRouterAPIProvider(api_key=get_api_key("openrouter_api"), model=cfg.openrouter_model)
    if provider_type == "codex_cli":
        return CodexCLIProvider(executable_path=cfg.codex_path, model=cfg.codex_model)
    if provider_type == "claude_cli":
        return ClaudeCodeCLIProvider(executable_path=cfg.claude_path, model=cfg.claude_model)
    if provider_type == "gemini_cli":
        return GeminiCLIProvider(executable_path=cfg.gemini_cli_path, model=cfg.gemini_cli_model)
    if provider_type == "custom_cli":
        return CustomCLIProvider(
            command_template=cfg.custom_cli_command,
            vision_command_template=cfg.custom_cli_vision_command,
        )

    raise ValueError(f"Unsupported provider: {provider_type}")
