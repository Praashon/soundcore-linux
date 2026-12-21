"""Soundcore RFCOMM command builders and response parsers.

Live-verified on soundcore Q20i (A3004, firmware 05.07, RFCOMM channel 6).
"""

from __future__ import annotations

from collections.abc import Sequence

from .drc import apply_drc, decode_bands, encode_bands
from .models import (
    AmbientSoundMode,
    AmbientSoundModeCycle,
    AutoPowerOff,
    DeviceState,
    DualConnectionDevice,
    EqualizerConfig,
    NoiseCancelingMode,
    SoundModes,
    TransparencyMode,
)
from .packet import encode_packet


# ---------------------------------------------------------------------------
# Command builders
# ---------------------------------------------------------------------------


def build_request_state() -> bytes:
    return encode_packet(0x01, 0x01)


def build_request_battery() -> bytes:
    return encode_packet(0x01, 0x03)


def build_request_charging() -> bytes:
    return encode_packet(0x01, 0x04)


def build_set_auto_power_off(enabled: bool, duration_index: int = 0) -> bytes:
    return encode_packet(0x01, 0x86, bytes((int(bool(enabled)), max(0, min(255, duration_index)))))


def build_request_eq() -> bytes:
    return encode_packet(0x02, 0x01)


def build_set_equalizer(preset_id: int, bands_tenths_db: Sequence[int]) -> bytes:
    """Build non-DRC EQ packet (0x02, 0x81) for legacy/fallback models."""
    vals = _normalize_10_bands(bands_tenths_db)
    payload = (preset_id & 0xFFFF).to_bytes(2, "little") + encode_bands(vals)
    return encode_packet(0x02, 0x81, payload)


def build_set_equalizer_with_drc(
    preset_id: int,
    bands_tenths_db: Sequence[int],
    band_count: int = 10,
) -> bytes:
    """Build EQ + DRC packet (0x02, 0x83).

    Supports both 10-band (live-verified on Q20i A3004) and 8-band variants
    (used by OpenSCQ30's golden test vector).
    """
    if band_count == 8:
        vals = [int(v) for v in bands_tenths_db[:8]]
        if len(vals) < 8:
            raise ValueError(f"Expected 8 EQ bands, got {len(vals)}")
        drc_vals = apply_drc(vals)[:8]
    else:
        vals = _normalize_10_bands(bands_tenths_db)
        drc_vals = apply_drc(vals)
    payload = (
        (preset_id & 0xFFFF).to_bytes(2, "little")
        + encode_bands(vals)
        + encode_bands(drc_vals)
    )
    return encode_packet(0x02, 0x83, payload)


def build_request_sound_modes() -> bytes:
    return encode_packet(0x06, 0x01)


def build_set_sound_modes(sound_modes: SoundModes) -> bytes:
    return encode_packet(0x06, 0x81, sound_modes.to_bytes())


def build_set_ambient_sound_mode_cycle(cycle: AmbientSoundModeCycle) -> bytes:
    return encode_packet(0x06, 0x82, bytes((cycle.to_byte(),)))


def build_request_dual_connections() -> bytes:
    return encode_packet(0x0B, 0x01)


def build_set_dual_connections_enabled(enabled: bool) -> bytes:
    return encode_packet(0x0B, 0x84, bytes((int(bool(enabled)),)))


def build_dual_disconnect(mac: str) -> bytes:
    return encode_packet(0x0B, 0x81, _parse_mac_bytes(mac))


def build_dual_connect(mac: str) -> bytes:
    return encode_packet(0x0B, 0x82, _parse_mac_bytes(mac))


def build_dual_forget(mac: str) -> bytes:
    return encode_packet(0x0B, 0x83, _parse_mac_bytes(mac))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _normalize_10_bands(bands_tenths_db: Sequence[int]) -> list[int]:
    if len(bands_tenths_db) < 8:
        raise ValueError(f"Expected at least 8 EQ bands, got {len(bands_tenths_db)}")
    vals = [int(v) for v in bands_tenths_db[:10]]
    while len(vals) < 8:
        vals.append(0)
    if len(vals) == 8:
        vals.append(0)
    if len(vals) == 9:
        vals.append(-120)
    return vals


def _parse_mac_bytes(mac: str) -> bytes:
    cleaned = mac.replace(":", "").replace("-", "").strip()
    if len(cleaned) != 12:
        raise ValueError(f"Invalid MAC address: {mac!r}")
    return bytes.fromhex(cleaned)


def _format_mac(raw: bytes) -> str:
    return ":".join(f"{b:02X}" for b in raw)


def _safe_enum(enum_cls, value: int, default):
    try:
        return enum_cls(value)
    except ValueError:
        return default


# ---------------------------------------------------------------------------
# Response parsers
# ---------------------------------------------------------------------------


def parse_battery_level(body: bytes) -> int:
    if not body:
        raise ValueError("Empty battery level packet")
    return body[0]


def parse_charging_status(body: bytes) -> bool:
    if not body:
        raise ValueError("Empty charging status packet")
    return bool(body[0])


