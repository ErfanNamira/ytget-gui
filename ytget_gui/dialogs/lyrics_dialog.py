# File: ytget_gui/dialogs/lyrics_dialog.py
"""The Lyrics tool — Tools › Fetch Synchronized Lyrics.

A standalone, modeless dialog that embeds the get_lyrics engine: pick a
music folder, tune the search, watch live counters, a progress bar and
a terminal-style log, stop any time. Settings persist in config.json
under "LYRICS" so the tool reopens exactly as it was left.

The dialog never blocks the main window: the fetch runs on its own
QThread (see workers/lyrics_worker.py) and the dialog can be left open
in the corner while the queue keeps downloading.
"""

from __future__ import annotations

import html
import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QGuiApplication, QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ytget_gui.dialogs import common as ui
from ytget_gui.lyrics_core import FetchConfig
from ytget_gui.lyrics_settings import (
    DEFAULT_LYRICS_EXTENSIONS,
    MAX_LYRICS_RETRIES,
    MAX_LYRICS_WORKERS,
    MAX_MIN_INTERVAL_S,
    MAX_RETRY_DELAY_S,
    LyricsSettings,
)
from ytget_gui.settings import AppSettings
from ytget_gui.styles import AppStyles, Palette as P

log = logging.getLogger(__name__)

_LOG_LINE_CAP = 4000

# Presentation-layer stylesheet for this dialog only. It layers on top of
# the shared dialogs/common.py sheet: the shared sheet styles the generic
# cards, inputs and checkboxes; this one styles the pieces unique to the
# Lyrics tool (terminal log, accent/danger buttons, progress bar, chips).
_LYRICS_QSS = f"""
/* Terminal-style log ------------------------------------------------- */
QTextEdit#lyricsLog {{
    background: {P.LOG_BG};
    color: rgba(226, 232, 240, 185);
    font-family: {P.MONO_FONTS};
    font-size: 12px;
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 10px;
    padding: 8px 10px;
    selection-background-color: {P.ACCENT};
    selection-color: {P.WINDOW_BG};
}}

/* Buttons ------------------------------------------------------------ */
QPushButton#primaryButton {{
    background: {P.ACCENT_GRADIENT};
    color: {P.WINDOW_BG};
    border: 1px solid rgba(0, 217, 255, 110);
    border-radius: 9px;
    padding: 8px 26px;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.4px;
}}
QPushButton#primaryButton:hover {{ background: {P.ACCENT_GRADIENT_HOVER}; }}
QPushButton#primaryButton:pressed {{ background: rgba(0, 217, 255, 170); }}
QPushButton#primaryButton:disabled {{
    background: rgba(148, 163, 184, 12);
    color: rgba(148, 163, 184, 95);
    border: 1px solid rgba(148, 163, 184, 22);
}}

QPushButton#dangerButton {{
    background: rgba(248, 113, 113, 16);
    color: {P.ERROR};
    border: 1px solid rgba(248, 113, 113, 60);
    border-radius: 9px;
    padding: 8px 18px;
    font-weight: 600;
}}
QPushButton#dangerButton:hover:enabled {{
    color: #FECACA;
    background: rgba(248, 113, 113, 34);
    border: 1px solid rgba(248, 113, 113, 95);
}}
QPushButton#dangerButton:pressed:enabled {{ background: rgba(248, 113, 113, 52); }}
QPushButton#dangerButton:disabled {{
    color: rgba(148, 163, 184, 55);
    background: rgba(148, 163, 184, 10);
    border: 1px solid rgba(148, 163, 184, 18);
}}

QPushButton#toolButton {{
    background: {P.GLASS_BG};
    color: {P.TEXT_MUTED};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 7px;
    padding: 3px 12px;
    font-size: 11px;
}}
QPushButton#toolButton:hover {{
    color: {P.TEXT};
    background: {P.GLASS_BG_HOVER};
    border: 1px solid {P.GLASS_BORDER_HOVER};
}}
QPushButton#toolButton:pressed {{ background: rgba(148, 163, 184, 40); }}

/* Spin buttons — flat triangles so they match the combos. */
QSpinBox#spin::up-button, QSpinBox#spin::down-button {{
    background: transparent;
    border: none;
    width: 20px;
}}
QSpinBox#spin::up-button:hover, QSpinBox#spin::down-button:hover {{
    background: rgba(148, 163, 184, 25);
    border-radius: 5px;
}}
QSpinBox#spin::up-arrow {{
    width: 0; height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-bottom: 6px solid rgba(226, 232, 240, 195);
}}
QSpinBox#spin::down-arrow {{
    width: 0; height: 0;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid rgba(226, 232, 240, 195);
}}

/* Progress bar -------------------------------------------------------- */
QProgressBar#lyricsProgress {{
    background: rgba(148, 163, 184, 45);
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 7px;
    min-height: 14px;
    max-height: 14px;
    text-align: center;
    color: {P.TEXT};
    font-size: 10px;
    font-weight: 700;
}}
QProgressBar#lyricsProgress::chunk {{
    background: {P.PROGRESS_GRADIENT};
    border-radius: 6px;
}}

/* Chips --------------------------------------------------------------- */
QLabel#percentChip {{
    background: {P.ACCENT_SOFT_BG};
    color: {P.ACCENT};
    border: 1px solid {P.ACCENT_SOFT_BORDER};
    border-radius: 7px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#statChip {{
    background: {P.GLASS_BG};
    color: {P.TEXT_MUTED};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 7px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#statChip[kind="found"] {{
    background: rgba(52, 211, 153, 22);
    color: {P.SUCCESS};
    border: 1px solid rgba(52, 211, 153, 55);
}}
QLabel#statChip[kind="missed"] {{
    background: rgba(251, 191, 36, 18);
    color: {P.WARNING};
    border: 1px solid rgba(251, 191, 36, 48);
}}
QLabel#statChip[kind="skipped"] {{
    background: rgba(125, 177, 255, 18);
    color: {P.INFO};
    border: 1px solid rgba(125, 177, 255, 48);
}}
QLabel#statChip[kind="errors"] {{
    background: rgba(248, 113, 113, 18);
    color: {P.ERROR};
    border: 1px solid rgba(248, 113, 113, 52);
}}
QLabel#depChip {{
    border-radius: 7px;
    padding: 2px 10px;
    font-size: 11px;
    font-weight: 700;
}}
QLabel#depChip[ok="true"] {{
    background: rgba(52, 211, 153, 22);
    color: {P.SUCCESS};
    border: 1px solid rgba(52, 211, 153, 55);
}}
QLabel#depChip[ok="false"] {{
    background: rgba(248, 113, 113, 18);
    color: {P.ERROR};
    border: 1px solid rgba(248, 113, 113, 52);
}}
"""


