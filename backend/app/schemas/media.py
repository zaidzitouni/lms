"""Schemas of media uploads and downloads."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core import messages


def _clean_filename(value: str) -> str:
    """Keep only the final name component and refuse control characters.

    The name is only displayed (as the download name); it never becomes a
    storage key or a path. Browsers already send bare names, but a hand-made
    request could send "../../etc/passwd" or "C:\\fakepath\\cours.pdf".
    """
    name = value.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not name or name in {".", ".."} or any(ord(char) < 32 for char in name):
        raise ValueError(messages.MEDIA_FILENAME_INVALID)
    return name


FileName = Annotated[str, Field(min_length=1, max_length=255), AfterValidator(_clean_filename)]


class UploadRequest(BaseModel):
    """What the browser knows about the chosen file before sending it."""

    model_config = ConfigDict(extra="forbid")

    filename: FileName
    content_type: str = Field(max_length=100, examples=["video/mp4"])
    size_bytes: int = Field(gt=0, examples=[52_428_800])


class UploadTicket(BaseModel):
    """A one-time upload form for the object store.

    The browser sends ``multipart/form-data`` to ``upload_url`` containing
    every entry of ``fields`` followed by the file itself (field ``file``,
    last), then calls the completion endpoint with ``asset_id``.
    """

    asset_id: uuid.UUID
    upload_url: str
    fields: dict[str, str]
    expires_at: datetime


class MediaInfo(BaseModel):
    """A verified file attached to a lesson."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    content_type: str
    original_filename: str
    size_bytes: int
    duration_seconds: int | None
    verified_at: datetime | None


class MediaLink(BaseModel):
    """A temporary address from which the browser reads the file directly."""

    url: str
    expires_at: datetime
    content_type: str
    filename: str
    size_bytes: int
