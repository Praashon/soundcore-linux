"""Light and dark design palettes and Qt stylesheet generator."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPalette
from PyQt6.QtWidgets import QApplication


@dataclass(frozen=True)
class ThemePalette:
    name: str
    is_dark: bool
    window: str
    sidebar: str
    card: str
    surface_alt: str
    hover: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    accent_on: str
    success: str
    success_soft: str
    warning: str
    warning_soft: str
    danger: str
    danger_soft: str


LIGHT_PALETTE = ThemePalette(
    name="light",
    is_dark=False,
    window="#F4F5F7",
    sidebar="#ECEEF2",
    card="#FFFFFF",
    surface_alt="#F8F9FB",
    hover="#E5E8EE",
    border="#DFE3EA",
    border_strong="#C8CFD9",
    text_primary="#111827",
    text_secondary="#4B5563",
    text_muted="#6B7280",
    accent="#0066FF",
    accent_hover="#0052CC",
    accent_soft="#E8F1FF",
    accent_text="#0052CC",
    accent_on="#FFFFFF",
    success="#15803D",
    success_soft="#DCFCE7",
    warning="#B45309",
    warning_soft="#FEF3C7",
    danger="#B91C1C",
    danger_soft="#FEE2E2",
)

DARK_PALETTE = ThemePalette(
    name="dark",
    is_dark=True,
    window="#101216",
    sidebar="#15181E",
    card="#1A1E26",
    surface_alt="#13161C",
    hover="#232833",
    border="#272D38",
    border_strong="#374050",
    text_primary="#F3F4F6",
    text_secondary="#CBD5E1",
    text_muted="#8B95A5",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_soft="#182842",
    accent_text="#60A5FA",
    accent_on="#FFFFFF",
    success="#22C55E",
    success_soft="#122B1E",
    warning="#F59E0B",
    warning_soft="#2D210E",
    danger="#EF4444",
    danger_soft="#30161A",
)


def detect_system_theme(app: QApplication | None = None) -> str:
    """Return 'dark' or 'light' matching the desktop color scheme."""
    inst = app or QApplication.instance()
    if inst is not None:
        try:
            scheme = inst.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
        except AttributeError:
            pass
        pal = inst.palette()
        win_color = pal.color(QPalette.ColorRole.Window)
        if win_color.lightness() < 128:
            return "dark"
    return "light"


def resolve_palette(mode: str, app: QApplication | None = None) -> ThemePalette:
    if mode == "dark":
        return DARK_PALETTE
    if mode == "light":
        return LIGHT_PALETTE
    return DARK_PALETTE if detect_system_theme(app) == "dark" else LIGHT_PALETTE


def build_stylesheet(p: ThemePalette) -> str:
    return f"""
QMainWindow, QWidget#root {{
    background-color: {p.window};
    color: {p.text_primary};
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {p.text_primary};
    font-family: "Inter", "Noto Sans", "Segoe UI", sans-serif;
}}

QDialog, QMessageBox, QInputDialog {{
    background-color: {p.card};
    color: {p.text_primary};
}}

QFrame#sidebar {{
    background-color: {p.sidebar};
    border-right: 1px solid {p.border};
}}

QFrame#contentArea {{
    background-color: {p.window};
    border: none;
}}

QFrame.card {{
    background-color: {p.card};
    border: 1px solid {p.border};
    border-radius: 14px;
}}

QFrame#deviceCard {{
    background-color: {p.card};
    border: 1px solid {p.border};
    border-radius: 12px;
}}

QFrame#hostRow {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 10px;
}}

QFrame#trackCard {{
    background-color: {p.card};
    border: 1px solid {p.border};
    border-radius: 12px;
}}

QFrame#divider {{
    background-color: {p.border};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}

QLabel#brandTitle {{
    font-size: 16px;
    font-weight: 700;
    color: {p.text_primary};
    letter-spacing: -0.2px;
}}

QLabel#pageTitle {{
    font-size: 22px;
    font-weight: 700;
    color: {p.text_primary};
    letter-spacing: -0.3px;
}}

QLabel#pageSubtitle {{
    font-size: 13px;
    color: {p.text_muted};
}}

QLabel#sectionTitle {{
    font-size: 14px;
    font-weight: 600;
    color: {p.text_primary};
}}

QLabel#deviceName {{
    font-size: 13px;
    font-weight: 600;
    color: {p.text_primary};
}}

QLabel#muted {{
    color: {p.text_muted};
    font-size: 12px;
}}

QLabel#secondary {{
    color: {p.text_secondary};
    font-size: 12px;
}}

QLabel#mono {{
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: {p.text_muted};
}}

QLabel#metricValue {{
    font-size: 15px;
    font-weight: 600;
    color: {p.text_primary};
}}

QLabel.pill {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 7px;
    padding: 2px 8px;
    color: {p.text_secondary};
    font-size: 11px;
    font-weight: 600;
}}

