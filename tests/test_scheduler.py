import random
from datetime import datetime, time

from frame import scheduler as s

Q_START, Q_END = time(22, 0), time(8, 0)


def at(hh, mm=0, day=22):
    return datetime(2026, 12, day, hh, mm)


def test_quiet_hours_across_midnight():
    assert s.is_quiet(at(23), Q_START, Q_END)
    assert s.is_quiet(at(0, 30), Q_START, Q_END)
    assert s.is_quiet(at(7, 59), Q_START, Q_END)
    assert not s.is_quiet(at(8), Q_START, Q_END)
    assert not s.is_quiet(at(21, 59), Q_START, Q_END)
    assert s.is_quiet(at(22), Q_START, Q_END)


def test_quiet_hours_same_day_and_disabled():
    assert s.is_quiet(at(13), time(12), time(14))
    assert not s.is_quiet(at(15), time(12), time(14))
    assert not s.is_quiet(at(3), time(8), time(8))


def test_is_due():
    assert s.is_due(at(10), None, 120)
    assert not s.is_due(at(11, 59), at(10), 120)
    assert s.is_due(at(12), at(10), 120)


def test_shuffle_shows_every_image_once_per_round():
    ids = [f"img{i}" for i in range(10)]
    rng = random.Random(1)
    bag, current, shown = [], None, []
    for _ in range(30):
        current, bag = s.next_from_bag(bag, ids, [], current, rng)
        shown.append(current)
    for r in range(3):
        assert sorted(shown[r * 10 : (r + 1) * 10]) == sorted(ids)
    assert all(a != b for a, b in zip(shown, shown[1:], strict=False))


def test_new_images_come_first_and_leave_the_bag_alone():
    chosen, bag = s.next_from_bag(["a", "b"], ["a", "b", "new"], ["new"])
    assert chosen == "new"
    assert bag == ["a", "b"]


def test_deleted_images_drop_out_of_the_bag():
    chosen, bag = s.next_from_bag(["gone", "a", "b"], ["a", "b"], [])
    assert chosen == "a" and bag == ["b"]


def test_empty():
    assert s.next_from_bag(["a"], [], []) == (None, [])


def test_next_change_rounds_up_to_timer_tick():
    assert s.next_change(at(10, 3), at(10, 3), 120, Q_START, Q_END) == at(12, 15)
    assert s.next_change(at(10, 0), at(8, 0), 120, Q_START, Q_END) == at(10, 0)


def test_next_change_skips_quiet_hours():
    assert s.next_change(at(21), at(21), 120, Q_START, Q_END) == at(8, 0, day=23)
