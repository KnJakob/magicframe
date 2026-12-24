"""Panel colors.

The driver (vendor/waveshare/epd7in3e.py, getbuffer) uses a 7-slot palette:
0 black, 1 white, 2 yellow, 3 red, 4 unused, 5 blue, 6 green.
Those indices are what the panel receives, two pixels per byte.
"""

RGB = tuple[int, int, int]

# Pure colors in driver order; slot 4 is unused by the Spectra 6 panel.
DRIVER: list[RGB] = [
    (0, 0, 0),
    (255, 255, 255),
    (255, 255, 0),
    (255, 0, 0),
    (0, 0, 0),
    (0, 0, 255),
    (0, 255, 0),
]

# What the panel actually shows, same order as MEASURED_TO_DRIVER below.
# Measured on 2026-12-23 from a phone photo of this panel (python -m frame.calibrate).
# The photo was taken indoors, so the absolute brightness is only approximate.
MEASURED: list[RGB] = [
    (35, 23, 25),  # black
    (181, 182, 176),  # white
    (211, 179, 2),  # yellow
    (119, 9, 6),  # red
    (7, 61, 126),  # blue
    (55, 88, 64),  # green
]

# Index in MEASURED -> index in DRIVER.
MEASURED_TO_DRIVER = [0, 1, 2, 3, 5, 6]


def flat(colors: list[RGB]) -> list[int]:
    return [c for rgb in colors for c in rgb]
