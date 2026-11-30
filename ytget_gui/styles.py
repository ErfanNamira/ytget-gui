# File: ytget_gui/styles.py
"""Design tokens and DPI-aware QSS builders."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtGui import QFont, QGuiApplication


class Palette:
    """Design tokens for the refined dark-glass theme.

    2.8.6 visual refresh: the glass overlays moved from plain white to a cool
    slate tint (so panels read as frosted indigo rather than grey), the
    electric-cyan accent was deepened a step and paired with a softer azure
    for gradients, and every text/border tier was re-graded so muted and faint
    are actually distinguishable on the new, slightly bluer page gradient.
    """

    # Surfaces (deep indigo)
    WINDOW_BG = "#0B0F1E"
    WIDGET_BG = "#141A2E"
    DIALOG_BG = "#0E1322"
    LOG_BG = "#05070D"

    # Text tiers
    TEXT = "#F2F5FA"
    TEXT_MUTED = "rgba(226, 232, 240, 162)"
    TEXT_FAINT = "rgba(148, 163, 184, 132)"

    # Accents
    ACCENT = "#00D9FF"
    ACCENT_ALT = "#8B5CF6"
    ACCENT_HOVER = "#33E0FF"
    SUCCESS = "#34D399"
    ERROR = "#F87171"
    WARNING = "#FBBF24"
    INFO = "#7DB1FF"

    # Glass — slate-tinted overlays
    GLASS_BG = "rgba(148, 163, 184, 16)"
    GLASS_BG_HOVER = "rgba(148, 163, 184, 30)"
    GLASS_BORDER = "rgba(148, 163, 184, 38)"
    GLASS_BORDER_HOVER = "rgba(148, 163, 184, 60)"
    DIVIDER = "rgba(148, 163, 184, 28)"
    POPUP_BG = "rgba(18, 23, 42, 246)"

    # Focus / soft-accent fills
    FOCUS_BORDER = "rgba(0, 217, 255, 130)"
    FOCUS_GLOW = "rgba(0, 217, 255, 14)"
    ACCENT_SOFT_BG = "rgba(0, 217, 255, 22)"
    ACCENT_SOFT_BORDER = "rgba(0, 217, 255, 55)"

    PAGE_GRADIENT = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
        "stop:0 #0B0F1E, stop:0.35 #101634, stop:0.7 #1C1B4B, stop:1 #0C1730)"
    )
    ACCENT_GRADIENT = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00D9FF, stop:1 #4D9FFF)"
    )
    ACCENT_GRADIENT_HOVER = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #33E0FF, stop:1 #66B0FF)"
    )
    PROGRESS_GRADIENT = (
        "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
        "stop:0 #00D9FF, stop:0.5 #8B5CF6, stop:1 #4D9FFF)"
    )

    UI_FONTS = '"Inter", "SF Pro Text", "Segoe UI Variable", "Segoe UI", sans-serif'
    MONO_FONTS = '"JetBrains Mono", "Cascadia Code", "Fira Code", Consolas, "SF Mono", monospace'


def dpi_scale() -> float:
    """Scale factor relative to 96 DPI.

    Deliberately a function, not a module constant: this module is imported
    before QApplication exists, so evaluating it at import time always
    yielded None -> 1.0 and froze scaling permanently on HiDPI displays.
    """
    app = QGuiApplication.instance()
    # instance() returns a plain QCoreApplication in headless tools and tests,
    # which has no screens at all.
    if isinstance(app, QGuiApplication):
        screen = app.primaryScreen()
        if screen is not None:
            return screen.logicalDotsPerInch() / 96.0
    return 1.0


def px(value: float) -> int:
    return max(1, int(round(value * dpi_scale())))


def global_font() -> QFont:
    font = QFont("Inter")
    font.setPointSizeF(10 * dpi_scale())
    return font


class AppStyles:
    """Compatibility facade.

    Existing workers import AppStyles.INFO_COLOR / ERROR_COLOR / etc. for log
    colours, so those names are preserved as aliases onto Palette.
    """

    # Log colours (used by every worker's `log` signal)
    TEXT_COLOR = Palette.TEXT
    INFO_COLOR = Palette.INFO
    SUCCESS_COLOR = Palette.SUCCESS
    ERROR_COLOR = Palette.ERROR
    WARNING_COLOR = Palette.WARNING
    PRIMARY_ACCENT = Palette.ACCENT

    WINDOW_BG = Palette.WINDOW_BG
    WIDGET_BG = Palette.WIDGET_BG
    LOG_BG = Palette.LOG_BG
    DIALOG_BG = Palette.DIALOG_BG
    GLASS_BG = Palette.GLASS_BG
    GLASS_BG_HOVER = Palette.GLASS_BG_HOVER
    GLASS_BORDER = Palette.GLASS_BORDER
    GLASS_BORDER_HOVER = Palette.GLASS_BORDER_HOVER
    GLASS_INNER = Palette.GLASS_BG

    MAIN = f"background-color: {Palette.WINDOW_BG}; color: {Palette.TEXT};"

    # Populated by refresh_styles(); kept as class attributes because the
    # dialogs read AppStyles.DIALOG directly.
    BUTTON: str = ""
    QUEUE: str = ""
    LOG: str = ""
    DIALOG: str = ""

    @staticmethod
    def button() -> str:
        return _button_qss(dpi_scale())

    @staticmethod
    def queue() -> str:
        return _queue_qss(dpi_scale())

    @staticmethod
    def log() -> str:
        return _log_qss(dpi_scale())

    @staticmethod
    def dialog() -> str:
        return _dialog_qss(dpi_scale())


# QSS strings are cached per DPI scale: they are pure functions of the scale
# and were previously rebuilt (string-formatted) on every dialog open.


@lru_cache(maxsize=8)
def _button_qss(scale: float) -> str:
    s = scale
    return f"""
