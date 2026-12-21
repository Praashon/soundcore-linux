"""Reusable custom-painted vector icons and controls that adapt to Light/Dark themes."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .theme import LIGHT_PALETTE, ThemePalette


def make_icon(name: str, color: str, size: int = 18) -> QIcon:
    """Render a crisp 2x vector icon via QPainter."""
    scale = 2
    px = size * scale
    pix = QPixmap(px, px)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(scale, scale)

    c = QColor(color)
    pen = QPen(c, 1.75, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    s = float(size)
    m = s / 18.0  # normalize to 18x18 design box
    p.scale(m, m)

    if name == "headphones":
        p.drawArc(QRectF(3.5, 3.0, 11.0, 11.0), 0, 180 * 16)
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(2.5, 8.5, 3.5, 6.2), 1.6, 1.6)
        p.drawRoundedRect(QRectF(12.0, 8.5, 3.5, 6.2), 1.6, 1.6)

    elif name == "sliders":
        for x, knob_y in ((4.5, 11.0), (9.0, 6.5), (13.5, 10.0)):
            p.drawLine(QPointF(x, 3.0), QPointF(x, 15.0))
            p.setBrush(c)
            p.drawEllipse(QPointF(x, knob_y), 1.7, 1.7)
            p.setBrush(Qt.BrushStyle.NoBrush)

    elif name == "devices":
        p.drawRoundedRect(QRectF(2.5, 3.5, 10.0, 7.5), 1.2, 1.2)
        p.drawLine(QPointF(1.5, 13.0), QPointF(13.0, 13.0))
        p.drawRoundedRect(QRectF(11.5, 7.5, 4.2, 7.2), 1.0, 1.0)

    elif name == "waves":
        for y_off, amp in ((5.5, 1.6), (9.0, 2.0), (12.5, 1.6)):
            path = QPainterPath(QPointF(2.5, y_off))
            path.cubicTo(QPointF(5.5, y_off - amp), QPointF(7.5, y_off + amp), QPointF(9.5, y_off))
            path.cubicTo(QPointF(11.5, y_off - amp), QPointF(13.5, y_off + amp), QPointF(15.5, y_off))
            p.drawPath(path)

    elif name == "settings":
        p.drawEllipse(QPointF(9.0, 9.0), 2.8, 2.8)
        for i in range(8):
            ang = i * (math.pi / 4.0)
            p.drawLine(
                QPointF(9.0 + math.cos(ang) * 4.5, 9.0 + math.sin(ang) * 4.5),
                QPointF(9.0 + math.cos(ang) * 6.5, 9.0 + math.sin(ang) * 6.5),
            )

    elif name == "sun":
        p.drawEllipse(QPointF(9.0, 9.0), 3.1, 3.1)
        for i in range(8):
            ang = i * (math.pi / 4.0)
            p.drawLine(
                QPointF(9.0 + math.cos(ang) * 5.0, 9.0 + math.sin(ang) * 5.0),
                QPointF(9.0 + math.cos(ang) * 6.7, 9.0 + math.sin(ang) * 6.7),
            )

    elif name == "moon":
        path = QPainterPath()
        path.addEllipse(QRectF(3.5, 3.0, 11.5, 11.5))
        cut = QPainterPath()
        cut.addEllipse(QRectF(7.2, 2.2, 10.2, 10.2))
        crescent = path.subtracted(cut)
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(crescent)

    elif name == "auto":
        p.drawEllipse(QPointF(9.0, 9.0), 6.0, 6.0)
        half = QPainterPath(QPointF(9.0, 3.0))
        half.arcTo(QRectF(3.0, 3.0, 12.0, 12.0), 90, 180)
        half.closeSubpath()
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(half)

    elif name == "anc":
        p.drawEllipse(QPointF(9.0, 9.0), 6.2, 6.2)
        p.drawLine(QPointF(5.5, 9.0), QPointF(12.5, 9.0))
        p.drawLine(QPointF(9.0, 5.5), QPointF(9.0, 12.5))
        p.drawLine(QPointF(4.8, 13.2), QPointF(13.2, 4.8))

    elif name == "normal":
        p.drawEllipse(QPointF(9.0, 9.0), 6.0, 6.0)
        p.drawLine(QPointF(5.8, 9.0), QPointF(12.2, 9.0))

    elif name == "transparency":
        p.drawEllipse(QPointF(9.0, 9.0), 2.3, 2.3)
        p.drawArc(QRectF(4.5, 4.5, 9.0, 9.0), -50 * 16, 100 * 16)
        p.drawArc(QRectF(4.5, 4.5, 9.0, 9.0), 130 * 16, 100 * 16)
        p.drawArc(QRectF(2.2, 2.2, 13.6, 13.6), -45 * 16, 90 * 16)
        p.drawArc(QRectF(2.2, 2.2, 13.6, 13.6), 135 * 16, 90 * 16)

    elif name == "play":
        tri = QPainterPath(QPointF(5.5, 3.8))
        tri.lineTo(QPointF(14.5, 9.0))
        tri.lineTo(QPointF(5.5, 14.2))
        tri.closeSubpath()
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(tri)

    elif name == "stop":
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(4.5, 4.5, 9.0, 9.0), 1.8, 1.8)

    elif name == "refresh":
        p.drawArc(QRectF(3.5, 3.5, 11.0, 11.0), 40 * 16, 280 * 16)
        p.drawLine(QPointF(12.8, 3.4), QPointF(13.6, 6.6))
        p.drawLine(QPointF(10.2, 6.4), QPointF(13.6, 6.6))

    elif name == "laptop":
        p.drawRoundedRect(QRectF(3.2, 3.8, 11.6, 7.8), 1.2, 1.2)
        p.drawLine(QPointF(1.8, 13.6), QPointF(16.2, 13.6))

    elif name == "phone":
        p.drawRoundedRect(QRectF(5.2, 2.5, 7.6, 13.0), 1.6, 1.6)
        p.drawLine(QPointF(8.0, 13.4), QPointF(10.0, 13.4))

    elif name == "bolt":
        bolt = QPainterPath(QPointF(10.2, 2.2))
        bolt.lineTo(QPointF(4.8, 10.0))
        bolt.lineTo(QPointF(8.8, 10.0))
        bolt.lineTo(QPointF(7.6, 15.8))
        bolt.lineTo(QPointF(13.2, 7.8))
        bolt.lineTo(QPointF(9.2, 7.8))
        bolt.closeSubpath()
        p.setBrush(c)
        p.setPen(Qt.PenStyle.NoPen)
        p.drawPath(bolt)

    p.end()
    pix.setDevicePixelRatio(scale)
    return QIcon(pix)


class ToggleSwitch(QAbstractButton):
    """Compact 40x22 pill toggle switch."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 22)
        self._palette = LIGHT_PALETTE

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(40, 22)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self._palette

        if not self.isEnabled():
            track_color = QColor(pal.border)
        elif self.isChecked():
            track_color = QColor(pal.accent)
        else:
            track_color = QColor(pal.border_strong)

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), 11, 11)

        knob_d = 16.0
        knob_x = self.width() - knob_d - 3.0 if self.isChecked() else 3.0
        knob_y = (self.height() - knob_d) / 2.0
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, knob_y, knob_d, knob_d))


