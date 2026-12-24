"""Console entry points: frame-web, frame-show (timer), frame-remote, frame-cli (admin)."""

import argparse
import getpass
import logging
import sys
from datetime import datetime

from frame import db, refresh, worker
from frame.config import Config


def _setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")


def web() -> None:
    from waitress import serve

    from frame.web import create_app

    _setup_logging()
    cfg = Config.from_env()
    serve(create_app(cfg), host="0.0.0.0", port=cfg.port, threads=4)


def show() -> None:
    _setup_logging()
    logging.info(refresh.tick(Config.from_env()))


def remote() -> None:
    from frame import remote as remote_control

    _setup_logging()
    remote_control.run(Config.from_env())


def _set_password(cfg: Config, _args) -> None:
    from frame.web.auth import set_password

    if sys.stdin.isatty():
        password = getpass.getpass("Neues Passwort: ")
        if password != getpass.getpass("Wiederholen: "):
            sys.exit("Passwörter stimmen nicht überein.")
    else:  # e.g. piped in by the setup script
        password = sys.stdin.readline().rstrip("\n")
    if len(password) < 8:
        sys.exit("Mindestens 8 Zeichen.")
    set_password(cfg, password)
    print("Passwort gesetzt.")


def _has_password(cfg: Config, _args) -> None:
    from frame.web.auth import password_is_set

    sys.exit(0 if password_is_set(cfg) else 1)


def _show(cfg: Config, args) -> None:
    with db.connect(cfg) as conn:
        row = db.get_image(conn, args.id)
        if row is None or row["status"] != "ready":
            sys.exit(f"Kein fertiges Bild mit id {args.id}.")
        db.set_state(conn, "pending_image", args.id)
    print("Warte auf das Display …")
    print(f"Angezeigt: {refresh.show_pending(cfg)}")


def _reprocess_all(cfg: Config, _args) -> None:
    with db.connect(cfg) as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM images")]
        conn.execute("UPDATE images SET status = 'processing'")
    for i, image_id in enumerate(ids, 1):
        worker.process(cfg, image_id)
        print(f"{i}/{len(ids)} {image_id}")


def _status(cfg: Config, _args) -> None:
    with db.connect(cfg) as conn:
        counts = dict(
            conn.execute("SELECT status, COUNT(*) FROM images GROUP BY status").fetchall()
        )
        current = db.get_state(conn, "current_image")
        last = db.get_state(conn, "last_refresh_at")
        settings = {
            k: db.get_setting(conn, k) for k in ("interval_minutes", "quiet_start", "quiet_end")
        }
    print(f"Daten:          {cfg.data_dir}")
    print(f"Bilder:         {counts or 0}")
    print(f"Aktuell:        {current or '–'}")
    print(f"Letzter Wechsel: {datetime.fromtimestamp(float(last)) if last else '–'}")
    print(f"Einstellungen:  {settings}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="frame-cli")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("set-password", help="Passwort setzen (liest von stdin, wenn nicht interaktiv)")
    sub.add_parser("has-password", help="Exit-Code 0, wenn ein Passwort gesetzt ist")
    p = sub.add_parser("show", help="Bild anzeigen (wartet die Mindestpause ab)")
    p.add_argument("id")
    sub.add_parser("reprocess-all", help="Alle Bilder neu berechnen, z. B. nach Palettenänderung")
    sub.add_parser("status")
    args = parser.parse_args()
    _setup_logging()
    commands = {
        "set-password": _set_password,
        "has-password": _has_password,
        "show": _show,
        "reprocess-all": _reprocess_all,
        "status": _status,
    }
    commands[args.cmd](Config.from_env(), args)
