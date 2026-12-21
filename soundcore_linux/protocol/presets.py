"""Official Soundcore EQ presets and persistent custom profile storage."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .models import EqualizerConfig

BAND_FREQUENCIES_HZ: tuple[int, ...] = (100, 200, 400, 800, 1600, 3200, 6400, 12800)
CUSTOM_PRESET_ID = 0xFEFE
DEFAULT_PRESETS_PATH = Path.home() / ".config" / "soundcore-linux" / "presets.json"


@dataclass(frozen=True)
class EqualizerPreset:
    id: int
    name: str
    category: str
    bands: tuple[int, ...]  # 10 values in tenths of a dB

    @property
    def visible_bands(self) -> tuple[int, ...]:
        return self.bands[:8]


OFFICIAL_PRESETS: tuple[EqualizerPreset, ...] = (
    EqualizerPreset(0x0000, "Soundcore Signature", "Balanced", (0, 0, 0, 0, 0, 0, 0, 0, 0, -120)),
    EqualizerPreset(0x0001, "Acoustic", "Instrumental", (40, 10, 20, 20, 40, 40, 40, 20, 0, -120)),
    EqualizerPreset(0x0002, "Bass Booster", "Bass", (40, 30, 10, 0, 0, 0, 0, 0, 0, -120)),
    EqualizerPreset(0x0003, "Bass Reducer", "Bass", (-40, -30, -10, 0, 0, 0, 0, 0, 0, -120)),
    EqualizerPreset(0x0004, "Classical", "Instrumental", (30, 30, -20, -20, 0, 20, 30, 40, 0, -120)),
    EqualizerPreset(0x0005, "Podcast", "Voice", (-30, 20, 40, 40, 30, 20, 0, -20, 0, -120)),
    EqualizerPreset(0x0006, "Dance", "Electronic", (20, -30, -10, 10, 20, 20, 10, -30, 0, -120)),
    EqualizerPreset(0x0007, "Deep", "Bass", (20, 10, 30, 30, 20, -20, -40, -50, 0, -120)),
    EqualizerPreset(0x0008, "Electronic", "Electronic", (30, 20, -20, 20, 10, 20, 30, 30, 0, -120)),
    EqualizerPreset(0x0009, "Flat", "Balanced", (-20, -20, -10, 0, 0, 0, -20, -20, 0, -120)),
    EqualizerPreset(0x000A, "Hip-Hop", "Bass", (20, 30, -10, -10, 20, -10, 20, 30, 0, -120)),
    EqualizerPreset(0x000B, "Jazz", "Instrumental", (20, 20, -20, -20, 0, 20, 30, 40, 0, -120)),
    EqualizerPreset(0x000C, "Latin", "Vocal & Pop", (0, 0, -20, -20, -20, 0, 30, 50, 0, -120)),
    EqualizerPreset(0x000D, "Lounge", "Chill", (-10, 20, 40, 30, 0, -20, 20, 10, 0, -120)),
    EqualizerPreset(0x000E, "Piano", "Instrumental", (0, 30, 30, 20, 40, 50, 30, 40, 0, -120)),
    EqualizerPreset(0x000F, "Pop", "Vocal & Pop", (-10, 10, 30, 30, 10, -10, -20, -30, 0, -120)),
    EqualizerPreset(0x0010, "R&B", "Vocal & Pop", (60, 20, -20, -20, 20, 30, 30, 40, 0, -120)),
    EqualizerPreset(0x0011, "Rock", "Rock", (30, 20, -10, -10, 10, 30, 30, 30, 0, -120)),
    EqualizerPreset(0x0012, "Small Speakers", "Balanced", (40, 30, 10, 0, -20, -30, -40, -40, 0, -120)),
    EqualizerPreset(0x0013, "Spoken Word", "Voice", (-30, -20, 10, 20, 20, 10, 0, -30, 0, -120)),
    EqualizerPreset(0x0014, "Treble Booster", "Treble", (-20, -20, -20, -10, 10, 20, 20, 40, 0, -120)),
    EqualizerPreset(0x0015, "Treble Reducer", "Treble", (0, 0, 0, -20, -30, -40, -40, -60, 0, -120)),
)


def _norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def find_preset_by_id(preset_id: int) -> EqualizerPreset | None:
    for preset in OFFICIAL_PRESETS:
        if preset.id == preset_id:
            return preset
    return None


def find_preset_by_name(
    name: str,
    custom_presets: Sequence[EqualizerPreset] = (),
) -> EqualizerPreset | None:
    target = _norm(name)
    for preset in OFFICIAL_PRESETS:
        if _norm(preset.name) == target:
            return preset
    for preset in custom_presets:
        if _norm(preset.name) == target:
            return preset
    return None


def match_preset_for_config(
    config: EqualizerConfig,
    custom_presets: Sequence[EqualizerPreset] = (),
) -> tuple[str, bool]:
    """Return (display_name, is_custom) for the current EqualizerConfig.

    Q20i firmware sometimes reports preset_id=0x7e7e even for built-in presets,
    so we check preset_id first and then fall back to exact 8-band curve matching.
    """
    visible = tuple(config.visible_bands)
    if config.preset_id != CUSTOM_PRESET_ID and config.preset_id != 0x7E7E:
        preset = find_preset_by_id(config.preset_id)
        if preset is not None:
            return (preset.name, False)

    for preset in OFFICIAL_PRESETS:
        if preset.visible_bands == visible:
            return (preset.name, False)

    for preset in custom_presets:
        if preset.visible_bands == visible:
            return (preset.name, True)

    return ("Custom", True)


def bands_from_db(values_db: Sequence[float]) -> list[int]:
    """Convert 8 or 10 floating-point dB values to tenths-of-dB integer list."""
    if len(values_db) not in (8, 10):
        raise ValueError(f"Expected 8 or 10 EQ band values, got {len(values_db)}")
    out = [max(-120, min(134, int(round(v * 10.0)))) for v in values_db[:8]]
    if len(values_db) == 10:
        out.extend(max(-120, min(134, int(round(v * 10.0)))) for v in values_db[8:10])
    else:
        out.extend([0, -120])
    return out


class CustomPresetStore:
    """Persist user custom EQ profiles to JSON."""

    def __init__(self, path: Path = DEFAULT_PRESETS_PATH) -> None:
        self.path = path

    def load(self) -> list[EqualizerPreset]:
        if not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        items = data.get("presets", []) if isinstance(data, dict) else []
        out: list[EqualizerPreset] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            raw_bands = item.get("bands")
            if not name or not isinstance(raw_bands, list) or len(raw_bands) < 8:
                continue
            bands = [max(-120, min(134, int(v))) for v in raw_bands[:8]]
            bands.extend([0, -120])
            out.append(
                EqualizerPreset(
                    id=CUSTOM_PRESET_ID,
                    name=name,
                    category="Custom",
                    bands=tuple(bands),
                )
            )
        return out

    def save(self, presets: Sequence[EqualizerPreset]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "presets": [
                {"name": p.name, "bands": list(p.visible_bands)}
                for p in presets
            ],
        }
        self.path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def upsert(self, name: str, bands_tenths_db: Sequence[int]) -> list[EqualizerPreset]:
        clean = name.strip()
        if not clean:
            raise ValueError("Preset name cannot be empty")
        if len(bands_tenths_db) < 8:
            raise ValueError("Expected at least 8 bands")
        bands = tuple(max(-120, min(134, int(v))) for v in bands_tenths_db[:8]) + (0, -120)
        presets = self.load()
        target = _norm(clean)
        updated = False
        new_list: list[EqualizerPreset] = []
        for p in presets:
            if _norm(p.name) == target:
                new_list.append(EqualizerPreset(CUSTOM_PRESET_ID, clean, "Custom", bands))
                updated = True
            else:
                new_list.append(p)
        if not updated:
            new_list.append(EqualizerPreset(CUSTOM_PRESET_ID, clean, "Custom", bands))
        self.save(new_list)
        return new_list

    def delete(self, name: str) -> list[EqualizerPreset]:
        target = _norm(name)
        presets = [p for p in self.load() if _norm(p.name) != target]
        self.save(presets)
        return presets

    def export_to(self, destination: Path) -> None:
        presets = self.load()
        destination.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": 1,
            "presets": [{"name": p.name, "bands": list(p.visible_bands)} for p in presets],
        }
        destination.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def import_from(self, source: Path) -> list[EqualizerPreset]:
        data = json.loads(source.read_text(encoding="utf-8"))
        items = data.get("presets", []) if isinstance(data, dict) else []
        existing = self.load()
        by_key = {_norm(p.name): p for p in existing}
        for item in items:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            raw_bands = item.get("bands")
            if not name or not isinstance(raw_bands, list) or len(raw_bands) < 8:
                continue
            bands = tuple(max(-120, min(134, int(v))) for v in raw_bands[:8]) + (0, -120)
            by_key[_norm(name)] = EqualizerPreset(CUSTOM_PRESET_ID, name, "Custom", bands)
        merged = list(by_key.values())
        self.save(merged)
        return merged
