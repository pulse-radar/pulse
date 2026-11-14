"""Object storage provider abstraction (S3 / Cloudflare R2 ready)."""

from abc import ABC, abstractmethod


class StorageProvider(ABC):
    @abstractmethod
    async def put_object(self, key: str, content: bytes, content_type: str) -> str: ...

    @abstractmethod
    async def delete_object(self, key: str) -> None: ...

