"""Image files on disk."""

import hashlib
import os
import tempfile
from pathlib import Path

from PIL import Image

from frame.config import Config

KINDS = {
    "incoming": "",  # raw upload, removed once the original is written
    "originals": ".jpg",
    "display": ".png",
    "previews": ".jpg",
    "thumbs": ".jpg",
}


def image_id(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def path(cfg: Config, kind: str, image_id: str) -> Path:
    return cfg.data_dir / kind / f"{image_id}{KINDS[kind]}"


def atomic_write(target: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def save_image(target: Path, img: Image.Image, **save_args) -> None:
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=target.suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            img.save(f, **save_args)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def delete(cfg: Config, image_id: str) -> None:
    for kind in KINDS:
        path(cfg, kind, image_id).unlink(missing_ok=True)