QPushButton {{
    background-color: {Palette.GLASS_BG};
    color: {Palette.TEXT};
    font-size: {int(13 * s)}px;
    padding: {int(10 * s)}px;
    border-radius: {int(9 * s)}px;
    border: 1px solid {Palette.GLASS_BORDER};
}}
QPushButton:hover {{
    background-color: {Palette.GLASS_BG_HOVER};
    border: 1px solid {Palette.GLASS_BORDER_HOVER};
}}
QPushButton:pressed {{
    background-color: rgba(148, 163, 184, 40);
}}
QPushButton:disabled {{
    background-color: rgba(148, 163, 184, 10);
    color: rgba(148, 163, 184, 90);
}}
"""


@lru_cache(maxsize=8)
def _queue_qss(scale: float) -> str:
    s = scale
    return f"""
QListWidget {{
    background-color: transparent;
    color: {Palette.TEXT};
    font-size: {int(13 * s)}px;
    border: none;
}}
QListWidget::item:selected {{
    background-color: {Palette.ACCENT_SOFT_BG};
    color: #ffffff;
    border-radius: {int(9 * s)}px;
}}
"""


@lru_cache(maxsize=8)
def _log_qss(scale: float) -> str:
    s = scale
    return f"""
background-color: {Palette.LOG_BG};
color: {Palette.TEXT_MUTED};
font-family: {Palette.MONO_FONTS};
font-size: {int(12 * s)}px;
border: 1px solid {Palette.GLASS_BORDER};
border-radius: {int(9 * s)}px;
"""


@lru_cache(maxsize=8)
def _dialog_qss(scale: float) -> str:
    s = scale
    return f"""
QDialog {{
    background: {Palette.PAGE_GRADIENT};
    color: {Palette.TEXT};
    font-family: {Palette.UI_FONTS};
}}
QGroupBox {{
    font-weight: bold;
    border: 1px solid {Palette.GLASS_BORDER};
    border-radius: {int(13 * s)}px;
    margin-top: 1ex;
    background: {Palette.GLASS_BG};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    subcontrol-position: top center;
    padding: 0 {int(6 * s)}px;
    color: {Palette.ACCENT};
}}
QCheckBox::indicator, QRadioButton::indicator {{
    width: {int(18 * s)}px;
    height: {int(18 * s)}px;
}}
QCheckBox::indicator:checked {{
    background-color: {Palette.ACCENT};
    border: 1px solid {Palette.ACCENT};
    border-radius: {int(5 * s)}px;
}}
QCheckBox::indicator:unchecked {{
    background-color: {Palette.GLASS_BG};
    border: 1px solid {Palette.GLASS_BORDER};
    border-radius: {int(5 * s)}px;
}}
QCheckBox::indicator:disabled {{
    background-color: rgba(148, 163, 184, 10);
}}
QRadioButton::indicator:checked {{
    background-color: {Palette.ACCENT};
    border: 1px solid {Palette.ACCENT};
    border-radius: {int(9 * s)}px;
}}
QRadioButton::indicator:unchecked {{
    background-color: {Palette.GLASS_BG};
    border: 1px solid {Palette.GLASS_BORDER};
    border-radius: {int(9 * s)}px;
}}
QLineEdit, QComboBox, QSpinBox {{
    background-color: {Palette.GLASS_BG};
    color: {Palette.TEXT};
    border: 1px solid {Palette.GLASS_BORDER};
    border-radius: {int(9 * s)}px;
    padding: {int(6 * s)}px;
    font-size: {int(13 * s)}px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 1px solid {Palette.FOCUS_BORDER};
    background-color: {Palette.FOCUS_GLOW};
}}
"""


def refresh_styles() -> None:
    """Recompute the cached QSS strings using the *current* DPI scale.

    Call once after QApplication and its primary screen exist.
    """
    AppStyles.BUTTON = AppStyles.button()
    AppStyles.QUEUE = AppStyles.queue()
    AppStyles.LOG = AppStyles.log()
    AppStyles.DIALOG = AppStyles.dialog()


# Best-effort values at import time (scale 1.0); corrected by refresh_styles().
refresh_styles()
