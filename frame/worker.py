"""Background thread that turns uploads into display-ready files, one at a time."""

import logging
import queue
import threading

from PIL import Image

from frame import db, imaging, store
from frame.config import Config

log = logging.getLogger(__name__)


def process(cfg: Config, image_id: str) -> None:
    """Create original (from the raw upload, once) and all derived files."""
    with db.connect(cfg) as conn:
        row = db.get_image(conn, image_id)
    if row is None:
        return  # deleted meanwhile
    try:
        original_path = store.path(cfg, "originals", image_id)
        incoming = store.path(cfg, "incoming", image_id)
        if not original_path.exists():
            original = imaging.load_upload(incoming.read_bytes())
            store.save_image(original_path, original, format="JPEG", quality=92)
            incoming.unlink(missing_ok=True)
        with Image.open(original_path) as f:
            original = f.convert("RGB")
        out = imaging.render(original, row["crop_y"], row["fit_mode"])
        store.save_image(store.path(cfg, "display", image_id), out.display, format="PNG")
        store.save_image(
            store.path(cfg, "previews", image_id), out.preview, format="JPEG", quality=90
        )
        store.save_image(store.path(cfg, "thumbs", image_id), out.thumb, format="JPEG", quality=85)
        status = "ready"
    except Exception:
        log.exception("processing %s failed", image_id)
        status, original = "failed", None
    with db.connect(cfg) as conn:
        if original is not None:
            cur = conn.execute(
                "UPDATE images SET status = ?, width = ?, height = ?, orientation = ? WHERE id = ?",
                (status, original.width, original.height, imaging.orientation(original), image_id),
            )
        else:
            cur = conn.execute("UPDATE images SET status = ? WHERE id = ?", (status, image_id))
        deleted_meanwhile = cur.rowcount == 0
    if deleted_meanwhile:
        store.delete(cfg, image_id)


class Worker:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.queue: queue.Queue[str] = queue.Queue()
        self.thread = threading.Thread(target=self._run, name="worker", daemon=True)

    def start(self) -> None:
        self.thread.start()
        with db.connect(self.cfg) as conn:  # resume work interrupted by a restart
            for row in conn.execute("SELECT id FROM images WHERE status = 'processing'"):
                self.submit(row[0])

    def submit(self, image_id: str) -> None:
        self.queue.put(image_id)

    def join(self) -> None:
        self.queue.join()

    def _run(self) -> None:
        while True:
            image_id = self.queue.get()
            try:
                process(self.cfg, image_id)
            except Exception:
                log.exception("worker crashed on %s", image_id)
            finally:
                self.queue.task_done()
