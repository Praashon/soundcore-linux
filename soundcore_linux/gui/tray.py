"""System tray icon with clean battery ring badge and quick controls."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from soundcore_linux.protocol import OFFICIAL_PRESETS, AmbientSoundMode, DeviceState

QUICK_EQ_NAMES = (
    "Soundcore Signature",
    "Acoustic",
    "Bass Booster",
    "Classical",
    "Podcast",
    "Rock",
)


def render_tray_icon(percent: int | None, connected: bool, charging: bool = False) -> QIcon:
    size = 64
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    bg = QColor("#111827") if connected else QColor("#262B35")
    track = QColor("#334155")
    if not connected:
        ring = QColor("#64748B")
    elif charging:
        ring = QColor("#3B82F6")
    elif percent is not None and percent <= 20:
        ring = QColor("#EF4444")
    else:
        ring = QColor("#22C55E")

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(bg)
    p.drawEllipse(QRectF(2, 2, size - 4, size - 4))

    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(track, 5))
    p.drawEllipse(QRectF(6, 6, size - 12, size - 12))

    if connected and percent is not None:
        span = int(-360 * 16 * (max(0, min(100, percent)) / 100.0))
        pen = QPen(ring, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(QRectF(6, 6, size - 12, size - 12), 90 * 16, span)

    p.setPen(QColor("#F8FAFC"))
    font = p.font()
    font.setBold(True)
    font.setPixelSize(20 if (percent is None or percent < 100) else 16)
    p.setFont(font)
    text = "--" if not connected else (str(percent) if percent is not None else "SC")
    p.drawText(pix.rect(), Qt.AlignmentFlag.AlignCenter, text)
    p.end()
    return QIcon(pix)


class SoundcoreTray(QSystemTrayIcon):
    mode_selected = pyqtSignal(int)
    preset_selected = pyqtSignal(int, list)
    toggle_whitenoise = pyqtSignal()
    show_window_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setIcon(render_tray_icon(None, False))
        self.setToolTip("Soundcore Linux — Disconnected")

        menu = QMenu()
        self.status_action = QAction("Disconnected")
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()

        mode_group = QActionGroup(menu)
        self._mode_actions: dict[AmbientSoundMode, QAction] = {}
        for mode in (
            AmbientSoundMode.NOISE_CANCELING,
            AmbientSoundMode.NORMAL,
            AmbientSoundMode.TRANSPARENCY,
        ):
            act = QAction(mode.label, menu)
            act.setCheckable(True)
            act.triggered.connect(lambda checked, m=mode: self.mode_selected.emit(int(m)))
            mode_group.addAction(act)
            menu.addAction(act)
            self._mode_actions[mode] = act

        menu.addSeparator()

        eq_menu = menu.addMenu("Quick Equalizer")
        for p in OFFICIAL_PRESETS:
            if p.name in QUICK_EQ_NAMES:
                act = QAction(p.name, eq_menu)
                act.triggered.connect(
                    lambda checked, preset=p: self.preset_selected.emit(preset.id, list(preset.visible_bands))
                )
                eq_menu.addAction(act)

        self.wn_action = QAction("Play / Stop Soundscapes", menu)
        self.wn_action.triggered.connect(self.toggle_whitenoise.emit)
        menu.addAction(self.wn_action)

        menu.addSeparator()
        show_act = QAction("Open Soundcore Linux", menu)
        show_act.triggered.connect(self.show_window_requested.emit)
        menu.addAction(show_act)
        quit_act = QAction("Quit", menu)
        quit_act.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_act)

        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window_requested.emit()

    def update_state(self, device_name: str, connected: bool, state: DeviceState | None) -> None:
        if not connected or state is None:
            self.setIcon(render_tray_icon(None, False))
            self.setToolTip("Soundcore Linux — Disconnected")
            self.status_action.setText("Disconnected")
            return

        pct = state.battery_percent
        self.setIcon(render_tray_icon(pct, True, state.is_charging))
        chg = " (Charging)" if state.is_charging else ""
        mode = state.sound_modes.ambient_sound_mode
        self.setToolTip(f"{device_name}\nBattery: {pct}%{chg}\nMode: {mode.label}")
        self.status_action.setText(f"{device_name} · {pct}%{chg}")
        act = self._mode_actions.get(mode)
        if act:
            act.setChecked(True)
