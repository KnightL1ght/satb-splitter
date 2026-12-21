"""Concert-desk Light & Dark themes for the SATB Splitter desktop UI.

Ivory score paper, ink, and a choir-wine accent in light mode.
Warm charcoal, cream type, and a champagne accent in dark mode.
The masthead stays dark in both themes so status chips and the
primary action read the same way.
"""

from __future__ import annotations

import struct
import tempfile
import zlib
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication, QWidget


def _encode_rgba_png(width: int, height: int, rgba: bytes) -> bytes:
    """Encode raw RGBA bytes as a minimal PNG without requiring QApplication."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    raw_rows = b"".join(
        b"\x00" + rgba[y * width * 4 : (y + 1) * width * 4] for y in range(height)
    )
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows, 9))
        + chunk(b"IEND", b"")
    )


def _dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    denom = dx * dx + dy * dy
    t = 0.0 if denom == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / denom))
    nx, ny = x1 + t * dx, y1 + t * dy
    return ((px - nx) ** 2 + (py - ny) ** 2) ** 0.5


def _ensure_ui_icons(theme: str, chevron_hex: str, check_hex: str) -> dict[str, str]:
    """Write cached PNG indicators for checkboxes, combos, and spinboxes."""
    out_dir = Path(tempfile.gettempdir()) / "satb_splitter_ui_icons"
    out_dir.mkdir(parents=True, exist_ok=True)

    def rgb(hex_color: str) -> tuple[int, int, int]:
        h = hex_color.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    chev = rgb(chevron_hex)
    tick = rgb(check_hex)

    def render_segs(
        size: int,
        segs: list[tuple[float, float, float, float]],
        color: tuple[int, int, int],
        stroke: float,
    ) -> bytes:
        buf = bytearray(size * size * 4)
        for y in range(size):
            for x in range(size):
                d = min(_dist_seg(x + 0.5, y + 0.5, *s) for s in segs)
                alpha = max(0.0, min(1.0, stroke + 0.6 - d))
                idx = (y * size + x) * 4
                buf[idx] = color[0]
                buf[idx + 1] = color[1]
                buf[idx + 2] = color[2]
                buf[idx + 3] = int(round(alpha * 255))
        return _encode_rgba_png(size, size, bytes(buf))

    tag = f"{theme}_{chevron_hex.lstrip('#')}_{check_hex.lstrip('#')}"
    specs = {
        "check": (
            out_dir / f"check_{tag}.png",
            16,
            [(3.2, 8.2, 6.6, 11.6), (6.6, 11.6, 12.6, 4.2)],
            tick,
            1.25,
        ),
        "chev_down": (
            out_dir / f"chev_down_{tag}.png",
            12,
            [(2.4, 4.2, 6.0, 7.8), (6.0, 7.8, 9.6, 4.2)],
            chev,
            1.05,
        ),
        "chev_up": (
            out_dir / f"chev_up_{tag}.png",
            12,
            [(2.4, 7.8, 6.0, 4.2), (6.0, 4.2, 9.6, 7.8)],
            chev,
            1.05,
        ),
    }
    urls: dict[str, str] = {}
    for key, (path, size, segs, color, stroke) in specs.items():
        if not path.is_file():
            path.write_bytes(render_segs(size, segs, color, stroke))
        urls[key] = path.as_posix()
    return urls


# Light brand constants kept for callers that still read the module globals.
BG = "#f3eee6"
SURFACE = "#fffdf9"
SURFACE_2 = "#f7f3ec"
SURFACE_3 = "#efe8dc"
BORDER = "#e6dccf"
BORDER_STRONG = "#d4c6b2"
TEXT = "#1c1612"
TEXT_MUTED = "#6f6458"
PRIMARY = "#7a2433"
PRIMARY_HOVER = "#641c29"
PRIMARY_SOFT = "#f8ecee"
SUCCESS = "#146b42"
SUCCESS_SOFT = "#e7f6ee"
WARNING = "#8a5a00"
WARNING_SOFT = "#fbf4e4"
DANGER = "#b42318"
DANGER_SOFT = "#fdeceb"
ACCENT_SA = "#8b5cf6"
ACCENT_TB = "#14b8a6"

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "name": "light",
        "bg": "#f3eee6",
        "surface": "#fffdf9",
        "surface_2": "#f7f3ec",
        "surface_3": "#efe8dc",
        "border": "#e6dccf",
        "border_strong": "#d4c6b2",
        "text": "#1c1612",
        "text_secondary": "#3f352c",
        "text_muted": "#6f6458",
        "disabled_text": "#a3988a",
        "disabled_bg": "#f3eee6",
        "primary": "#7a2433",
        "primary_hover": "#641c29",
        "primary_pressed": "#511622",
        "primary_text": "#ffffff",
        "primary_soft": "#f8ecee",
        "primary_soft_text": "#7a2433",
        "success": "#146b42",
        "success_soft": "#e7f6ee",
        "success_border": "#b7e0c8",
        "success_button": "#146b42",
        "success_button_hover": "#0f5534",
        "warning": "#8a5a00",
        "warning_soft": "#fbf4e4",
        "warning_border": "#efd7a4",
        "danger": "#b42318",
        "danger_soft": "#fdeceb",
        "danger_border": "#f5c2bc",
        "hero_bg": "#2a1e24",
        "hero_border": "#3d2a32",
        "hero_title": "#faf6f1",
        "hero_sub": "#e2d0c4",
        "hero_accent": "#e7c89a",
        "hero_chip_bg": "rgba(255, 248, 240, 0.08)",
        "hero_chip_text": "#f6efe6",
        "hero_chip_border": "rgba(255, 248, 240, 0.18)",
        "hero_ok_bg": "rgba(90, 190, 140, 0.18)",
        "hero_ok_text": "#d8f8e8",
        "hero_ok_border": "rgba(150, 220, 180, 0.42)",
        "hero_warn_bg": "rgba(230, 170, 80, 0.18)",
        "hero_warn_text": "#ffe6bc",
        "hero_warn_border": "rgba(240, 190, 110, 0.45)",
        "row_bg": "#fbf8f3",
        "row_hover": "#f3ece3",
        "row_selected": "#f8ecee",
        "drop_bg": "#fbf8f3",
        "drop_border": "#d4c6b2",
        "log_bg": "#fbf8f3",
        "log_text": "#2a241e",
        "log_border": "#e6dccf",
        "scrollbar": "#d4c6b2",
        "scrollbar_hover": "#b5a48e",
    },
    "dark": {
        "name": "dark",
        "bg": "#12100e",
        "surface": "#1c1916",
        "surface_2": "#24201c",
        "surface_3": "#2e2924",
        "border": "#3a332c",
        "border_strong": "#524a40",
        "text": "#f7f1e8",
        "text_secondary": "#e4d8c8",
        "text_muted": "#b5a898",
        "disabled_text": "#6f655c",
        "disabled_bg": "#1a1714",
        "primary": "#e7c89a",
        "primary_hover": "#f3ddb6",
        "primary_pressed": "#d7b483",
        "primary_text": "#2a1c12",
        "primary_soft": "#3a2e22",
        "primary_soft_text": "#f0d7b0",
        "success": "#8ee0b8",
        "success_soft": "#13281e",
        "success_border": "#1f5c40",
        "success_button": "#1c7a4d",
        "success_button_hover": "#166340",
        "warning": "#f6d48a",
        "warning_soft": "#3a2c14",
        "warning_border": "#7a5a22",
        "danger": "#ffb4ac",
        "danger_soft": "#3f1816",
        "danger_border": "#7a3330",
        "hero_bg": "#221910",
        "hero_border": "#3a2d22",
        "hero_title": "#f8f1e6",
        "hero_sub": "#d2c2ae",
        "hero_accent": "#e7c89a",
        "hero_chip_bg": "rgba(255, 244, 230, 0.08)",
        "hero_chip_text": "#f6efe4",
        "hero_chip_border": "rgba(255, 244, 230, 0.16)",
        "hero_ok_bg": "rgba(80, 180, 130, 0.18)",
        "hero_ok_text": "#c8f5df",
        "hero_ok_border": "rgba(140, 220, 180, 0.40)",
        "hero_warn_bg": "rgba(220, 160, 70, 0.16)",
        "hero_warn_text": "#ffe3b0",
        "hero_warn_border": "rgba(240, 190, 110, 0.42)",
        "row_bg": "#221e1a",
        "row_hover": "#2c271f",
        "row_selected": "#3a2e22",
        "drop_bg": "#1a1714",
        "drop_border": "#524a40",
        "log_bg": "#100e0c",
        "log_text": "#e7dccb",
        "log_border": "#3a332c",
        "scrollbar": "#4a4238",
        "scrollbar_hover": "#6a5f52",
    },
}


def get_theme_colors(theme: str = "light") -> dict[str, str]:
    """Return color token dictionary for ``'light'`` or ``'dark'``."""
    key = "dark" if str(theme).lower().strip() == "dark" else "light"
    return THEMES[key]


def build_stylesheet(theme: str = "light") -> str:
    """Compile the complete Qt stylesheet for the requested theme."""
    c = get_theme_colors(theme)
    icons = _ensure_ui_icons(c["name"], c["text_secondary"], c["primary_text"])
    mono = '"Cascadia Mono", "JetBrains Mono", "Liberation Mono", "Consolas", "Courier New", monospace'
    serif = '"Liberation Serif", "Noto Serif", "Palatino Linotype", "Palatino", "Georgia", "Times New Roman", serif'
    return f"""
