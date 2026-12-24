from datetime import datetime, timedelta

from PIL import Image

from frame import db, refresh, store, worker
from frame.config import MIN_REFRESH_GAP_S

from .conftest import jpeg_bytes

DAY = datetime(2026, 12, 22, 12, 0)


def add_image(cfg, color=(200, 0, 0)) -> str:
    data = jpeg_bytes(color=color)
    image_id = store.image_id(data)
    store.atomic_write(store.path(cfg, "incoming", image_id), data)
    with db.connect(cfg) as conn:
        conn.execute(
            "INSERT INTO images (id, filename, uploaded_at) VALUES (?, ?, ?)",
            (image_id, "x.jpg", DAY.timestamp()),
        )
    worker.process(cfg, image_id)
    return image_id


def state(cfg, key):
    with db.connect(cfg) as conn:
        return db.get_state(conn, key)


def test_no_images_shows_welcome_once(cfg):
    assert refresh.tick(cfg, DAY) == f"showed {refresh.WELCOME}"
    assert Image.open(cfg.fake_display_path).size == (800, 480)
    later = DAY + timedelta(hours=1)
    assert refresh.tick(cfg, later) == "nothing to do"


def test_first_upload_replaces_welcome_then_waits_for_interval(cfg, monkeypatch):
    refresh.tick(cfg, DAY)
    image_id = add_image(cfg)
    # the minimum gap counts from the real clock: pretend the welcome was drawn long ago
    with db.connect(cfg) as conn:
        db.set_state(conn, "last_refresh_at", str((DAY - timedelta(hours=1)).timestamp()))
    monkeypatch.setattr(refresh.time, "time", lambda: DAY.timestamp())
    assert refresh.tick(cfg, DAY) == f"showed {image_id}"
    assert state(cfg, "current_image") == image_id
    assert refresh.tick(cfg, DAY + timedelta(minutes=30)) == "nothing to do"


def test_quiet_hours_block_the_timer(cfg):
    add_image(cfg)
    night = datetime(2026, 12, 22, 23, 0)
    assert refresh.tick(cfg, night) == "nothing to do"


def test_min_gap_is_enforced(cfg, monkeypatch):
    add_image(cfg)
    add_image(cfg, color=(0, 0, 200))
    monkeypatch.setattr(refresh.time, "time", lambda: DAY.timestamp())
    assert refresh.tick(cfg, DAY).startswith("showed")
    first = state(cfg, "current_image")
    with db.connect(cfg) as conn:
        db.set_setting(conn, "interval_minutes", "1")
    soon = DAY + timedelta(seconds=MIN_REFRESH_GAP_S - 1)
    assert refresh.tick(cfg, soon) == "nothing to do"
    later = DAY + timedelta(seconds=MIN_REFRESH_GAP_S + 1)
    assert refresh.tick(cfg, later).startswith("showed")
    assert state(cfg, "current_image") != first


def test_show_pending_draws_requested_image(cfg):
    add_image(cfg)
    b = add_image(cfg, color=(0, 0, 200))
    with db.connect(cfg) as conn:
        db.set_state(conn, "pending_image", b)
    assert refresh.show_pending(cfg) == b
    assert state(cfg, "pending_image") is None
    with db.connect(cfg) as conn:
        assert db.get_image(conn, b)["show_count"] == 1


def test_remote_off_and_on(cfg, monkeypatch):
    a = add_image(cfg)
    now = [DAY.timestamp()]
    monkeypatch.setattr(refresh.time, "time", lambda: now[0])
    assert refresh.change(cfg, off=True) == f"showed {refresh.OFF}"
    assert state(cfg, "current_image") == refresh.OFF
    assert refresh.change(cfg) == "too soon"  # the 180 s gap holds for the remote
    assert refresh.tick(cfg, DAY + timedelta(hours=18)) == "nothing to do"  # still off
    now[0] += MIN_REFRESH_GAP_S + 1
    assert refresh.change(cfg) == f"showed {a}"
    with db.connect(cfg) as conn:
        assert db.get_image(conn, a)["show_count"] == 1


def test_off_ends_when_the_next_quiet_hours_end(cfg, monkeypatch):
    a = add_image(cfg)
    monkeypatch.setattr(refresh.time, "time", lambda: DAY.timestamp())
    refresh.change(cfg, off=True)
    before = datetime(2026, 12, 23, 7, 45)
    assert refresh.tick(cfg, before) == "nothing to do"
    assert refresh.tick(cfg, datetime(2026, 12, 23, 8, 0)) == f"showed {a}"
