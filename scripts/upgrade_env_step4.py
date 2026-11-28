# /// script
# requires-python = ">=3.12"
# dependencies = []
# ///
"""Upgrade a step-0 ``.env`` to the step-4 storage settings.

Until step 3, ``S3_ACCESS_KEY`` / ``S3_SECRET_KEY`` held MinIO's *root*
credentials. From step 4 they are the backend's own restricted key, and the
root credentials move to ``MINIO_ROOT_USER`` / ``MINIO_ROOT_PASSWORD``.

This script makes exactly that change, keeping your existing root values
(your MinIO data volume was initialised with them), generating a random
secret for the new backend key, and adding the new optional settings.
A copy of the original is saved as ``.env.before-step4``.

    uv run scripts/upgrade_env_step4.py

Running it again on an upgraded file changes nothing.
"""

from __future__ import annotations

import re
import secrets
import shutil
import sys
from pathlib import Path

ENV = Path(__file__).resolve().parents[1] / ".env"


def read_value(text: str, name: str) -> str | None:
    match = re.search(rf"^{name}=(.*)$", text, flags=re.MULTILINE)
    return match.group(1).strip() if match else None


def main() -> int:
    if not ENV.exists():
        print("No .env found: copy .env.example to .env instead (cp .env.example .env).")
        return 1
    text = ENV.read_text(encoding="utf-8")
    if read_value(text, "MINIO_ROOT_USER") is not None:
        print(".env already has MINIO_ROOT_USER: nothing to do.")
        return 0

    root_user = read_value(text, "S3_ACCESS_KEY")
    root_password = read_value(text, "S3_SECRET_KEY")
    if not root_user or not root_password:
        print(
            "S3_ACCESS_KEY / S3_SECRET_KEY not found in .env; edit it by hand (see .env.example)."
        )
        return 1

    shutil.copy2(ENV, ENV.with_name(".env.before-step4"))
    api_secret = secrets.token_urlsafe(32)
    text = re.sub(
        r"^S3_ACCESS_KEY=.*$",
        "# Root account of MinIO (console and minio-setup only; never the backend).\n"
        f"MINIO_ROOT_USER={root_user}\n"
        f"MINIO_ROOT_PASSWORD={root_password}\n"
        "# The backend's own key, created by minio-setup, limited to S3_BUCKET.\n"
        "S3_ACCESS_KEY=lms-api",
        text,
        count=1,
        flags=re.MULTILINE,
    )
    text = re.sub(
        r"^S3_SECRET_KEY=.*$", f"S3_SECRET_KEY={api_secret}", text, count=1, flags=re.MULTILINE
    )
    if read_value(text, "S3_PUBLIC_ENDPOINT_URL") is None:
        text = text.rstrip("\n") + (
            "\n\n# --- Added for step 4 ---------------------------------------------\n"
            "S3_PUBLIC_ENDPOINT_URL=\n"
            "MEDIA_MAX_VIDEO_MB=1024\n"
            "MEDIA_MAX_DOCUMENT_MB=50\n"
        )
    ENV.write_text(text, encoding="utf-8")
    print("Done. Root credentials kept as MINIO_ROOT_*; new backend key S3_ACCESS_KEY=lms-api.")
    print("Backup of the previous file: .env.before-step4")
    print("Next: docker compose up -d   (minio-setup creates the backend user)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
