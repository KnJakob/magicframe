"""Screens shown when there are no photos yet."""

import socket

import qrcode
from PIL import Image, ImageDraw, ImageFont

from frame import imaging
from frame.config import HEIGHT, WIDTH, Config


def local_ip() -> str | None:
    """The LAN address. connect() on UDP sends nothing, it only picks a route."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return None


def _port_suffix(cfg: Config) -> str:
    return "" if cfg.port == 80 else f":{cfg.port}"


def hostname_url(cfg: Config) -> str:
    return f"http://{socket.gethostname()}.local{_port_suffix(cfg)}"


def ip_url(cfg: Config) -> str | None:
    ip = local_ip()
    return f"http://{ip}{_port_suffix(cfg)}" if ip else None


def render_welcome(cfg: Config) -> Image.Image:
    """RGB welcome screen with upload address and QR code."""
    url, alt = hostname_url(cfg), ip_url(cfg)
    img = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default

    qr = qrcode.QRCode(border=0)
    qr.add_data(url)
    qr.make(fit=True)
    qr.box_size = 280 // qr.modules_count  # whole pixels per module keep it crisp
    code = qr.make_image(fill_color="black", back_color="white").get_image().convert("RGB")
    img.paste(code, (WIDTH - code.width - 60, (HEIGHT - code.height) // 2))

    x, y = 60, 120
    draw.text((x, y), "Fotos hochladen unter", fill="black", font=font(size=30))
    draw.text((x, y + 50), url.removeprefix("http://"), fill="black", font=font(size=34))
    if alt:
        draw.text((x, y + 110), f"oder {alt}", fill="black", font=font(size=22))
    draw.text(
        (x, y + 190),
        "Handy mit demselben WLAN verbinden\nund den Code scannen.",
        fill="black",
        font=font(size=20),
        spacing=8,
    )
    return img


def welcome_display_image(cfg: Config) -> Image.Image:
    # Threshold first: anti-aliased grey would otherwise snap to blue or green.
    bw = render_welcome(cfg).convert("L").point(lambda v: 255 if v > 128 else 0)
    return imaging.to_driver(imaging.dither(bw.convert("RGB"), dither=False))
