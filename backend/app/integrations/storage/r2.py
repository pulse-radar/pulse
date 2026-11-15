"""Cloudflare R2 storage provider (S3-compatible API).

The bucket must be private (no public access / no r2.dev URL). Objects are only
read back by the PULSE backend; nothing is ever served directly to browsers.
"""

import asyncio
import re

from app.integrations.storage.base import StorageError, StorageProvider

_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-./]{0,400}$")


def _validate_key(key: str) -> str:
    if not _KEY_RE.match(key) or ".." in key.split("/") or "\\" in key:
        raise StorageError("Invalid storage key.")
    return key


class R2StorageProvider(StorageProvider):
    def __init__(self, *, account_id: str, access_key_id: str, secret_access_key: str, bucket: str) -> None:
        import boto3  # imported lazily: only needed when R2 is configured
        from botocore.config import Config

        self.bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=f"https://{account_id}.r2.cloudflarestorage.com",
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )
        from botocore.exceptions import BotoCoreError, ClientError

        self._errors = (BotoCoreError, ClientError)

    async def put_object(self, key: str, content: bytes, content_type: str) -> str:
        _validate_key(key)
        try:
            await asyncio.to_thread(
                self._client.put_object, Bucket=self.bucket, Key=key, Body=content, ContentType=content_type
            )
        except self._errors as exc:
            raise StorageError("Could not store object.") from exc
        return key

    async def get_object(self, key: str) -> bytes:
        _validate_key(key)
        try:
            res = await asyncio.to_thread(self._client.get_object, Bucket=self.bucket, Key=key)
            return await asyncio.to_thread(res["Body"].read)
        except self._errors as exc:
            raise StorageError("Object not found.") from exc

    async def delete_object(self, key: str) -> None:
        _validate_key(key)
        try:
            await asyncio.to_thread(self._client.delete_object, Bucket=self.bucket, Key=key)
        except self._errors as exc:
            raise StorageError("Could not delete object.") from exc

    async def exists(self, key: str) -> bool:
        _validate_key(key)
        try:
            await asyncio.to_thread(self._client.head_object, Bucket=self.bucket, Key=key)
            return True
        except self._errors:
            return False
