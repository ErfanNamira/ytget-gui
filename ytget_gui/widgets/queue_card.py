# File: ytget_gui/widgets/queue_card.py
"""Queue item card.

Takes a QueueItem and renders it. The previous revision passed five loose
positional arguments and then required the caller to keep the card, the
QListWidgetItem's UserRole dict and the backing queue entry manually in sync --
three copies of the same state that regularly disagreed.

Performance characteristics that matter in a long, scrolling list:
  * The drop shadow is attached only while hovered. QGraphicsDropShadowEffect
    forces an offscreen compositing pass; keeping one live on every row is the
    single largest cause of scroll lag.
  * Hover uses enterEvent/leaveEvent rather than an installed event filter, so
    mouse traffic is not routed through Python for a type check per event.
  * unpolish/polish runs only when a style property actually changes.
  * Repeated identical updates are no-ops, so a backend re-emitting the same
    value costs nothing.
"""

from __future__ import annotations

import os

from typing import Callable, List, Optional, Sequence, Tuple, Union

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
)

from ytget_gui.queue.model import QueueItem, Status
from ytget_gui.styles import Palette as P
from ytget_gui.utils.text import clamp, human_bytes

__all__ = ["QueueCard"]

# Hard bound on the card's reported size-hint width. Titles and meta text
# are elided to the label width, so the layout only needs room for the fixed
# elements (thumbnail, buttons); this guards against any future change
# reintroducing content-driven widths -- one long title used to widen the
# whole queue past the viewport and force a horizontal scrollbar, pushing
# the action buttons out of reach.
_MAX_HINT_WIDTH = 900
_DEFAULT_TITLE_WIDTH = 360
# Floor for the card's reported minimum width. Text lines are elided to the
# available width, so the only genuine minimum is the fixed furniture
# (drag handle, thumbnail, buttons, chip); without this override the
# QLabel minimum hints ratchet upward with every re-elide and the card can
# never shrink again.
_MIN_CARD_WIDTH = 320

# 2.8.6 refresh: status chips follow the re-graded palette — softer fills,
# borders matched to each tier, and the neutral PENDING chip on the slate
# tint instead of pure grey so it sits inside the same glass family.
_CHIP_STYLES = {
    Status.PENDING: (
        f"background: rgba(148, 163, 184, 30); color: #AEB9CF; "
        f"border: 1px solid rgba(148, 163, 184, 60);"
    ),
    Status.DOWNLOADING: (
        f"background: {P.ACCENT_SOFT_BG}; color: {P.ACCENT}; "
        f"border: 1px solid {P.ACCENT_SOFT_BORDER};"
    ),
    Status.COMPLETED: (
        "background: rgba(52, 211, 153, 26); color: #34D399; "
        "border: 1px solid rgba(52, 211, 153, 70);"
    ),
    Status.ERROR: (
        "background: rgba(248, 113, 113, 26); color: #F87171; "
        "border: 1px solid rgba(248, 113, 113, 70);"
    ),
    Status.CANCELLED: (
        "background: rgba(251, 191, 36, 24); color: #FBBF24; "
        "border: 1px solid rgba(251, 191, 36, 60);"
    ),
}
_DEFAULT_CHIP = _CHIP_STYLES[Status.PENDING]


def _format_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return ""
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


class _PixmapCache:
    """Small LRU of card-sized thumbnails, keyed by path + mtime."""

    def __init__(self, limit: int = 400) -> None:
        from collections import OrderedDict

        self._limit = limit
        self._data: "OrderedDict[tuple, QPixmap]" = OrderedDict()

    @staticmethod
    def _key(path: str):
        try:
            return (path, os.stat(path).st_mtime_ns)
        except OSError:
            return None

    def get(self, path: str) -> Optional[QPixmap]:
        key = self._key(path)
        if key is None:
            return None
        pixmap = self._data.get(key)
        if pixmap is not None:
            self._data.move_to_end(key)
        return pixmap

    def put(self, path: str, pixmap: QPixmap) -> None:
        key = self._key(path)
        if key is None:
            return
        self._data[key] = pixmap
        self._data.move_to_end(key)
        while len(self._data) > self._limit:
            self._data.popitem(last=False)


