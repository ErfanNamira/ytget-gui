# File: ytget_gui/utils/images.py
"""Shared Pillow safety limits.

Embedded cover art and thumbnails come from downloaded files, i.e. from
content an attacker fully controls. Pillow's default decompression-bomb
guard only warns at ~89.5 MP and raises at ~179 MP; a crafted image just
under that ceiling still costs hundreds of megabytes of RAM and seconds of
CPU inside the GUI process (CWE-400). Setting an explicit, tighter ceiling
turns those into an ordinary exception that the existing per-file handlers
already swallow.
"""

from __future__ import annotations

# ~40 MP: four times a 4K frame, plenty for any album cover or thumbnail.
MAX_IMAGE_PIXELS = 40_000_000

_applied = False


def apply_image_limits() -> None:
    """Apply the pixel ceiling to Pillow. Idempotent and best-effort."""
    global _applied
    if _applied:
        return
    try:
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        _applied = True
    except Exception:  # noqa: BLE001 - Pillow is optional at import time
        pass