/* ---- Global ---- */
QMainWindow, QDialog {{
    background: {c['bg']};
    color: {c['text']};
}}
QWidget {{
    color: {c['text']};
    font-size: 13px;
}}
QLabel {{
    color: {c['text']};
    background: transparent;
}}
QToolTip {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 6px;
    padding: 6px 8px;
    font-size: 12px;
}}
QLabel#heroTitle {{
    font-family: {serif};
    font-size: 20px;
    font-weight: 600;
    color: {c['text']};
    letter-spacing: -0.3px;
}}
QLabel#heroSub {{
    font-size: 12.5px;
    color: {c['text_muted']};
}}
QLabel#muted {{
    color: {c['text_muted']};
    font-size: 12px;
}}
QLabel#stepLabel {{
    color: {c['text_secondary']};
    font-size: 12.5px;
    font-weight: 600;
}}
QLabel#emptyTitle {{
    color: {c['text']};
    font-family: {serif};
    font-size: 18px;
    font-weight: 600;
    letter-spacing: -0.2px;
}}
QLabel#dropTitle {{
    color: {c['text']};
    font-size: 15px;
    font-weight: 700;
    letter-spacing: -0.2px;
    background: transparent;
}}
QLabel#dropSub {{
    color: {c['text_muted']};
    font-size: 12px;
    background: transparent;
}}
QLabel#dialogTitle {{
    font-family: {serif};
    font-size: 20px;
    font-weight: 600;
    color: {c['text']};
    letter-spacing: -0.3px;
}}
QLabel#badgeOk {{
    color: {c['success']};
    font-weight: 600;
    font-size: 12px;
}}
QLabel#badgeBad {{
    color: {c['danger']};
    font-weight: 600;
    font-size: 12px;
}}
QLabel#sectionTitle {{
    font-size: 13px;
    font-weight: 700;
    color: {c['text']};
    letter-spacing: -0.1px;
}}
QLabel#subSectionTitle {{
    font-size: 10.5px;
    font-weight: 700;
    color: {c['text_muted']};
    letter-spacing: 0.8px;
    padding-top: 6px;
}}
QLabel#countPill {{
    background: {c['primary_soft']};
    color: {c['primary_soft_text']};
    border: 1px solid transparent;
    font-weight: 600;
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
}}
QLabel#statusPillOk {{
    background: {c['success_soft']};
    color: {c['success']};
    border: 1px solid {c['success_border']};
    font-weight: 600;
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
}}
QLabel#statusPillBad {{
    background: {c['danger_soft']};
    color: {c['danger']};
    border: 1px solid {c['danger_border']};
    font-weight: 600;
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
}}
QLabel#statusPillWarn {{
    background: {c['warning_soft']};
    color: {c['warning']};
    border: 1px solid {c['warning_border']};
    font-weight: 600;
    font-size: 11px;
    padding: 3px 9px;
    border-radius: 999px;
}}

