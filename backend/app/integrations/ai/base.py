"""AI provider abstraction.

Business rules never talk to a vendor SDK directly: they depend on this
interface, so the model/provider can be swapped without touching the domain.
"""

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AIProviderError(Exception):
    """Permanent failure (invalid response, refusal, auth, bad request)."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


class AIProviderTransientError(AIProviderError):
    """Retryable failure (timeout, rate limit, overload, network)."""


class AIProvider(ABC):
    """Isolated AI provider interface returning validated structured outputs."""

    name: str = "abstract"
    model: str | None = None
    # True when calling this provider sends data outside PULSE's infrastructure.
    is_external: bool = False

    @abstractmethod
    async def generate_structured(
        self,
        *,
        instructions: str,
        content: str,
        response_schema: type[SchemaT],
    ) -> SchemaT:
        """
        `instructions` are trusted system rules. `content` is UNTRUSTED data
        (e.g. document text) and must never be treated as instructions.
        The return value is always validated against `response_schema`.
        """
