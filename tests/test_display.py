from PIL import Image

from frame import display


def test_epd_display_draws_in_child_process(monkeypatch):
    calls = []
    monkeypatch.setattr(display.subprocess, "run", lambda args, **kw: calls.append((args, kw)))
    img = Image.new("P", (800, 480), 1)
    display.EpdDisplay().show(img)
    ((args, kw),) = calls
    assert args[1:] == ["-m", "frame.display"]
    assert kw["input"] == bytes([0x11]) * (800 * 480 // 2)
    assert kw["check"] is True


def test_panel_lock_is_exclusive(cfg):
    with display.panel_lock(cfg) as first:
        assert first
        with display.panel_lock(cfg, blocking=False) as second:
            assert not second
