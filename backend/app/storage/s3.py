"""S3-compatible object storage (LocalStack locally, real S3 hosted)."""

from __future__ import annotations

import threading
from typing import Any

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings
from app.storage.base import StorageError


class S3Storage:
    """Lazily-initialised S3 client that also creates the bucket on first use."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: Any = None
        self._bucket_ready = False
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        if self._client is None:
            kwargs: dict[str, Any] = {"region_name": self._settings.aws_region}
            if self._settings.s3_endpoint_url:
                kwargs["endpoint_url"] = self._settings.s3_endpoint_url
            if self._settings.aws_access_key_id:
                kwargs["aws_access_key_id"] = self._settings.aws_access_key_id
            if self._settings.aws_secret_access_key:
                kwargs["aws_secret_access_key"] = self._settings.aws_secret_access_key
            self._client = boto3.client("s3", **kwargs)
        return self._client

    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        with self._lock:
            if self._bucket_ready:
                return
            client = self._get_client()
            bucket = self._settings.s3_bucket
            try:
                client.head_bucket(Bucket=bucket)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if code not in {"404", "NoSuchBucket", "NotFound"}:
                    raise StorageError(f"Unable to access bucket {bucket!r}") from exc
                if self._settings.aws_region == "us-east-1":
                    client.create_bucket(Bucket=bucket)
                else:
                    client.create_bucket(
                        Bucket=bucket,
                        CreateBucketConfiguration={"LocationConstraint": self._settings.aws_region},
                    )
            self._bucket_ready = True

    def put(self, key: str, data: bytes, content_type: str) -> None:
        self._ensure_bucket()
        try:
            self._get_client().put_object(
                Bucket=self._settings.s3_bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Unable to store document") from exc

    def get(self, key: str) -> bytes:
        self._ensure_bucket()
        try:
            response = self._get_client().get_object(Bucket=self._settings.s3_bucket, Key=key)
            return response["Body"].read()
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Unable to read document") from exc

    def delete(self, key: str) -> None:
        self._ensure_bucket()
        try:
            self._get_client().delete_object(Bucket=self._settings.s3_bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("Unable to delete document") from exc
