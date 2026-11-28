# /// script
# requires-python = ">=3.12"
# dependencies = ["boto3>=1.35"]
# ///
"""A guided, end-to-end check of the MinIO object store.

Run it from the repository root once ``docker compose up -d`` is running:

    uv run --env-file .env scripts/storage_check.py

``uv`` reads the inline metadata block above, creates a throw-away
environment containing boto3 and runs the script in it. Nothing is
installed into your project.

Each numbered step demonstrates one object-storage concept that the LMS
relies on later:

1. connect through the S3 API (MinIO speaks the same protocol as AWS S3);
2. make sure the *bucket* exists (a bucket is a top-level container);
3. upload an *object* under a *key* (a key is just a string, the
   slashes only *look* like folders);
4. list objects that share a key prefix;
5. create a *presigned URL*: a link carrying a time-limited signature,
   which is how browsers will read private videos without credentials;
6. show that the same object is refused without a signature;
7. delete the test object, leaving the bucket clean.
"""

from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError, EndpointConnectionError

TEST_KEY = "smoke-test/hello.txt"
TEST_BODY = b"Bonjour depuis le LMS !"


@dataclass(frozen=True)
class StorageSettings:
    """Connection settings read from environment variables (see .env.example)."""

    endpoint_url: str
    access_key: str
    secret_key: str
    bucket: str
    region: str

    @classmethod
    def from_env(cls) -> StorageSettings:
        missing = [
            name
            for name in ("S3_ENDPOINT_URL", "S3_ACCESS_KEY", "S3_SECRET_KEY", "S3_BUCKET")
            if not os.environ.get(name)
        ]
        if missing:
            sys.exit(
                f"Missing environment variables: {', '.join(missing)}.\n"
                "Did you run the script with `uv run --env-file .env ...`?"
            )
        return cls(
            endpoint_url=os.environ["S3_ENDPOINT_URL"],
            access_key=os.environ["S3_ACCESS_KEY"],
            secret_key=os.environ["S3_SECRET_KEY"],
            bucket=os.environ["S3_BUCKET"],
            region=os.environ.get("S3_REGION", "us-east-1"),
        )


def make_client(settings: StorageSettings):
    """Create a boto3 S3 client pointed at MinIO instead of AWS.

    * ``signature_version="s3v4"`` is the modern request-signing scheme.
    * ``addressing_style="path"`` builds URLs as ``http://host/bucket/key``.
      AWS defaults to ``http://bucket.host/key``, which needs DNS tricks
      that a local MinIO does not have.
    """
    return boto3.client(
        "s3",
        endpoint_url=settings.endpoint_url,
        aws_access_key_id=settings.access_key,
        aws_secret_access_key=settings.secret_key,
        region_name=settings.region,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def ensure_bucket(client, bucket: str) -> bool:
    """Create ``bucket`` if needed. Returns True when it was created now."""
    try:
        client.head_bucket(Bucket=bucket)
        return False
    except ClientError as error:
        if error.response["Error"]["Code"] not in ("404", "NoSuchBucket", "NotFound"):
            raise
    try:
        client.create_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["Error"]["Code"] == "AccessDenied":
            # Expected since step 4: the backend's key may not create buckets.
            sys.exit(
                f"The bucket '{bucket}' does not exist and this key may not create it.\n"
                "Run `make storage-setup` (it creates the bucket with the root account)."
            )
        raise
    return True


def http_get(url: str) -> tuple[int, bytes]:
    """Fetch a URL like a browser would, returning (status, body)."""
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310 (local URL)
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""


def step(number: int, text: str) -> None:
    print(f"[{number}/7] {text}")


def main() -> None:
    settings = StorageSettings.from_env()
    client = make_client(settings)

    step(1, f"Connecting to {settings.endpoint_url} ...")
    try:
        client.list_buckets()
    except EndpointConnectionError:
        sys.exit(
            "      Cannot reach MinIO. Is it running?  ->  docker compose up -d\n"
            "      Then check:                         ->  docker compose logs minio"
        )
    except ClientError as error:
        sys.exit(f"      MinIO rejected the credentials: {error.response['Error']['Code']}")
    print("      OK")

    step(2, f"Ensuring bucket '{settings.bucket}' exists ...")
    created = ensure_bucket(client, settings.bucket)
    print("      created" if created else "      already present")

    step(3, f"Uploading object '{TEST_KEY}' ({len(TEST_BODY)} bytes) ...")
    client.put_object(
        Bucket=settings.bucket,
        Key=TEST_KEY,
        Body=TEST_BODY,
        ContentType="text/plain; charset=utf-8",
    )
    print("      OK")

    step(4, "Listing objects under the prefix 'smoke-test/' ...")
    listing = client.list_objects_v2(Bucket=settings.bucket, Prefix="smoke-test/")
    for obj in listing.get("Contents", []):
        print(f"      - {obj['Key']}  ({obj['Size']} bytes)")

    step(5, "Creating a presigned URL valid for 60 seconds and downloading it ...")
    url = client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.bucket, "Key": TEST_KEY},
        ExpiresIn=60,
    )
    print(f"      {url[:90]}...")
    status, body = http_get(url)
    if status != 200 or body != TEST_BODY:
        sys.exit(f"      Unexpected result: HTTP {status}")
    print(f"      HTTP 200, content: {body.decode('utf-8')!r}")

    step(6, "Requesting the same object WITHOUT a signature ...")
    plain_url = f"{settings.endpoint_url.rstrip('/')}/{settings.bucket}/{TEST_KEY}"
    status, _ = http_get(plain_url)
    if status == 403:
        print("      HTTP 403 Forbidden: the bucket is private, as intended")
    else:
        print(f"      HTTP {status}: WARNING, a private bucket should answer 403")

    step(7, "Deleting the test object ...")
    client.delete_object(Bucket=settings.bucket, Key=TEST_KEY)
    print("      OK\n\nObject storage is ready.")
    print("Open the MinIO console at http://localhost:9001 to browse the bucket.")


if __name__ == "__main__":
    main()
