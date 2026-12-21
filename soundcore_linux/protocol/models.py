"""Data models and capability profiles for Soundcore RFCOMM devices."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class AmbientSoundMode(IntEnum):
    NOISE_CANCELING = 0
    TRANSPARENCY = 1
    NORMAL = 2

    @property
    def label(self) -> str:
        return {
            AmbientSoundMode.NOISE_CANCELING: "Noise Cancellation",
            AmbientSoundMode.TRANSPARENCY: "Transparency",
            AmbientSoundMode.NORMAL: "Normal",
        }[self]

    @property
    def cli_name(self) -> str:
        return {
            AmbientSoundMode.NOISE_CANCELING: "anc",
            AmbientSoundMode.TRANSPARENCY: "transparency",
            AmbientSoundMode.NORMAL: "normal",
        }[self]


class NoiseCancelingMode(IntEnum):
    TRANSPORT = 0
    OUTDOOR = 1
    INDOOR = 2
    CUSTOM = 3


class TransparencyMode(IntEnum):
    FULLY_TRANSPARENT = 0
    VOCAL_MODE = 1


@dataclass
class SoundModes:
    ambient_sound_mode: AmbientSoundMode = AmbientSoundMode.NORMAL
    noise_canceling_mode: NoiseCancelingMode = NoiseCancelingMode.TRANSPORT
    transparency_mode: TransparencyMode = TransparencyMode.FULLY_TRANSPARENT
    custom_noise_canceling: int = 0

    def to_bytes(self) -> bytes:
        return bytes(
            (
                int(self.ambient_sound_mode),
                int(self.noise_canceling_mode),
                int(self.transparency_mode),
                max(0, min(255, int(self.custom_noise_canceling))),
            )
        )


@dataclass
class AmbientSoundModeCycle:
    noise_canceling: bool = True
    transparency: bool = True
    normal: bool = True

    @classmethod
    def from_byte(cls, value: int) -> AmbientSoundModeCycle:
        return cls(
            noise_canceling=bool(value & (1 << 0)),
            transparency=bool(value & (1 << 1)),
            normal=bool(value & (1 << 2)),
        )

    def to_byte(self) -> int:
        out = 0
        if self.noise_canceling:
            out |= 1 << 0
        if self.transparency:
            out |= 1 << 1
        if self.normal:
            out |= 1 << 2
        return out


@dataclass
class AutoPowerOff:
    enabled: bool = True
    duration_index: int = 0

    DURATION_LABELS: dict[int, str] = field(
        default_factory=lambda: {
            0: "10 min",
            1: "30 min",
            2: "60 min",
            3: "120 min",
        },
        init=False,
        repr=False,
        compare=False,
    )


AUTO_POWER_OFF_LABELS: dict[int, str] = {
    0: "10 min",
    1: "30 min",
    2: "60 min",
    3: "120 min",
}


@dataclass
class EqualizerConfig:
    """Equalizer configuration with values in tenths of a dB."""

    preset_id: int = 0x0000
    bands: list[int] = field(default_factory=lambda: [0] * 8 + [0, -120])

    @property
    def visible_bands(self) -> list[int]:
        """Return the 8 user-visible bands in tenths of a dB."""
        padded = list(self.bands[:8])
        while len(padded) < 8:
            padded.append(0)
        return padded

    @property
    def visible_db(self) -> list[float]:
        return [v / 10.0 for v in self.visible_bands]

    def full_10_bands(self) -> list[int]:
        vals = list(self.bands[:10])
        while len(vals) < 8:
            vals.append(0)
        if len(vals) == 8:
            vals.append(0)
        if len(vals) == 9:
            vals.append(-120)
        return vals


@dataclass
class DualConnectionDevice:
    connected: bool
    mac: str
    name: str


@dataclass(frozen=True)
class DeviceCapabilities:
    model_code: str
    marketing_name: str
    battery_max_level: int = 5
    has_anc: bool = True
    has_transparency: bool = True
    has_normal: bool = True
    has_anc_submodes: bool = False
    has_transparency_submodes: bool = False
    has_mode_cycle: bool = True
    has_eq_drc: bool = True
    has_dual_connections: bool = True
    has_auto_power_off: bool = True
    eq_band_count: int = 8


A3004_CAPABILITIES = DeviceCapabilities(
    model_code="A3004",
    marketing_name="soundcore Q20i",
    battery_max_level=5,
    has_anc=True,
    has_transparency=True,
    has_normal=True,
    has_anc_submodes=False,
    has_transparency_submodes=False,
    has_mode_cycle=True,
    has_eq_drc=True,
    has_dual_connections=True,
    has_auto_power_off=True,
    eq_band_count=8,
)

GENERIC_CAPABILITIES = DeviceCapabilities(
    model_code="UNKNOWN",
    marketing_name="Soundcore Device",
    battery_max_level=5,
    has_anc=True,
    has_transparency=True,
    has_normal=True,
    has_anc_submodes=True,
    has_transparency_submodes=True,
    has_mode_cycle=True,
    has_eq_drc=True,
    has_dual_connections=True,
    has_auto_power_off=True,
    eq_band_count=8,
)

_MODEL_PROFILES: dict[str, DeviceCapabilities] = {
    "3004": A3004_CAPABILITIES,
    "A3004": A3004_CAPABILITIES,
}


def capabilities_for_model(serial_number: str, device_name: str = "") -> DeviceCapabilities:
    """Resolve device capabilities from serial prefix or Bluetooth name."""
    prefix = serial_number[:4].upper()
    if prefix in _MODEL_PROFILES:
        return _MODEL_PROFILES[prefix]
    if "q20i" in device_name.lower():
        return A3004_CAPABILITIES
    return GENERIC_CAPABILITIES


@dataclass
class DeviceState:
    battery_level: int = 0
    battery_max: int = 5
    is_charging: bool = False
    firmware_version: str = ""
    serial_number: str = ""
    equalizer: EqualizerConfig = field(default_factory=EqualizerConfig)
    sound_modes: SoundModes = field(default_factory=SoundModes)
    dual_connections_enabled: bool = False
    dual_devices: list[DualConnectionDevice] = field(default_factory=list)
    auto_power_off: AutoPowerOff = field(default_factory=AutoPowerOff)
    mode_cycle: AmbientSoundModeCycle = field(default_factory=AmbientSoundModeCycle)
    counter: int = 0
    raw_state: bytes = b""

    @property
    def battery_percent(self) -> int:
        if self.battery_max <= 0:
            return 0
        return max(0, min(100, int(round((self.battery_level / self.battery_max) * 100))))

    @property
    def model_code(self) -> str:
        if len(self.serial_number) >= 4 and self.serial_number[:4].isdigit():
            return f"A{self.serial_number[:4]}"
        return "UNKNOWN"
