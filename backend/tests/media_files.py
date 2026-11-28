"""Tiny but structurally valid media files, built byte by byte for tests."""

from __future__ import annotations

import struct


def box(kind: bytes, payload: bytes, *, largesize: bool = False) -> bytes:
    """An ISO-BMFF box: 4-byte size, 4-byte type, payload (or 64-bit size)."""
    if largesize:
        return struct.pack(">I4sQ", 1, kind, 16 + len(payload)) + payload
    return struct.pack(">I4s", 8 + len(payload), kind) + payload


def mvhd(duration: int, timescale: int = 1000, *, version: int = 0) -> bytes:
    if version == 1:
        times = struct.pack(">QQIQ", 0, 0, timescale, duration)
    else:
        times = struct.pack(">IIII", 0, 0, timescale, duration)
    # version + flags, the times, then rate/volume/matrix/... (zeros suffice)
    return box(b"mvhd", bytes([version, 0, 0, 0]) + times + bytes(80))


def make_mp4(
    duration_ms: int = 90_500,
    *,
    brand: bytes = b"isom",
    version: int = 0,
    moov_at_end: bool = True,
    largesize_mdat: bool = False,
    with_moov: bool = True,
    media_bytes: int = 4096,
) -> bytes:
    ftyp = box(b"ftyp", brand + struct.pack(">I", 512) + brand + b"mp41")
    mdat = box(b"mdat", bytes(media_bytes), largesize=largesize_mdat)
    moov = box(b"moov", mvhd(duration_ms, version=version) + box(b"trak", bytes(16)))
    if not with_moov:
        return ftyp + mdat
    return ftyp + (mdat + moov if moov_at_end else moov + mdat)


def make_pdf(pages: int = 1) -> bytes:
    body = b"".join(b"%d 0 obj << /Type /Page >> endobj\n" % (n + 1) for n in range(pages))
    return b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n" + body + b"trailer << >>\n%%EOF\n"
