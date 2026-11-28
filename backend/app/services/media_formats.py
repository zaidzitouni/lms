"""Recognising uploaded files from their content, not their name.

A browser reports a file's type from its extension, and anyone can rename
``virus.exe`` to ``cours.pdf``. After an upload the backend therefore reads
a few bytes of the stored object and checks the file's real structure.

* **PDF**: a ``%PDF-`` header in the first kilobyte and an ``%%EOF`` marker
  in the last one (a truncated upload lacks the latter).
* **MP4** (ISO base media file format): the file is a sequence of *boxes*,
  each starting with a 4-byte big-endian size and a 4-byte type. The first
  box must be ``ftyp``; somewhere there must be a ``moov`` box (the index of
  the video), whose ``mvhd`` child holds the duration. Only box headers and
  the ``moov`` box are read, never the media data (``mdat``), so checking a
  one-gigabyte video costs a handful of small range requests.

The functions take a ``Reader`` (``await read(offset, length)``) so they
work on a stored object as well as on bytes in a test.
"""

from __future__ import annotations

import math
import struct
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

Reader = Callable[[int, int], Awaitable[bytes]]

#: Upper bound for the ``moov`` box we are willing to read. Its size grows
#: with the number of video frames; a few megabytes cover hours of video.
MAX_MOOV_BYTES = 32 * 1024 * 1024
#: Containers we refuse although they start with ``ftyp``: QuickTime
#: (``.mov``) plays in few browsers, HEIF is an image format.
REFUSED_BRANDS = frozenset({b"qt  ", b"heic", b"heix", b"mif1", b"msf1", b"avif"})


class InvalidMediaError(Exception):
    """The content does not match the declared format (message in French)."""


@dataclass(frozen=True)
class MediaFacts:
    duration_seconds: int | None = None


async def inspect_pdf(read: Reader, size: int) -> MediaFacts:
    head = await read(0, min(size, 1024))
    if b"%PDF-" not in head:
        raise InvalidMediaError("Le fichier n’est pas un document PDF valide.")
    tail = await read(max(0, size - 1024), min(size, 1024))
    if b"%%EOF" not in tail:
        raise InvalidMediaError("Le document PDF est incomplet ou endommagé.")
    return MediaFacts()


async def inspect_mp4(read: Reader, size: int) -> MediaFacts:
    not_mp4 = InvalidMediaError("Le fichier n’est pas une vidéo MP4 valide.")
    boxes = [box async for box in _top_level_boxes(read, size)]
    if not boxes or boxes[0].kind != b"ftyp":
        raise not_mp4
    brand = await read(boxes[0].payload_offset, 4)
    if brand in REFUSED_BRANDS:
        raise InvalidMediaError(
            "Ce format vidéo n’est pas pris en charge : exportez la vidéo en MP4 (H.264)."
        )

    moov = next((box for box in boxes if box.kind == b"moov"), None)
    if moov is None:
        raise InvalidMediaError("La vidéo MP4 est incomplète : son index (moov) est absent.")
    if moov.payload_size > MAX_MOOV_BYTES:
        raise not_mp4
    payload = await read(moov.payload_offset, moov.payload_size)
    return MediaFacts(duration_seconds=_duration_from_moov(payload))


# ---------------------------------------------------------------------------
# ISO base media file format
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Box:
    kind: bytes
    offset: int
    header_size: int
    size: int

    @property
    def payload_offset(self) -> int:
        return self.offset + self.header_size

    @property
    def payload_size(self) -> int:
        return self.size - self.header_size


async def _top_level_boxes(read: Reader, size: int) -> AsyncIterator[_Box]:
    """Yield top-level boxes, reading 16 bytes per box and skipping payloads."""
    offset = 0
    for _ in range(10_000):  # guard against crafted files with tiny boxes
        if offset >= size:
            return
        header = await read(offset, min(16, size - offset))
        if len(header) < 8:
            raise InvalidMediaError("Le fichier n’est pas une vidéo MP4 valide.")
        box_size, kind = struct.unpack(">I4s", header[:8])
        header_size = 8
        if box_size == 1:  # 64-bit "largesize" follows the type
            if len(header) < 16:
                raise InvalidMediaError("Le fichier n’est pas une vidéo MP4 valide.")
            (box_size,) = struct.unpack(">Q", header[8:16])
            header_size = 16
        elif box_size == 0:  # the box extends to the end of the file
            box_size = size - offset
        if box_size < header_size or offset + box_size > size or not kind.isalnum():
            raise InvalidMediaError("Le fichier n’est pas une vidéo MP4 valide.")
        yield _Box(kind=kind, offset=offset, header_size=header_size, size=box_size)
        offset += box_size
    raise InvalidMediaError("Le fichier n’est pas une vidéo MP4 valide.")


def _duration_from_moov(moov: bytes) -> int | None:
    """Read ``mvhd`` (movie header) inside a ``moov`` payload.

    Returns whole seconds, rounded up, or ``None`` when the file does not
    state a duration (fragmented MP4 used for streaming).
    """
    position = 0
    while position + 8 <= len(moov):
        size, kind = struct.unpack(">I4s", moov[position : position + 8])
        if size < 8:
            break
        if kind == b"mvhd":
            body = moov[position + 8 : position + size]
            version = body[0] if body else 0
            try:
                if version == 1:  # 64-bit times: created, modified, scale, duration
                    timescale, duration = struct.unpack(">IQ", body[20:32])
                else:
                    timescale, duration = struct.unpack(">II", body[12:20])
            except struct.error:
                return None
            if timescale == 0 or duration in (0, 0xFFFFFFFF, 0xFFFFFFFFFFFFFFFF):
                return None
            return math.ceil(int(duration) / int(timescale))
        position += size
    return None