/* ---- Cards, Metrics & Hero ---- */
QFrame#card {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#metricsBar {{
    background: {c['surface']};
    border: 1px solid {c['border']};
    border-radius: 12px;
}}
QFrame#kpiCard {{
    background: transparent;
    border: none;
    border-radius: 0px;
}}
QFrame#vDivider {{
    background: {c['border']};
    max-width: 1px;
    min-width: 1px;
    margin-top: 12px;
    margin-bottom: 12px;
}}
QFrame#hDivider {{
    background: {c['border']};
    max-height: 1px;
    min-height: 1px;
    margin-top: 4px;
    margin-bottom: 2px;
}}
QLabel#kpiTitle {{
    color: {c['text_muted']};
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.7px;
}}
QLabel#kpiValue {{
    color: {c['text']};
    font-size: 22px;
    font-weight: 700;
    letter-spacing: -0.4px;
}}
QLabel#kpiSub {{
    color: {c['text_muted']};
    font-size: 11.5px;
}}
QFrame#dropZone {{
    background: {c['drop_bg']};
    border: 1.5px dashed {c['drop_border']};
    border-radius: 12px;
}}
QFrame#dropZone:hover {{
    border-color: {c['primary']};
    background: {c['primary_soft']};
}}
QFrame#dropZone[dragging="true"] {{
    border: 1.5px solid {c['primary']};
    background: {c['primary_soft']};
}}
QFrame#hero {{
    background: {c['hero_bg']};
    border: 1px solid {c['hero_border']};
    border-bottom: 2px solid {c['hero_accent']};
    border-radius: 14px;
}}
QLabel#heroTitleOnDark {{
    color: {c['hero_title']};
    background: transparent;
    font-family: {serif};
    font-size: 20px;
    font-weight: 600;
    letter-spacing: -0.35px;
}}
QLabel#heroSubOnDark {{
    color: {c['hero_sub']};
    background: transparent;
    font-size: 12px;
    font-weight: 500;
    letter-spacing: 0.1px;
}}
QLabel#heroPillOk {{
    background: {c['hero_ok_bg']};
    color: {c['hero_ok_text']};
    border: 1px solid {c['hero_ok_border']};
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#heroPillWarn {{
    background: {c['hero_warn_bg']};
    color: {c['hero_warn_text']};
    border: 1px solid {c['hero_warn_border']};
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}}
QLabel#heroPillInfo {{
    background: {c['hero_chip_bg']};
    color: {c['hero_chip_text']};
    border: 1px solid {c['hero_chip_border']};
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 600;
}}

