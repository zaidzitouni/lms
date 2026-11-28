"""Object storage: the only module that talks to S3 / MinIO.

The rest of the application sees the small ``Storage`` interface below and
never imports boto3. Two consequences:

* the business rules (who may upload what, when a file is accepted) are
  tested against any S3 implementation, in the test suite an in-process
  emulator;
* moving from MinIO to another S3-compatible service is a configuration
  change.

boto3 is synchronous. Presigning is pure computation (an HMAC signature,
no network), so it runs inline. Calls that do reach the server run in a
worker thread through ``anyio.to_thread``, so a slow storage request never
blocks the event loop that serves every other user.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, Protocol
from urllib.parse import quote

import boto3
from anyio import to_thread
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client
    from mypy_boto3_s3.type_defs import ObjectIdentifierTypeDef

logger = logging.getLogger(__name__)


class StorageError(Exception):
    """The object store could not be reached or refused a request."""


@dataclass(frozen=True)
class PresignedPost:
    """An HTML form target: POST ``fields`` plus the file to ``url``."""

    url: str
    fields: dict[str, str]


@dataclass(frozen=True)
class ObjectInfo:
    size: int
    content_type: str | None
    last_modified: datetime


class Storage(Protocol):
    bucket: str

    def presign_upload(
        self, key: str, *, content_type: str, size: int, expires_seconds: int
    ) -> PresignedPost: ...

    def presign_download(
        self, key: str, *, content_type: str, filename: str, expires_seconds: int
    ) -> str: ...

    async def head(self, key: str) -> ObjectInfo | None: ...

    async def read_range(self, key: str, start: int, length: int) -> bytes: ...

    async def delete(self, keys: Iterable[str]) -> None: ...

    async def list_keys(self, prefix: str) -> list[tuple[str, datetime]]: ...

    async def check(self) -> None: ...


def content_disposition(filename: str, *, inline: bool = True) -> str:
    """RFC 6266 header value that survives accents and quotes in names.

    ``filename`` is an ASCII fallback for old clients; ``filename*`` carries
    the exact UTF-8 name ("Leçon 1.pdf").
    """
    ascii_name = filename.encode("ascii", "replace").decode().replace('"', "'").replace("?", "_")
    kind = "inline" if inline else "attachment"
    return f"{kind}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename, safe='')}"


class S3Storage:
    """``Storage`` backed by an S3-compatible service through boto3."""

    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket
        config = Config(
            signature_version="s3v4",
            # MinIO serves buckets as paths (http://host:9000/bucket/key);
            # AWS's default "virtual host" style would need DNS per bucket.
            s3={"addressing_style": "path"},
            # Recent boto3 adds CRC checksums to every upload by default;
            # only send them when the operation requires one, which every
            # S3-compatible server understands.
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "standard"},
        )
        secret = settings.s3_secret_key.get_secret_value()
        # Two clients: one for requests made by the backend, one that only
        # signs URLs for browsers. A signature covers the host name, so it
        # must be computed for the address the browser will actually use.
        self._client: S3Client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=secret,
            region_name=settings.s3_region,
            config=config,
        )
        self._signer: S3Client = boto3.client(
            "s3",
            endpoint_url=settings.s3_browser_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=secret,
            region_name=settings.s3_region,
            config=config,
        )

    # --- Presigning (no network) ---------------------------------------------

    def presign_upload(
        self, key: str, *, content_type: str, size: int, expires_seconds: int
    ) -> PresignedPost:
        """A browser upload form that the store itself constrains.

        The signed policy pins the key, the content type and the exact size:
        the store rejects any other file before storing a byte. The backend
        still verifies the result afterwards (defence in depth).
        """
        post = self._signer.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", size, size],
            ],
            ExpiresIn=expires_seconds,
        )
        return PresignedPost(url=post["url"], fields=dict(post["fields"]))

    def presign_download(
        self, key: str, *, content_type: str, filename: str, expires_seconds: int
    ) -> str:
        return self._signer.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentType": content_type,
                "ResponseContentDisposition": content_disposition(filename),
            },
            ExpiresIn=expires_seconds,
        )

    # --- Requests to the store (worker threads) ----------------------------

    async def head(self, key: str) -> ObjectInfo | None:
        def run() -> ObjectInfo | None:
            try:
                response = self._client.head_object(Bucket=self.bucket, Key=key)
            except ClientError as error:
                if error.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                    return None
                raise
            return ObjectInfo(
                size=response["ContentLength"],
                content_type=response.get("ContentType"),
                last_modified=response["LastModified"],
            )

        return await self._call(run)

    async def read_range(self, key: str, start: int, length: int) -> bytes:
        """Read ``length`` bytes from ``start`` without downloading the file."""
        if length <= 0:
            return b""

        def run() -> bytes:
            response = self._client.get_object(
                Bucket=self.bucket, Key=key, Range=f"bytes={start}-{start + length - 1}"
            )
            return response["Body"].read()

        return await self._call(run)

    async def delete(self, keys: Iterable[str]) -> None:
        batch: list[ObjectIdentifierTypeDef] = [{"Key": key} for key in keys]
        if not batch:
            return

        def run() -> None:
            for chunk in _chunks(batch, 1000):  # the S3 limit per request
                self._client.delete_objects(
                    Bucket=self.bucket, Delete={"Objects": chunk, "Quiet": True}
                )

        await self._call(run)

    async def list_keys(self, prefix: str) -> list[tuple[str, datetime]]:
        def run() -> list[tuple[str, datetime]]:
            found: list[tuple[str, datetime]] = []
            paginator = self._client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
                found.extend(
                    (item["Key"], item["LastModified"]) for item in page.get("Contents", [])
                )
            return found

        return await self._call(run)

    async def check(self) -> None:
        """Prove that the bucket exists and that our key may use it."""
        await self._call(lambda: self._client.head_bucket(Bucket=self.bucket))

    @staticmethod
    async def _call[T](function: Callable[[], T]) -> T:
        try:
            return await to_thread.run_sync(function)
        except (BotoCoreError, ClientError) as error:
            logger.warning("Storage request failed: %s", error)
            raise StorageError(str(error)) from error


async def delete_quietly(storage: Storage, keys: Iterable[str]) -> None:
    """Delete objects after their database rows are gone, logging failures.

    Called *after* the commit: if the store is unreachable at that moment,
    the rows are already deleted and the request must still succeed. The
    leftover objects are orphans, which ``cleanup-media`` removes later.
    """
    keys = list(keys)
    if not keys:
        return
    try:
        await storage.delete(keys)
    except StorageError:
        logger.warning("Could not delete %d object(s); cleanup-media will retry", len(keys))


def _chunks[T](items: list[T], size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]
