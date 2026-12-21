"""PyQt6 application bootstrapper with persisted themes and thread-safe BT bridge."""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

from soundcore_linux.bluetooth import (
    AbstractSoundcoreClient,
    MockSoundcoreClient,
    SoundcoreClient,
    discover_soundcore_devices,
)
from soundcore_linux.bluetooth.client import SoundcoreError
from soundcore_linux.protocol import AmbientSoundMode, AmbientSoundModeCycle, DeviceState

from .main_window import MainWindow
from .settings_store import load_settings, save_settings
from .theme import build_stylesheet, resolve_palette
from .tray import SoundcoreTray


def _load_app_icon() -> QIcon:
    candidates = (
        Path(__file__).resolve().parents[2] / "assets" / "soundcore-linux.svg",
        Path("/usr/share/icons/hicolor/scalable/apps/soundcore-linux.svg"),
        Path("/usr/lib/soundcore-linux/assets/soundcore-linux.svg"),
    )
    for path in candidates:
        if path.exists():
            return QIcon(str(path))
    return QIcon()


class ClientBridge(QObject):
    state_updated = pyqtSignal(object)
    packet_logged = pyqtSignal(str, bytes)
    connection_changed = pyqtSignal(bool, str)
    error_occurred = pyqtSignal(str)

    def __init__(self, client: AbstractSoundcoreClient) -> None:
        super().__init__()
        self.client = client
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="soundcore-cmd")
        client.on_state_change(self.state_updated.emit)
        client.on_packet(self.packet_logged.emit)
        client.on_connection_change(self.connection_changed.emit)

    def run_async(self, fn) -> None:
        def _worker() -> None:
            try:
                fn()
            except SoundcoreError as exc:
                self.error_occurred.emit(str(exc))
            except Exception as exc:
                self.error_occurred.emit(f"Unexpected error: {exc}")

        self._executor.submit(_worker)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


def launch_gui(
    mac: str | None = None,
    channel: int | None = None,
    demo: bool = False,
    start_tray: bool = False,
) -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Soundcore Linux")
    app.setDesktopFileName("soundcore-linux")
    app.setQuitOnLastWindowClosed(False)
    icon = _load_app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    prefs = load_settings()
    client: AbstractSoundcoreClient = MockSoundcoreClient() if demo else SoundcoreClient()
    bridge = ClientBridge(client)
    window = MainWindow(
        demo=demo,
        initial_theme=prefs.theme,
        minimize_to_tray=prefs.minimize_to_tray,
    )

    def apply_theme(mode: str, persist: bool = True) -> None:
        palette = resolve_palette(mode, app)
        app.setStyleSheet(build_stylesheet(palette))
        window.set_theme_mode(mode)
        window.set_palette(palette)
        if persist:
            prefs.theme = mode
            save_settings(prefs)

    apply_theme(prefs.theme, persist=False)

    # React live if desktop theme switches while in Auto mode
    try:
        app.styleHints().colorSchemeChanged.connect(
            lambda _: apply_theme("system", persist=False) if prefs.theme == "system" else None
        )
    except AttributeError:
        pass

    window.theme_changed.connect(lambda mode: apply_theme(mode, persist=True))

    def _on_tray_pref(enabled: bool) -> None:
        prefs.minimize_to_tray = enabled
        save_settings(prefs)

    window.tray_pref_changed.connect(_on_tray_pref)

    tray = SoundcoreTray(window) if QSystemTrayIcon.isSystemTrayAvailable() else None
    if tray is None:
        window.minimize_to_tray = False
        window.tray_switch.setChecked(False)
        window.tray_switch.setEnabled(False)

    def _on_state(state: DeviceState) -> None:
        window.apply_device_state(state, client.mac, client.device_name)
        if tray is not None:
            tray.update_state(client.device_name, client.is_connected, state)

    def _on_conn(connected: bool, message: str) -> None:
        window.set_connection_status(connected, message)
        if tray is not None:
            tray.update_state(client.device_name, connected, client.state if connected else None)

    bridge.state_updated.connect(_on_state)
    bridge.packet_logged.connect(window.append_packet_log)
    bridge.connection_changed.connect(_on_conn)
    bridge.error_occurred.connect(lambda msg: QMessageBox.warning(window, "Soundcore Error", msg))

    window.connect_requested.connect(
        lambda target_mac, ch: bridge.run_async(lambda: client.connect(target_mac, ch))
    )
    window.disconnect_requested.connect(lambda: bridge.run_async(client.disconnect))
    window.refresh_requested.connect(lambda: bridge.run_async(client.refresh_state))
    window.mode_requested.connect(
        lambda mode_int: bridge.run_async(lambda: client.set_ambient_mode(AmbientSoundMode(mode_int)))
    )
    window.mode_cycle_requested.connect(
        lambda a, t, n: bridge.run_async(lambda: client.set_mode_cycle(AmbientSoundModeCycle(a, t, n)))
    )
    window.eq_requested.connect(
        lambda pid, bands: bridge.run_async(lambda: client.set_equalizer(pid, bands))
    )
    window.dual_refresh_requested.connect(
        lambda: bridge.run_async(client.refresh_dual_connections)
    )
    window.dual_enabled_requested.connect(
        lambda en: bridge.run_async(lambda: client.set_dual_connections_enabled(en))
    )
    window.dual_connect_requested.connect(
        lambda m: bridge.run_async(lambda: client.dual_connect(m))
    )
    window.dual_disconnect_requested.connect(
        lambda m: bridge.run_async(lambda: client.dual_disconnect(m))
    )
    window.dual_forget_requested.connect(
        lambda m: bridge.run_async(lambda: client.dual_forget(m))
    )
    window.auto_off_requested.connect(
        lambda en, dur: bridge.run_async(lambda: client.set_auto_power_off(en, dur))
    )

    if tray is not None:
        tray.mode_selected.connect(
            lambda mode_int: bridge.run_async(lambda: client.set_ambient_mode(AmbientSoundMode(mode_int)))
        )
        tray.preset_selected.connect(
            lambda pid, bands: bridge.run_async(lambda: client.set_equalizer(pid, bands))
        )
        tray.toggle_whitenoise.connect(window.toggle_white_noise)

        def _show_window() -> None:
            window.showNormal()
            window.raise_()
            window.activateWindow()

        def _quit() -> None:
            window.allow_quit()
            client.disconnect()
            window.close()
            app.quit()

        tray.show_window_requested.connect(_show_window)
        tray.quit_requested.connect(_quit)
        tray.show()

    if demo:
        bridge.run_async(lambda: client.connect("84:9D:4B:76:67:A7", 6))
    elif mac:
        bridge.run_async(lambda: client.connect(mac, channel))
    else:
        devices = discover_soundcore_devices()
        connected = [d for d in devices if d.connected]
        if connected:
            target = connected[0]
            client.device_name = target.name
            bridge.run_async(lambda: client.connect(target.mac, target.cached_channel))

    if not start_tray:
        window.show()

    code = app.exec()
    bridge.shutdown()
    client.disconnect()
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="soundcore-gui", description="Soundcore Linux Desktop App")
    parser.add_argument("--mac", help="Target Bluetooth MAC address")
    parser.add_argument("--channel", type=int, help="Explicit RFCOMM channel")
    parser.add_argument("--demo", action="store_true", help="Run with simulated Q20i headset")
    parser.add_argument("--tray", action="store_true", help="Start minimized to system tray")
    args = parser.parse_args(argv)
    return launch_gui(mac=args.mac, channel=args.channel, demo=args.demo, start_tray=args.tray)
