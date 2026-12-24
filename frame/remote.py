"""433 MHz remote on GPIO27.

One click shows the next picture. A double click turns the panel off, or on again.
"""

import logging
import queue
from collections.abc import Iterator

from frame import db, refresh
from frame.config import Config

log = logging.getLogger(__name__)

PIN = 27
BITS = 24
PRESS_GAP = 0.25  # s; the frames of one press come closer together than this
DOUBLE_WINDOW = 0.4  # s; a second press within this time makes a double click


class Decoder:
    """RCSwitch protocol 1, as pulse lengths in units of T.

    Sync: 1 high, 31 low. Bit 0: 1 high, 3 low. Bit 1: 3 high, 1 low.
    """

    def __init__(self) -> None:
        self.last: int | None = None  # time of the previous edge in us
        self.active = False  # inside a frame
        self.t = 0.0  # base pulse length, from the sync gap
        self.high: int | None = None
        self.value = 0
        self.n = 0

    def edge(self, tick_us: int, level: int) -> int | None:
        """Feed one edge (level after the edge). Returns the code when a frame is complete."""
        if self.last is None:
            self.last = tick_us
            return None
        d, self.last = tick_us - self.last, tick_us
        if level == 0:  # falling: the high part before it ended
            self.high = d if self.active else None
            return None
        if 4000 < d < 20000:  # rising after a long low: sync gap
            self.active, self.t, self.high, self.value, self.n = True, d / 31, None, 0, 0
            return None
        if not self.active or self.high is None:
            return None
        t, high = self.t, self.high
        if abs(high - t) < 0.6 * t and abs(d - 3 * t) < 1.2 * t:
            bit = 0
        elif abs(high - 3 * t) < 1.2 * t and abs(d - t) < 0.6 * t:
            bit = 1
        else:  # noise
            self.active = False
            return None
        self.value, self.n, self.high = self.value << 1 | bit, self.n + 1, None
        if self.n == BITS:
            self.active = False
            return self.value
        return None


def clicks(
    frames: queue.Queue, press_gap: float = PRESS_GAP, double_window: float = DOUBLE_WINDOW
) -> Iterator[int]:
    """Yield 1 for a single click, 2 for a double click.

    One press sends many frames. Frames closer than press_gap are one press.
    """
    count, pressed = 0, False
    while True:
        try:
            frames.get(timeout=None if count == 0 else (press_gap if pressed else double_window))
        except queue.Empty:
            if pressed:
                pressed = False
            else:
                yield min(count, 2)
                count = 0
            continue
        if not pressed:
            count += 1
        pressed = True


def handle(cfg: Config, count: int) -> str:
    with db.connect(cfg) as conn:
        off = db.get_state(conn, "current_image") == refresh.OFF
    if count == 1 and off:
        return "ignored: panel is off"
    return refresh.change(cfg, off=count == 2 and not off)


def run(cfg: Config) -> None:
    import lgpio

    frames: queue.Queue = queue.Queue()
    decoder = Decoder()

    def on_edge(_chip: int, _gpio: int, level: int, tick_ns: int) -> None:
        if decoder.edge(tick_ns // 1000, level) == cfg.remote_code:
            frames.put(None)

    chip = lgpio.gpiochip_open(0)
    lgpio.gpio_claim_alert(chip, PIN, lgpio.BOTH_EDGES, lgpio.SET_PULL_DOWN)
    listener = lgpio.callback(chip, PIN, lgpio.BOTH_EDGES, on_edge)
    log.info("listening on GPIO%d for code %d", PIN, cfg.remote_code)
    try:
        for count in clicks(frames):
            log.info("%s click: %s", "single" if count == 1 else "double", handle(cfg, count))
            while not frames.empty():  # presses during the draw are dropped
                frames.get_nowait()
    finally:
        listener.cancel()
