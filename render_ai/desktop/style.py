"""Look of the desktop app, after the reference screenshot: light grid canvas, white floating panels,
round icon rail on the left, properties panel on the right, dark pill action bar at the bottom, purple accent."""
from __future__ import annotations

LIGHT = {
    "canvas": "#f3f3f7", "grid": "#e7e7ee", "panel": "#ffffff", "line": "#ececf2", "line_strong": "#dcdce6",
    "ink": "#17151f", "text": "#2b2936", "muted": "#8b899a", "faint": "#b9b7c6",
    "accent": "#5b4cdb", "accent_hover": "#4c3ec9", "accent_soft": "#eeecfd", "accent_dis": "#cfcbf3",
    "dark": "#1d1b28", "dark_line": "#34313f", "bar_text": "#c9c7d6", "bar_dis": "#6f6c7e",
    "green": "#3f8f33", "green_soft": "#e5f3e1", "orange": "#c26a12", "orange_soft": "#fdf0e1",
    "red": "#d23a4a", "red_soft": "#fde7ea", "pink": "#e0457b",
    "dis_bg": "#fafafc", "head_bg": "#f7f7fa", "gray_bg": "#f0f0f4", "on_accent": "#ffffff",
}
DARK = {
    "canvas": "#14131b", "grid": "#1e1d28", "panel": "#1d1c27", "line": "#2c2b38", "line_strong": "#3b3a4a",
    "ink": "#f2f1f7", "text": "#d7d5e2", "muted": "#9290a5", "faint": "#62607a",
    "accent": "#7c6dff", "accent_hover": "#9185ff", "accent_soft": "#2b2748", "accent_dis": "#3a3470",
    "dark": "#2e2c3d", "dark_line": "#444257", "bar_text": "#d7d5e2", "bar_dis": "#77758b",
    "green": "#62c453", "green_soft": "#1e3320", "orange": "#ec9440", "orange_soft": "#3a2a17",
    "red": "#ff7482", "red_soft": "#40202a", "pink": "#ff6a9c",
    "dis_bg": "#232230", "head_bg": "#232230", "gray_bg": "#2a2938", "on_accent": "#ffffff",
}
C = dict(LIGHT)  # the active palette; mutated in place by set_theme so widgets reading C[...] follow it


def set_theme(name: str) -> None:
    C.clear()
    C.update(DARK if name == "dark" else LIGHT)

from pathlib import Path

FONT = "Segoe UI"
CHEVRON = (Path(__file__).resolve().parent / "assets" / "chevron.png").as_posix()

