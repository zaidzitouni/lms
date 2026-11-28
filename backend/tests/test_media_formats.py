"""Content checks of uploaded files, without any storage."""

from __future__ import annotations

import re

import pytest

from app.services.media_formats import InvalidMediaError, Reader, inspect_mp4, inspect_pdf
from tests.media_files import box, make_mp4, make_pdf

pytestmark = pytest.mark.anyio


def reader_of(data: bytes) -> tuple[Reader, list[tuple[int, int]]]:
    """A Reader over bytes that records every range request."""
    calls: list[tuple[int, int]] = []

    async def read(offset: int, length: int) -> bytes:
        calls.append((offset, length))
        return data[offset : offset + length]

    return read, calls


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({}, 91),  # 90.5 s rounds up
        ({"moov_at_end": False}, 91),  # "fast start" layout
        ({"version": 1, "duration_ms": 3_600_000}, 3600),  # 64-bit header
        ({"largesize_mdat": True}, 91),  # 64-bit box size
        ({"duration_ms": 0}, None),  # fragmented files state no duration
    ],
)
async def test_mp4_duration(options: dict[str, object], expected: int | None) -> None:
    data = make_mp4(**options)  # type: ignore[arg-type]
    read, _ = reader_of(data)
    assert (await inspect_mp4(read, len(data))).duration_seconds == expected


async def test_mp4_inspection_skips_media_data() -> None:
    data = make_mp4(media_bytes=5_000_000)
    read, calls = reader_of(data)
    await inspect_mp4(read, len(data))
    assert sum(length for _, length in calls) < 1_000  # headers and moov only


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"MZ\x90\x00 this is an executable", "n’est pas une vidéo MP4 valide"),
        (box(b"mdat", bytes(64)) + make_mp4(), "n’est pas une vidéo MP4 valide"),
        (make_mp4(with_moov=False), "index (moov) est absent"),
        (make_mp4(brand=b"qt  "), "exportez la vidéo en MP4"),
        (make_mp4()[:-20], "n’est pas une vidéo MP4 valide"),  # truncated box
    ],
)
async def test_mp4_rejections(data: bytes, message: str) -> None:
    read, _ = reader_of(data)
    with pytest.raises(InvalidMediaError, match=re.escape(message)):
        await inspect_mp4(read, len(data))


async def test_pdf_checks() -> None:
    good = make_pdf()
    read, _ = reader_of(good)
    await inspect_pdf(read, len(good))

    for bad, message in [
        (b"GIF89a fake", "n’est pas un document PDF"),
        (good[:-8], "incomplet ou endommagé"),
    ]:
        read, _ = reader_of(bad)
        with pytest.raises(InvalidMediaError, match=re.escape(message)):
            await inspect_pdf(read, len(bad))
