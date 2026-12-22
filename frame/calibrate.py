"""Measure the real panel colors.

1. `python -m frame.calibrate show`        draws the six colors as a 3x2 grid.
2. Photograph the panel in daylight. Crop the photo to the screen area.
3. `python -m frame.calibrate measure photo.jpg`  prints a MEASURED list for palette.py.
"""

import sys
import time

from PIL import Image, ImageStat

from frame import db, palette, refresh
from frame.config import HEIGHT, WIDTH, Config
from frame.display import get_display, panel_lock

COLS, ROWS = 3, 2
CENTER = 0.4  # share of each cell that is sampled; the rest is skipped (edges, glare)
CALIBRATION = "__calibration__"


def pattern() -> Image.Image:
    """P image in DRIVER colors. Cells in MEASURED order: black white yellow / red blue green."""
    img = Image.new("P", (WIDTH, HEIGHT))
    img.putpalette(palette.flat(palette.DRIVER))
    cw, ch = WIDTH // COLS, HEIGHT // ROWS
    for i, driver_index in enumerate(palette.MEASURED_TO_DRIVER):
        x, y = (i % COLS) * cw, (i // COLS) * ch
        img.paste(driver_index, (x, y, x + cw, y + ch))
    return img


def measure(photo: Image.Image) -> list[palette.RGB]:
    """Median color of the center of each grid cell."""
    photo = photo.convert("RGB")
    cw, ch = photo.width / COLS, photo.height / ROWS
    colors = []
    for i in range(len(palette.MEASURED)):
        cx, cy = (i % COLS + 0.5) * cw, (i // COLS + 0.5) * ch
        box = (
            round(cx - cw * CENTER / 2),
            round(cy - ch * CENTER / 2),
            round(cx + cw * CENTER / 2),
            round(cy + ch * CENTER / 2),
        )
        r, g, b = ImageStat.Stat(photo.crop(box)).median
        colors.append((round(r), round(g), round(b)))
    return colors


def show(cfg: Config) -> None:
    with panel_lock(cfg):
        with db.connect(cfg) as conn:
            time.sleep(refresh.seconds_until_allowed(conn))  # Waveshare: 180 s between refreshes
        get_display(cfg).show(pattern())
        with db.connect(cfg) as conn:  # the timer shows the next photo once the gap has passed
            db.set_state(conn, "current_image", CALIBRATION)
            db.set_state(conn, "last_refresh_at", str(time.time()))


def main() -> None:
    names = ["black", "white", "yellow", "red", "blue", "green"]
    if sys.argv[1:2] == ["show"]:
        show(Config.from_env())
    elif sys.argv[1:2] == ["measure"] and len(sys.argv) == 3:
        print("MEASURED: list[RGB] = [")
        for name, rgb in zip(names, measure(Image.open(sys.argv[2])), strict=True):
            print(f"    {rgb},  # {name}")
        print("]")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
