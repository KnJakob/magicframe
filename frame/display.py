"""Panel access. Only EpdDisplay needs the hardware; it imports the driver lazily."""

import fcntl
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from PIL import Image

from frame import imaging, store
from frame.config import HEIGHT, WIDTH, Config

log = logging.getLogger(__name__)


class Display(Protocol):
    def show(self, img: Image.Image) -> None:
        """Draw an 800x480 P image in the DRIVER palette."""


def pack(img: Image.Image) -> bytes:
    """Two 4-bit palette indices per byte, left pixel in the high nibble (as getbuffer does)."""
    if img.mode != "P" or img.size != (WIDTH, HEIGHT):
        raise ValueError(f"expected P image {WIDTH}x{HEIGHT}, got {img.mode} {img.size}")
    px = img.tobytes()
    return bytes((a << 4) | b for a, b in zip(px[0::2], px[1::2], strict=True))


class EpdDisplay:
    def show(self, img: Image.Image) -> None:
        # Imported here: epdconfig touches GPIO at import time.
        from frame.vendor.waveshare import epd7in3e

        buf = pack(img)  # our own packing: getbuffer() would quantize again
        epd = epd7in3e.EPD()
        if epd.init() != 0:
            raise RuntimeError("e-paper init failed")
        try:
            epd.display(buf)
        finally:
            epd.sleep()  # never leave the panel powered: high voltage damages it


class FakeDisplay:
    def __init__(self, cfg: Config) -> None:
        self.path = cfg.fake_display_path

    def show(self, img: Image.Image) -> None:
        pack(img)  # same validation as the real panel
        store.save_image(self.path, imaging.to_preview(img), format="PNG")
        log.info("fake display updated: %s", self.path)


def get_display(cfg: Config) -> Display:
    return FakeDisplay(cfg) if cfg.fake_display else EpdDisplay()


@contextmanager
def panel_lock(cfg: Config, blocking: bool = True) -> Iterator[bool]:
    """Yields True if we hold the lock. One refresh at a time across processes."""
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    with open(cfg.lock_path, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
