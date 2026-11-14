"""Background worker foundation for asynchronous tasks (reminders, notifications, imports)."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class JobContext:
    job_id: str
    idempotency_key: str
    organization_id: str
    payload: dict[str, Any]


class BaseWorker(ABC):
    """Abstract base for idempotent asynchronous background workers."""

    name: str = "base_worker"

    @abstractmethod
    async def handle(self, ctx: JobContext) -> None:
        """Process a single job idempotently."""

