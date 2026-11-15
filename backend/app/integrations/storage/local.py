"""Private local-disk storage provider (development / single-node deployments)."""

import asyncio
import os
import re
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.integrations.storage.base import StorageError, StorageProvider

_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-./]{0,400}$")


class LocalPrivateStorageProvider(StorageProvider):
    """
    Stores objects under a private root directory that is NOT exposed by any
    HTTP route. Keys are validated and resolved strictly inside the root to
    prevent path traversal.
    """

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()

    def _path_for(self, key: str) -> Path:
        if not _KEY_RE.match(key) or ".." in key.split("/") or "\\" in key:
            raise StorageError("Invalid storage key.")
        path = (self.root / key).resolve()
        if self.root != path and self.root not in path.parents:
            raise StorageError("Storage key escapes the storage root.")
        return path

    async def put_object(self, key: str, content: bytes, content_type: str) -> str:  # noqa: ARG002
        path = self._path_for(key)

        def _write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(path.suffix + ".part")
            with open(tmp, "wb") as fh:
                fh.write(content)
            os.replace(tmp, path)

        await asyncio.to_thread(_write)
        return key

    async def get_object(self, key: str) -> bytes:
        path = self._path_for(key)
        try:
            return await asyncio.to_thread(path.read_bytes)
        except FileNotFoundError as exc:
            raise StorageError("Object not found.") from exc

    async def delete_object(self, key: str) -> None:
        path = self._path_for(key)

        def _delete() -> None:
            try:
                path.unlink()
            except FileNotFoundError:
                return

        await asyncio.to_thread(_delete)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._path_for(key).exists)


@lru_cache
def get_storage_provider() -> StorageProvider:
    settings = get_settings()
    if settings.storage_provider == "r2":
        from app.integrations.storage.r2 import R2StorageProvider

        return R2StorageProvider(
            account_id=settings.r2_account_id,
            access_key_id=settings.r2_access_key_id,
            secret_access_key=settings.r2_secret_access_key,
            bucket=settings.r2_bucket,
        )
    return LocalPrivateStorageProvider(settings.storage_local_root)
