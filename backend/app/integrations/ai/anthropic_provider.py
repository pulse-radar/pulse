"""Anthropic (Claude) implementation of AIProvider.

Disabled by default. Only constructed when AI_PROVIDER=anthropic, AI_API_KEY is
set and IMPORT_AI_EXTERNAL_ENABLED=true (see docs/AI-IMPORT-ENGINE.md).
"""

import json
import logging
from typing import Any

from pydantic import ValidationError

from app.integrations.ai.base import AIProvider, AIProviderError, AIProviderTransientError, SchemaT

logger = logging.getLogger("pulse.ai.anthropic")


def _strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Make a Pydantic JSON schema acceptable for structured outputs."""

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            node = {k: walk(v) for k, v in node.items() if k not in ("title", "default")}
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            return node
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(schema)


class AnthropicProvider(AIProvider):
    name = "anthropic"
    is_external = True

    def __init__(self, api_key: str, model: str, timeout_seconds: float) -> None:
        import anthropic  # imported lazily: the SDK is only needed when enabled

        self._anthropic = anthropic
        self.model = model
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=1,  # the import worker owns the retry policy
        )

    async def generate_structured(
        self,
        *,
        instructions: str,
        content: str,
        response_schema: type[SchemaT],
    ) -> SchemaT:
        a = self._anthropic
        schema = _strict_schema(response_schema.model_json_schema())
        try:
            async with self._client.beta.messages.stream(
                model=self.model,
                max_tokens=32000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": schema},
                },
                system=instructions,
                messages=[{"role": "user", "content": content}],
            ) as stream:
                message = await stream.get_final_message()
        except (a.APITimeoutError, a.APIConnectionError, a.RateLimitError) as exc:
            raise AIProviderTransientError("AI_TRANSIENT", "AI provider temporarily unavailable.") from exc
        except a.APIStatusError as exc:
            if exc.status_code >= 500 or exc.status_code == 429:
                raise AIProviderTransientError("AI_TRANSIENT", "AI provider temporarily unavailable.") from exc
            raise AIProviderError("AI_REQUEST_REJECTED", "AI provider rejected the request.") from exc

        if message.stop_reason == "refusal":
            raise AIProviderError("AI_REFUSED", "AI provider declined to process this content.")
        if message.stop_reason == "max_tokens":
            raise AIProviderError("AI_RESPONSE_TRUNCATED", "AI response was truncated.")

        text = next((b.text for b in message.content if getattr(b, "type", None) == "text"), None)
        if not text:
            raise AIProviderError("AI_RESPONSE_INVALID", "AI response had no structured content.")
        try:
            return response_schema.model_validate(json.loads(text))
        except (json.JSONDecodeError, ValidationError) as exc:
            logger.warning("AI structured response failed validation (%s)", type(exc).__name__)
            raise AIProviderError("AI_RESPONSE_INVALID", "AI response did not match the schema.") from exc
