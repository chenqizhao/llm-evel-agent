"""Artifact storage service with local filesystem and S3 support."""

import json
import os
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

import aiofiles
import boto3
from botocore.config import Config

from app.config import get_settings


class ArtifactService(ABC):
    """Abstract base class for artifact storage."""

    @abstractmethod
    async def save(self, uri: str, data: bytes | str | dict[str, Any]) -> str:
        """Save data to storage and return the URI."""
        pass

    @abstractmethod
    async def load(self, uri: str) -> bytes:
        """Load data from storage."""
        pass

    @abstractmethod
    async def load_json(self, uri: str) -> dict[str, Any] | list[dict[str, Any]]:
        """Load and parse JSON data from storage."""
        pass

    @abstractmethod
    async def get_presigned_url(self, uri: str, expires_in: int = 3600) -> str:
        """Generate a presigned URL for accessing the artifact."""
        pass

    @abstractmethod
    async def delete(self, uri: str) -> None:
        """Delete an artifact."""
        pass

    @abstractmethod
    async def exists(self, uri: str) -> bool:
        """Check if an artifact exists."""
        pass


class LocalArtifactService(ArtifactService):
    """Local filesystem artifact storage."""

    def __init__(self, base_path: str):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _get_full_path(self, uri: str) -> Path:
        """Get the full filesystem path for a URI."""
        return self.base_path / uri

    async def save(self, uri: str, data: bytes | str | dict[str, Any]) -> str:
        """Save data to local filesystem."""
        full_path = self._get_full_path(uri)
        full_path.parent.mkdir(parents=True, exist_ok=True)

        if isinstance(data, dict):
            content = json.dumps(data, indent=2).encode("utf-8")
        elif isinstance(data, str):
            content = data.encode("utf-8")
        else:
            content = data

        async with aiofiles.open(full_path, "wb") as f:
            await f.write(content)

        return uri

    async def load(self, uri: str) -> bytes:
        """Load data from local filesystem."""
        full_path = self._get_full_path(uri)

        if not full_path.exists():
            raise FileNotFoundError(f"Artifact not found: {uri}")

        async with aiofiles.open(full_path, "rb") as f:
            return await f.read()

    async def load_json(self, uri: str) -> dict[str, Any] | list[dict[str, Any]]:
        """Load and parse JSON data."""
        data = await self.load(uri)
        return json.loads(data.decode("utf-8"))

    async def get_presigned_url(self, uri: str, expires_in: int = 3600) -> str:
        """Generate a file:// URL for local access."""
        full_path = self._get_full_path(uri)
        if not full_path.exists():
            raise FileNotFoundError(f"Artifact not found: {uri}")
        return f"file://{full_path.absolute()}"

    async def delete(self, uri: str) -> None:
        """Delete a local file."""
        full_path = self._get_full_path(uri)
        if full_path.exists():
            os.remove(full_path)

    async def exists(self, uri: str) -> bool:
        """Check if a local file exists."""
        return self._get_full_path(uri).exists()


class S3ArtifactService(ArtifactService):
    """S3 artifact storage."""

    def __init__(
        self,
        bucket: str,
        region: str,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
    ):
        self.bucket = bucket
        self.region = region

        config = Config(
            region_name=region,
            signature_version="s3v4",
            retries={"max_attempts": 3, "mode": "standard"},
        )

        if access_key_id and secret_access_key:
            self.client = boto3.client(
                "s3",
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                config=config,
            )
        else:
            # Use default credentials chain
            self.client = boto3.client("s3", config=config)

    async def save(self, uri: str, data: bytes | str | dict[str, Any]) -> str:
        """Save data to S3."""
        if isinstance(data, dict):
            content = json.dumps(data, indent=2).encode("utf-8")
            content_type = "application/json"
        elif isinstance(data, str):
            content = data.encode("utf-8")
            content_type = "text/plain"
        else:
            content = data
            content_type = "application/octet-stream"

        self.client.put_object(
            Bucket=self.bucket,
            Key=uri,
            Body=content,
            ContentType=content_type,
        )

        return uri

    async def load(self, uri: str) -> bytes:
        """Load data from S3."""
        response = self.client.get_object(Bucket=self.bucket, Key=uri)
        return response["Body"].read()

    async def load_json(self, uri: str) -> dict[str, Any] | list[dict[str, Any]]:
        """Load and parse JSON data from S3."""
        data = await self.load(uri)
        return json.loads(data.decode("utf-8"))

    async def get_presigned_url(self, uri: str, expires_in: int = 3600) -> str:
        """Generate a presigned S3 URL."""
        url = self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": uri},
            ExpiresIn=expires_in,
        )
        return url

    async def delete(self, uri: str) -> None:
        """Delete an object from S3."""
        self.client.delete_object(Bucket=self.bucket, Key=uri)

    async def exists(self, uri: str) -> bool:
        """Check if an object exists in S3."""
        try:
            self.client.head_object(Bucket=self.bucket, Key=uri)
            return True
        except self.client.exceptions.ClientError:
            return False


@lru_cache
def get_artifact_service() -> ArtifactService:
    """Get the configured artifact service instance."""
    settings = get_settings()

    if settings.artifact_store == "s3":
        return S3ArtifactService(
            bucket=settings.s3_bucket,
            region=settings.aws_region,
            access_key_id=settings.aws_access_key_id or None,
            secret_access_key=settings.aws_secret_access_key or None,
        )
    else:
        return LocalArtifactService(settings.artifact_local_path)
