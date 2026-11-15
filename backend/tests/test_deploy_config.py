"""Deployment-related behaviour: DB URL normalization, production guards, cron tick, R2 storage."""

import pytest
from httpx import AsyncClient

from app.core.config import Settings, get_settings
from app.integrations.storage.base import StorageError
from app.integrations.storage.r2 import R2StorageProvider


def test_supabase_url_is_normalized_for_asyncpg() -> None:
    s = Settings(
        database_url="postgresql://postgres.ref:pw@aws-0-sa-east-1.pooler.supabase.com:5432/postgres?sslmode=require",
        db_ssl=True,
    )
    assert s.database_url == "postgresql+asyncpg://postgres.ref:pw@aws-0-sa-east-1.pooler.supabase.com:5432/postgres"
    assert s.asyncpg_connect_args() == {"ssl": "require"}
    assert Settings(database_url="postgres://u:p@h/db").database_url == "postgresql+asyncpg://u:p@h/db"
    # Values pasted into multi-line dashboard fields may carry a trailing newline.
    assert Settings(database_url="postgresql://u:p@h:5432/postgres\n ").database_url.endswith("/postgres")
    pooled = Settings(database_url="postgresql://u:p@h:6543/db", db_statement_cache_size=0)
    assert pooled.asyncpg_connect_args() == {"statement_cache_size": 0}


def test_production_refuses_insecure_defaults() -> None:
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(app_env="production", secret_key="dev-only-insecure-key-override-in-env-min-32-bytes")
    with pytest.raises(ValueError, match="R2"):
        Settings(app_env="production", secret_key="x" * 48, storage_provider="r2")
    ok = Settings(app_env="production", secret_key="x" * 48)
    assert ok.app_env == "production"


@pytest.mark.asyncio
async def test_internal_tick_requires_secret(client: AsyncClient, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "cron_secret", "")
    assert (await client.post("/internal/tick")).status_code == 404  # disabled by default

    monkeypatch.setattr(settings, "cron_secret", "s3cr3t-value")
    called = {}

    async def fake_tick():
        called["yes"] = True
        return {"reminders": {"processed": 0}}

    monkeypatch.setattr("app.api.internal.run_tick", fake_tick)
    assert (await client.post("/internal/tick")).status_code == 401
    assert (await client.post("/internal/tick", headers={"X-Cron-Secret": "wrong"})).status_code == 401
    res = await client.post("/internal/tick", headers={"X-Cron-Secret": "s3cr3t-value"})
    assert res.status_code == 200 and called["yes"]


class _FakeS3:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, Bucket, Key, Body, ContentType):  # noqa: N803 - boto3 signature
        self.objects[Key] = Body

    def get_object(self, Bucket, Key):  # noqa: N803
        from botocore.exceptions import ClientError

        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        import io

        return {"Body": io.BytesIO(self.objects[Key])}

    def delete_object(self, Bucket, Key):  # noqa: N803
        self.objects.pop(Key, None)

    def head_object(self, Bucket, Key):  # noqa: N803
        from botocore.exceptions import ClientError

        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")


@pytest.mark.asyncio
async def test_r2_provider_roundtrip_and_key_validation() -> None:
    provider = R2StorageProvider(account_id="acc", access_key_id="k", secret_access_key="s", bucket="b")
    provider._client = _FakeS3()
    key = "imports/org/job/original.bin"
    await provider.put_object(key, b"data", "text/csv")
    assert await provider.exists(key)
    assert await provider.get_object(key) == b"data"
    await provider.delete_object(key)
    assert not await provider.exists(key)
    with pytest.raises(StorageError):
        await provider.get_object(key)
    for bad in ("../x", "a/../b", "/abs", "a\\b"):
        with pytest.raises(StorageError):
            await provider.put_object(bad, b"", "x")
