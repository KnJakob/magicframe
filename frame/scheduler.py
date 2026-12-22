"""Pure scheduling logic: no I/O, so it is easy to test."""

import random
from datetime import datetime, time, timedelta

TICK_MINUTES = 15  # the systemd timer runs on every quarter hour


def parse_hhmm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def is_quiet(now: datetime, start: time, end: time) -> bool:
    t = now.time()
    if start == end:
        return False
    if start < end:
        return start <= t < end
    return t >= start or t < end  # window crosses midnight


def is_due(now: datetime, last: datetime | None, interval_minutes: int) -> bool:
    return last is None or now - last >= timedelta(minutes=interval_minutes)


def next_from_bag(
    bag: list[str],
    ids: list[str],
    new_ids: list[str],
    current: str | None = None,
    rng: random.Random | None = None,
) -> tuple[str | None, list[str]]:
    """Pick the next image. Returns (image_id, remaining bag).

    New (never shown) images go first, in the given order. Otherwise draw from the
    bag; when it is empty, refill it with all ids shuffled, so every image is shown
    once per round and the round never starts with the image currently on the wall.
    """
    if not ids:
        return None, []
    valid = set(ids)
    bag = [i for i in bag if i in valid]
    fresh = [i for i in new_ids if i in valid]
    if fresh:
        chosen = fresh[0]
        return chosen, [i for i in bag if i != chosen]
    if not bag:
        bag = list(ids)
        (rng or random).shuffle(bag)
        if len(bag) > 1 and bag[0] == current:
            bag.append(bag.pop(0))
    return bag[0], bag[1:]


def _ceil_to_tick(dt: datetime) -> datetime:
    floor = dt.replace(second=0, microsecond=0) - timedelta(minutes=dt.minute % TICK_MINUTES)
    return floor if floor == dt else floor + timedelta(minutes=TICK_MINUTES)


def quiet_end_after(now: datetime, end: time) -> datetime:
    candidate = now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


def next_change(
    now: datetime,
    last: datetime | None,
    interval_minutes: int,
    quiet_start: time,
    quiet_end: time,
) -> datetime:
    """When the timer will most likely change the picture next."""
    due = now if last is None else max(now, last + timedelta(minutes=interval_minutes))
    t = _ceil_to_tick(due)
    if is_quiet(t, quiet_start, quiet_end):
        t = _ceil_to_tick(quiet_end_after(t, quiet_end))
    return t