/* ---- Buttons ---- */
QPushButton {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
    min-height: 18px;
}}
QPushButton:hover {{
    background: {c['surface_3']};
    border-color: {c['primary']};
    color: {c['text']};
}}
QPushButton:pressed {{
    background: {c['surface_3']};
}}
QPushButton:focus {{
    border: 1px solid {c['primary']};
}}
QPushButton:disabled {{
    color: {c['disabled_text']};
    background: {c['disabled_bg']};
    border-color: {c['border']};
}}
QPushButton#primary {{
    background: {c['primary']};
    color: {c['primary_text']};
    border: 1px solid {c['primary']};
    border-radius: 8px;
    padding: 7px 16px;
    font-size: 12.5px;
    font-weight: 700;
}}
QPushButton#primary:hover {{
    background: {c['primary_hover']};
    border-color: {c['primary_hover']};
    color: {c['primary_text']};
}}
QPushButton#primary:pressed {{
    background: {c['primary_pressed']};
    border-color: {c['primary_pressed']};
}}
QPushButton#primary:disabled {{
    background: {c['disabled_bg']};
    color: {c['disabled_text']};
    border-color: {c['border']};
}}
QPushButton#heroPrimary {{
    background: #f3e2c4;
    color: #2a1c12;
    border: 1px solid #e7c89a;
    border-radius: 8px;
    padding: 7px 16px;
    font-size: 13px;
    font-weight: 700;
}}
QPushButton#heroPrimary:hover {{
    background: #ffe9c8;
    border-color: #f3e2c4;
    color: #2a1c12;
}}
QPushButton#heroPrimary:pressed {{
    background: #e4d0aa;
    color: #2a1c12;
}}
QPushButton#heroPrimary:focus {{
    border: 2px solid #fff6e8;
}}
QPushButton#heroPrimary:disabled {{
    background: rgba(255, 248, 240, 0.12);
    color: rgba(255, 244, 230, 0.45);
    border-color: rgba(255, 248, 240, 0.08);
}}
QPushButton#ghost {{
    background: {c['surface']};
    color: {c['text_secondary']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#ghost:hover {{
    background: {c['surface_3']};
    color: {c['text']};
    border-color: {c['primary']};
}}
QPushButton#heroGhost {{
    background: rgba(255, 248, 240, 0.06);
    color: #f6efe6;
    border: 1px solid rgba(255, 248, 240, 0.18);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#heroGhost:hover {{
    background: rgba(255, 248, 240, 0.14);
    color: #ffffff;
    border-color: rgba(255, 248, 240, 0.32);
}}
QPushButton#heroGhost:pressed {{
    background: rgba(255, 248, 240, 0.20);
}}
QPushButton#danger {{
    background: {c['danger_soft']};
    color: {c['danger']};
    border: 1px solid {c['danger_border']};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#danger:hover {{
    border-color: {c['danger']};
    background: {c['danger_soft']};
}}
QPushButton#danger:disabled {{
    color: {c['disabled_text']};
    background: {c['disabled_bg']};
    border-color: {c['border']};
}}
QPushButton#heroDanger {{
    background: rgba(220, 70, 60, 0.16);
    color: #ffd4ce;
    border: 1px solid rgba(255, 170, 160, 0.45);
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#heroDanger:hover {{
    background: rgba(220, 70, 60, 0.30);
    color: #ffffff;
}}
QPushButton#success {{
    background: {c['success_button']};
    color: #ffffff;
    border: 1px solid {c['success_button']};
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 12.5px;
    font-weight: 700;
}}
QPushButton#success:hover {{
    background: {c['success_button_hover']};
    border-color: {c['success_button_hover']};
    color: #ffffff;
}}
QPushButton#success:disabled {{
    background: {c['disabled_bg']};
    color: {c['disabled_text']};
    border: 1px solid {c['border']};
}}
QPushButton#subtle {{
    background: transparent;
    color: {c['text_secondary']};
    border: 1px solid {c['border']};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12.5px;
    font-weight: 600;
}}
QPushButton#subtle:hover {{
    background: {c['surface_2']};
    color: {c['text']};
    border-color: {c['border_strong']};
}}
QPushButton#subtle:disabled {{
    color: {c['disabled_text']};
    background: transparent;
    border-color: {c['border']};
}}
QPushButton#nudge {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 4px 0px;
    min-width: 32px;
    font-size: 13px;
    font-weight: 700;
}}
QPushButton#nudge:hover {{
    background: {c['surface_3']};
    border-color: {c['primary']};
}}