QLabel.pillAccent {{
    background-color: {p.accent_soft};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 2px 8px;
    color: {p.accent_text};
    font-size: 11px;
    font-weight: 600;
}}

QLabel.pillSuccess {{
    background-color: {p.success_soft};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 2px 8px;
    color: {p.success};
    font-size: 11px;
    font-weight: 600;
}}

QLabel#statusConnected {{
    color: {p.success};
    font-size: 11px;
    font-weight: 600;
}}

QLabel#statusDisconnected {{
    color: {p.text_muted};
    font-size: 11px;
    font-weight: 600;
}}

QPushButton {{
    background-color: {p.card};
    color: {p.text_primary};
    border: 1px solid {p.border_strong};
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton:hover {{
    background-color: {p.hover};
    border-color: {p.border_strong};
}}

QPushButton:pressed {{
    background-color: {p.surface_alt};
}}

QPushButton:disabled {{
    color: {p.text_muted};
    background-color: {p.surface_alt};
    border-color: {p.border};
}}

QPushButton#primaryBtn {{
    background-color: {p.accent};
    border: 1px solid {p.accent};
    color: {p.accent_on};
}}

QPushButton#primaryBtn:hover {{
    background-color: {p.accent_hover};
    border-color: {p.accent_hover};
}}

QPushButton#dangerBtn {{
    background-color: {p.danger_soft};
    border: 1px solid transparent;
    color: {p.danger};
}}

QPushButton#dangerBtn:hover {{
    border-color: {p.danger};
}}

QPushButton#ghostBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    color: {p.accent_text};
    padding: 4px 6px;
}}

QPushButton#ghostBtn:hover {{
    background-color: {p.accent_soft};
}}

QPushButton.navBtn {{
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 9px;
    padding: 9px 12px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
    color: {p.text_secondary};
}}

QPushButton.navBtn:hover {{
    background-color: {p.hover};
    color: {p.text_primary};
}}

QPushButton.navBtn:checked {{
    background-color: {p.accent_soft};
    color: {p.accent_text};
    font-weight: 600;
}}

QPushButton.chip {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 12px;
    font-weight: 500;
    color: {p.text_secondary};
}}

QPushButton.chip:hover {{
    background-color: {p.hover};
    color: {p.text_primary};
}}

QPushButton.chip:checked {{
    background-color: {p.accent_soft};
    border-color: {p.accent};
    color: {p.accent_text};
    font-weight: 600;
}}

QPushButton.filterChip {{
    background-color: transparent;
    border: 1px solid {p.border};
    border-radius: 14px;
    padding: 4px 11px;
    font-size: 11px;
    font-weight: 600;
    color: {p.text_secondary};
}}

QPushButton.filterChip:hover {{
    background-color: {p.hover};
    color: {p.text_primary};
}}

QPushButton.filterChip:checked {{
    background-color: {p.accent};
    border-color: {p.accent};
    color: {p.accent_on};
}}

QPushButton.modeCard {{
    background-color: {p.surface_alt};
    border: 1.5px solid {p.border};
    border-radius: 12px;
    padding: 0px;
}}

QPushButton.modeCard:hover {{
    background-color: {p.hover};
    border-color: {p.border_strong};
}}

QPushButton.modeCard:checked {{
    background-color: {p.accent_soft};
    border-color: {p.accent};
}}

QComboBox, QLineEdit {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border_strong};
    border-radius: 8px;
    padding: 5px 10px;
    color: {p.text_primary};
    font-size: 12px;
}}

QComboBox:hover, QLineEdit:hover {{
    border-color: {p.accent};
}}

QComboBox::drop-down {{
    border: none;
    width: 20px;
}}

QComboBox QAbstractItemView {{
    background-color: {p.card};
    border: 1px solid {p.border_strong};
    border-radius: 8px;
    selection-background-color: {p.accent_soft};
    selection-color: {p.accent_text};
    color: {p.text_primary};
    padding: 4px;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {p.border_strong};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: {p.accent};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {p.card};
    border: 2px solid {p.accent};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 8px;
}}

QSlider::groove:vertical {{
    width: 4px;
    background: {p.border_strong};
    border-radius: 2px;
}}

QSlider::add-page:vertical {{
    background: {p.accent};
    border-radius: 2px;
}}

QSlider::handle:vertical {{
    background: {p.card};
    border: 2px solid {p.accent};
    height: 12px;
    width: 12px;
    margin: 0 -6px;
    border-radius: 8px;
}}

QPlainTextEdit {{
    background-color: {p.surface_alt};
    border: 1px solid {p.border};
    border-radius: 8px;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    color: {p.text_secondary};
    padding: 8px;
}}

QScrollArea {{
    border: none;
    background-color: transparent;
}}

QScrollArea > QWidget > QWidget {{
    background-color: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px 1px;
}}

QScrollBar::handle:vertical {{
    background: {p.border_strong};
    border-radius: 4px;
    min-height: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""
