# PROJECT.md – E-ink photo frame "Analog"

> Overview for a coding agent. As of 2026-12-19. **Hard deadline: evening of 2026-12-23.**

## What this is about

We are building a picture frame with a color e-ink display for someone who shoots a lot of analog film (about 300 pictures per trip, all already digitized). The frame shows the photos and changes the picture on its own. Pictures are uploaded through a simple web interface that runs directly on the frame.

Goals:
- It should look like a matte photo print: no glow, no visible tangle of cables.
- The user is **not a tinkerer**. Using and running it must require no maintenance. They should never have to SSH into the device.
- The device must run **independently of any other infrastructure**: no self-hosted server, no cloud, no subscription.

## Hardware (ordered 2026-12-16 from BerryBase)

| Part | Details |
|---|---|
| Waveshare 7.3inch e-Paper HAT (E) | E Ink Spectra 6, 800 × 480 px, 6 colors, SPI, driver HAT in Pi form factor, active area 160 × 96 mm |
| Raspberry Pi Zero 2 WH | Header already soldered, the HAT plugs on directly |
| microSD, Class 10 / UHS-I | Raspberry Pi OS Lite (64-bit) |
| Power supply | Micro-USB, 5 V (an old phone charger is enough) |
| Frame | Deep IKEA frame (SANNAHED or similar) with a hand-cut passe-partout, opening approx. 15.5 × 9 cm |

An ESP32 was part of an earlier plan but has been **dropped**. There is no ESP code.

### Display facts that drive the design
- A **full refresh takes about 12–20 s** and flickers visibly. There is no partial refresh.
- Colors on the display are much duller than on a monitor. The palette: black, white, yellow, red, blue, green. Photos must be dithered.
- Waveshare specifies a minimum interval between two refreshes (about 180 s) and recommends putting the display to sleep after drawing. **Check the Waveshare wiki and follow it:** https://www.waveshare.com/wiki/7.3inch_e-Paper_HAT_(E)
- The image stays visible without power.

### GPIO (default HAT pinout, double-check against the wiki)
SPI0: DIN = MOSI (GPIO10), CLK = SCLK (GPIO11), CS = CE0 (GPIO8). Plus DC = GPIO25, RST = GPIO17, BUSY = GPIO24 and, on newer HAT revisions, PWR = GPIO18. SPI must be enabled (`raspi-config` or `dtparam=spi=on`).

## Behavior (requirements)

1. **Change the picture every 2 hours**, daytime only. **Quiet hours roughly 22:00–08:00** (configurable). During quiet hours the last picture stays up and there is no flicker.
2. Order: random, but without repeats until every picture has been shown once (shuffle bag). Newly uploaded pictures are preferred as the next ones.
3. **Upload web interface** on the local Wi-Fi, easy to use on a phone:
   - upload several pictures at once (JPEG, PNG; HEIC would be nice)
   - gallery with a preview of how the picture looks **on the e-ink** (dithered)
   - delete pictures, "show now", choose the crop (at least top/center/bottom)
   - settings: interval and quiet hours
   - protection: a simple password or token, not an open network tool
4. **Robust:** starts on its own after a power cut and shows a picture again. The file system must survive power cuts (write little, possibly overlayfs or logs in RAM). No data may be lost.
5. **Without pictures** the display shows a start screen with the upload address (e.g. `http://<hostname>.local`) and ideally a QR code.

## Image processing

- Apply EXIF rotation and crop the image to 800 × 480 (5:3). Analog scans are usually 3:2, so a little gets cropped. Portrait pictures: **open decision**, see below.
- Boost contrast and saturation a bit before dithering, because the panel is pale.
- **Floyd–Steinberg dithering** to the 6 colors. Quantize against the *measured* display colors, not pure RGB, otherwise the result looks wrong. The error is clamped per pixel so that no color banding appears. The output is a palette image in the *driver* colors, as `epd7in3e` expects them.
- Preprocessing happens **at upload time, not at display time**. Stored are the original (downscaled to about 2000 px max), the finished dithered image and a preview. The Zero 2 is slow and dithering in pure Python takes too long: use numpy, Pillow (`quantize` with a custom palette and dithering) or a small C extension.

## Suggested software architecture

- **Python 3**, a small web app (Flask or FastAPI) and a display job. No heavy dependencies, no Docker (the Zero has 512 MB RAM).
- Display driver: Waveshare's `waveshare_epd` (`epd7in3e.py`) from `waveshare/e-Paper`, or a lean custom driver using `spidev` and `gpiozero`/`lgpio`. Call `epd.sleep()` after every draw.
- Flow: a **systemd timer** (e.g. every full hour) starts `show_next`. The script checks interval and quiet hours itself. The web app runs as its own systemd service. A lock (`flock`) prevents the timer and "show now" from drawing at the same time.
- Data under `/var/lib/frame/` (or `~/frame/data`): `originals/`, `display/` (finished 800×480 images), `previews/` and `state.json` (shuffle bag, last shown, settings).
- mDNS via avahi so that `<hostname>.local` works (the hostname is set when flashing the SD card).

Possible repo structure:
```
rahmen/
  app/            # web app (routes, templates, static files)
  rahmen/
    imaging.py    # crop, color adjustment, dithering, preview
    display.py    # display control, lock, sleep
    scheduler.py  # interval, quiet hours, shuffle bag
    store.py      # files and state.json
  bin/show_next   # entry point for the timer
  deploy/         # systemd units, install.sh
  tests/          # mainly imaging and scheduler, runnable without hardware
```
**Important:** Everything except `display.py` must be testable without a display on a normal computer. For that there is a fake display that writes PNG files.

## Network

- The frame goes into a Wi-Fi network whose credentials are not known when the software is set up. So we need **Wi-Fi setup without a keyboard**: if the Zero finds no known network, it opens its own hotspot with a captive portal (e.g. *comitup* or *balena wifi-connect*). Meanwhile the display shows instructions and the hotspot name. → Pick a solution.
- **Optional:** Tailscale on the Zero for remote help. Low priority, and only if the user agrees.

## Milestones

1. **Hardware works:** OS installed, SPI on, the Waveshare example shows a test image. *(Sat 12-19)*
2. **Pipeline:** image in, result on the display, dithering looks good. Preview matches the display.
3. **Web app:** upload, gallery, delete, "show now", password.
4. **Automation:** timer, quiet hours, shuffle, autostart, start screen with QR code.
5. **Ready for use:** Wi-Fi setup via hotspot, power-cut test, `install.sh` sets everything up on a fresh SD card. *(by 12-22)*
6. Build the frame, long-running test. *(12-23)*

## Open decisions

- **Portrait pictures:** crop, two pictures side by side, or with a border (white or blurred extension)?
- Wi-Fi setup: comitup or wifi-connect.
- Hang it in landscape only, or also portrait (then rotate the image)?
- Later: IR remote for "next picture" (the GPIOs are covered by the HAT, so connect via a cable or solder from below).

## What you (the agent) must not do

- No cloud services, no accounts, no telemetry.
- Don't refresh the display more often than necessary, and respect Waveshare's minimum interval.
- No features that need regular maintenance. Prefer fewer features that work reliably.