/* ---- Inputs & Checkboxes ---- */
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12.5px;
    min-height: 20px;
    selection-background-color: {c['primary']};
    selection-color: {c['primary_text']};
}}
QLineEdit:hover, QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover {{
    border-color: {c['text_muted']};
}}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {{
    border: 1.5px solid {c['primary']};
    background: {c['surface']};
}}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled {{
    color: {c['disabled_text']};
    background: {c['disabled_bg']};
    border-color: {c['border']};
}}
QComboBox::drop-down {{
    border: none;
    width: 26px;
}}
QComboBox::down-arrow {{
    image: url({icons['chev_down']});
    width: 11px;
    height: 11px;
}}
QComboBox QAbstractItemView {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 8px;
    selection-background-color: {c['primary_soft']};
    selection-color: {c['primary_soft_text']};
    outline: none;
    padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button,
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
    background: transparent;
    border: none;
    border-left: 1px solid {c['border']};
    width: 18px;
}}
QSpinBox::up-button:hover, QSpinBox::down-button:hover,
QDoubleSpinBox::up-button:hover, QDoubleSpinBox::down-button:hover {{
    background: {c['surface_3']};
}}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url({icons['chev_up']});
    width: 9px;
    height: 9px;
}}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url({icons['chev_down']});
    width: 9px;
    height: 9px;
}}
QCheckBox {{
    spacing: 8px;
    font-size: 12.5px;
    color: {c['text']};
}}
QCheckBox:disabled {{
    color: {c['disabled_text']};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {c['border_strong']};
    background: {c['surface']};
}}
QCheckBox::indicator:hover {{
    border-color: {c['primary']};
}}
QCheckBox::indicator:checked {{
    background: {c['primary']};
    border: 1px solid {c['primary']};
    image: url({icons['check']});
}}
QCheckBox::indicator:disabled {{
    background: {c['disabled_bg']};
    border-color: {c['border']};
}}
QCheckBox#voiceSoprano, QCheckBox#voiceAlto, QCheckBox#voiceTenor,
QCheckBox#voiceBass, QCheckBox#voiceSatb {{
    spacing: 6px;
    padding: 5px 10px 5px 8px;
    border-radius: 999px;
    border: 1px solid {c['border']};
    background: {c['surface_2']};
    font-weight: 600;
}}
QCheckBox#voiceSoprano:hover, QCheckBox#voiceAlto:hover, QCheckBox#voiceTenor:hover,
QCheckBox#voiceBass:hover, QCheckBox#voiceSatb:hover {{
    border-color: {c['border_strong']};
}}
QCheckBox#voiceSoprano:checked {{
    background: rgba(139, 92, 246, 0.16);
    border-color: #8b5cf6;
    color: {c['text']};
}}
QCheckBox#voiceAlto:checked {{
    background: rgba(236, 72, 153, 0.16);
    border-color: #ec4899;
    color: {c['text']};
}}
QCheckBox#voiceTenor:checked {{
    background: rgba(20, 184, 166, 0.16);
    border-color: #14b8a6;
    color: {c['text']};
}}
QCheckBox#voiceBass:checked {{
    background: rgba(99, 102, 241, 0.16);
    border-color: #6366f1;
    color: {c['text']};
}}
QCheckBox#voiceSatb:checked {{
    background: rgba(176, 74, 98, 0.16);
    border-color: #b04a62;
    color: {c['text']};
}}

