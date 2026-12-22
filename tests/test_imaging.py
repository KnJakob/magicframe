import io

from PIL import Image

from frame import imaging, palette
from frame.display import pack

USED = set(palette.MEASURED_TO_DRIVER)


def gradient(size) -> Image.Image:
    w, h = size
    r = Image.linear_gradient("L").resize(size)
    g = Image.linear_gradient("L").rotate(90).resize(size)
    b = Image.radial_gradient("L").resize(size)
    return Image.merge("RGB", (r, g, b))


def test_landscape_render_sizes_and_driver_indices():
    out = imaging.render(gradient((1500, 1000)), 0.5, "auto")
    assert out.display.size == (800, 480) and out.display.mode == "P"
    assert set(out.display.tobytes()) <= USED
    assert 4 not in set(out.display.tobytes())  # unused driver slot
    assert out.display.getpalette()[: 7 * 3] == palette.flat(palette.DRIVER)
    assert out.preview.size == (800, 480) and out.preview.mode == "RGB"
    assert out.thumb.size == imaging.THUMB_SIZE
    assert len(pack(out.display)) == 800 * 480 // 2


def test_preview_uses_measured_colors():
    out = imaging.render(gradient((800, 480)), 0.5, "fill")
    assert {c for _, c in out.preview.getcolors(1 << 20)} <= set(palette.MEASURED)


def test_portrait_auto_gets_white_mat():
    img = Image.new("RGB", (600, 900), (0, 0, 0))
    composed = imaging.compose(img, 0.5, "auto")
    assert composed.size == (800, 480)
    assert composed.getpixel((5, 240)) == imaging.MAT_COLOR  # left border
    assert composed.getpixel((400, 240)) == (0, 0, 0)  # photo in the middle


def test_portrait_fill_has_no_mat():
    composed = imaging.compose(Image.new("RGB", (600, 900), (0, 0, 0)), 0.5, "fill")
    assert composed.getpixel((5, 240)) == (0, 0, 0)


def test_crop_y_selects_top_or_bottom():
    img = Image.new("RGB", (1000, 1000), (255, 0, 0))
    img.paste((0, 0, 255), (0, 500, 1000, 1000))  # bottom half blue
    top = imaging.compose(img, 0.0, "fill")
    bottom = imaging.compose(img, 1.0, "fill")
    assert top.getpixel((400, 10)) == (255, 0, 0)
    assert bottom.getpixel((400, 470)) == (0, 0, 255)


def test_load_upload_applies_exif_rotation_and_downscales():
    img = Image.new("RGB", (4000, 3000), (10, 20, 30))
    exif = Image.Exif()
    exif[0x0112] = 6  # rotate 90° on display
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    out = imaging.load_upload(buf.getvalue())
    assert out.mode == "RGB"
    assert max(out.size) <= imaging.ORIGINAL_MAX
    assert out.height > out.width


def test_load_upload_flattens_transparency_onto_white():
    buf = io.BytesIO()
    Image.new("RGBA", (100, 60), (0, 0, 0, 0)).save(buf, format="PNG")
    assert imaging.load_upload(buf.getvalue()).getpixel((50, 30)) == (255, 255, 255)
