"""Single password, session cookie, CSRF token on every POST."""

import hmac
import secrets

from flask import (
    Blueprint,
    Flask,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from frame import db
from frame.config import Config

bp = Blueprint("auth", __name__)

PUBLIC_ENDPOINTS = {"auth.login", "static"}


def set_password(cfg: Config, password: str) -> None:
    with db.connect(cfg) as conn:
        db.set_setting(conn, "password_hash", generate_password_hash(password))


def password_is_set(cfg: Config) -> bool:
    with db.connect(cfg) as conn:
        return bool(db.get_setting(conn, "password_hash"))


def check_password(cfg: Config, password: str) -> bool:
    with db.connect(cfg) as conn:
        stored = db.get_setting(conn, "password_hash")
    return bool(stored) and check_password_hash(stored, password)


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def _cfg() -> Config:
    return current_app.extensions["frame_cfg"]


def init(app: Flask) -> None:
    app.register_blueprint(bp)
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def guard():
        if request.method == "POST":
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
            if not sent or not hmac.compare_digest(sent, session.get("csrf", "")):
                abort(400, "Sitzung abgelaufen. Bitte Seite neu laden.")
        if request.endpoint not in PUBLIC_ENDPOINTS and not session.get("auth"):
            if request.path.startswith("/api/") or request.method == "POST":
                abort(401)
            return redirect(url_for("auth.login"))
        return None


@bp.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        if check_password(_cfg(), request.form.get("password", "")):
            session.clear()
            session.permanent = True
            session["auth"] = True
            return redirect(url_for("main.gallery"))
        error = "Falsches Passwort."
    return render_template("login.html", error=error, no_password=not password_is_set(_cfg())), (
        401 if error else 200
    )


@bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