class LyricsToolDialog(QDialog):
    def __init__(self, settings: AppSettings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Fetch Synchronized Lyrics")
        self.setStyleSheet(ui.dialog_qss() + _LYRICS_QSS)
        self.setModal(False)
        self.setMinimumSize(720, 660)

        self.app_settings = settings
        self.lyrics: LyricsSettings = settings.LYRICS

        self._thread: Optional[QThread] = None
        self._worker = None
        self._running = False
        # Set when the user closed the dialog mid-run: the fetch is stopped,
        # the dialog hides, and the actual close (and Qt deletion, because the
        # dialog uses WA_DeleteOnClose) is deferred until the worker thread
        # has finished -- destroying a running QThread is a fatal Qt abort.
        self._closing = False

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 14)
        root.setSpacing(10)

        root.addWidget(self._build_header())
        root.addWidget(ui.divider())

        body = QHBoxLayout()
        body.setSpacing(10)
        root.addLayout(body, 1)

        # Left column: options (scrollable so nothing clips at min height).
        # Right column: progress + live counters + log.
        options = QVBoxLayout()
        options.setSpacing(8)
        options.addWidget(self._build_folder_card())
        options.addWidget(self._build_search_card())
        options.addWidget(self._build_network_card())
        options.addStretch(1)
        options_holder = QWidget()
        options_holder.setLayout(options)
        body.addWidget(ui.wrap_scroll(options_holder), 3)

        run = QVBoxLayout()
        run.setSpacing(8)
        run.addWidget(self._build_run_card(), 1)
        body.addLayout(run, 4)

        root.addWidget(self._build_buttons())

        self._load_settings()
        self._check_dependencies()

    # ==================================================================
    # UI
    # ==================================================================

    def _build_header(self) -> QWidget:
        header = QWidget()
        layout = QHBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        brand = QLabel("🎵")
        brand.setObjectName("brandIcon")
        brand.setFixedSize(40, 40)
        brand.setAlignment(Qt.AlignCenter)
        layout.addWidget(brand)

        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("Synchronized Lyrics")
        title.setObjectName("dlgTitle")
        subtitle = QLabel(
            "Scans a music folder, reads each track's artist/title tags and "
            "fetches time-synced .lrc lyrics for it."
        )
        subtitle.setObjectName("dlgSubtitle")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        layout.addLayout(titles, 1)

        # Dependency state lives in the header where it cannot be missed,
        # instead of only being buried in the log.
        self.dep_chip = QLabel("syncedlyrics ✓")
        self.dep_chip.setObjectName("depChip")
        self.dep_chip.setProperty("ok", True)
        layout.addWidget(self.dep_chip)

        return header

    def _wrap(self, layout) -> QWidget:
        """Turn a layout into a widget the shared card() helper accepts."""
        holder = QWidget()
        holder.setLayout(layout)
        layout.setContentsMargins(0, 0, 0, 0)
        return holder

    def _build_folder_card(self) -> QWidget:
        holder = QVBoxLayout()
        holder.setSpacing(6)

        self.dir_edit = ui.line_edit("", "Folder to scan recursively", "Music folder")
        picker = ui.picker_row(self.dir_edit, "Browse…", self._choose_folder)
        holder.addWidget(picker)

        self.overwrite_check = ui.check(
            "Overwrite existing .lrc files",
            "Re-download lyrics for tracks that already have an .lrc file. "
            "Default skips them.",
        )
        holder.addWidget(self.overwrite_check)

        self.ext_edit = ui.line_edit(
            " ".join(DEFAULT_LYRICS_EXTENSIONS),
            "Space-separated audio extensions to scan",
            "Extensions",
        )
        holder.addWidget(ui.form_row("Extensions", self.ext_edit, "Space separated, with dots"))

        return ui.card(
            self._wrap(holder), title="Folder", subtitle="Defaults to your download folder."
        )

    def _build_search_card(self) -> QWidget:
        holder = QVBoxLayout()
        holder.setSpacing(6)

        self.plain_check = ui.check(
            "Accept plain (unsynced) lyrics as a fallback",
            "Only time-synced lyrics are accepted by default, so a plain-text "
            "result is never written as a bogus .lrc.",
        )
        holder.addWidget(self.plain_check)

        self.enhanced_check = ui.check(
            "Prefer word-level (karaoke) lyrics",
            "When a provider offers word-by-word synced lyrics, prefer them.",
        )
        holder.addWidget(self.enhanced_check)

        self.clean_check = ui.check(
            "Clean queries before searching",
            'Strips "(feat. …)", "(Remastered 2011)", "[Explicit]" and similar '
            "noise; retries with the raw tags if the cleaned query misses.",
        )
        self.clean_check.setChecked(True)
        holder.addWidget(self.clean_check)

        self.dry_run_check = ui.check(
            "Dry run (search but don't write anything)",
            "Useful to preview how many tracks would get lyrics.",
        )
        holder.addWidget(self.dry_run_check)

        self.reports_check = ui.check(
            "Write report files into the folder",
            "lyrics_report.json, lyrics_not_found.txt, lyrics_failed.txt",
        )
        self.reports_check.setChecked(True)
        holder.addWidget(self.reports_check)

        return ui.card(self._wrap(holder), title="Search")

    def _build_network_card(self) -> QWidget:
        holder = QVBoxLayout()
        holder.setSpacing(6)

        self.workers_spin = ui.spin(1, MAX_LYRICS_WORKERS, "Workers", " threads")
        holder.addWidget(
            ui.form_row(
                "Workers", self.workers_spin, f"Simultaneous searches (1–{MAX_LYRICS_WORKERS})"
            )
        )

        self.retries_spin = ui.spin(0, MAX_LYRICS_RETRIES, "Retries")
        holder.addWidget(
            ui.form_row("Retries", self.retries_spin, "Per query, on network errors")
        )

        self.retry_delay_spin = ui.spin(0, int(MAX_RETRY_DELAY_S), "Retry delay", " s")
        holder.addWidget(
            ui.form_row(
                "Retry delay", self.retry_delay_spin, "Base for exponential backoff"
            )
        )

        self.min_interval_spin = ui.spin(0, int(MAX_MIN_INTERVAL_S), "Min interval", " s")
        holder.addWidget(
            ui.form_row(
                "Min interval",
                self.min_interval_spin,
                "Seconds between provider requests (politeness)",
            )
        )

        self.providers_edit = ui.line_edit(
            "Lrclib NetEase",
            "Comma- or space-separated syncedlyrics providers. Empty = all providers.",
            "Providers",
        )
        holder.addWidget(ui.form_row("Providers", self.providers_edit, "Empty = all"))

        self.lang_edit = ui.line_edit(
            "de", "ISO 639-1 code, e.g. de, es, fa — fetches a translation", "Language"
        )
        holder.addWidget(ui.form_row("Translation", self.lang_edit, "ISO 639-1 code, optional"))

        return ui.card(self._wrap(holder), title="Network & providers")

    @staticmethod
    def _stat_chip(text: str, kind: str, tooltip: str = "") -> QLabel:
        chip = QLabel(text)
        chip.setObjectName("statChip")
        chip.setProperty("kind", kind)
        if tooltip:
            chip.setToolTip(tooltip)
        return chip

    def _build_run_card(self) -> QWidget:
        holder = QVBoxLayout()
        holder.setSpacing(8)

        # Status line + live percent on the right.
        status_row = QHBoxLayout()
        status_row.setSpacing(8)
        self.status_label = QLabel("Idle. Pick a folder and press Start.")
        self.status_label.setObjectName("status")
        self.status_label.setWordWrap(True)
        status_row.addWidget(self.status_label, 1)
        self.percent_chip = QLabel("0%")
        self.percent_chip.setObjectName("percentChip")
        self.percent_chip.setToolTip("Processed / total")
        status_row.addWidget(self.percent_chip)
        holder.addLayout(status_row)

        # Progress bar, then live result counters.
        self.progress = QProgressBar()
        self.progress.setObjectName("lyricsProgress")
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        # The percent chip beside the status line carries the number; an
        # inline "%p" label would just duplicate it a few pixels below.
        self.progress.setTextVisible(False)
        holder.addWidget(self.progress)

        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.found_chip = self._stat_chip(
            "✓ Found 0", "found", "Tracks that got synced lyrics (dry-run hits included)"
        )
        self.missed_chip = self._stat_chip(
            "∅ Not found 0", "missed", "No provider had (synced) lyrics"
        )
        self.skipped_chip = self._stat_chip(
            "⏭ Skipped 0", "skipped", "Already had an .lrc sidecar"
        )
        self.errors_chip = self._stat_chip(
            "! Errors 0", "errors", "Tag errors and other failures"
        )
        for chip in (self.found_chip, self.missed_chip, self.skipped_chip, self.errors_chip):
            chips.addWidget(chip)
        chips.addStretch(1)
        holder.addLayout(chips)

        holder.addWidget(ui.divider())

        # Log header with copy / clear.
        log_row = QHBoxLayout()
        log_row.setSpacing(6)
        log_title = QLabel("Live log")
        log_title.setObjectName("sectionLabel")
        log_row.addWidget(log_title, 1)

        btn_copy = QPushButton("Copy")
        btn_copy.setObjectName("toolButton")
        btn_copy.setToolTip("Copy the whole log to the clipboard")
        btn_copy.clicked.connect(self._copy_log)
        btn_clear = QPushButton("Clear")
        btn_clear.setObjectName("toolButton")
        btn_clear.setToolTip("Clear the log view")
        btn_clear.clicked.connect(self.log_clear)
        log_row.addWidget(btn_copy)
        log_row.addWidget(btn_clear)
        holder.addLayout(log_row)

        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setObjectName("lyricsLog")
        self.log_view.setLineWrapMode(QTextEdit.WidgetWidth)
        holder.addWidget(self.log_view, 1)

        return ui.card(self._wrap(holder), title="Progress", subtitle="Live log of every lookup.")

    def _build_buttons(self) -> QWidget:
        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.btn_start = QPushButton("Start")
        self.btn_start.setObjectName("primaryButton")
        self.btn_start.setDefault(True)
        self.btn_start.clicked.connect(self._start)
        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setObjectName("dangerButton")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        btn_close = QPushButton("Close")
        btn_close.clicked.connect(self.reject)

        layout.addStretch(1)
        layout.addWidget(self.btn_start)
        layout.addWidget(self.btn_stop)
        layout.addWidget(btn_close)
        return bar

    # ==================================================================
    # Settings <-> form
    # ==================================================================

    def _load_settings(self) -> None:
        s = self.lyrics

        music_dir = (s.LYRICS_MUSIC_DIR or "").strip()
        if not music_dir or not Path(music_dir).is_dir():
            music_dir = str(self.app_settings.DOWNLOADS_DIR)
        self.dir_edit.setText(music_dir)

        self.workers_spin.setValue(s.LYRICS_WORKERS)
        self.retries_spin.setValue(s.LYRICS_MAX_RETRIES)
        self.retry_delay_spin.setValue(int(round(s.LYRICS_RETRY_DELAY)))
        self.min_interval_spin.setValue(int(round(s.LYRICS_MIN_INTERVAL)))
        self.providers_edit.setText(" ".join(s.LYRICS_PROVIDERS))
        self.lang_edit.setText(s.LYRICS_LANG)
        self.ext_edit.setText(" ".join(s.LYRICS_EXTENSIONS))
        self.overwrite_check.setChecked(s.LYRICS_OVERWRITE)
        self.plain_check.setChecked(s.LYRICS_PLAIN_OK)
        self.enhanced_check.setChecked(s.LYRICS_ENHANCED)
        self.clean_check.setChecked(s.LYRICS_CLEAN_QUERY)
        self.dry_run_check.setChecked(s.LYRICS_DRY_RUN)
        self.reports_check.setChecked(s.LYRICS_WRITE_REPORTS)

    def _write_settings(self) -> None:
        s = self.lyrics
        s.LYRICS_MUSIC_DIR = self.dir_edit.text().strip()
        s.LYRICS_WORKERS = self.workers_spin.value()
        s.LYRICS_MAX_RETRIES = self.retries_spin.value()
        s.LYRICS_RETRY_DELAY = float(self.retry_delay_spin.value())
        s.LYRICS_MIN_INTERVAL = float(self.min_interval_spin.value())
        s.LYRICS_PROVIDERS = self.providers_edit.text().replace(",", " ").split()
        s.LYRICS_LANG = self.lang_edit.text().strip()
        s.LYRICS_EXTENSIONS = self.ext_edit.text().replace(",", " ").split()
        s.LYRICS_OVERWRITE = self.overwrite_check.isChecked()
        s.LYRICS_PLAIN_OK = self.plain_check.isChecked()
        s.LYRICS_ENHANCED = self.enhanced_check.isChecked()
        s.LYRICS_CLEAN_QUERY = self.clean_check.isChecked()
        s.LYRICS_DRY_RUN = self.dry_run_check.isChecked()
        s.LYRICS_WRITE_REPORTS = self.reports_check.isChecked()
        s.normalise()
        self.app_settings.save_config()

    def _choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select Music Folder", self.dir_edit.text().strip() or str(Path.home())
        )
        if path:
            self.dir_edit.setText(path)

    def _check_dependencies(self) -> None:
        from ytget_gui.workers.lyrics_worker import syncedlyrics_available

        if syncedlyrics_available():
            self._set_dep_ok(True)
            return
        self._set_dep_ok(False)
        self._append_log(
            "⚠ The 'syncedlyrics' package is not installed. Lyrics lookups will "
            "fail. Install it with:  pip install syncedlyrics",
            AppStyles.WARNING_COLOR,
        )

    def _set_dep_ok(self, ok: bool) -> None:
        self.dep_chip.setText("syncedlyrics ✓" if ok else "syncedlyrics missing")
        self.dep_chip.setProperty("ok", ok)
        self.dep_chip.setToolTip(
            "The syncedlyrics package powers every lookup."
            if ok
            else "Install it with: pip install syncedlyrics"
        )
        self.dep_chip.style().unpolish(self.dep_chip)
        self.dep_chip.style().polish(self.dep_chip)

    # ==================================================================
    # Run
    # ==================================================================

    def _start(self) -> None:
        if self._running:
            return

        music_dir = Path(self.dir_edit.text().strip()).expanduser()
        if not music_dir.exists() or not music_dir.is_dir():
            self._append_log("❌ That folder doesn't exist — pick a valid music folder.",
                             AppStyles.ERROR_COLOR)
            self.dir_edit.setFocus()
            return

        self._write_settings()
        cfg = FetchConfig.from_settings(self.lyrics, music_dir)

        self._running = True
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress.setRange(0, 0)  # busy until the scan count is known
        self.percent_chip.setText("…")
        self._on_counts(0, 0, 0, 0, 0, 0)
        self.status_label.setText("Scanning…")
        self.status_label.setProperty("state", "")
        self._append_log(
            f"🎵 Fetching synchronized lyrics for: {music_dir}\n"
            f"   Workers: {cfg.workers} · Synced only: {cfg.synced_only} · "
            f"Overwrite: {not cfg.skip_existing} · Dry run: {cfg.dry_run}",
            AppStyles.INFO_COLOR,
        )

        from ytget_gui.workers.lyrics_worker import LyricsFetchWorker

        thread = QThread(self)
        thread.setObjectName("lyrics-fetch")
        worker = LyricsFetchWorker(cfg)
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.log.connect(self._on_log, Qt.QueuedConnection)
        worker.progress.connect(self._on_progress, Qt.QueuedConnection)
        worker.counts.connect(self._on_counts, Qt.QueuedConnection)
        worker.finished.connect(thread.quit, Qt.QueuedConnection)
        thread.finished.connect(self._on_done, Qt.QueuedConnection)

        self._thread = thread
        self._worker = worker
        thread.start()

    def _stop(self) -> None:
        if self._worker is not None:
            self.btn_stop.setEnabled(False)
            self._append_log(
                "⛔ Stopping — finishing in-flight lookups…", AppStyles.WARNING_COLOR
            )
            self._worker.cancel()

    def _on_log(self, text: str, colour: str) -> None:
        self._append_log(text, colour)

    def _on_progress(self, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, total)
            self.progress.setValue(done)
            self.status_label.setText(f"{done} / {total} processed")
            self.percent_chip.setText(f"{round(done * 100 / total)}%")

    def _on_counts(
        self, total: int, found: int, not_found: int,
        skipped: int, tag_errors: int, errors: int,
    ) -> None:
        """Live tallies straight from the engine, after every file."""
        self.found_chip.setText(f"✓ Found {found}")
        self.missed_chip.setText(f"∅ Not found {not_found}")
        self.skipped_chip.setText(f"⏭ Skipped {skipped}")
        self.errors_chip.setText(f"! Errors {tag_errors + errors}")

    def _on_done(self) -> None:
        thread, worker = self._thread, self._worker
        self._thread = None
        self._worker = None
        if thread is not None:
            # finished is emitted just before the native thread ends; wait()
            # guarantees it is gone before any deferred delete runs.
            if thread.wait(5000):
                thread.deleteLater()
            else:
                log.warning("Lyrics fetch thread did not end; leaking it safely.")
        if worker is not None:
            worker.deleteLater()

        self._running = False
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress.setRange(0, 1)

        if self._closing:
            # The user already closed the hidden dialog; finish the job now.
            self._write_settings()
            self._closing = False
            self.close()
            return

        stats = worker.stats if worker is not None else None
        if stats is not None:
            self.status_label.setText(stats.as_summary())
            self.status_label.setProperty("state", "clean" if stats.found else "dirty")
            self.status_label.style().unpolish(self.status_label)
            self.status_label.style().polish(self.status_label)
            self.percent_chip.setText("100%" if stats.total else "0%")
            colour = (
                AppStyles.SUCCESS_COLOR if stats.found else AppStyles.WARNING_COLOR
            )
            self._append_log(f"🎉 Finished. {stats.as_summary()}", colour)
        else:
            self.status_label.setText("Finished.")

    # ==================================================================
    # Log view
    # ==================================================================

    def _append_log(self, text: str, colour: str) -> None:
        # Titles/artists come straight from local file tags, and exception
        # text from providers; QTextEdit.append() renders rich text, so both
        # must be escaped or a crafted tag can spoof the log (CWE-79).
        self.log_view.append(
            f'<span style="color:{html.escape(colour)}">{html.escape(text)}</span>'
        )
        # Cap the buffer so a 10k-track library can't grow it without bound.
        doc = self.log_view.document()
        if doc.blockCount() > _LOG_LINE_CAP:
            cursor = QTextCursor(doc)
            cursor.movePosition(QTextCursor.Start)
            cursor.movePosition(
                QTextCursor.NextBlock, QTextCursor.KeepAnchor,
                doc.blockCount() - _LOG_LINE_CAP,
            )
            cursor.removeSelectedText()
        self.log_view.moveCursor(QTextCursor.End)

    def log_clear(self) -> None:
        self.log_view.clear()

    def _copy_log(self) -> None:
        QGuiApplication.clipboard().setText(self.log_view.toPlainText())

    # ==================================================================
    # Qt
    # ==================================================================

    def reject(self) -> None:  # noqa: D102 - QDialog override
        if self._running:
            self._closing = True
            self._stop()
            self.hide()
            return
        self._write_settings()
        super().reject()

    def closeEvent(self, event) -> None:  # noqa: D102 - QDialog override
        if self._running:
            self._closing = True
            self._stop()
            self.hide()
            event.ignore()
            return
        self._write_settings()
        super().closeEvent(event)
