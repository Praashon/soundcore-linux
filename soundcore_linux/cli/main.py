"""CLI entry point (`soundcore-ctl`) for controlling Soundcore headphones on Linux."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from soundcore_linux.bluetooth import (
    AbstractSoundcoreClient,
    MockSoundcoreClient,
    SoundcoreClient,
    discover_soundcore_devices,
)
from soundcore_linux.bluetooth.client import SoundcoreError
from soundcore_linux.protocol import (
    AUTO_POWER_OFF_LABELS,
    BAND_FREQUENCIES_HZ,
    CUSTOM_PRESET_ID,
    OFFICIAL_PRESETS,
    AmbientSoundMode,
    AmbientSoundModeCycle,
    CustomPresetStore,
    DeviceState,
    find_preset_by_name,
    match_preset_for_config,
)
from soundcore_linux.protocol.presets import bands_from_db

MODE_MAP = {
    "anc": AmbientSoundMode.NOISE_CANCELING,
    "noise-canceling": AmbientSoundMode.NOISE_CANCELING,
    "noisecanceling": AmbientSoundMode.NOISE_CANCELING,
    "transparency": AmbientSoundMode.TRANSPARENCY,
    "trans": AmbientSoundMode.TRANSPARENCY,
    "normal": AmbientSoundMode.NORMAL,
    "off": AmbientSoundMode.NORMAL,
}

DURATION_MAP = {
    "10": 0,
    "10m": 0,
    "30": 1,
    "30m": 1,
    "60": 2,
    "60m": 2,
    "120": 3,
    "120m": 3,
}


def _open_client(mac: str | None, channel: int | None, demo: bool) -> AbstractSoundcoreClient:
    if demo:
        client = MockSoundcoreClient()
        client.connect(mac or "84:9D:4B:76:67:A7", channel or 6)
        return client

    target_mac = mac
    target_name = "Soundcore Device"
    target_ch = channel
    if not target_mac:
        devices = discover_soundcore_devices()
        connected = [d for d in devices if d.connected]
        if connected:
            target_mac = connected[0].mac
            target_name = connected[0].name
            target_ch = target_ch or connected[0].cached_channel
        elif devices:
            raise SoundcoreError(
                f"Found paired device {devices[0].name} ({devices[0].mac}) but it is not connected."
            )
        else:
            raise SoundcoreError(
                "No Soundcore Bluetooth devices found. Pair and connect your headphones first."
            )

    client = SoundcoreClient(device_name=target_name)
    client.connect(target_mac, target_ch)
    return client


def _state_to_dict(client: AbstractSoundcoreClient, state: DeviceState) -> dict:
    store = CustomPresetStore()
    preset_name, is_custom = match_preset_for_config(state.equalizer, store.load())
    return {
        "device_name": client.device_name,
        "mac": client.mac,
        "rfcomm_channel": client.channel,
        "model": state.model_code,
        "firmware": state.firmware_version,
        "serial_number": state.serial_number,
        "battery_level": state.battery_level,
        "battery_max": state.battery_max,
        "battery_percent": state.battery_percent,
        "is_charging": state.is_charging,
        "ambient_mode": state.sound_modes.ambient_sound_mode.cli_name,
        "ambient_mode_label": state.sound_modes.ambient_sound_mode.label,
        "mode_cycle": {
            "anc": state.mode_cycle.noise_canceling,
            "transparency": state.mode_cycle.transparency,
            "normal": state.mode_cycle.normal,
        },
        "equalizer": {
            "preset_id": f"0x{state.equalizer.preset_id:04x}",
            "preset_name": preset_name,
            "is_custom": is_custom,
            "bands_hz": list(BAND_FREQUENCIES_HZ),
            "bands_db": state.equalizer.visible_db,
        },
        "dual_connections": {
            "enabled": state.dual_connections_enabled,
            "devices": [
                {"name": d.name, "mac": d.mac, "connected": d.connected}
                for d in state.dual_devices
            ],
        },
        "auto_power_off": {
            "enabled": state.auto_power_off.enabled,
            "duration_index": state.auto_power_off.duration_index,
            "duration_label": AUTO_POWER_OFF_LABELS.get(
                state.auto_power_off.duration_index,
                f"index {state.auto_power_off.duration_index}",
            ),
        },
    }


def _print_status(client: AbstractSoundcoreClient, state: DeviceState, as_json: bool) -> None:
    data = _state_to_dict(client, state)
    if as_json:
        print(json.dumps(data, indent=2))
        return
    chg = " (charging)" if data["is_charging"] else ""
    print(f"Device:        {data['device_name']} [{data['model']}] ({data['mac']}, RFCOMM ch {data['rfcomm_channel']})")
    print(f"Firmware:      {data['firmware']}  |  Serial: {data['serial_number']}")
    print(f"Battery:       {data['battery_percent']}% ({data['battery_level']}/{data['battery_max']}){chg}")
    print(f"Sound Mode:    {data['ambient_mode_label']} ({data['ambient_mode']})")
    cy = data["mode_cycle"]
    enabled_cy = [k.upper() for k, v in cy.items() if v]
    print(f"Button Cycle:  {', '.join(enabled_cy) or 'none'}")
    eq = data["equalizer"]
    bands_str = " ".join(f"{b:+.1f}" for b in eq["bands_db"])
    print(f"EQ Preset:     {eq['preset_name']} ({eq['preset_id']})")
    print(f"EQ Bands (dB): {bands_str}")
    dc = data["dual_connections"]
    print(f"Dual Connect:  {'ON' if dc['enabled'] else 'OFF'} ({len(dc['devices'])} paired host(s))")
    for dev in dc["devices"]:
        mark = "*" if dev["connected"] else " "
        print(f"  [{mark}] {dev['name']} ({dev['mac']})")
    apo = data["auto_power_off"]
    print(f"Auto Off:      {'ON' if apo['enabled'] else 'OFF'} ({apo['duration_label']})")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="soundcore-ctl",
        description="Control Anker Soundcore Q20i (A3004) and compatible headsets on Linux.",
    )
    parser.add_argument("--mac", help="Target Bluetooth MAC address")
    parser.add_argument("--channel", type=int, help="Explicit RFCOMM channel")
    parser.add_argument("--demo", action="store_true", help="Use in-memory demo simulator")

    sub = parser.add_subparsers(dest="command", required=True)

    scan_p = sub.add_parser("scan", help="Scan BlueZ for paired/connected Soundcore devices")
    scan_p.add_argument("--json", action="store_true", help="Output JSON")

    st_p = sub.add_parser("status", help="Show live device status")
    st_p.add_argument("--json", action="store_true", help="Output JSON")

    mode_p = sub.add_parser("mode", help="Set ambient sound mode")
    mode_p.add_argument("value", choices=sorted(set(MODE_MAP.keys())), help="anc|transparency|normal")

    cyc_p = sub.add_parser("mode-cycle", help="Configure physical NC button mode cycle")
    cyc_p.add_argument("--anc", action="store_true", help="Include Noise Cancellation")
    cyc_p.add_argument("--transparency", action="store_true", help="Include Transparency")
    cyc_p.add_argument("--normal", action="store_true", help="Include Normal")

    eq_p = sub.add_parser("eq", help="Manage equalizer presets and custom bands")
    eq_sub = eq_p.add_subparsers(dest="eq_cmd", required=True)
    eq_list = eq_sub.add_parser("list", help="List built-in and saved custom EQ presets")
    eq_list.add_argument("--json", action="store_true")
    eq_preset = eq_sub.add_parser("preset", help="Apply a named EQ preset")
    eq_preset.add_argument("name", nargs="+", help="Preset name (e.g. Acoustic, 'Bass Booster')")
    eq_custom = eq_sub.add_parser("custom", help="Apply custom 8-band EQ values in dB")
    eq_custom.add_argument("bands", nargs=8, type=float, metavar="dB", help="8 values from 100Hz to 12.8kHz (-6.0..+6.0)")
    eq_custom.add_argument("--save", help="Save this custom EQ under a name")
    eq_del = eq_sub.add_parser("delete", help="Delete a saved custom EQ preset")
    eq_del.add_argument("name", nargs="+")
    eq_exp = eq_sub.add_parser("export", help="Export custom EQ presets to JSON")
    eq_exp.add_argument("path")
    eq_imp = eq_sub.add_parser("import", help="Import custom EQ presets from JSON")
    eq_imp.add_argument("path")

    dual_p = sub.add_parser("dual", help="Manage dual-device (multipoint) connections")
    dual_sub = dual_p.add_subparsers(dest="dual_cmd", required=True)
    dual_list = dual_sub.add_parser("list", help="List paired host devices")
    dual_list.add_argument("--json", action="store_true")
    dual_sub.add_parser("on", help="Enable dual connections")
    dual_sub.add_parser("off", help="Disable dual connections")
    for act in ("connect", "disconnect", "forget"):
        ap = dual_sub.add_parser(act, help=f"{act.capitalize()} a paired host MAC")
        ap.add_argument("target_mac", metavar="MAC")

    apo_p = sub.add_parser("auto-power-off", help="Configure auto power-off timer")
    apo_p.add_argument("state", choices=["on", "off"])
    apo_p.add_argument("duration", nargs="?", default="10m", choices=sorted(DURATION_MAP.keys()))

    gui_p = sub.add_parser("gui", help="Launch the PyQt6 desktop application")
    gui_p.add_argument("--tray", action="store_true", help="Start minimized to system tray")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "gui":
        from soundcore_linux.gui.app import launch_gui

        return launch_gui(mac=args.mac, channel=args.channel, demo=args.demo, start_tray=args.tray)

    if args.command == "scan":
        devices = discover_soundcore_devices()
        if args.json:
            print(
                json.dumps(
                    [
                        {
                            "mac": d.mac,
                            "name": d.name,
                            "connected": d.connected,
                            "paired": d.paired,
                            "bluez_battery": d.bluez_battery,
                            "has_vendor_uuid": d.has_vendor_uuid,
                            "cached_channel": d.cached_channel,
                        }
                        for d in devices
                    ],
                    indent=2,
                )
            )
            return 0
        if not devices:
            print("No Soundcore devices found via BlueZ.")
            return 0
        for d in devices:
            print(d.display_label)
        return 0

    store = CustomPresetStore()
    if args.command == "eq" and args.eq_cmd in ("list", "delete", "export", "import"):
        if args.eq_cmd == "list":
            customs = store.load()
            if args.json:
                print(
                    json.dumps(
                        {
                            "official": [
                                {"id": f"0x{p.id:04x}", "name": p.name, "category": p.category, "bands_db": [b / 10.0 for b in p.visible_bands]}
                                for p in OFFICIAL_PRESETS
                            ],
                            "custom": [
                                {"name": p.name, "bands_db": [b / 10.0 for b in p.visible_bands]}
                                for p in customs
                            ],
                        },
                        indent=2,
                    )
                )
            else:
                print("Official Presets:")
                for p in OFFICIAL_PRESETS:
                    b = " ".join(f"{v/10.0:+.1f}" for v in p.visible_bands)
                    print(f"  0x{p.id:04x}  {p.name:20s} [{p.category:12s}]  {b}")
                if customs:
                    print("\nCustom Presets:")
                    for p in customs:
                        b = " ".join(f"{v/10.0:+.1f}" for v in p.visible_bands)
                        print(f"  custom  {p.name:20s} [Custom      ]  {b}")
            return 0
        if args.eq_cmd == "delete":
            name = " ".join(args.name)
            store.delete(name)
            print(f"Deleted custom preset: {name}")
            return 0
        if args.eq_cmd == "export":
            store.export_to(Path(args.path))
            print(f"Exported custom presets to {args.path}")
            return 0
        if args.eq_cmd == "import":
            merged = store.import_from(Path(args.path))
            print(f"Imported presets; {len(merged)} custom preset(s) stored.")
            return 0

    try:
        client = _open_client(args.mac, args.channel, args.demo)
    except SoundcoreError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        if args.command == "status":
            _print_status(client, client.state, args.json)
        elif args.command == "mode":
            mode = MODE_MAP[args.value]
            client.set_ambient_mode(mode)
            print(f"Sound mode set to {mode.label}")
        elif args.command == "mode-cycle":
            if not (args.anc or args.transparency or args.normal):
                parser.error("Enable at least one mode in mode-cycle (--anc/--transparency/--normal)")
            cycle = AmbientSoundModeCycle(
                noise_canceling=args.anc,
                transparency=args.transparency,
                normal=args.normal,
            )
            client.set_mode_cycle(cycle)
            chosen = [n for n, on in [("ANC", cycle.noise_canceling), ("Transparency", cycle.transparency), ("Normal", cycle.normal)] if on]
            print(f"NC button cycle set to: {', '.join(chosen)}")
        elif args.command == "eq":
            if args.eq_cmd == "preset":
                name = " ".join(args.name)
                preset = find_preset_by_name(name, store.load())
                if preset is None:
                    print(f"Error: Unknown preset {name!r}. Run 'soundcore-ctl eq list'.", file=sys.stderr)
                    return 2
                client.set_equalizer(preset.id, preset.bands)
                print(f"EQ set to {preset.name}")
            elif args.eq_cmd == "custom":
                bands = bands_from_db(args.bands)
                client.set_equalizer(CUSTOM_PRESET_ID, bands)
                if args.save:
                    store.upsert(args.save, bands)
                    print(f"EQ applied and saved as '{args.save}'")
                else:
                    print("Custom EQ applied:", " ".join(f"{b/10.0:+.1f}" for b in bands[:8]))
        elif args.command == "dual":
            if args.dual_cmd == "list":
                devs = client.refresh_dual_connections()
                if args.json:
                    print(
                        json.dumps(
                            {
                                "enabled": client.state.dual_connections_enabled,
                                "devices": [{"name": d.name, "mac": d.mac, "connected": d.connected} for d in devs],
                            },
                            indent=2,
                        )
                    )
                else:
                    print(f"Dual Connections: {'ON' if client.state.dual_connections_enabled else 'OFF'}")
                    for d in devs:
                        mark = "*" if d.connected else " "
                        print(f"  [{mark}] {d.name} ({d.mac})")
            elif args.dual_cmd == "on":
                client.set_dual_connections_enabled(True)
                print("Dual connections enabled")
            elif args.dual_cmd == "off":
                client.set_dual_connections_enabled(False)
                print("Dual connections disabled")
            elif args.dual_cmd == "connect":
                client.dual_connect(args.target_mac)
                print(f"Connected {args.target_mac}")
            elif args.dual_cmd == "disconnect":
                client.dual_disconnect(args.target_mac)
                print(f"Disconnected {args.target_mac}")
            elif args.dual_cmd == "forget":
                client.dual_forget(args.target_mac)
                print(f"Forgot {args.target_mac}")
        elif args.command == "auto-power-off":
            enabled = args.state == "on"
            dur_idx = DURATION_MAP[args.duration]
            client.set_auto_power_off(enabled, dur_idx)
            label = AUTO_POWER_OFF_LABELS.get(dur_idx, args.duration)
            print(f"Auto power off: {'ON' if enabled else 'OFF'} ({label})")
        return 0
    except SoundcoreError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        client.disconnect()
