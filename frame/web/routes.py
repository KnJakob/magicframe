"""Pages and actions."""

import io
import re
import shutil
import socket
import time
from datetime import datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from PIL import Image, UnidentifiedImageError

import frame
from frame import db, refresh, scheduler, store
from frame.config import Config
from frame.web import auth
from frame.welcome import hostname_url, local_ip
from frame.worker import Worker

bp = Blueprint("main", __name__)

ID_RE = re.compile(r"^[0-9a-f]{12}$")
ACCEPTED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP"}
INTERVALS = [30, 60, 120, 180, 240, 360, 720, 1440]
MEDIA_KINDS = {"thumbs", "previews", "originals"}
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _cfg() -> Config:
    return current_app.extensions["frame_cfg"]


def _worker() -> Worker:
    return current_app.extensions["frame_worker"]


def _row_or_404(conn, image_id: str):
    row = db.get_image(conn, image_id) if ID_RE.match(image_id) else None
    if row is None:
        abort(404)
    return row


def _media_url(kind: str, image_id: str) -> str:
    p = store.path(_cfg(), kind, image_id)
    version = int(p.stat().st_mtime) if p.exists() else 0
    return url_for("main.media", kind=kind, image_id=image_id, v=version)


def _fmt_interval(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} Minuten"
    hours = minutes // 60
    return "1 Stunde" if hours == 1 else f"{hours} Stunden"


def _wall_status(conn, now: datetime) -> str | None:
    """'Nächster Wechsel um 14:00' or 'Ruhezeit bis 08:00'."""
    start = scheduler.parse_hhmm(db.get_setting(conn, "quiet_start"))
    end = scheduler.parse_hhmm(db.get_setting(conn, "quiet_end"))
    if scheduler.is_quiet(now, start, end):
        return f"Ruhezeit bis {end:%H:%M}"
    last = db.get_state(conn, "last_refresh_at")
    nxt = scheduler.next_change(
        now,
        datetime.fromtimestamp(float(last)) if last else None,
        int(db.get_setting(conn, "interval_minutes")),
        start,
        end,
    )
    day = "" if nxt.date() == now.date() else "morgen "
    return f"Nächster Wechsel {day}um {nxt:%H:%M}"


@bp.app_context_processor
def helpers():
    return {"media_url": _media_url, "fmt_interval": _fmt_interval}


@bp.get("/")
def gallery():
    with db.connect(_cfg()) as conn:
        images = db.list_images(conn)
        current = db.get_state(conn, "current_image")
        has_ready = any(r["status"] == "ready" for r in images)
        status = _wall_status(conn, datetime.now()) if has_ready else None
        if current == refresh.OFF:
            status = "Aus. Das Bild kommt nach der Ruhezeit zurück, oder per Doppelklick."
    current_row = next((r for r in images if r["id"] == current), None)
    return render_template("gallery.html", images=images, current=current_row, status=status)


@bp.get("/upload")
def upload_page():
    return render_template("upload.html", max_mb=_cfg().max_upload_mb)


@bp.post("/upload")
def upload():
    cfg = _cfg()
    results = []
    for f in request.files.getlist("files"):
        data = f.read()
        name = (f.filename or "foto")[:200]
        try:
            with Image.open(io.BytesIO(data)) as probe:
                fmt = probe.format
        except (UnidentifiedImageError, OSError):
            fmt = None
        if fmt not in ACCEPTED_FORMATS:
            results.append({"filename": name, "error": "Kein JPEG- oder PNG-Bild."})
            continue
        image_id = store.image_id(data)
        with db.connect(cfg) as conn:
            if db.get_image(conn, image_id):
                results.append({"filename": name, "id": image_id, "duplicate": True})
                continue
            store.atomic_write(store.path(cfg, "incoming", image_id), data)
            conn.execute(
                "INSERT INTO images (id, filename, uploaded_at, status) VALUES (?, ?, ?, ?)",
                (image_id, name, time.time(), "processing"),
            )
        _worker().submit(image_id)
        results.append({"filename": name, "id": image_id})
    if request.accept_mimetypes.best == "application/json":
        return jsonify(results)
    return redirect(url_for("main.gallery"))


@bp.get("/image/<image_id>")
def image(image_id: str):
    with db.connect(_cfg()) as conn:
        row = _row_or_404(conn, image_id)
    return render_template("image.html", img=row)


