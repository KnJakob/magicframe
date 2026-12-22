from frame import store


def test_image_id_is_stable_and_short():
    assert store.image_id(b"abc") == store.image_id(b"abc")
    assert len(store.image_id(b"abc")) == 12
    assert store.image_id(b"abc") != store.image_id(b"abd")


def test_atomic_write_leaves_no_temp_files(tmp_path):
    target = tmp_path / "x.bin"
    store.atomic_write(target, b"one")
    store.atomic_write(target, b"two")
    assert target.read_bytes() == b"two"
    assert [p.name for p in tmp_path.iterdir()] == ["x.bin"]


def test_delete_removes_all_kinds(cfg):
    for kind in store.KINDS:
        store.path(cfg, kind, "abc").write_bytes(b"x")
    store.delete(cfg, "abc")
    assert not any(store.path(cfg, k, "abc").exists() for k in store.KINDS)
