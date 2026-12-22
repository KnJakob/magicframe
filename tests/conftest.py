import io

import pytest
from PIL import Image

from frame.config import Config


@pytest.fixture
def cfg(tmp_path) -> Config:
    c = Config(data_dir=tmp_path / "data", fake_display=True)
    c.ensure_dirs()
    return c


def jpeg_bytes(size=(1200, 800), color=(200, 120, 40)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()
