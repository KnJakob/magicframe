from frame import calibrate, imaging, palette


def test_measure_recovers_palette_from_pattern():
    photo = imaging.to_preview(calibrate.pattern())
    assert calibrate.measure(photo) == palette.MEASURED


def test_show_draws_pattern_on_fake_display(cfg):
    calibrate.show(cfg)
    assert cfg.fake_display_path.exists()
