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
# Approximate values from photos of Spectra 6 panels: tune them against the real panel.
MEASURED: list[RGB] = [
    (25, 30, 33),  # black
    (232, 232, 224),  # white
    (239, 222, 68),  # yellow
    (178, 19, 24),  # red
    (33, 87, 186),  # blue
    (18, 95, 32),  # green
]

# Index in MEASURED -> index in DRIVER.
MEASURED_TO_DRIVER = [0, 1, 2, 3, 5, 6]


def flat(colors: list[RGB]) -> list[int]:
    return [c for rgb in colors for c in rgb]
