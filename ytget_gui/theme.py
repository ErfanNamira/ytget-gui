# File: ytget_gui/theme.py
"""Main-window stylesheet, built from the Palette tokens.

Previously a ~500-line string literal inside main_window.py with every colour
hard-coded, so changing an accent meant a find-and-replace across two files
that had already drifted apart. Generated once and cached.

The 2.8.6 visual refresh reworked every block against the slate-tinted glass
tokens in styles.py: a consistent radius ladder (6 / 8 / 10 / 12), graded
text tiers, focus rings on every text input, pressed states on the buttons,
softer slate glass overlays, and a quieter console that keeps the queue pane
the visual focus of the window.
"""

from __future__ import annotations

from functools import lru_cache

from ytget_gui.styles import Palette as P


@lru_cache(maxsize=1)
def main_window_qss() -> str:
    return f"""
/* ---- Root ---------------------------------------------------------- */
QMainWindow {{
    background: {P.PAGE_GRADIENT};
    color: {P.TEXT};
    font-family: {P.UI_FONTS};
    font-size: 13px;
    selection-background-color: {P.ACCENT};
    selection-color: {P.WINDOW_BG};
}}
#CentralWidget, #TopBar, #BottomBar, #QueuePane, #QueueHeader {{
    background: transparent;
}}
#TopBar {{ border-bottom: 1px solid {P.DIVIDER}; }}
#BottomBar {{ border-top: 1px solid {P.DIVIDER}; }}
#QueuePane {{ border-right: 1px solid {P.DIVIDER}; }}
#QueueHeader {{ border-bottom: 1px solid {P.DIVIDER}; }}

/* ---- Brand --------------------------------------------------------- */
#Brand {{
    font-size: 16px;
    font-weight: 800;
    letter-spacing: 1.5px;
    color: {P.TEXT};
}}
#BrandDot {{ color: {P.ACCENT}; font-size: 22px; font-weight: 900; }}
#VersionChip {{
    background: {P.GLASS_BG};
    border: 1px solid {P.GLASS_BORDER};
    color: {P.TEXT_MUTED};
    font-size: 10px;
    font-weight: 600;
    border-radius: 6px;
    padding: 2px 8px;
}}
#Separator {{ color: {P.GLASS_BORDER}; }}

/* ---- URL entry ----------------------------------------------------- */
#UrlWrap {{
    background: {P.GLASS_BG};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 11px;
}}
#UrlWrap:hover {{
    background: {P.GLASS_BG_HOVER};
    border: 1px solid {P.GLASS_BORDER_HOVER};
}}
#UrlWrap QLineEdit {{
    background: transparent;
    border: none;
    color: {P.TEXT};
    font-size: 13px;
    padding: 9px 12px;
    selection-background-color: {P.ACCENT};
    selection-color: {P.WINDOW_BG};
}}
#UrlWrap[invalid="true"] {{
    border: 1px solid rgba(248, 113, 113, 150);
    background: rgba(248, 113, 113, 20);
}}

/* ---- Combo boxes (shared) ------------------------------------------ */
#FormatBox, #SortBox, #FilterBox, #PostActionBox {{
    background: {P.GLASS_BG};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 9px;
    color: {P.TEXT_MUTED};
    padding: 6px 10px;
}}
#FormatBox {{ font-size: 12px; min-width: 150px; }}
#SortBox {{ font-size: 11px; min-width: 78px; }}
#FilterBox {{ font-size: 11px; min-width: 84px; }}
#PostActionBox {{ font-size: 11px; min-width: 96px; }}
#FormatBox:hover, #SortBox:hover, #FilterBox:hover, #PostActionBox:hover {{
    background: {P.GLASS_BG_HOVER};
    border: 1px solid {P.GLASS_BORDER_HOVER};
    color: {P.TEXT};
}}
#FormatBox:focus, #SortBox:focus, #FilterBox:focus, #PostActionBox:focus {{
    border: 1px solid {P.FOCUS_BORDER};
    color: {P.TEXT};
}}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox::down-arrow {{
    width: 0; height: 0;
    border-left: 4px solid transparent;
    border-right: 4px solid transparent;
    border-top: 5px solid {P.TEXT_FAINT};
    margin-right: 7px;
}}
QComboBox QAbstractItemView {{
    background: {P.POPUP_BG};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 9px;
    color: {P.TEXT};
    selection-background-color: {P.ACCENT_SOFT_BG};
    selection-color: #ffffff;
    padding: 4px;
    outline: none;
}}

/* ---- Buttons ------------------------------------------------------- */
QPushButton {{ font-family: {P.UI_FONTS}; font-size: 12px; }}

#BtnAdd, #BtnStart {{
    background: {P.ACCENT_GRADIENT};
    color: {P.WINDOW_BG};
    border: 1px solid rgba(0, 217, 255, 110);
    border-radius: 9px;
    font-weight: 700;
    letter-spacing: 0.5px;
}}
#BtnAdd {{ padding: 8px 18px; }}
#BtnStart {{ padding: 9px 22px; font-size: 13px; min-width: 92px; }}
#BtnAdd:hover, #BtnStart:hover {{ background: {P.ACCENT_GRADIENT_HOVER}; }}
#BtnAdd:pressed, #BtnStart:pressed {{ background: rgba(0, 217, 255, 170); }}
#BtnAdd:disabled, #BtnStart:disabled {{
    background: rgba(148, 163, 184, 12);
    color: rgba(148, 163, 184, 95);
    border: 1px solid rgba(148, 163, 184, 25);
}}

#BtnPaste, #BtnTopbar, #BtnPause, #BtnSkip, #ConsoleTool, #BulkBtn, #PathBtn {{
    background: {P.GLASS_BG};
    color: {P.TEXT_MUTED};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 9px;
}}
#BtnPaste {{ padding: 8px 14px; }}
#BtnTopbar {{ padding: 7px 13px; }}
#BtnPause {{ padding: 9px 18px; }}
#BtnSkip {{ padding: 9px 14px; }}
#ConsoleTool, #BulkBtn {{ padding: 4px 10px; font-size: 11px; border-radius: 7px; }}
#PathBtn {{ padding: 5px 10px; font-size: 11px; max-width: 300px; }}
#BtnPaste:hover, #BtnTopbar:hover, #BtnPause:hover:enabled, #BtnSkip:hover:enabled,
#ConsoleTool:hover, #BulkBtn:hover, #PathBtn:hover {{
    color: {P.TEXT};
    background: {P.GLASS_BG_HOVER};
    border: 1px solid {P.GLASS_BORDER_HOVER};
}}
#BtnPaste:pressed, #BtnTopbar:pressed, #BtnPause:pressed:enabled, #BtnSkip:pressed:enabled,
#ConsoleTool:pressed, #BulkBtn:pressed, #PathBtn:pressed {{
    background: rgba(148, 163, 184, 40);
}}
#BtnPause:disabled, #BtnSkip:disabled {{
    color: rgba(148, 163, 184, 60);
    border: 1px solid rgba(148, 163, 184, 18);
}}

#BtnClear {{
    background: transparent;
    color: {P.TEXT_FAINT};
    border: none;
    border-radius: 7px;
    font-size: 14px;
}}
#BtnClear:hover {{ color: {P.TEXT}; background: {P.GLASS_BG}; }}
#BtnClear:pressed {{ background: {P.GLASS_BG_HOVER}; }}

#BtnStop {{
    background: rgba(248, 113, 113, 16);
    color: rgba(248, 113, 113, 135);
    border: 1px solid rgba(248, 113, 113, 35);
    border-radius: 9px;
    padding: 9px 14px;
}}
#BtnStop:enabled {{ color: {P.ERROR}; border: 1px solid rgba(248, 113, 113, 65); }}
#BtnStop:hover:enabled {{
    color: #FECACA;
    background: rgba(248, 113, 113, 34);
    border: 1px solid rgba(248, 113, 113, 95);
}}
#BtnStop:pressed:enabled {{ background: rgba(248, 113, 113, 52); }}
#BtnStop:disabled {{
    color: rgba(148, 163, 184, 55);
    background: rgba(148, 163, 184, 10);
    border: 1px solid rgba(148, 163, 184, 18);
}}

/* ---- Splitter ------------------------------------------------------ */
QSplitter::handle {{ background: {P.DIVIDER}; width: 1px; }}
QSplitter::handle:hover {{ background: {P.ACCENT_SOFT_BORDER}; }}

/* ---- Queue pane ---------------------------------------------------- */
#PaneLabel, #ConsolePaneLabel {{
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    color: {P.TEXT_FAINT};
}}
#CountBadge {{
    background: {P.ACCENT_SOFT_BG};
    color: {P.ACCENT};
    border: 1px solid {P.ACCENT_SOFT_BORDER};
    border-radius: 6px;
    font-size: 10px;
    font-weight: 600;
    padding: 1px 7px;
}}
#SearchBox {{
    background: {P.GLASS_BG};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 9px;
    color: {P.TEXT_MUTED};
    font-size: 12px;
    padding: 6px 10px;
}}
#SearchBox:focus {{
    border: 1px solid {P.FOCUS_BORDER};
    background: {P.FOCUS_GLOW};
    color: {P.TEXT};
}}
#QueueList {{ background: transparent; border: none; }}
#QueueList::item {{
    background: transparent;
    border: none;
    padding: 0px;
    border-radius: 12px;
}}
#QueueList::item:selected {{ background: {P.ACCENT_SOFT_BG}; border-radius: 12px; }}
#EmptyState {{
    color: {P.TEXT_FAINT};
    background: transparent;
    font-size: 12px;
}}
#QueuePane[dropActive="true"] {{
    background: rgba(0, 217, 255, 26);
    border-right: 2px solid {P.FOCUS_BORDER};
}}

/* ---- Bulk bar ------------------------------------------------------ */
#BulkBar {{
    background: {P.ACCENT_SOFT_BG};
    border-top: 1px solid {P.ACCENT_SOFT_BORDER};
}}
#BulkLabel {{ color: {P.ACCENT}; font-size: 11px; font-weight: 600; }}

/* ---- Console ------------------------------------------------------- */
#ConsolePane {{
    background: rgba(5, 7, 13, 210);
    border-left: 1px solid {P.DIVIDER};
}}
#ConsoleToolbar {{
    background: transparent;
    border-bottom: 1px solid {P.DIVIDER};
}}
#Console {{
    background: transparent;
    color: rgba(226, 232, 240, 175);
    border: none;
    border-top: 1px solid {P.DIVIDER};
    font-family: {P.MONO_FONTS};
    font-size: 12px;
    padding: 14px;
    selection-background-color: {P.ACCENT};
    selection-color: {P.WINDOW_BG};
}}

/* ---- Progress ------------------------------------------------------ */
#GlobalProgress {{
    background: rgba(148, 163, 184, 30);
    border: none;
    border-radius: 2px;
    max-height: 3px;
}}
#GlobalProgress::chunk {{ background: {P.PROGRESS_GRADIENT}; border-radius: 2px; }}
#AfterLabel {{
    color: {P.TEXT_FAINT};
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1.5px;
}}

/* ---- Scrollbars ---------------------------------------------------- */
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 0; border: none; }}
QScrollBar::handle:vertical {{
    background: rgba(148, 163, 184, 55);
    border-radius: 4px;
    min-height: 24px;
}}
QScrollBar::handle:vertical:hover {{ background: rgba(148, 163, 184, 95); }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 0; border: none; }}
QScrollBar::handle:horizontal {{
    background: rgba(148, 163, 184, 55);
    border-radius: 4px;
    min-width: 24px;
}}
QScrollBar::handle:horizontal:hover {{ background: rgba(148, 163, 184, 95); }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* ---- Menus --------------------------------------------------------- */
QMenuBar {{
    background: transparent;
    color: {P.TEXT_MUTED};
    font-size: 12px;
    border-bottom: 1px solid {P.DIVIDER};
    padding: 2px 4px;
}}
QMenuBar::item {{ padding: 4px 10px; border-radius: 7px; }}
QMenuBar::item:selected {{ background: {P.GLASS_BG_HOVER}; color: {P.TEXT}; }}
QMenu {{
    background: {P.POPUP_BG};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 11px;
    color: rgba(226, 232, 240, 205);
    font-size: 12px;
    padding: 6px;
}}
QMenu::item {{ padding: 6px 24px 6px 14px; border-radius: 7px; }}
QMenu::item:selected {{ background: {P.ACCENT_SOFT_BG}; color: #ffffff; }}
QMenu::item:disabled {{ color: {P.TEXT_FAINT}; }}
QMenu::separator {{ height: 1px; background: {P.DIVIDER}; margin: 4px 8px; }}

/* ---- Queue card ---------------------------------------------------- */
QFrame#QueueCard {{
    background: rgba(148, 163, 184, 20);
    border: 1px solid rgba(148, 163, 184, 42);
    border-radius: 12px;
}}
QFrame#QueueCard[elevated="true"] {{
    background: rgba(148, 163, 184, 34);
    border: 1px solid rgba(148, 163, 184, 62);
}}
QFrame#QueueCard[active="true"] {{
    border: 1px solid {P.ACCENT_SOFT_BORDER};
    background: rgba(0, 217, 255, 20);
}}
QFrame#QueueCard #DragHandle {{ color: rgba(148, 163, 184, 85); font-size: 14px; }}
QFrame#QueueCard #Thumb {{
    background: rgba(0, 0, 0, 110);
    border: 1px solid rgba(148, 163, 184, 45);
    border-radius: 9px;
}}
QFrame#QueueCard #CardTitle {{ color: {P.TEXT}; font-size: 13px; font-weight: 600; }}
QFrame#QueueCard #CardMeta {{ color: {P.TEXT_FAINT}; font-size: 11px; }}
QFrame#QueueCard #StatusChip {{
    border-radius: 7px;
    padding: 1px 9px;
    font-size: 10px;
    font-weight: 600;
}}
QFrame#QueueCard #Progress {{
    background: rgba(148, 163, 184, 40);
    border: none;
    border-radius: 3px;
}}
QFrame#QueueCard #Progress::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {P.ACCENT}, stop:1 {P.ACCENT_ALT});
    border-radius: 3px;
}}
QFrame#QueueCard #Percent {{ color: {P.TEXT_MUTED}; font-size: 10px; }}
QFrame#QueueCard #IconBtn {{
    background: {P.GLASS_BG};
    color: {P.TEXT_FAINT};
    border: 1px solid rgba(148, 163, 184, 32);
    border-radius: 7px;
    font-size: 11px;
}}
QFrame#QueueCard #IconBtn:hover {{
    background: {P.GLASS_BG_HOVER};
    color: {P.TEXT};
    border: 1px solid rgba(148, 163, 184, 55);
}}
QFrame#QueueCard #IconBtn:pressed {{ background: rgba(148, 163, 184, 42); }}

/* ---- Tooltip ------------------------------------------------------- */
QToolTip {{
    background: {P.POPUP_BG};
    color: {P.TEXT};
    border: 1px solid {P.GLASS_BORDER};
    border-radius: 7px;
    padding: 5px 9px;
    font-size: 11px;
}}
"""
