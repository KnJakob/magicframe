# Development

## Run locally

```sh
export FRAME_DATA=./data FRAME_FAKE_DISPLAY=1
uv run frame-cli set-password
uv run frame-web          # http://localhost:8080
uv run frame-show         # one timer run; the "panel" is data/fake_display.png
uv run pytest && uv run ruff check
```

## Measuring the panel colors

`MEASURED` in `frame/palette.py` holds the colors that the panel really shows. The dithering uses them. The web preview uses them too.

1. Draw the test pattern on the frame. It shows the six colors in a 3 x 2 grid:
   ```sh
   sudo -u frame sh -c 'cd /var/lib/frame && FRAME_DATA=/var/lib/frame /opt/frame/.venv/bin/python -m frame.calibrate show'
   ```
   The `cd` must run as the user `frame`: only that user can enter `/var/lib/frame`. The GPIO library writes files into the working directory, and the user `frame` can write only there.
   The command waits for the minimum gap of 180 s between two refreshes. Then the timer shows the next photo.
2. Photograph the panel in daylight, straight from the front, without flash. Lock the white balance if the phone allows it. Crop the photo to the screen.
3. On your computer:
   ```sh
   uv run python -m frame.calibrate measure photo.jpg
   ```
4. Copy the printed list into `MEASURED`. Do not change `DRIVER` or `MEASURED_TO_DRIVER`.
5. Copy the code to the frame, run the setup, then run `frame-cli reprocess-all` on the frame.
