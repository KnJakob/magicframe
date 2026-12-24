"""Image pipeline: upload -> original -> 800x480 -> dithered panel image + previews."""

import io
from dataclasses import dataclass

from PIL import Image, ImageEnhance, ImageOps

from frame import palette
from frame.config import HEIGHT, WIDTH

ORIGINAL_MAX = 2000
THUMB_SIZE = (400, 240)

# The panel is pale; boost before dithering. Tweak against the real panel.
SATURATION = 1.3
CONTRAST = 1.1

MAT_COLOR = (255, 255, 255)


def load_upload(data: bytes) -> Image.Image:
    """Decode, apply EXIF rotation, flatten alpha onto white, downscale to ORIGINAL_MAX."""
    img = Image.open(io.BytesIO(data))
    img.draft("RGB", (ORIGINAL_MAX, ORIGINAL_MAX))  # JPEG: decode at reduced size, saves RAM
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or "transparency" in img.info:
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, MAT_COLOR)
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    img = img.convert("RGB")
    img.thumbnail((ORIGINAL_MAX, ORIGINAL_MAX), Image.Resampling.LANCZOS)
    return img


def orientation(img: Image.Image) -> str:
    return "portrait" if img.height > img.width else "landscape"


def resolve_fit(fit_mode: str, img: Image.Image) -> str:
    if fit_mode == "auto":
        return "mat" if orientation(img) == "portrait" else "fill"
    return fit_mode


def compose(img: Image.Image, crop_y: float = 0.5, fit_mode: str = "auto") -> Image.Image:
    """Bring any image to exactly WIDTH x HEIGHT."""
    if resolve_fit(fit_mode, img) == "mat":
        scaled = ImageOps.contain(img, (WIDTH, HEIGHT), Image.Resampling.LANCZOS)
        out = Image.new("RGB", (WIDTH, HEIGHT), MAT_COLOR)
        out.paste(scaled, ((WIDTH - scaled.width) // 2, (HEIGHT - scaled.height) // 2))
        return out
    return ImageOps.fit(img, (WIDTH, HEIGHT), Image.Resampling.LANCZOS, centering=(0.5, crop_y))


def enhance(img: Image.Image) -> Image.Image:
    img = ImageEnhance.Contrast(img).enhance(CONTRAST)
    return ImageEnhance.Color(img).enhance(SATURATION)


def blank() -> Image.Image:
    """All white, as the panel gets it: a P image in the DRIVER palette."""
    img = Image.new("P", (WIDTH, HEIGHT), 1)  # DRIVER index 1 is white
    img.putpalette(palette.flat(palette.DRIVER))
    return img


def dither(img: Image.Image, dither: bool = True) -> Image.Image:
    """Quantize against the MEASURED colors. Returns a P image with indices 0..5."""
    pal = Image.new("P", (1, 1))
    pal.putpalette(palette.flat(palette.MEASURED))
    mode = Image.Dither.FLOYDSTEINBERG if dither else Image.Dither.NONE
    return img.convert("RGB").quantize(palette=pal, dither=mode)


def to_driver(indexed: Image.Image) -> Image.Image:
    """Re-map MEASURED indices to DRIVER indices and colors, so the panel gets them 1:1."""
    table = bytes(palette.MEASURED_TO_DRIVER) + bytes(256 - len(palette.MEASURED_TO_DRIVER))
    out = Image.frombytes("P", indexed.size, indexed.tobytes().translate(table))
    out.putpalette(palette.flat(palette.DRIVER))
    return out


def to_preview(driver_img: Image.Image) -> Image.Image:
    """Render a DRIVER-palette image in MEASURED colors, i.e. how it looks on the panel."""
    colors = list(palette.DRIVER)
    for m, d in enumerate(palette.MEASURED_TO_DRIVER):
        colors[d] = palette.MEASURED[m]
    out = driver_img.copy()
    out.putpalette(palette.flat(colors))
    return out.convert("RGB")


@dataclass
class Rendered:
    display: Image.Image  # P, DRIVER palette
    preview: Image.Image  # RGB, MEASURED colors
    thumb: Image.Image  # RGB, composed photo before dithering


def render(original: Image.Image, crop_y: float, fit_mode: str) -> Rendered:
    composed = compose(original, crop_y, fit_mode)
    display = to_driver(dither(enhance(composed)))
    thumb = composed.copy()
    thumb.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
    return Rendered(display=display, preview=to_preview(display), thumb=thumb)