class BatteryPill(QWidget):
    """Minimal vector battery gauge with percentage and charging bolt."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._percent: int | None = None
        self._charging = False
        self._palette = LIGHT_PALETTE
        self.setFixedHeight(22)
        self.setMinimumWidth(68)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.update()

    def set_battery(self, percent: int | None, charging: bool = False) -> None:
        self._percent = None if percent is None else max(0, min(100, int(percent)))
        self._charging = bool(charging)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = self._palette

        # Battery shell
        bx, by, bw, bh = 2.0, 5.0, 22.0, 12.0
        p.setPen(QPen(QColor(pal.border_strong), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 3.0, 3.0)
        # Terminal nub
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.border_strong))
        p.drawRoundedRect(QRectF(bx + bw + 1.0, by + 3.2, 2.2, 5.6), 1.0, 1.0)

        if self._percent is not None:
            fill_max = bw - 4.0
            fill_w = max(2.0, fill_max * (self._percent / 100.0)) if self._percent > 0 else 0.0
            if self._charging:
                fill_color = QColor(pal.accent)
            elif self._percent <= 20:
                fill_color = QColor(pal.danger)
            elif self._percent <= 35:
                fill_color = QColor(pal.warning)
            else:
                fill_color = QColor(pal.success)
            p.setBrush(fill_color)
            if fill_w > 0:
                p.drawRoundedRect(QRectF(bx + 2.0, by + 2.0, fill_w, bh - 4.0), 1.5, 1.5)
            label = f"{self._percent}%"
        else:
            label = "--"

        p.setPen(QColor(pal.text_secondary))
        font = p.font()
        font.setPixelSize(11)
        font.setWeight(600)
        p.setFont(font)
        text_x = int(bx + bw + 8)
        p.drawText(
            QRectF(text_x, 0, self.width() - text_x, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            label,
        )

        if self._charging:
            bolt_x = self.width() - 12.0
            bolt = QPainterPath(QPointF(bolt_x + 5.5, 4.5))
            bolt.lineTo(QPointF(bolt_x + 1.5, 11.5))
            bolt.lineTo(QPointF(bolt_x + 4.5, 11.5))
            bolt.lineTo(QPointF(bolt_x + 3.5, 17.5))
            bolt.lineTo(QPointF(bolt_x + 7.5, 10.0))
            bolt.lineTo(QPointF(bolt_x + 4.5, 10.0))
            bolt.closeSubpath()
            p.setBrush(QColor(pal.accent))
            p.drawPath(bolt)


class SegmentedControl(QWidget):
    """Pill-style mutually exclusive segmented control."""

    changed = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette = LIGHT_PALETTE
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, tuple[QPushButton, str | None]] = {}
        self._current_key: str = ""
        self._suppress = False

        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(3, 3, 3, 3)
        self._lay.setSpacing(2)

    def set_options(self, options: list[tuple[str, str, str | None]]) -> None:
        while self._lay.count():
            item = self._lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self._buttons.clear()
        for key, label, icon_name in options:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            btn.clicked.connect(lambda checked, k=key: self._on_clicked(k))
            self._group.addButton(btn)
            self._buttons[key] = (btn, icon_name)
            self._lay.addWidget(btn)
        self.set_palette(self._palette)

    def set_value(self, key: str) -> None:
        self._suppress = True
        try:
            self._current_key = key
            entry = self._buttons.get(key)
            if entry:
                entry[0].setChecked(True)
            self._refresh_icons()
        finally:
            self._suppress = False

    def value(self) -> str:
        return self._current_key

    def _on_clicked(self, key: str) -> None:
        if self._suppress:
            return
        self._current_key = key
        self._refresh_icons()
        self.changed.emit(key)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self.setStyleSheet(
            f"SegmentedControl {{ background-color: {palette.surface_alt}; border: 1px solid {palette.border}; border-radius: 9px; }}"
        )
        for key, (btn, _) in self._buttons.items():
            btn.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: transparent;
                    border: none;
                    border-radius: 6px;
                    padding: 5px 8px;
                    font-size: 11px;
                    font-weight: 600;
                    color: {palette.text_secondary};
                }}
                QPushButton:hover {{
                    color: {palette.text_primary};
                }}
                QPushButton:checked {{
                    background-color: {palette.card};
                    color: {palette.text_primary};
                    border: 1px solid {palette.border};
                }}
                """
            )
        self._refresh_icons()

    def _refresh_icons(self) -> None:
        pal = self._palette
        for key, (btn, icon_name) in self._buttons.items():
            if not icon_name:
                continue
            color = pal.accent_text if btn.isChecked() else pal.text_muted
            btn.setIcon(make_icon(icon_name, color, 13))
            btn.setIconSize(QSize(13, 13))