def parse_sound_modes_update(body: bytes) -> tuple[SoundModes, int | None]:
    """Parse (0x06, 0x01) sound mode body (4 bytes standard, 6 bytes on Q20i with counter)."""
    if len(body) < 4:
        raise ValueError(f"Sound modes packet too short: {len(body)} bytes")
    sm = SoundModes(
        ambient_sound_mode=_safe_enum(AmbientSoundMode, body[0], AmbientSoundMode.NORMAL),
        noise_canceling_mode=_safe_enum(NoiseCancelingMode, body[1], NoiseCancelingMode.TRANSPORT),
        transparency_mode=_safe_enum(TransparencyMode, body[2], TransparencyMode.FULLY_TRANSPARENT),
        custom_noise_canceling=body[3],
    )
    counter = int.from_bytes(body[4:6], "little") if len(body) >= 6 else None
    return (sm, counter)


def parse_equalizer_update(body: bytes) -> EqualizerConfig:
    """Parse (0x02, 0x01) EQ update body."""
    if len(body) < 10:
        raise ValueError(f"EQ packet too short: {len(body)} bytes")
    preset_id = int.from_bytes(body[0:2], "little")
    band_count = 10 if len(body) >= 12 else 8
    bands = decode_bands(body[2 : 2 + band_count])
    return EqualizerConfig(preset_id=preset_id, bands=bands)


def parse_state_update(body: bytes, battery_max: int = 5) -> DeviceState:
    """Parse (0x01, 0x01) state update body.

    Verified Q20i (A3004, fw 05.07) 61-byte body offsets:
        [0]      battery level (0..5)
        [1]      charging (0/1)
        [2..6]   firmware version ASCII ("05.07")
        [7..22]  serial number ASCII (16 chars, "3004A767764B9D84")
        [23..24] EQ preset id (uint16 LE)
        [25..34] EQ bands (10 bytes, offset +120)
        [35..38] SoundModes (ambient, nc_mode, trans_mode, custom_nc)
        [39..40] counter (uint16 LE)
        [41]     dual_connections_enabled (0/1)
        [42]     reserved / unknown
        [43]     auto_power_off enabled (0/1)
        [44]     auto_power_off duration index
        [45..46] unknown (03 04 observed on A3004)
        [47]     ambient_sound_mode_cycle bitmask (bit0=ANC, bit1=Trans, bit2=Normal)
    """
    if len(body) < 39:
        raise ValueError(f"State update body too short: {len(body)} bytes")

    battery_level = body[0]
    is_charging = bool(body[1])
    firmware_version = body[2:7].decode("ascii", errors="ignore").strip("\x00 ")
    serial_number = body[7:23].decode("ascii", errors="ignore").strip("\x00 ")

    preset_id = int.from_bytes(body[23:25], "little")
    bands = decode_bands(body[25:35])
    eq = EqualizerConfig(preset_id=preset_id, bands=bands)

    sound_modes, _ = parse_sound_modes_update(body[35:39])

    counter = int.from_bytes(body[39:41], "little") if len(body) >= 41 else 0
    dual_enabled = bool(body[41]) if len(body) >= 42 else False
    auto_off = (
        AutoPowerOff(enabled=bool(body[43]), duration_index=body[44])
        if len(body) >= 45
        else AutoPowerOff()
    )
    mode_cycle = (
        AmbientSoundModeCycle.from_byte(body[47])
        if len(body) >= 48
        else AmbientSoundModeCycle()
    )

    return DeviceState(
        battery_level=battery_level,
        battery_max=battery_max,
        is_charging=is_charging,
        firmware_version=firmware_version,
        serial_number=serial_number,
        equalizer=eq,
        sound_modes=sound_modes,
        dual_connections_enabled=dual_enabled,
        auto_power_off=auto_off,
        mode_cycle=mode_cycle,
        counter=counter,
        raw_state=body,
    )


def parse_dual_connections(body: bytes) -> tuple[int, int, list[DualConnectionDevice]]:
    """Parse (0x0B, 0x01) dual connections device list.

    Layout:
        [0] total_packets
        [1] current_packet_index (1-based)
        Repeated entries:
            [0]      entry_len (total bytes in entry including this length byte)
            [1]      is_connected (0/1)
            [2..7]   MAC address (6 bytes, big-endian)
            [8..n]   device name (UTF-8, null-padded)
    """
    if len(body) < 2:
        raise ValueError(f"Dual connections body too short: {len(body)} bytes")
    total_packets = body[0]
    current_index = body[1]
    devices: list[DualConnectionDevice] = []
    pos = 2
    while pos < len(body):
        entry_len = body[pos]
        if entry_len < 8 or pos + entry_len > len(body):
            break
        entry = body[pos : pos + entry_len]
        connected = bool(entry[1])
        mac = _format_mac(entry[2:8])
        name = entry[8:].split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
        devices.append(DualConnectionDevice(connected=connected, mac=mac, name=name or mac))
        pos += entry_len
    return (total_packets, current_index, devices)
