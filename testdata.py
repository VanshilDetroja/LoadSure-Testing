"""Generated test files for the logo upload scenarios."""
from __future__ import annotations

import io
import os

from PIL import Image

_MIME = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp", "gif": "image/gif"}


def make_image(fmt: str, side: int = 300) -> tuple[bytes, str]:
    """Return (bytes, mime) of a real, decodable image filled with random noise.

    Noise does not compress, so the file size grows with `side`
    (png 300 -> ~270 KB, png 900 -> ~2.4 MB).
    """
    image = Image.frombytes("RGB", (side, side), os.urandom(side * side * 3))
    buffer = io.BytesIO()
    options = {"quality": 85} if fmt in ("jpeg", "webp") else {}
    image.save(buffer, format=fmt.upper(), **options)
    return buffer.getvalue(), _MIME[fmt]
