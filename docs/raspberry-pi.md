# Raspberry Pi

## Install

1. Flash *Raspberry Pi OS Lite (64-bit)* with Raspberry Pi Imager. Set a hostname, a user, SSH and the **time zone** (quiet hours depend on it). Wi-Fi is optional: the frame can also get it through its hotspot (see [Wi-Fi setup](#wi-fi-setup)).
2. Plug the HAT onto the Pi, insert the card, power on, wait a minute.
3. On the Pi:
   ```sh
   ssh <user>@<hostname>.local
   sudo apt-get install -y git
   git clone <repository-url> ~/frame
   cd ~/frame && sudo ./deploy/setup-pi.sh
   ```
   The first run takes a few minutes.
4. Write down the password that the setup prints. It is shown only once. Reboot (`sudo reboot`) if the setup asks for it, so SPI becomes active.
5. Open `http://<hostname>.local` on a phone in the same Wi-Fi. Until photos are uploaded, the frame shows that address and a QR code.

The setup only copies files that are tracked by git. Commit changes before you run it.

## Update

```sh
cd ~/frame
sudo ./deploy/update.sh      # git pull, then the setup again (without apt)
```

## What the setup does

`deploy/setup-pi.sh` is safe to run again.

- installs `python3-spidev`, `python3-lgpio`, `python3-gpiozero` (needed by Waveshare's driver), `avahi-daemon` and `comitup` via apt, and `uv` to `/usr/local/bin`
- enables SPI and leaves the hostname as set in the Imager
- creates the system user `frame` (no login, no sudo; groups `spi`, `gpio`), copies the code to `/opt/frame` (owned by root) and keeps data in `/var/lib/frame`
- creates `/opt/frame/.venv` on the system Python with access to the apt packages
- sets a random password if none is set yet
- installs `frame-web.service` (web interface on port 80) and `frame-show.timer` (every quarter hour and one minute after boot; `frame-show` decides itself whether a new picture is due)
- writes `/etc/comitup.conf` from `deploy/comitup.conf`. `comitup` starts `frame-web` when the frame is on Wi-Fi, so `frame-web` is **disabled** in systemd on purpose
- keeps the journal in RAM only and turns off the swap file to reduce SD card wear

## Wi-Fi setup

The frame does not need to know the Wi-Fi in advance. `comitup` manages the connection.

- If the frame knows a network in range, it joins it. `frame-web` runs.
- If it knows none, it opens the open hotspot `frame-<nnn>`. The number is fixed for each frame. Read it with `nmcli -t -f NAME con show | grep ^frame-`: the connection name is `frame-<nnn>-0000`.
- On a phone: join the hotspot. The setup page opens by itself. If not, open `http://10.41.0.1`. Choose the Wi-Fi and enter its password. The hotspot then stops and the frame joins that Wi-Fi.
- While the hotspot is up, `frame-web` is stopped. Both use port 80.

The panel does **not** show the hotspot name. Give the frame a card with these steps and the hotspot name.

The hotspot is open: the Wi-Fi password goes without encryption between phone and frame. Set `ap_password` in `deploy/comitup.conf` to change this, and put the password on the card too.

To test it, delete the saved network and restart `comitup`. The SSH connection drops. A frame without Ethernet is not reachable until you finish the setup on the phone:

```sh
sudo nmcli con delete <name of the Wi-Fi connection>
sudo systemctl restart comitup
```

## Remote control

`frame-remote.service` reads a 433 MHz remote on GPIO27. Wiring: [hardware/pi-zero-433.md](../hardware/pi-zero-433.md). The code of the button is `133857`. Set `FRAME_REMOTE_CODE` to use another code.

- **One click:** show the next picture.
- **Double click:** turn the panel off (blank white). A double click while it is off turns it on again and shows the next picture. A single click while it is off does nothing.
- The panel must not refresh more often than every 180 s. A click inside that time is ignored, not queued. Presses while the panel draws are ignored too.
- While the panel is off, the timer does not draw. It turns the panel on again when the quiet hours end, the next morning at 08:00 with the default settings. The web interface "show now" turns it on at any time.

Run it by hand to see the codes and actions in the log:

```sh
sudo systemctl stop frame-remote
sudo -u frame sh -c 'cd /var/lib/frame && FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/frame-remote'
```

## Useful commands

```sh
systemctl status frame-web
systemctl list-timers frame-show.timer
journalctl -u frame-web -u frame-show -u comitup -n 50
sudo -u frame FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/frame-cli status
sudo -u frame FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/frame-cli set-password
```

## Later option: read-only root file system

`sudo raspi-config nonint enable_overlayfs` makes the SD card read-only and the frame immune to corruption on power loss, but every update then needs the overlay switched off and a reboot. Photos and settings live in `/var/lib/frame` and would need a separate writable partition. Not enabled for now.
