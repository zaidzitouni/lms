# /// script
# requires-python = ">=3.12"
# dependencies = ["httpx>=0.28"]
# ///
"""Upload a video or PDF to a lesson from the terminal, like the browser will.

Until the React studio exists (step 8), this script performs the three
steps of an upload so you can watch them happen:

1. ask the API for an upload form (``POST /api/studio/lessons/{id}/media/uploads``);
2. send the file *directly to MinIO* with that form;
3. ask the API to verify the stored file (``POST /api/studio/media/{id}/complete``).

Then it asks for a playback link, as a learner's browser would.

    uv run scripts/upload_media.py --email prof@example.com LESSON_ID cours.pdf

The password is asked for interactively (never stored), or read from the
``LMS_PASSWORD`` environment variable when set. The account must
be the instructor of the course or an administrator.
"""

from __future__ import annotations

import argparse
import getpass
import mimetypes
import os
import sys
from pathlib import Path

import httpx

TYPES = {".mp4": "video/mp4", ".m4v": "video/mp4", ".pdf": "application/pdf"}


def fail(response: httpx.Response) -> None:
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = response.text[:300]
    sys.exit(f"  -> {response.status_code}: {detail}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("lesson_id")
    parser.add_argument("file", type=Path)
    parser.add_argument("--email", required=True)
    parser.add_argument("--api", default="http://localhost:8000", help="API base address")
    args = parser.parse_args()

    path: Path = args.file
    content_type = TYPES.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0] or ""
    data = path.read_bytes()
    password = os.environ.get("LMS_PASSWORD") or getpass.getpass(f"Password for {args.email}: ")

    # The API expects the browser's Origin and the CSRF double-submit header.
    api = httpx.Client(base_url=args.api, headers={"Origin": "http://localhost:5173"}, timeout=60)
    api.headers["X-CSRF-Token"] = api.get("/api/auth/csrf").json()["csrf_token"]
    response = api.post("/api/auth/login", json={"email": args.email, "password": password})
    if response.status_code != 200:
        fail(response)
    api.headers["X-CSRF-Token"] = api.cookies["lms_csrf"]  # rotated at login
    print(f"Logged in as {args.email}")

    print(f"1. Upload form for {path.name} ({len(data)} bytes, {content_type})")
    response = api.post(
        f"/api/studio/lessons/{args.lesson_id}/media/uploads",
        json={"filename": path.name, "content_type": content_type, "size_bytes": len(data)},
    )
    if response.status_code != 201:
        fail(response)
    ticket = response.json()
    print(f"   form for {ticket['upload_url']}, key {ticket['fields']['key']}")

    print("2. Sending the file directly to object storage...")
    stored = httpx.post(
        ticket["upload_url"],
        data=ticket["fields"],
        files={"file": (path.name, data, content_type)},
        # Generous: a large video over a slow link. Each value bounds one
        # network operation, not the whole transfer.
        timeout=httpx.Timeout(connect=10, read=600, write=600, pool=10),
    )
    if stored.status_code not in (200, 201, 204):
        sys.exit(f"  -> storage refused the upload ({stored.status_code}):\n{stored.text[:500]}")
    print(f"   stored ({stored.status_code})")

    print("3. Verification by the API...")
    response = api.post(f"/api/studio/media/{ticket['asset_id']}/complete")
    if response.status_code != 200:
        fail(response)
    lesson = next(
        lesson
        for module in response.json()["modules"]
        for lesson in module["lessons"]
        if lesson["id"] == args.lesson_id
    )
    print(f"   accepted: {lesson['media']['original_filename']}", end="")
    if lesson["duration_seconds"] is not None:
        print(f", duration {lesson['duration_seconds']} s", end="")
    print()

    response = api.get(f"/api/lessons/{args.lesson_id}/media")
    if response.status_code != 200:
        fail(response)
    link = response.json()
    print(f"Playback link (valid until {link['expires_at']}):\n{link['url']}")


if __name__ == "__main__":
    main()
