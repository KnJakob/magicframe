import io
import re
import time

import pytest

from frame import db, refresh, store
from frame.web import create_app
from frame.web.auth import set_password

from .conftest import jpeg_bytes

PASSWORD = "geheim123"


@pytest.fixture
def app(cfg):
    set_password(cfg, PASSWORD)
    app = create_app(cfg)
    app.config["TESTING"] = True
    return app


def csrf(client, path="/login") -> str:
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([^"]+)"', html).group(1)


@pytest.fixture
def client(app):
    c = app.test_client()
    token = csrf(c)
    r = c.post("/login", data={"password": PASSWORD, "csrf_token": token})
    assert r.status_code == 302
    c.token = csrf(c, "/")
    return c


def upload(client, data: bytes, name="a.jpg"):
    return client.post(
        "/upload",
        data={"files": (io.BytesIO(data), name)},
        headers={"X-CSRF-Token": client.token, "Accept": "application/json"},
        content_type="multipart/form-data",
    )


def wait_processed(app):
    app.extensions["frame_worker"].join()


def test_login_required(app):
    c = app.test_client()
    assert c.get("/").status_code == 302
    assert c.get("/api/status").status_code == 401


def test_wrong_password(app):
    c = app.test_client()
    r = c.post("/login", data={"password": "nope", "csrf_token": csrf(c)})
    assert r.status_code == 401


def test_post_without_csrf_is_rejected(client):
    assert client.post("/settings", data={"interval_minutes": "60"}).status_code == 400


def test_upload_process_and_gallery(client, app, cfg):
    r = upload(client, jpeg_bytes())
    image_id = r.get_json()[0]["id"]
    wait_processed(app)
    status = client.get("/api/status").get_json()
    assert status == {"images": [{"id": image_id, "status": "ready"}], "processing": 0}
    for kind in ("originals", "display", "previews", "thumbs"):
        assert store.path(cfg, kind, image_id).exists()
    assert not store.path(cfg, "incoming", image_id).exists()
    assert image_id in client.get("/").get_data(as_text=True)
    assert client.get(f"/media/thumbs/{image_id}").status_code == 200
    assert client.get(f"/image/{image_id}").status_code == 200


def test_duplicate_upload(client, app):
    data = jpeg_bytes()
    upload(client, data)
    assert upload(client, data).get_json()[0]["duplicate"] is True


def test_non_image_upload_is_refused(client):
    assert "error" in upload(client, b"not an image", "x.txt").get_json()[0]


def test_crop_reprocesses(client, app, cfg):
    image_id = upload(client, jpeg_bytes()).get_json()[0]["id"]
    wait_processed(app)
    r = client.post(f"/image/{image_id}/crop", data={"crop_y": "0.0", "csrf_token": client.token})
    assert r.status_code == 302
    wait_processed(app)
    with db.connect(cfg) as conn:
        row = db.get_image(conn, image_id)
    assert row["crop_y"] == 0.0 and row["status"] == "ready"


def test_delete(client, app, cfg):
    image_id = upload(client, jpeg_bytes()).get_json()[0]["id"]
    wait_processed(app)
    r = client.post(f"/image/{image_id}/delete", data={"csrf_token": client.token})
    assert r.status_code == 302
    assert client.get("/api/status").get_json()["images"] == []
    assert not store.path(cfg, "display", image_id).exists()


def test_show_now_writes_fake_display(client, app, cfg):
    image_id = upload(client, jpeg_bytes()).get_json()[0]["id"]
    wait_processed(app)
    r = client.post(f"/image/{image_id}/show", data={"csrf_token": client.token})
    assert r.status_code == 302
    for _ in range(50):
        with db.connect(cfg) as conn:
            if db.get_state(conn, "current_image") == image_id:
                break
        time.sleep(0.1)
    assert cfg.fake_display_path.exists()
    with db.connect(cfg) as conn:
        assert db.get_state(conn, "current_image") == image_id


def test_show_now_during_gap_tells_user_to_wait(client, app, cfg, monkeypatch):
    image_id = upload(client, jpeg_bytes()).get_json()[0]["id"]
    wait_processed(app)
    with db.connect(cfg) as conn:
        db.set_state(conn, "last_refresh_at", str(time.time()))
    monkeypatch.setattr(refresh, "show_pending", lambda cfg: None)
    client.post(f"/image/{image_id}/show", data={"csrf_token": client.token})
    assert "Pause" in client.get("/").get_data(as_text=True)


def test_settings_roundtrip(client, cfg):
    r = client.post(
        "/settings",
        data={
            "interval_minutes": "60",
            "quiet_start": "23:00",
            "quiet_end": "07:30",
            "csrf_token": client.token,
        },
    )
    assert r.status_code == 302
    with db.connect(cfg) as conn:
        assert db.get_setting(conn, "interval_minutes") == "60"
        assert db.get_setting(conn, "quiet_end") == "07:30"
    assert client.get("/settings").status_code == 200


def test_settings_reject_bad_values(client):
    data = {"interval_minutes": "5", "quiet_start": "22:00", "quiet_end": "08:00"}
    assert client.post("/settings", data={**data, "csrf_token": client.token}).status_code == 400
