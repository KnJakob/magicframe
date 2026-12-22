# Frame

Software for an e-ink photo frame (Raspberry Pi Zero 2 W + Waveshare 7.3" e-Paper HAT (E), 6 colors). Photos are uploaded through a small web interface on the local Wi-Fi, dithered for the display at upload time, and a systemd timer changes the picture at fixed intervals during the day – no cloud, no accounts.

Background and requirements: see [PROJECT.md](PROJECT.md).

## Local development

```sh
export FRAME_DATA=./data FRAME_FAKE_DISPLAY=1
uv run frame-cli set-password
uv run frame-web          # http://localhost:8080
uv run frame-show         # one timer run; the "panel" is data/fake_display.png
uv run pytest && uv run ruff check
```

## Installing on the Pi

1. **Flash the SD card** with Raspberry Pi Imager: *Raspberry Pi OS Lite (64-bit)*. In the
   settings, set a hostname (the frame will be reachable as `http://<hostname>.local`), a user,
   Wi-Fi, SSH and the **time zone** (quiet hours depend on it).
2. Plug the e-paper HAT onto the Pi, insert the card, power on, wait a minute.
3. Log in and fetch the code:
   ```sh
   ssh <user>@<hostname>.local
   sudo apt-get install -y git
   git clone <repository-url> ~/frame
   ```
4. Run the setup (takes a few minutes the first time):
   ```sh
   cd ~/frame
   sudo ./deploy/setup-pi.sh
   ```
   At the end it prints the web address and a generated password. **Write the password down**:
   it is shown only once. If it says so, reboot (`sudo reboot`) so SPI becomes active.
5. Open `http://<hostname>.local` on a phone in the same Wi-Fi. Until photos are uploaded the
   frame shows that address and a QR code.

The setup only copies files that are tracked by git, so commit changes before running it.

### What the setup does

- installs `python3-spidev`, `python3-lgpio`, `python3-gpiozero` (needed by Waveshare's driver)
  and `avahi-daemon` via apt, and `uv` to `/usr/local/bin`
- enables SPI; leaves the hostname as set in the Imager
- creates the system user `frame` (no login, no sudo; groups `spi`, `gpio`), copies the code to
  `/opt/frame` (owned by root) and keeps data in `/var/lib/frame`
- creates `/opt/frame/.venv` on the system Python with access to the apt packages
- sets a random password if none is set yet
- installs `frame-web.service` (web interface on port 80) and `frame-show.timer` (every quarter
  hour and one minute after boot; `frame-show` decides itself whether a new picture is due)
- keeps the journal in RAM only and turns off the swap file to reduce SD card wear

### Updating

```sh
cd ~/frame
sudo ./deploy/update.sh      # git pull, then the setup again (without apt)
```

### Useful commands

```sh
systemctl status frame-web
systemctl list-timers frame-show.timer
journalctl -u frame-web -u frame-show -n 50
sudo -u frame FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/frame-cli status
sudo -u frame FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/frame-cli set-password
```

### Later option: read-only root file system

`sudo raspi-config nonint enable_overlayfs` makes the SD card read-only and the frame immune to
corruption on power loss, but every update then needs the overlay switched off and a reboot.
Photos and settings live in `/var/lib/frame` and would need a separate writable partition.
Not enabled for now.