_QSS = """
* {{ font-family: "{font}", "Inter", "DejaVu Sans", sans-serif; font-size: 13px; color: {text}; }}
QMainWindow, #Root {{ background: {canvas}; }}
QToolTip {{ background: {dark}; color: {on_accent}; border: none; padding: 4px 8px; border-radius: 6px; }}

/* top bar */
#TopBar {{ background: {panel}; border-bottom: 1px solid {line}; }}
#Logo {{ font-size: 20px; font-weight: 800; color: {ink}; }}
#ProjectTitle {{ font-weight: 600; color: {ink}; }}
#ProjectMeta {{ color: {muted}; }}
QComboBox#ProjectPicker {{ border: none; background: transparent; font-weight: 600; color: {ink}; padding: 4px 6px; }}
QComboBox#ProjectPicker::drop-down {{ border: none; width: 16px; }}

/* buttons */
QPushButton {{ background: {panel}; border: 1px solid {line_strong}; border-radius: 15px; padding: 6px 14px;
    font-weight: 600; color: {ink}; }}
QPushButton:hover {{ border-color: {accent}; color: {accent}; }}
QPushButton:disabled {{ color: {faint}; border-color: {line}; background: {dis_bg}; }}
QPushButton[kind="primary"] {{ background: {accent}; border: 1px solid {accent}; color: white; }}
QPushButton[kind="primary"]:hover {{ background: {accent_hover}; color: white; }}
QPushButton[kind="primary"]:disabled {{ background: {accent_dis}; border-color: {accent_dis}; color: {on_accent}; }}
QPushButton[kind="ghost"] {{ border: none; background: transparent; color: {text}; padding: 4px 8px; }}
QPushButton[kind="ghost"]:hover {{ color: {accent}; }}
QPushButton[kind="round"] {{ border-radius: 17px; min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
    padding: 0; font-size: 15px; border: 1px solid {line}; }}
QPushButton[kind="danger"]:hover {{ border-color: {red}; color: {red}; }}

/* left rail */
QPushButton[kind="rail"] {{ border-radius: 22px; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px;
    padding: 0; font-size: 18px; border: none; background: {panel}; color: {ink}; }}
QPushButton[kind="rail"]:hover {{ background: {accent_soft}; color: {accent}; }}
QPushButton[kind="rail"]:checked {{ background: {accent}; color: white; }}
#RailLabel {{ background: {dark}; color: white; border-radius: 6px; padding: 3px 8px; font-size: 12px; font-weight: 600; }}

/* floating chips on the canvas */
#Chip {{ background: {panel}; border-radius: 18px; border: 1px solid {line}; }}
#Toggle {{ background: {green}; border-radius: 16px; }}
#Toggle QPushButton {{ border: none; border-radius: 13px; background: transparent; color: white; padding: 4px 12px;
    font-weight: 700; }}
#Toggle QPushButton:checked {{ background: {panel}; color: {ink}; }}

/* cards on the canvas */
#Card {{ background: {panel}; border: 1px solid {line}; border-radius: 14px; }}
#Card[selected="true"] {{ border: 2px solid {accent}; }}
#CardTitle {{ font-weight: 700; color: {ink}; }}
#Muted, QLabel[muted="true"] {{ color: {muted}; }}
#SectionTitle {{ font-size: 15px; font-weight: 700; color: {ink}; }}
#Banner {{ border-radius: 12px; padding: 10px 14px; }}
#Banner[tone="error"] {{ background: {red_soft}; color: {red}; }}
#Banner[tone="warn"] {{ background: {orange_soft}; color: {orange}; }}
#Banner[tone="ok"] {{ background: {green_soft}; color: {green}; }}
#Banner[tone="info"] {{ background: {accent_soft}; color: {accent}; }}
QLabel[badge="green"] {{ background: {green_soft}; color: {green}; border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 700; }}
QLabel[badge="orange"] {{ background: {orange_soft}; color: {orange}; border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 700; }}
QLabel[badge="red"] {{ background: {red_soft}; color: {red}; border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 700; }}
QLabel[badge="blue"], QLabel[badge="gray"] {{ background: {accent_soft}; color: {accent}; border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 700; }}
QLabel[badge="gray"] {{ background: {gray_bg}; color: {muted}; }}
#ModePill {{ border-radius: 13px; padding: 4px 12px; font-weight: 700; font-size: 12px; }}
#ModePill[live="true"] {{ background: {green_soft}; color: {green}; }}
#ModePill[live="false"] {{ background: {orange_soft}; color: {orange}; }}

/* right properties panel */
#Panel {{ background: {panel}; border-left: 1px solid {line}; }}
#PanelTabs QPushButton {{ border: none; border-radius: 0; background: transparent; color: {muted}; padding: 10px 4px;
    font-weight: 600; }}
#PanelTabs QPushButton:checked {{ color: {ink}; border-bottom: 2px solid {ink}; }}
#PanelHeader {{ color: {muted}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
#PanelSep {{ background: {line}; max-height: 1px; min-height: 1px; }}
#ActionRow {{ border: none; background: transparent; text-align: left; padding: 8px 0; font-weight: 600; color: {ink};
    border-radius: 0; }}
#ActionRow:hover {{ color: {accent}; }}

/* bottom floating bar */
#BottomBar {{ background: {dark}; border-radius: 12px; }}
#BottomBar QLabel {{ color: {bar_text}; }}
#BottomBar QPushButton {{ background: transparent; border: none; color: white; padding: 8px 14px; border-radius: 8px; }}
#BottomBar QPushButton:hover {{ background: {dark_line}; }}
#BottomBar QPushButton:disabled {{ color: {bar_dis}; }}
#BottomBar QPushButton[kind="primary"] {{ background: {accent}; }}
#BottomBar QPushButton[kind="primary"]:disabled {{ background: {dark_line}; color: {bar_dis}; }}
#BottomSep {{ background: {dark_line}; min-width: 1px; max-width: 1px; }}

/* inputs */
QLineEdit, QPlainTextEdit, QSpinBox, QComboBox {{ background: {panel}; border: 1px solid {line_strong};
    border-radius: 8px; padding: 6px 8px; selection-background-color: {accent}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {accent}; }}
QLineEdit[cell="true"] {{ border-radius: 8px; }}
QTableWidget {{ border: 1px solid {line}; border-radius: 8px; gridline-color: {line}; background: {panel}; }}
QHeaderView::section {{ background: {head_bg}; border: none; border-bottom: 1px solid {line}; padding: 4px;
    color: {muted}; font-size: 11px; font-weight: 700; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {line_strong}; background: {panel}; }}
QCheckBox::indicator:checked {{ background: {accent}; border-color: {accent}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ width: 8px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {line_strong}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {line_strong}; border-radius: 4px; }}

/* toast */
#Toast {{ background: {dark}; color: white; border-radius: 10px; padding: 10px 16px; font-weight: 600; }}
#Toast[tone="error"] {{ background: {red}; }}

QDialog {{ background: {panel}; }}
#Cell {{ border: 1px solid {line_strong}; border-radius: 8px; background: {panel}; }}
#Cell:focus-within {{ border-color: {accent}; }}
QLineEdit#CellEdit {{ border: none; padding: 0; background: transparent; font-weight: 600; }}
QComboBox::drop-down {{ border: none; width: 24px; subcontrol-position: center right; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 16px; height: 16px; }}
QComboBox QLineEdit {{ border: none; padding: 0; background: transparent; }}
QComboBox QAbstractItemView {{ border: 1px solid {line_strong}; background: {panel}; selection-background-color: {accent_soft}; selection-color: {accent}; outline: 0; padding: 4px; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}
#PanelScroll, #PanelScroll > QWidget > QWidget {{ background: {panel}; }}
"""


def qss() -> str:
    return _QSS.format(font=FONT, chevron=CHEVRON, **C)