@bp.post("/image/<image_id>/crop")
def crop(image_id: str):
    cfg = _cfg()
    with db.connect(cfg) as conn:
        row = _row_or_404(conn, image_id)
        crop_y = request.form.get("crop_y", type=float, default=row["crop_y"])
        fit_mode = request.form.get("fit_mode", default=row["fit_mode"])
        if crop_y not in (0.0, 0.5, 1.0) or fit_mode not in ("auto", "mat", "fill"):
            abort(400)
        conn.execute(
            "UPDATE images SET crop_y = ?, fit_mode = ?, status = 'processing' WHERE id = ?",
            (crop_y, fit_mode, image_id),
        )
    _worker().submit(image_id)
    return redirect(url_for("main.image", image_id=image_id))


@bp.post("/image/<image_id>/show")
def show(image_id: str):
    cfg = _cfg()
    with db.connect(cfg) as conn:
        row = _row_or_404(conn, image_id)
    if row["status"] != "ready":
        flash("Das Bild wird noch vorbereitet.")
        return redirect(url_for("main.image", image_id=image_id))
    wait = refresh.request_show(cfg, image_id)
    if wait > 0:
        minutes = max(1, round(wait / 60))
        flash(
            "Das Display braucht eine Pause zwischen zwei Wechseln. "
            f"Das Bild erscheint in etwa {minutes} Minute{'n' if minutes > 1 else ''}."
        )
    else:
        flash("Das Bild wird jetzt angezeigt. Der Wechsel dauert etwa eine halbe Minute.")
    return redirect(url_for("main.gallery"))


@bp.post("/image/<image_id>/delete")
def delete(image_id: str):
    cfg = _cfg()
    with db.connect(cfg) as conn:
        _row_or_404(conn, image_id)
        conn.execute("DELETE FROM images WHERE id = ?", (image_id,))
        if db.get_state(conn, "pending_image") == image_id:
            db.set_state(conn, "pending_image", None)
    store.delete(cfg, image_id)
    flash("Foto gelöscht.")
    return redirect(url_for("main.gallery"))


@bp.get("/media/<kind>/<image_id>")
def media(kind: str, image_id: str):
    if kind not in MEDIA_KINDS or not ID_RE.match(image_id):
        abort(404)
    p = store.path(_cfg(), kind, image_id)
    if not p.exists():
        abort(404)
    return send_file(p, max_age=31536000 if request.args.get("v") else 0)


@bp.route("/settings", methods=["GET", "POST"])
def settings():
    cfg = _cfg()
    if request.method == "POST":
        interval = request.form.get("interval_minutes", type=int)
        start, end = request.form.get("quiet_start", ""), request.form.get("quiet_end", "")
        if interval not in INTERVALS or not HHMM_RE.match(start) or not HHMM_RE.match(end):
            abort(400)
        with db.connect(cfg) as conn:
            db.set_setting(conn, "interval_minutes", str(interval))
            db.set_setting(conn, "quiet_start", start)
            db.set_setting(conn, "quiet_end", end)
        flash("Einstellungen gespeichert.")
        return redirect(url_for("main.settings"))

    with db.connect(cfg) as conn:
        values = {
            k: db.get_setting(conn, k) for k in ("interval_minutes", "quiet_start", "quiet_end")
        }
        count = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
        last = db.get_state(conn, "last_refresh_at")
    disk = shutil.disk_usage(cfg.data_dir)
    status = {
        "Adresse": hostname_url(cfg),
        "IP-Adresse": local_ip() or "–",
        "Gerätename": socket.gethostname(),
        "Fotos": str(count),
        "Freier Speicher": f"{disk.free / 1e9:.1f} GB",
        "Letzter Wechsel": (
            datetime.fromtimestamp(float(last)).strftime("%d.%m. %H:%M") if last else "–"
        ),
        "Version": frame.__version__,
    }
    return render_template(
        "settings.html",
        values=values,
        intervals=INTERVALS,
        status=status,
    )


@bp.post("/settings/password")
def change_password():
    cfg = _cfg()
    new = request.form.get("new_password", "")
    if not auth.check_password(cfg, request.form.get("current_password", "")):
        flash("Das aktuelle Passwort stimmt nicht.")
    elif len(new) < 8:
        flash("Das neue Passwort braucht mindestens 8 Zeichen.")
    elif new != request.form.get("new_password_repeat", ""):
        flash("Die beiden neuen Passwörter sind nicht gleich.")
    else:
        auth.set_password(cfg, new)
        flash("Passwort geändert.")
    return redirect(url_for("main.settings"))


@bp.get("/api/status")
def api_status():
    with db.connect(_cfg()) as conn:
        rows = conn.execute("SELECT id, status FROM images").fetchall()
    return jsonify(
        images=[{"id": r["id"], "status": r["status"]} for r in rows],
        processing=sum(r["status"] == "processing" for r in rows),
    )
