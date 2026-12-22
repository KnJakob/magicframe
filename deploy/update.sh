#!/usr/bin/env bash
# Update the frame: pull the latest code, then re-run the (idempotent) setup without apt.
# Run from the checkout:  sudo ./deploy/update.sh
set -euo pipefail
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[[ $EUID -eq 0 ]] || { echo "Bitte mit sudo ausführen: sudo $0" >&2; exit 1; }

owner="$(stat -c %U "$SRC_DIR")"
echo "Hole neuen Code …"
runuser -u "$owner" -- git -C "$SRC_DIR" pull --ff-only

SKIP_APT=1 exec "$SRC_DIR/deploy/setup-pi.sh"
