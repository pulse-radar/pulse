"""AI provider abstraction."""

from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AIProvider(ABC):
    """Isolated AI provider interface returning validated structured outputs."""

    @abstractmethod
    async def generate_structured(
        self,
        prompt: str,
        response_schema: type[SchemaT],
    ) -> SchemaT: ...