class ModeOptionCard(QPushButton):
    """Structured card button for ambient sound mode selection."""

    def __init__(self, icon_name: str, title: str, subtitle: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setProperty("class", "modeCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._icon_name = icon_name
        self._palette = LIGHT_PALETTE

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(6)
        lay.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self._icon_badge = QLabel()
        self._icon_badge.setFixedSize(36, 36)
        self._icon_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._icon_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._title_lbl = QLabel(title)
        self._title_lbl.setWordWrap(False)
        self._title_lbl.setFixedHeight(22)
        self._title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._sub_lbl = QLabel(subtitle)
        self._sub_lbl.setWordWrap(True)
        self._sub_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._sub_lbl.setFixedHeight(36)
        self._sub_lbl.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._sub_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        lay.addWidget(self._icon_badge)
        lay.addSpacing(4)
        lay.addWidget(self._title_lbl)
        lay.addWidget(self._sub_lbl)
        lay.addStretch(1)

        self.toggled.connect(lambda _: self._refresh_visuals())
        self.set_palette(self._palette)

    def set_palette(self, palette: ThemePalette) -> None:
        self._palette = palette
        self._refresh_visuals()

    def _refresh_visuals(self) -> None:
        pal = self._palette
        active = self.isChecked()
        icon_bg = pal.accent if active else pal.hover
        icon_fg = pal.accent_on if active else pal.text_secondary
        self._icon_badge.setStyleSheet(f"background-color: {icon_bg}; border-radius: 9px; border: none;")
        self._icon_badge.setPixmap(make_icon(self._icon_name, icon_fg, 18).pixmap(18, 18))
        title_color = pal.accent_text if active else pal.text_primary
        self._title_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 600; color: {title_color}; background: transparent; border: none;"
        )
        self._sub_lbl.setStyleSheet(
            f"font-size: 12px; color: {pal.text_muted}; background: transparent; border: none;"
        )
