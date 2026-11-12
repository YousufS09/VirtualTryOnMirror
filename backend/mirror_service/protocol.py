"""Binary frame message sent to the browser, one per processed frame.

Layout (little-endian):
    uint32  header_len
    bytes   header (UTF-8 JSON)
    uint32  jpeg_len
    bytes   jpeg (mirrored camera frame)
    bytes   mask (mask_w * mask_h uint8, person probability 0..255; may be empty)

Header keys: t (ms, monotonic), w, h (frame size), pose (33 x [x, y, z, visibility], normalised to the
mirrored frame, or null), world (33 x [x, y, z] metres, hip-centred, or null), mw, mh (mask size), ms (perception time in ms).
"""
from __future__ import annotations

import json
import struct

_U32 = struct.Struct("<I")


def pack_frame(header: dict, jpeg: bytes, mask: bytes) -> bytes:
    h = json.dumps(header, separators=(",", ":")).encode("utf-8")
    return b"".join((_U32.pack(len(h)), h, _U32.pack(len(jpeg)), jpeg, mask))


def unpack_frame(buf: bytes) -> tuple[dict, bytes, bytes]:
    """Inverse of pack_frame (used by tests; the browser has its own parser)."""
    (hl,) = _U32.unpack_from(buf, 0)
    header = json.loads(buf[4 : 4 + hl].decode("utf-8"))
    o = 4 + hl
    (jl,) = _U32.unpack_from(buf, o)
    o += 4
    jpeg = buf[o : o + jl]
    mask = buf[o + jl :]
    return header, jpeg, mask
