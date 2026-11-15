"""AI integrations."""

from app.core.config import Settings, get_settings
from app.integrations.ai.base import AIProvider


def get_import_ai_provider(settings: Settings | None = None) -> AIProvider | None:
    """
    Returns the external AI provider for imports, or None when external AI is not
    explicitly enabled. None means the local deterministic interpreter is used and
    no document content leaves PULSE.
    """
    settings = settings or get_settings()
    if not settings.import_external_ai_active:
        return None
    if settings.ai_provider == "anthropic":
        from app.integrations.ai.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=settings.ai_api_key,
            model=settings.ai_model,
            timeout_seconds=float(settings.import_ai_timeout_seconds),
        )
    return None
