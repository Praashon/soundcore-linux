"""Offscreen smoke tests for the redesigned PyQt6 UI, themes, and widgets."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from soundcore_linux.bluetooth import MockSoundcoreClient
from soundcore_linux.gui.main_window import MainWindow
from soundcore_linux.gui.settings_store import AppSettings, load_settings, save_settings
from soundcore_linux.gui.theme import DARK_PALETTE, LIGHT_PALETTE, build_stylesheet
from soundcore_linux.gui.tray import SoundcoreTray, render_tray_icon
from soundcore_linux.protocol import AmbientSoundMode


class TestGuiSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_settings_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_settings(AppSettings(theme="dark", minimize_to_tray=False), path)
            loaded = load_settings(path)
            self.assertEqual(loaded.theme, "dark")
            self.assertFalse(loaded.minimize_to_tray)

    def test_main_window_themes_and_pages(self) -> None:
        client = MockSoundcoreClient()
        state = client.connect()
        window = MainWindow(demo=True, initial_theme="dark")
        self.app.setStyleSheet(build_stylesheet(DARK_PALETTE))
        window.set_palette(DARK_PALETTE)
        window.set_connection_status(True, "Connected")
        window.apply_device_state(state, client.mac, "soundcore Q20i")

        # 5 sidebar pages
        self.assertEqual(window.pages.count(), 5)
        for idx in range(5):
            window.select_page(idx)
            self.assertEqual(window.pages.currentIndex(), idx)

        self.assertEqual(window.battery_pill._percent, 80)
        self.assertEqual(window.model_badge.text(), "A3004")
        self.assertEqual(window.ov_eq_val.text(), "Bass Booster")

        # Switch to light theme
        self.app.setStyleSheet(build_stylesheet(LIGHT_PALETTE))
        window.set_theme_mode("light")
        window.set_palette(LIGHT_PALETTE)

        # Mode switch reflects in ModeOptionCard
        client.set_ambient_mode(AmbientSoundMode.NOISE_CANCELING)
        window.apply_device_state(client.state, client.mac, "soundcore Q20i")
        self.assertTrue(window._mode_buttons[AmbientSoundMode.NOISE_CANCELING].isChecked())

        # EQ curve node drag updates slider
        window.eq_widget.curve.band_dragged.emit(0, 35)
        self.assertEqual(window.eq_widget._sliders[0].value(), 35)

        # Tray icon renders cleanly
        icon = render_tray_icon(80, True, False)
        self.assertFalse(icon.isNull())
        tray = SoundcoreTray(window)
        tray.update_state(client.device_name, True, client.state)

        # Protocol log drawer works
        window.append_packet_log("TX", b"\x08\xee\x00\x00\x00\x01\x01\x0a\x00\x03")
        self.assertIn("01,01", window.packet_log.toPlainText())

        window.allow_quit()
        window.close()


if __name__ == "__main__":
    unittest.main()
