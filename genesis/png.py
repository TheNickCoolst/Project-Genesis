"""PNG output for GENESIS framebuffer captures (host display bridge)."""
from __future__ import annotations

import binascii
from pathlib import Path
import struct
import zlib
from typing import Iterable

from .cpu import FB_WIDTH, FB_HEIGHT, FB_BYTES


def framebuffer_to_rgb_rows(framebuffer: bytes, width: int = FB_WIDTH, height: int = FB_HEIGHT) -> list[bytes]:
    if len(framebuffer) != width * height * 4:
        raise ValueError("framebuffer size does not match dimensions")
    rows: list[bytes] = []
    for y in range(height):
        row = bytearray(width * 3)
        base = y * width * 4
        for x in range(width):
            px = struct.unpack_from("<I", framebuffer, base + x * 4)[0]
            off = x * 3
            row[off] = (px >> 16) & 0xFF
            row[off + 1] = (px >> 8) & 0xFF
            row[off + 2] = px & 0xFF
        rows.append(bytes(row))
    return rows


def write_png(path: str | Path, width: int, height: int, rgb_rows: Iterable[bytes]) -> None:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + bytes(row) for row in rgb_rows)
    data = b"\x89PNG\r\n\x1a\n"
    data += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    data += chunk(b"IDAT", zlib.compress(raw, 9))
    data += chunk(b"IEND", b"")
    Path(path).write_bytes(data)


def save_framebuffer_png(path: str | Path, framebuffer: bytes,
                         width: int = FB_WIDTH, height: int = FB_HEIGHT) -> None:
    write_png(path, width, height, framebuffer_to_rgb_rows(framebuffer, width, height))
