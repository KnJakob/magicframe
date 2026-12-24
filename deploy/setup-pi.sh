#!/usr/bin/env bash
# Set up (or update) the photo frame on Raspberry Pi OS Lite 64-bit.
# Run from a checkout of this repository:  sudo ./deploy/setup-pi.sh
# Safe to run again: every step checks what is already there.
set -euo pipefail

APP_USER=frame
APP_DIR=/opt/frame
DATA_DIR=/var/lib/frame
UV_VERSION=0.13.12
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# uv must use the system Python: spidev, lgpio and gpiozero come from apt and only
# exist for that interpreter. Never let it download its own.
export UV_PYTHON=/usr/bin/python3
export UV_PYTHON_DOWNLOADS=never

REBOOT_NEEDED=0
PASSWORD=""
step=0
step() { step=$((step + 1)); printf '\n\033[1m[%d] %s\033[0m\n' "$step" "$*"; }
die() { printf '\n\033[31mFehler: %s\033[0m\n' "$*" >&2; exit 1; }

# --- 1. checks ---------------------------------------------------------------
step "Prüfe System"
[[ $EUID -eq 0 ]] || die "Bitte mit sudo ausführen: sudo $0"
[[ "$(uname -m)" == aarch64 ]] || die "Erwartet 64-bit Raspberry Pi OS (aarch64), gefunden: $(uname -m)"
if [[ ! -f /etc/rpi-issue ]] || ! grep -q "Raspberry Pi" /proc/device-tree/model 2>/dev/null; then
  die "Das ist kein Raspberry Pi OS."
fi
[[ -f "$SRC_DIR/pyproject.toml" ]] || die "Skript bitte aus dem Repository heraus starten."
[[ "$SRC_DIR" != "$APP_DIR" ]] || die "Bitte aus dem Git-Checkout starten, nicht aus $APP_DIR."
# shellcheck disable=SC1091
echo "OK: $(tr -d '\0' </proc/device-tree/model), $(. /etc/os-release && echo "$PRETTY_NAME")"

# --- 2. packages -------------------------------------------------------------
if [[ "${SKIP_APT:-0}" != 1 ]]; then
  step "Installiere Pakete"
  apt-get update -q
  # Pillow's aarch64 wheels bundle their own libraries; nothing extra needed.
  DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
    git curl ca-certificates python3 python3-spidev python3-lgpio python3-gpiozero avahi-daemon \
    comitup
fi

# --- 3. SPI ------------------------------------------------------------------
step "Aktiviere SPI"
if [[ "$(raspi-config nonint get_spi)" == 0 ]]; then
  echo "SPI ist schon an."
else
  raspi-config nonint do_spi 0
  REBOOT_NEEDED=1
  echo "SPI aktiviert (wirkt nach dem Neustart)."
fi

# --- 4. hostname: set in Raspberry Pi Imager, only reported here ---------------
echo "Gerätename: $(hostname) → http://$(hostname).local"

# --- 5. uv -------------------------------------------------------------------
step "Installiere uv"
if command -v uv >/dev/null && [[ "$(uv --version | cut -d' ' -f2)" == "$UV_VERSION" ]]; then
  echo "uv $UV_VERSION ist schon da."
else
  curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" \
    | env UV_INSTALL_DIR=/usr/local/bin UV_NO_MODIFY_PATH=1 sh
fi

# --- 6. user, code, data -----------------------------------------------------
step "Lege Benutzer und Ordner an"
if id "$APP_USER" >/dev/null 2>&1; then
  usermod -a -G spi,gpio "$APP_USER"
else
  useradd --system --home-dir "$DATA_DIR" --no-create-home --shell /usr/sbin/nologin \
    --groups spi,gpio "$APP_USER"
fi
install -d -o "$APP_USER" -g "$APP_USER" -m 750 "$DATA_DIR"

# Code belongs to root, so the service cannot modify itself. Keep the venv, replace the rest.
install -d -m 755 "$APP_DIR"
find "$APP_DIR" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +
if git -c safe.directory="$SRC_DIR" -C "$SRC_DIR" rev-parse --git-dir >/dev/null 2>&1; then
  git -c safe.directory="$SRC_DIR" -C "$SRC_DIR" ls-files -z \
    | (cd "$SRC_DIR" && tar --null -T - -cf -) | tar -C "$APP_DIR" --no-same-owner -xf -