_THUMB_CACHE = _PixmapCache()


class QueueCard(QFrame):
    removed = Signal(str)
    retry_requested = Signal(str)
    open_requested = Signal(str)
    reveal_requested = Signal(str)

    THUMB_SIZE = QSize(120, 68)

    def __init__(self, item: QueueItem, parent=None) -> None:
        super().__init__(parent)
        self.url = item.url
        self.key = item.key

        self.setObjectName("QueueCard")
        self.setFrameShape(QFrame.StyledPanel)
        self.setProperty("elevated", False)
        self.setProperty("active", False)

        # A fresh effect is built on each attach: Qt deletes the previously
        # installed QGraphicsEffect whenever setGraphicsEffect() is called
        # again (even with None), so reusing one instance leaves a Python
        # wrapper around a destroyed C++ object.
        self._shadow: Optional[QGraphicsDropShadowEffect] = None
        self._elevated = False
        self._active = False

        self._context_actions: List[Tuple[str, Callable[[], None]]] = []
        self._context_provider: Optional[
            Callable[[], Sequence[Tuple[str, Callable[[], None]]]]
        ] = None
        self._menu: Optional[QMenu] = None
        self._last_status: Optional[Status] = None
        self._last_percent = -1
        self._last_title = ""
        self._title_text = ""
        self._title_width = -1
        self._last_meta = ""
        self._meta_text = ""
        self._meta_width = -1
        self._thumb_path: Optional[str] = None
        self._playable = False
        self._missing = False

        self._build_ui()
        self.update_from(item)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        self.handle = QLabel("\u283f")
        self.handle.setObjectName("DragHandle")
        self.handle.setFixedWidth(16)
        self.handle.setAlignment(Qt.AlignCenter)
        self.handle.setToolTip("Drag to reorder")
        root.addWidget(self.handle)

        self.thumb = QLabel()
        self.thumb.setObjectName("Thumb")
        self.thumb.setFixedSize(self.THUMB_SIZE)
        self.thumb.setAlignment(Qt.AlignCenter)
        self.thumb.setAccessibleName("Thumbnail")
        root.addWidget(self.thumb)

        centre = QVBoxLayout()
        centre.setSpacing(4)

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("CardTitle")
        # Single line, elided to the available width (see _set_title): a
        # word-wrapped label reports the width of its longest line/word as
        # its minimum, so an unbroken 90-character title or URL expanded
        # every card -- and the list -- horizontally.
        self.title_lbl.setWordWrap(False)
        self.title_lbl.setMinimumWidth(0)
        self.title_lbl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        # Re-elide whenever the layout gives the label a new width; the
        # card-level resizeEvent fires before the children are re-laid out,
        # so by itself it always elides against the previous width.
        self.title_lbl.installEventFilter(self)
        title_row.addWidget(self.title_lbl, 1)

        self.status_chip = QLabel()
        self.status_chip.setObjectName("StatusChip")
        self.status_chip.setAlignment(Qt.AlignCenter)
        self.status_chip.setFixedHeight(20)
        self.status_chip.setAccessibleName("Status")
        title_row.addWidget(self.status_chip, 0, Qt.AlignRight)
        centre.addLayout(title_row)

        self.meta_lbl = QLabel()
        self.meta_lbl.setObjectName("CardMeta")
        self.meta_lbl.setWordWrap(False)
        self.meta_lbl.setMinimumWidth(0)
        self.meta_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.meta_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.meta_lbl.installEventFilter(self)
        centre.addWidget(self.meta_lbl)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(8)
        self.progress = QProgressBar()
        self.progress.setObjectName("Progress")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setRange(0, 100)
        self.progress.setAccessibleName("Download progress")
        progress_row.addWidget(self.progress, 1)

        self.percent_lbl = QLabel()
        self.percent_lbl.setObjectName("Percent")
        self.percent_lbl.setFixedWidth(38)
        self.percent_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        progress_row.addWidget(self.percent_lbl, 0)
        centre.addLayout(progress_row)

        root.addLayout(centre, 1)

        right = QVBoxLayout()
        right.setSpacing(6)

        self.more_btn = QPushButton("\u22ef")
        self.more_btn.setObjectName("IconBtn")
        self.more_btn.setFixedSize(28, 22)
        self.more_btn.setCursor(Qt.PointingHandCursor)
        self.more_btn.setToolTip("More actions")
        self.more_btn.setAccessibleName("More actions")
        right.addWidget(self.more_btn, 0, Qt.AlignRight)

        self.btn_delete = QPushButton("\u2715")
        self.btn_delete.setObjectName("IconBtn")
        self.btn_delete.setFixedSize(28, 22)
        self.btn_delete.setCursor(Qt.PointingHandCursor)
        self.btn_delete.setToolTip("Remove from queue")
        self.btn_delete.setAccessibleName("Remove from queue")
        right.addWidget(self.btn_delete, 0, Qt.AlignRight)

        self.play_btn = QPushButton("\u25b6")
        self.play_btn.setObjectName("IconBtn")
        self.play_btn.setFixedSize(28, 22)
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.setToolTip("Play the downloaded file")
        self.play_btn.setAccessibleName("Play downloaded file")
        self.play_btn.setVisible(False)
        right.addWidget(self.play_btn, 0, Qt.AlignRight)

        self.play_btn.clicked.connect(lambda: self.open_requested.emit(self.key))

        right.addStretch(1)
        root.addLayout(right)

        self.more_btn.clicked.connect(self._open_menu_at_button)
        # The delete button previously only emitted a signal nothing was
        # connected to, so clicking it did nothing at all.
        self.btn_delete.clicked.connect(lambda: self.removed.emit(self.key))

        # Right-click anywhere works even when the window is narrow enough that
        # the icon buttons get squeezed out of the layout.
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._open_menu_at_point)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def update_from(self, item: QueueItem) -> None:
        """Refresh every field from the model. Cheap when nothing changed."""
        self.url = item.url
        self.key = item.key
        self._set_title(item.display_title)
        self._set_status(item.status)
        self._set_progress(item.progress)
        # One filesystem check per refresh. has_output and output_missing
        # each stat the file, and _compose_meta asked a third time, so every
        # progress tick on a finished row cost three stat() calls.
        has_output = item.has_output
        missing = bool(item.output_path) and not has_output
        self._set_meta(self._compose_meta(item, missing=missing))
        self._set_active(item.status is Status.DOWNLOADING)
        self._set_playable(has_output, missing)
        if item.thumb_path:
            self.set_thumbnail_path(item.thumb_path)

    def set_context_actions(
        self,
        actions: Union[
            Sequence[Tuple[str, Callable[[], None]]],
            Callable[[], Sequence[Tuple[str, Callable[[], None]]]],
        ],
    ) -> None:
        """A fixed action list, or a callable evaluated each time the menu opens.

        A callable keeps the menu in step with the item: a list built when the
        card was created never offered "Play file" / "Show in folder" for a
        download that finished later in the session.
        """
        if callable(actions):
            self._context_provider = actions
            self._context_actions = []
        else:
            self._context_provider = None
            self._context_actions = list(actions)

    def _set_playable(self, playable: bool, missing: bool) -> None:
        if playable == self._playable and missing == self._missing:
            return
        self._playable = playable
        self._missing = missing
        self.play_btn.setVisible(playable or missing)
        self.play_btn.setEnabled(playable)
        self.play_btn.setToolTip(
            "Play the downloaded file"
            if playable
            else "The file is no longer at its original location"
        )

    def mouseDoubleClickEvent(self, event) -> None:
        if self._playable:
            self.open_requested.emit(self.key)
        super().mouseDoubleClickEvent(event)

    def set_thumbnail_path(self, path: str) -> None:
        if not path or path == self._thumb_path:
            return
        fitted = _THUMB_CACHE.get(path)
        if fitted is None:
            # Thumbnails are cached at full resolution; decoding and smooth-
            # scaling one costs tens of milliseconds on the GUI thread, and
            # every re-created card used to pay it again.
            pixmap = QPixmap(path)
            if pixmap.isNull():
                return
            fitted = self._fit(pixmap)
            _THUMB_CACHE.put(path, fitted)
        self._thumb_path = path
        self.thumb.setPixmap(fitted)

    # ------------------------------------------------------------------
    # Field updates
    # ------------------------------------------------------------------

    def _set_title(self, title: str) -> None:
        if title == self._last_title:
            return
        self._last_title = title
        # The label shows the width-elided text; the tooltip keeps the full
        # title. clamp() only bounds the stored copy.
        self._title_text = clamp(title, 300)
        self._apply_elided_title(force=True)

    def _apply_elided_title(self, *, force: bool = False) -> None:
        width = self.title_lbl.width()
        if width <= 0:
            width = _DEFAULT_TITLE_WIDTH
        if not force and width == self._title_width:
            return
        self._title_width = width
        metrics = self.title_lbl.fontMetrics()
        self.title_lbl.setText(
            metrics.elidedText(self._title_text, Qt.ElideRight, width)
        )
        self.title_lbl.setToolTip(self._title_text)

    def _set_status(self, status: Status) -> None:
        if status is self._last_status:
            return
        self._last_status = status
        self.status_chip.setText(status.value)
        self.status_chip.setStyleSheet(_CHIP_STYLES.get(status, _DEFAULT_CHIP))
        # A finished item's progress bar is noise; hide it so the card reads as
        # "done" rather than "stalled at 100%".
        show_progress = status in (Status.DOWNLOADING, Status.CANCELLED)
        self.progress.setVisible(show_progress)
        self.percent_lbl.setVisible(show_progress)

    def _set_progress(self, percent: int) -> None:
        value = max(0, min(100, int(percent)))
        if value == self._last_percent:
            return
        self._last_percent = value
        self.progress.setValue(value)
        self.percent_lbl.setText(f"{value}%")

    @staticmethod
    def _compose_meta(item: QueueItem, *, missing: Optional[bool] = None) -> str:
        parts: List[str] = []
        if item.stage:
            parts.append(item.stage)
        if item.format_label:
            parts.append(item.format_label)
        # Right after the format, which is what the size belongs to.
        # Playlists are skipped: their total is unknown without one
        # metadata fetch per entry.
        if item.filesize and not item.is_playlist:
            parts.append(f"~{human_bytes(item.filesize)}")
        duration = _format_duration(item.duration)
        if duration:
            parts.append(duration)
        if item.is_playlist:
            parts.append("playlist")
        if item.uploader:
            parts.append(item.uploader)
        if item.last_error and item.status is Status.ERROR:
            parts.append(clamp(item.last_error, 70))
        if item.output_missing if missing is None else missing:
            parts.append("file moved or deleted")
        if not parts:
            parts.append(item.url)
        return "  \u00b7  ".join(parts)

    def _set_meta(self, text: str) -> None:
        if text == self._meta_text:
            return
        self._meta_text = text
        self._apply_elided_meta(force=True)

    def _apply_elided_meta(self, *, force: bool = False) -> None:
        width = self.meta_lbl.width()
        if width <= 0:
            width = 240
        if not force and width == self._meta_width:
            return
        self._meta_width = width
        metrics = self.meta_lbl.fontMetrics()
        self.meta_lbl.setText(
            metrics.elidedText(self._meta_text, Qt.ElideRight, width)
        )
        self.meta_lbl.setToolTip(self._meta_text)

    def _fit(self, pixmap: QPixmap) -> QPixmap:
        size = self.THUMB_SIZE
        scaled = pixmap.scaled(
            size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation
        )
        if scaled.size() == size:
            return scaled
        x = max(0, (scaled.width() - size.width()) // 2)
        y = max(0, (scaled.height() - size.height()) // 2)
        return scaled.copy(x, y, size.width(), size.height())

    # ------------------------------------------------------------------
    # Menu
    # ------------------------------------------------------------------

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)
        # Without this, every invocation leaves a QMenu parented to the card.
        menu.setAttribute(Qt.WA_DeleteOnClose)

        actions: Sequence[Tuple[str, Callable[[], None]]] = self._context_actions
        if self._context_provider is not None:
            try:
                actions = list(self._context_provider())
            except Exception:  # noqa: BLE001 - a menu must always open
                actions = []
        actions = actions or [
            ("Remove", lambda: self.removed.emit(self.key))
        ]
        for label, callback in actions:
            # Deferred to the next event-loop turn. These callbacks can rebuild
            # the queue list, which destroys this card -- and therefore this
            # menu, whose handler is still on the stack. Letting the emission
            # unwind first is what makes Remove work on the first click.
            menu.addAction(label).triggered.connect(
                lambda _checked=False, fn=callback: QTimer.singleShot(0, fn)
            )
        return menu

    def _show_menu(self, global_pos) -> None:
        menu = self._build_menu()
        # popup() rather than exec(): exec() opens a nested event loop and grabs
        # the mouse, but a right-button context-menu request arrives on press,
        # while the list view still holds its own grab. The release then lands on
        # the menu as a click-through and dismisses it before any action fires.
        # popup() is non-blocking and leaves grab handling to Qt.
        self._menu = menu  # keep alive; WA_DeleteOnClose handles teardown
        menu.popup(global_pos)

    def _open_menu_at_button(self) -> None:
        self._show_menu(self.more_btn.mapToGlobal(self.more_btn.rect().bottomLeft()))

    def _open_menu_at_point(self, pos) -> None:
        self._show_menu(self.mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Hover / state styling
    # ------------------------------------------------------------------

    def _set_elevated(self, on: bool) -> None:
        if on == self._elevated:
            return
        self._elevated = on
        if on:
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(18)
            shadow.setColor(QColor(0, 0, 0, 70))
            shadow.setOffset(0, 3)
            self._shadow = shadow
            self.setGraphicsEffect(shadow)
        else:
            self.setGraphicsEffect(None)
            self._shadow = None
        self._repolish("elevated", on)

    def _set_active(self, on: bool) -> None:
        if on == self._active:
            return
        self._active = on
        self._repolish("active", on)

    def _repolish(self, prop: str, value: bool) -> None:
        self.setProperty(prop, value)
        style = self.style()
        style.unpolish(self)
        style.polish(self)

    def enterEvent(self, event) -> None:
        self._set_elevated(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._set_elevated(False)
        super().leaveEvent(event)

    def eventFilter(self, obj, event) -> bool:
        if event.type() == QEvent.Resize:
            if obj is self.title_lbl:
                self._apply_elided_title()
            elif obj is self.meta_lbl:
                self._apply_elided_meta()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._apply_elided_meta()
        self._apply_elided_title()

    def sizeHint(self) -> QSize:
        # Bounded in width: the list sizes rows from this hint, and a hint
        # wider than the viewport is exactly what created the horizontal
        # scrollbar that pushed the action buttons out of view.
        hint = super().sizeHint()
        hint.setWidth(max(_MIN_CARD_WIDTH, min(hint.width(), _MAX_HINT_WIDTH)))
        return hint

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        hint.setWidth(_MIN_CARD_WIDTH)
        return hint
