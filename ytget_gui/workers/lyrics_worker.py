# File: ytget_gui/workers/lyrics_worker.py
"""Lyrics fetch worker — a thin Qt shell around ytget_gui.lyrics_core.

The engine itself is Qt-free and testable; this QObject just runs it on a
QThread (started by the Lyrics tool dialog) and marshals log lines,
progress and completion back onto the GUI thread via queued signals.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, Signal

from ytget_gui.lyrics_core import FetchConfig, run_fetch
from ytget_gui.styles import AppStyles

log = logging.getLogger(__name__)


class LyricsFetchWorker(QObject):
    # (text, colour) — mirrors CoverCropWorker's logging contract.
    log = Signal(str, str)
    progress = Signal(int, int)  # processed, total
    # Live counters after every completed file:
    # (total, found, not_found, skipped, tag_errors, errors)
    counts = Signal(int, int, int, int, int, int)
    finished = Signal()

    def __init__(self, cfg: FetchConfig, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.cfg = cfg
        self._stop = threading.Event()
        self._stats = None
        self._results = []

    def cancel(self) -> None:
        """Stop after the in-flight lookups; reports still get written."""
        self._stop.set()

    @property
    def stats(self):
        return self._stats

    @property
    def results(self):
        return self._results

    # ------------------------------------------------------------------

    def run(self) -> None:
        colour = AppStyles.TEXT_COLOR
        try:
            self._stats, self._results = run_fetch(
                self.cfg,
                log=lambda text: self.log.emit(text, colour),
                progress=lambda done, total: self.progress.emit(done, total),
                stop=self._stop,
                on_stats=lambda s: self.counts.emit(
                    s.total, s.found, s.not_found, s.skipped,
                    s.metadata_error, s.error,
                ),
            )
        except Exception as exc:  # noqa: BLE001 - must always emit finished()
            log.exception("Lyrics fetch crashed")
            self.log.emit(f"💥 Lyrics fetch failed: {exc}", AppStyles.ERROR_COLOR)
        finally:
            self.finished.emit()


def syncedlyrics_available() -> bool:
    """True when the syncedlyrics package can be imported."""
    try:
        import syncedlyrics  # noqa: F401
        return True
    except ImportError:
        return False


def syncedlyrics_version() -> Optional[str]:
    try:
        from importlib.metadata import version
        return version("syncedlyrics")
    except Exception:  # noqa: BLE001 - optional metadata
        return None


def default_music_dir(downloads_dir: Path) -> Path:
    """Where the dialog points itself before any setting exists."""
    p = Path(downloads_dir)
    return p if p.is_dir() else Path.home()
