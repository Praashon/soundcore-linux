"""Persistent user preferences for the desktop app."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

SETTINGS_PATH = Path.home() / ".config" / "soundcore-linux" / "settings.json"
VALID_THEMES = ("system", "light", "dark")


@dataclass
class AppSettings:
    theme: str = "system"
    minimize_to_tray: bool = True

    def normalized(self) -> AppSettings:
        theme = self.theme if self.theme in VALID_THEMES else "system"
        return AppSettings(theme=theme, minimize_to_tray=bool(self.minimize_to_tray))


def load_settings(path: Path = SETTINGS_PATH) -> AppSettings:
    if not path.exists():
        return AppSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return AppSettings()
        return AppSettings(
            theme=str(raw.get("theme", "system")),
            minimize_to_tray=bool(raw.get("minimize_to_tray", True)),
        ).normalized()
    except (OSError, json.JSONDecodeError, ValueError):
        return AppSettings()


def save_settings(settings: AppSettings, path: Path = SETTINGS_PATH) -> None:
    clean = settings.normalized()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(clean), indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