/* ---- Lists / Tables / Text ---- */
QListWidget {{
    background: transparent;
    color: {c['text']};
    border: none;
    padding: 0px;
    outline: none;
}}
QListWidget[dragging="true"] {{
    background: {c['primary_soft']};
    border: 1.5px solid {c['primary']};
    border-radius: 10px;
}}
QTreeWidget, QTableWidget {{
    background: {c['surface']};
    color: {c['text']};
    alternate-background-color: {c['surface_2']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    padding: 2px;
    outline: none;
    gridline-color: {c['border']};
    selection-background-color: {c['primary_soft']};
    selection-color: {c['text']};
}}
QTableWidget::item {{
    padding: 6px 8px;
    border: none;
}}
QTableWidget::item:selected {{
    background: {c['primary_soft']};
    color: {c['text']};
}}
QListWidget::item {{
    background: {c['row_bg']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    margin: 2px 0px;
    padding: 1px;
    min-height: 52px;
}}
QListWidget::item:selected {{
    background: {c['row_selected']};
    border: 1px solid {c['primary']};
    color: {c['text']};
}}
QListWidget::item:hover:!selected {{
    background: {c['row_hover']};
    border-color: {c['border_strong']};
}}
QListWidget QLabel {{
    background: transparent;
}}
QPlainTextEdit, QTextEdit {{
    background: {c['surface_2']};
    color: {c['text']};
    border: 1px solid {c['border']};
    border-radius: 10px;
    font-family: {mono};
    font-size: 12px;
    padding: 12px;
    selection-background-color: {c['primary']};
    selection-color: {c['primary_text']};
}}
QPlainTextEdit#logConsole, QPlainTextEdit#monoPane {{
    background: {c['log_bg']};
    color: {c['log_text']};
    border: 1px solid {c['log_border']};
    border-radius: 10px;
    font-family: {mono};
    font-size: 12px;
    padding: 12px;
}}
QHeaderView::section {{
    background: {c['surface_2']};
    color: {c['text_muted']};
    font-weight: 700;
    font-size: 11px;
    letter-spacing: 0.4px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid {c['border_strong']};
    border-right: 1px solid {c['border']};
}}

