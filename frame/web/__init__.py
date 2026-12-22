"""Flask app factory."""

import secrets
from datetime import timedelta

from flask import Flask

from frame import db
from frame.config import Config
from frame.worker import Worker


def _secret_key(cfg: Config) -> str:
    with db.connect(cfg) as conn:
        key = db.get_setting(conn, "secret_key")
        if not key:
            key = secrets.token_hex(32)
            db.set_setting(conn, "secret_key", key)
    return key


def create_app(cfg: Config | None = None, start_worker: bool = True) -> Flask:
    cfg = cfg or Config.from_env()
    cfg.ensure_dirs()

    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=_secret_key(cfg),
        MAX_CONTENT_LENGTH=cfg.max_upload_mb * 1024 * 1024,
        PERMANENT_SESSION_LIFETIME=timedelta(days=365),
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_HTTPONLY=True,
    )
    app.extensions["frame_cfg"] = cfg
    worker = Worker(cfg)
    app.extensions["frame_worker"] = worker
    if start_worker:
        worker.start()

    from frame.web import auth, routes

    auth.init(app)
    app.register_blueprint(routes.bp)
    return app
