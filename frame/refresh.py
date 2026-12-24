"""Deciding what goes on the panel, and drawing it. Shared by the timer, CLI and web."""

import json
import logging
import threading
import time
from datetime import datetime, timedelta

from PIL import Image

from frame import db, imaging, scheduler, store
from frame.config import MIN_REFRESH_GAP_S, Config
from frame.display import get_display, panel_lock
from frame.welcome import welcome_display_image

log = logging.getLogger(__name__)

WELCOME = "__welcome__"
OFF = "__off__"  # blank white panel, set by the remote; the timer leaves it alone
MAX_AGE = timedelta(hours=24)  # Waveshare: refresh at least once every 24 hours


def _last_refresh(conn) -> float | None:
    value = db.get_state(conn, "last_refresh_at")
    return float(value) if value else None


def seconds_until_allowed(conn, now: float | None = None) -> float:
    last = _last_refresh(conn)
    if last is None:
        return 0.0
    return max(0.0, last + MIN_REFRESH_GAP_S - (now if now is not None else time.time()))


def _ready_ids(conn) -> list[str]:
    rows = conn.execute("SELECT id FROM images WHERE status = 'ready' ORDER BY uploaded_at, id")
    return [r[0] for r in rows]


def _draw(cfg: Config, image_id: str, bag: list[str] | None = None) -> None:
    """Draw one image. Caller holds the panel lock."""
    if image_id == WELCOME:
        img = welcome_display_image(cfg)
    elif image_id == OFF:
        img = imaging.blank()
    else:
        with Image.open(store.path(cfg, "display", image_id)) as f:
            img = f.copy()
    log.info("drawing %s", image_id)
    get_display(cfg).show(img)
    now = time.time()
    with db.connect(cfg) as conn:
        db.set_state(conn, "current_image", image_id)
        db.set_state(conn, "last_refresh_at", str(now))
        if bag is not None:
            db.set_state(conn, "shuffle_bag", json.dumps(bag))
        if db.get_state(conn, "pending_image") == image_id:
            db.set_state(conn, "pending_image", None)
        if image_id not in (WELCOME, OFF):
            conn.execute(
                "UPDATE images SET last_shown_at = ?, show_count = show_count + 1 WHERE id = ?",
                (now, image_id),
            )


def _choose(conn, now: datetime) -> tuple[str | None, list[str] | None]:
    """What the timer should draw now, if anything. Returns (image_id, new bag)."""
    if seconds_until_allowed(conn, now.timestamp()) > 0:
        return None, None
    current = db.get_state(conn, "current_image")
    last_ts = _last_refresh(conn)
    last = datetime.fromtimestamp(last_ts) if last_ts else None
    stale = last is None or now - last >= MAX_AGE
    quiet = scheduler.is_quiet(
        now,
        scheduler.parse_hhmm(db.get_setting(conn, "quiet_start")),
        scheduler.parse_hhmm(db.get_setting(conn, "quiet_end")),
    )
    ready = _ready_ids(conn)

    pending = db.get_state(conn, "pending_image")
    if pending in ready:
        return pending, None

    if current == OFF:  # stays off until the quiet hours end after the day it was turned off
        end = scheduler.parse_hhmm(db.get_setting(conn, "quiet_end"))
        if last is None or now < scheduler.quiet_end_after(last, end):
            return None, None

    if not ready:
        if current != WELCOME or (stale and not quiet):
            return WELCOME, None
        return None, None

    if quiet:
        return None, None
    interval = int(db.get_setting(conn, "interval_minutes"))
    if current in ready and not scheduler.is_due(now, last, interval):
        return None, None

    return _pick(conn, ready, current)


def _pick(conn, ready: list[str], current: str | None) -> tuple[str | None, list[str] | None]:
    """The next image from the shuffle bag; new images go first. Returns (image_id, new bag)."""
    new_ids = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM images WHERE status = 'ready' AND show_count = 0 "
            "ORDER BY uploaded_at, id"
        )
    ]
    bag = json.loads(db.get_state(conn, "shuffle_bag") or "[]")
    return scheduler.next_from_bag(bag, ready, new_ids, current)


def tick(cfg: Config, now: datetime | None = None) -> str:
    """Timer entry: draw the next image if one is due. Returns a short log message."""
    with panel_lock(cfg, blocking=False) as locked:
        if not locked:
            return "panel busy"
        with db.connect(cfg) as conn:
            image_id, bag = _choose(conn, now or datetime.now())
        if image_id is None:
            return "nothing to do"
        _draw(cfg, image_id, bag)
        return f"showed {image_id}"


def change(cfg: Config, off: bool = False) -> str:
    """Remote entry: draw the next image now, or the blank screen. Never waits or queues."""
    with panel_lock(cfg, blocking=False) as locked:
        if not locked:
            return "panel busy"
        with db.connect(cfg) as conn:
            if seconds_until_allowed(conn) > 0:
                return "too soon"
            current = db.get_state(conn, "current_image")
            image_id, bag = (OFF, None) if off else _pick(conn, _ready_ids(conn), current)
        _draw(cfg, image_id or WELCOME, bag)
        return f"showed {image_id or WELCOME}"


def show_pending(cfg: Config) -> str | None:
    """Wait out the minimum gap, then draw the pending image. Returns what was drawn."""
    while True:
        with db.connect(cfg) as conn:
            wait = seconds_until_allowed(conn)
        if wait > 0:
            time.sleep(wait)
            continue
        with panel_lock(cfg):
            with db.connect(cfg) as conn:
                if seconds_until_allowed(conn) > 0:
                    continue
                pending = db.get_state(conn, "pending_image")
                if pending not in _ready_ids(conn):
                    return None
            _draw(cfg, pending)
            return pending


def request_show(cfg: Config, image_id: str) -> float:
    """Queue an image for "show now". Returns the seconds until it can be drawn."""
    with db.connect(cfg) as conn:
        db.set_state(conn, "pending_image", image_id)
        wait = seconds_until_allowed(conn)

    def run() -> None:
        try:
            show_pending(cfg)
        except Exception:
            log.exception("show now failed")

    threading.Thread(target=run, name="show-now", daemon=True).start()
    return wait
