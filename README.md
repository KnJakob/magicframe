# Frame

Software for an e-ink photo frame (Raspberry Pi Zero 2 W + Waveshare 7.3" e-Paper HAT (E), 6 colors). Photos are uploaded through a small web interface on the local Wi-Fi, dithered for the display at upload time, and a systemd timer changes the picture at fixed intervals during the day – no cloud, no accounts.

Background and requirements: [PROJECT.md](PROJECT.md).

## Documentation

- [docs/raspberry-pi.md](docs/raspberry-pi.md): install, update, Wi-Fi hotspot, commands
- [docs/development.md](docs/development.md): local development, tests, measuring the panel colors