else
  tar -C "$SRC_DIR" --exclude=.venv --exclude=data --exclude=__pycache__ -cf - . \
    | tar -C "$APP_DIR" --no-same-owner -xf -
fi
echo "Code nach $APP_DIR kopiert, Daten in $DATA_DIR."

# --- 7. Python environment ---------------------------------------------------
step "Richte Python-Umgebung ein (dauert beim ersten Mal ein paar Minuten)"
cd "$APP_DIR"
if ! grep -qs "include-system-site-packages = true" .venv/pyvenv.cfg; then
  uv venv --system-site-packages .venv
fi
uv sync --frozen --no-dev --compile-bytecode
.venv/bin/python -c "import spidev, lgpio, gpiozero, PIL, flask" \
  || die "Python-Pakete fehlen in der Umgebung."

# --- 8. password -------------------------------------------------------------
step "Prüfe Passwort"
as_app() { runuser -u "$APP_USER" -- env FRAME_DATA="$DATA_DIR" "$@"; }
if as_app "$APP_DIR/.venv/bin/frame-cli" has-password; then
  echo "Passwort ist schon gesetzt."
else
  # Easy to type on a phone: no 0/O or 1/l.
  PASSWORD="$(python3 -c 'import secrets; a="abcdefghjkmnpqrstuvwxyz23456789"; print("-".join("".join(secrets.choice(a) for _ in range(4)) for _ in range(3)))')"
  printf '%s\n' "$PASSWORD" | as_app "$APP_DIR/.venv/bin/frame-cli" set-password >/dev/null
  echo "Neues Passwort erzeugt (steht unten)."
fi

# --- 9. services -------------------------------------------------------------
step "Installiere Dienste"
install -m 644 "$APP_DIR"/deploy/systemd/frame-web.service \
  "$APP_DIR"/deploy/systemd/frame-show.service "$APP_DIR"/deploy/systemd/frame-remote.service \
  "$APP_DIR"/deploy/systemd/frame-show.timer /etc/systemd/system/
systemctl daemon-reload
# comitup starts frame-web when the Pi is on Wi-Fi and stops it while the hotspot is up.
# So frame-web must not start on its own.
systemctl disable --quiet frame-web.service
systemctl enable --quiet frame-show.timer frame-remote.service
systemctl restart frame-show.timer frame-remote.service
if ! cmp -s "$APP_DIR/deploy/comitup.conf" /etc/comitup.conf; then
  install -m 644 "$APP_DIR/deploy/comitup.conf" /etc/comitup.conf
  systemctl restart comitup
fi
systemctl try-restart frame-web.service  # load new code; does nothing if comitup stopped it
echo "comitup: $(systemctl is-active comitup), frame-web: $(systemctl is-active frame-web.service), frame-show.timer: $(systemctl is-active frame-show.timer), frame-remote: $(systemctl is-active frame-remote.service)"

# --- 10. less SD card wear ---------------------------------------------------
step "Schone die SD-Karte"
install -d /etc/systemd/journald.conf.d
cat >/etc/systemd/journald.conf.d/frame.conf <<'CONF'
[Journal]
Storage=volatile
RuntimeMaxUse=20M
CONF
systemctl restart systemd-journald
echo "Logs liegen jetzt nur im Arbeitsspeicher."
if command -v dphys-swapfile >/dev/null; then
  dphys-swapfile swapoff || true
  dphys-swapfile uninstall || true
  systemctl disable --now --quiet dphys-swapfile.service || true
  echo "Swap-Datei abgeschaltet."
else
  echo "Keine Swap-Datei (dphys-swapfile) vorhanden."
fi

# --- 11. summary -------------------------------------------------------------
IP="$(hostname -I | awk '{print $1}')"
printf '\n\033[1m==== Fertig ====\033[0m\n'
echo "Weboberfläche:  http://$(hostname).local   (oder http://${IP:-<IP>})"
if [[ -n "$PASSWORD" ]]; then
  printf 'Passwort:       \033[1m%s\033[0m\n' "$PASSWORD"
  echo "                Bitte jetzt notieren: es wird nur dieses eine Mal angezeigt."
  echo "                Neu setzen: sudo -u $APP_USER FRAME_DATA=$DATA_DIR $APP_DIR/.venv/bin/frame-cli set-password"
fi
if [[ "$REBOOT_NEEDED" == 1 ]]; then
  printf '\n\033[33mNeustart nötig, damit SPI aktiv wird: sudo reboot\033[0m\n'
fi