/* ---- Tabs ---- */
QTabWidget::pane {{
    border: none;
    background: transparent;
    top: 0px;
}}
QTabBar::tab {{
    background: transparent;
    color: {c['text_muted']};
    border: none;
    border-bottom: 2px solid transparent;
    padding: 9px 14px 8px 14px;
    margin-right: 2px;
    font-weight: 600;
    font-size: 13px;
}}
QTabBar::tab:selected {{
    color: {c['primary']};
    border-bottom: 2px solid {c['primary']};
}}
QTabBar::tab:hover:!selected {{
    color: {c['text']};
    border-bottom: 2px solid {c['border_strong']};
}}

/* ---- Progress / Status / Menus ---- */
QProgressBar {{
    border: none;
    border-radius: 4px;
    background: {c['border']};
    min-height: 8px;
    max-height: 8px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    border-radius: 4px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {c['primary']}, stop:1 {c['hero_accent']});
}}
QStatusBar {{
    background: {c['bg']};
    color: {c['text_muted']};
    border-top: 1px solid {c['border']};
    font-size: 12px;
    padding: 2px 8px;
}}
QMenuBar {{
    background: {c['bg']};
    color: {c['text_secondary']};
    border-bottom: 1px solid transparent;
    padding: 2px 8px;
    font-size: 12.5px;
}}
QMenuBar::item {{
    padding: 5px 10px;
    border-radius: 6px;
    background: transparent;
}}
QMenuBar::item:selected {{
    background: {c['surface']};
    color: {c['text']};
}}
QMenu {{
    background: {c['surface']};
    color: {c['text']};
    border: 1px solid {c['border_strong']};
    border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 6px 22px 6px 12px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {c['primary_soft']};
    color: {c['primary_soft_text']};
}}
QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 4px 2px;
}}
QScrollBar::handle:vertical {{
    background: {c['scrollbar']};
    border-radius: 5px;
    min-height: 32px;
}}
QScrollBar::handle:vertical:hover {{
    background: {c['scrollbar_hover']};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    height: 0;
    width: 0;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px 4px;
}}
QScrollBar::handle:horizontal {{
    background: {c['scrollbar']};
    border-radius: 5px;
    min-width: 32px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {c['scrollbar_hover']};
}}
QSplitter::handle {{
    background: transparent;
}}
QSplitter::handle:hover {{
    background: {c['border_strong']};
    border-radius: 2px;
    margin: 10px 3px;
}}
"""


LIGHT_STYLESHEET = build_stylesheet("light")
DARK_STYLESHEET = build_stylesheet("dark")
STYLESHEET = LIGHT_STYLESHEET


def apply_app_theme(app: QApplication, theme: str = "light") -> str:
    """Apply Fusion style, explicit QPalette, typography, and studio stylesheet.

    Returns the normalized theme name (``'light'`` or ``'dark'``).
    """
    c = get_theme_colors(theme)
    app.setStyle("Fusion")

    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(c["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Base, QColor(c["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(c["surface_2"]))
    pal.setColor(QPalette.ColorRole.Text, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(c["text_muted"]))
    pal.setColor(QPalette.ColorRole.Button, QColor(c["surface"]))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(c["primary"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(c["primary_text"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(c["surface"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(c["text"]))
    pal.setColor(QPalette.ColorRole.Link, QColor(c["primary"]))

    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.WindowText,
        QColor(c["disabled_text"]),
    )
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.Text,
        QColor(c["disabled_text"]),
    )
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.ButtonText,
        QColor(c["disabled_text"]),
    )
    app.setPalette(pal)

    font = QFont()
    font.setFamilies(
        [
            "Segoe UI Variable Text",
            "Segoe UI",
            "Liberation Sans",
            "Noto Sans",
            "DejaVu Sans",
            "Arial",
        ]
    )
    font.setPointSizeF(10.0)
    font.setHintingPreference(QFont.HintingPreference.PreferDefaultHinting)
    app.setFont(font)

    app.setStyleSheet(DARK_STYLESHEET if c["name"] == "dark" else LIGHT_STYLESHEET)
    return c["name"]


def apply_card_shadow(widget: QWidget, theme: str = "light") -> None:
    """Keep panels flat. Depth comes from the warm surface stacked on the page."""
    widget.setGraphicsEffect(None)
