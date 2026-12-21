"""BlueZ D-Bus discovery for paired/connected Soundcore headphones."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

SOUNDCORE_VENDOR_UUID = "0cf12d31-fac3-4553-bd80-d6832e7b3004"
CHANNEL_CACHE_PATH = Path.home() / ".config" / "soundcore-linux" / "rfcomm_cache.json"
_MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")
_MAX_CACHE_BYTES = 64 * 1024


def is_valid_mac(mac: str) -> bool:
    return bool(_MAC_RE.match(mac.strip()))
_SOUNDCORE_KEYWORDS = (
    "soundcore",
    "anker",
    "liberty",
    "space q",
    "q20i",
    "q30",
    "q35",
    "q45",
    "life q",
)


@dataclass
class DiscoveredDevice:
    mac: str
    name: str
    connected: bool
    paired: bool
    bluez_battery: int | None = None
    has_vendor_uuid: bool = False
    cached_channel: int | None = None

    @property
    def display_label(self) -> str:
        status = "Connected" if self.connected else "Disconnected"
        bat = f" · {self.bluez_battery}%" if self.bluez_battery is not None else ""
        return f"{self.name} ({self.mac}){bat} [{status}]"


def load_channel_cache() -> dict[str, int]:
    if not CHANNEL_CACHE_PATH.exists():
        return {}
    try:
        if CHANNEL_CACHE_PATH.stat().st_size > _MAX_CACHE_BYTES:
            return {}
        data = json.loads(CHANNEL_CACHE_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {
                str(k).upper(): int(v)
                for k, v in data.items()
                if isinstance(k, str)
                and is_valid_mac(k)
                and isinstance(v, int)
                and not isinstance(v, bool)
                and 1 <= v <= 30
            }
    except (OSError, ValueError, json.JSONDecodeError):
        pass
    return {}


def save_channel_cache(mac: str, channel: int) -> None:
    if not is_valid_mac(mac) or isinstance(channel, bool) or not (1 <= channel <= 30):
        return
    cache = load_channel_cache()
    cache[mac.upper()] = int(channel)
    try:
        CHANNEL_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(
            dir=CHANNEL_CACHE_PATH.parent, prefix=".rfcomm_cache.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(cache, indent=2) + "\n")
            os.replace(tmp_name, CHANNEL_CACHE_PATH)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
    except OSError:
        pass


def _discover_via_bluetoothctl(cache: dict[str, int]) -> list[DiscoveredDevice]:
    try:
        res = subprocess.run(
            ["bluetoothctl", "devices"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []

    devices: list[DiscoveredDevice] = []
    for line in res.stdout.splitlines():
        m = re.match(r"Device\s+([0-9A-Fa-f:]{17})\s+(.+)", line.strip())
        if not m:
            continue
        mac = m.group(1).upper()
        name = m.group(2).strip()
        try:
            info_res = subprocess.run(
                ["bluetoothctl", "info", mac],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            info = info_res.stdout
        except (OSError, subprocess.SubprocessError):
            info = ""

        lower_info = info.lower()
        has_vendor = SOUNDCORE_VENDOR_UUID in lower_info
        looks_like_soundcore = any(kw in name.lower() for kw in _SOUNDCORE_KEYWORDS)
        if not (has_vendor or looks_like_soundcore):
            continue

        connected = bool(re.search(r"^\s*Connected:\s+yes\b", info, re.MULTILINE))
        paired = bool(re.search(r"^\s*Paired:\s+yes\b", info, re.MULTILINE))
        bat_match = re.search(r"Battery Percentage:\s+0x[0-9A-Fa-f]+\s+\((\d+)\)", info)
        bluez_battery = int(bat_match.group(1)) if bat_match else None
        alias_match = re.search(r"^\s*Alias:\s+(.+)$", info, re.MULTILINE)
        if alias_match:
            name = alias_match.group(1).strip()

        devices.append(
            DiscoveredDevice(
                mac=mac,
                name=name,
                connected=connected,
                paired=paired,
                bluez_battery=bluez_battery,
                has_vendor_uuid=has_vendor,
                cached_channel=cache.get(mac),
            )
        )

    return devices


def discover_soundcore_devices() -> list[DiscoveredDevice]:
    """Query BlueZ (D-Bus or bluetoothctl fallback) and return Soundcore devices."""
    cache = load_channel_cache()
    devices: list[DiscoveredDevice] = []
    try:
        import dbus  # type: ignore[import-not-found]

        bus = dbus.SystemBus()
        mgr = dbus.Interface(
            bus.get_object("org.bluez", "/"),
            "org.freedesktop.DBus.ObjectManager",
        )
        objects = mgr.GetManagedObjects()

        batteries: dict[str, int] = {}
        for path, ifaces in objects.items():
            bat_iface = ifaces.get("org.bluez.Battery1")
            if bat_iface and "Percentage" in bat_iface:
                batteries[str(path)] = int(bat_iface["Percentage"])

        for path, ifaces in objects.items():
            dev = ifaces.get("org.bluez.Device1")
            if not dev:
                continue
            mac = str(dev.get("Address", "")).upper()
            name = str(dev.get("Alias") or dev.get("Name") or mac)
            uuids = [str(u).lower() for u in dev.get("UUIDs", [])]
            has_vendor = SOUNDCORE_VENDOR_UUID in uuids
            looks_like_soundcore = any(kw in name.lower() for kw in _SOUNDCORE_KEYWORDS)
            if not (has_vendor or looks_like_soundcore):
                continue

            devices.append(
                DiscoveredDevice(
                    mac=mac,
                    name=name,
                    connected=bool(dev.get("Connected", False)),
                    paired=bool(dev.get("Paired", False)),
                    bluez_battery=batteries.get(str(path)),
                    has_vendor_uuid=has_vendor,
                    cached_channel=cache.get(mac),
                )
            )
    except Exception:
        devices = _discover_via_bluetoothctl(cache)

    devices.sort(key=lambda d: (not d.connected, not d.has_vendor_uuid, d.name.lower()))
    return devices
