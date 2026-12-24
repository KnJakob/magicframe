"""Paths and settings that come from the environment."""

import os
from dataclasses import dataclass
from pathlib import Path

WIDTH, HEIGHT = 800, 480

# Waveshare: "the refresh interval be at least 180s, and refresh at least once every 24 hours."
MIN_REFRESH_GAP_S = 180

DEFAULT_SETTINGS = {
    "interval_minutes": "120",
    "quiet_start": "22:00",
    "quiet_end": "08:00",
}


@dataclass(frozen=True)
class Config:
    data_dir: Path
    fake_display: bool = False
    port: int = 8080
    max_upload_mb: int = 40
    remote_code: int = 133857  # the 433 MHz code of the remote button

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            data_dir=Path(os.environ.get("FRAME_DATA", "/var/lib/frame")).resolve(),
            fake_display=os.environ.get("FRAME_FAKE_DISPLAY") == "1",
            port=int(os.environ.get("FRAME_PORT", "8080")),
            max_upload_mb=int(os.environ.get("FRAME_MAX_UPLOAD_MB", "40")),
            remote_code=int(os.environ.get("FRAME_REMOTE_CODE", "133857")),
        )

    @property
    def db_path(self) -> Path:
        return self.data_dir / "frame.db"

    @property
    def lock_path(self) -> Path:
        return self.data_dir / "display.lock"

    @property
    def fake_display_path(self) -> Path:
        return self.data_dir / "fake_display.png"

    def ensure_dirs(self) -> None:
        for sub in ("incoming", "originals", "display", "previews", "thumbs"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)
