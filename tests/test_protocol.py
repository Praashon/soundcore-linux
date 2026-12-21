"""Unit tests for Soundcore RFCOMM protocol, DRC math, presets, and deframer."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from soundcore_linux.bluetooth import SoundcoreClient
from soundcore_linux.bluetooth.client import SoundcoreError
from soundcore_linux.protocol import (
    CUSTOM_PRESET_ID,
    OFFICIAL_PRESETS,
    AmbientSoundMode,
    AmbientSoundModeCycle,
    CustomPresetStore,
    EqualizerConfig,
    NoiseCancelingMode,
    PacketDeframer,
    SoundModes,
    TransparencyMode,
    apply_drc,
    build_dual_connect,
    build_dual_disconnect,
    build_dual_forget,
    build_set_ambient_sound_mode_cycle,
    build_set_auto_power_off,
    build_set_dual_connections_enabled,
    build_set_equalizer_with_drc,
    build_set_sound_modes,
    encode_packet,
    match_preset_for_config,
    parse_dual_connections,
    parse_equalizer_update,
    parse_sound_modes_update,
    parse_state_update,
)
from soundcore_linux.protocol.packet import MAX_PACKET_LEN

# Real captured packets from user's soundcore Q20i (A3004, fw 05.07, RFCOMM ch 6)
REAL_STATE_HEX = (
    "09ff00000101014700040030352e303733303034413736373736344239443834"
    "7e7ea09682787878787878780200000000000100010003040700000000000000000000000000d6"
)
REAL_EQ_HEX = "09ff000001020118007e7ea0968278787878787878ffff1e"
REAL_SOUND_MODE_HEX = "09ff0000010601100002000000000022"
REAL_DUAL_HEX = (
    "09ff0000010b017e00010126013c5576e9573470726173686f6e6465760000000000000000000000000000000000000000"
    "260070357b31fa147669766f2056343000000000000000000000000000000000000000000000"
    "26000c2d716e649f50756a616e00000000000000000000000000000000000000000000000000d3"
)


class TestProtocolGoldenPackets(unittest.TestCase):
    def test_set_sound_modes_golden_normal(self) -> None:
        sm = SoundModes(
            ambient_sound_mode=AmbientSoundMode.NORMAL,
            noise_canceling_mode=NoiseCancelingMode.TRANSPORT,
            transparency_mode=TransparencyMode.VOCAL_MODE,
            custom_noise_canceling=0,
        )
        expected = bytes.fromhex("08ee00000006810e00020001008e")
        self.assertEqual(build_set_sound_modes(sm), expected)

    def test_set_sound_modes_golden_anc(self) -> None:
        sm = SoundModes(
            ambient_sound_mode=AmbientSoundMode.NOISE_CANCELING,
            noise_canceling_mode=NoiseCancelingMode.OUTDOOR,
            transparency_mode=TransparencyMode.VOCAL_MODE,
            custom_noise_canceling=0,
        )
        expected = bytes.fromhex("08ee00000006810e00000101008d")
        self.assertEqual(build_set_sound_modes(sm), expected)

    def test_set_equalizer_with_drc_golden(self) -> None:
        bands_8 = [-60, 60, 23, 120, 22, -120, -4, 16]
        expected = bytes.fromhex(
            "08ee00000002831c00fefe3cb48ff08e0074886d8670887b667e794f"
        )
        actual = build_set_equalizer_with_drc(CUSTOM_PRESET_ID, bands_8, band_count=8)
        self.assertEqual(actual, expected)

    def test_set_equalizer_with_drc_10band_length(self) -> None:
        bands_10 = [40, 10, 20, 20, 40, 40, 40, 20, 0, -120]
        pkt = build_set_equalizer_with_drc(0x0001, bands_10, band_count=10)
        # 5 header + 2 cmd + 2 len + 2 id + 10 raw + 10 drc + 1 chk = 32 bytes
        self.assertEqual(len(pkt), 32)
        self.assertEqual(int.from_bytes(pkt[7:9], "little"), 32)

    def test_drc_output_length_and_padding(self) -> None:
        out = apply_drc([0, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(out, [0, 0, 0, 0, 0, 0, 0, 0, 0, -120])

    def test_other_builders(self) -> None:
        self.assertEqual(
            build_set_ambient_sound_mode_cycle(AmbientSoundModeCycle(True, False, True))[9:-1],
            b"\x05",
        )
        self.assertEqual(build_set_auto_power_off(True, 2)[9:-1], b"\x01\x02")
        self.assertEqual(build_set_dual_connections_enabled(False)[9:-1], b"\x00")
        self.assertEqual(build_dual_connect("70:35:7B:31:FA:14")[5:7], b"\x0b\x82")
        self.assertEqual(build_dual_disconnect("70:35:7B:31:FA:14")[5:7], b"\x0b\x81")
        self.assertEqual(build_dual_forget("70:35:7B:31:FA:14")[5:7], b"\x0b\x83")


class TestRealQ20iCaptures(unittest.TestCase):
    def test_parse_real_state_packet(self) -> None:
        deframer = PacketDeframer()
        pkts = deframer.feed(bytes.fromhex(REAL_STATE_HEX))
        self.assertEqual(len(pkts), 1)
        state = parse_state_update(pkts[0].body)
        self.assertEqual(state.battery_level, 4)
        self.assertEqual(state.battery_percent, 80)
        self.assertFalse(state.is_charging)
        self.assertEqual(state.firmware_version, "05.07")
        self.assertEqual(state.serial_number, "3004A767764B9D84")
        self.assertEqual(state.model_code, "A3004")
        self.assertEqual(state.equalizer.preset_id, 0x7E7E)
        self.assertEqual(state.equalizer.visible_bands, [40, 30, 10, 0, 0, 0, 0, 0])
        self.assertEqual(state.sound_modes.ambient_sound_mode, AmbientSoundMode.NORMAL)
        self.assertTrue(state.dual_connections_enabled)
        self.assertTrue(state.auto_power_off.enabled)
        self.assertEqual(state.auto_power_off.duration_index, 0)
        self.assertEqual(state.mode_cycle.to_byte(), 0x07)

        name, is_custom = match_preset_for_config(state.equalizer)
        self.assertEqual(name, "Bass Booster")
        self.assertFalse(is_custom)

    def test_parse_real_eq_and_sound_mode(self) -> None:
        deframer = PacketDeframer()
        pkts = deframer.feed(bytes.fromhex(REAL_EQ_HEX) + bytes.fromhex(REAL_SOUND_MODE_HEX))
        self.assertEqual(len(pkts), 2)
        eq = parse_equalizer_update(pkts[0].body)
        self.assertEqual(eq.visible_bands, [40, 30, 10, 0, 0, 0, 0, 0])
        sm, counter = parse_sound_modes_update(pkts[1].body)
        self.assertEqual(sm.ambient_sound_mode, AmbientSoundMode.NORMAL)
        self.assertEqual(counter, 0)

    def test_parse_real_dual_connections(self) -> None:
        deframer = PacketDeframer()
        pkts = deframer.feed(bytes.fromhex(REAL_DUAL_HEX))
        self.assertEqual(len(pkts), 1)
        total, idx, devs = parse_dual_connections(pkts[0].body)
        self.assertEqual((total, idx), (1, 1))
        self.assertEqual(len(devs), 3)
        self.assertEqual(devs[0].name, "prashondev")
        self.assertTrue(devs[0].connected)
        self.assertEqual(devs[1].name, "vivo V40")
        self.assertEqual(devs[1].mac, "70:35:7B:31:FA:14")
        self.assertFalse(devs[1].connected)
        self.assertEqual(devs[2].name, "Pujan")


class TestDeframerAndPresets(unittest.TestCase):
    def test_deframer_split_noise_and_corrupted_checksum(self) -> None:
        valid1 = bytes.fromhex(REAL_EQ_HEX)
        valid2 = bytes.fromhex(REAL_SOUND_MODE_HEX)
        bad = bytearray(valid1)
        bad[-1] ^= 0xFF
        stream = b"\xaa\xbb\xcc" + bytes(bad) + valid1 + valid2

        deframer = PacketDeframer()
        collected = []
        # Feed 3 bytes at a time
        for i in range(0, len(stream), 3):
            collected.extend(deframer.feed(stream[i : i + 3]))

        self.assertEqual(len(collected), 2)
        self.assertEqual(collected[0].command, (0x02, 0x01))
        self.assertEqual(collected[1].command, (0x06, 0x01))

    def test_official_presets_count(self) -> None:
        self.assertEqual(len(OFFICIAL_PRESETS), 22)

    def test_custom_preset_store_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "presets.json"
            export_path = Path(tmp) / "export.json"
            store = CustomPresetStore(store_path)
            store.upsert("Warm V", [30, 20, 0, -10, -10, 10, 20, 30])
            loaded = store.load()
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].name, "Warm V")
            self.assertEqual(loaded[0].visible_bands, (30, 20, 0, -10, -10, 10, 20, 30))

            eq = EqualizerConfig(CUSTOM_PRESET_ID, [30, 20, 0, -10, -10, 10, 20, 30, 0, -120])
            name, is_custom = match_preset_for_config(eq, loaded)
            self.assertEqual((name, is_custom), ("Warm V", True))

            store.export_to(export_path)
            store.delete("Warm V")
            self.assertEqual(store.load(), [])
            imported = store.import_from(export_path)
            self.assertEqual(len(imported), 1)

    def test_security_bounds_and_validation(self) -> None:
        with self.assertRaises(ValueError):
            encode_packet(0x01, 0x01, b"\x00" * MAX_PACKET_LEN)

        deframer = PacketDeframer()
        deframer.feed(b"\x55" * (MAX_PACKET_LEN * 8))
        self.assertLessEqual(len(deframer._buffer), MAX_PACKET_LEN * 4)
        pkts = deframer.feed(bytes.fromhex(REAL_EQ_HEX))
        self.assertEqual(len(pkts), 1)
        self.assertEqual(pkts[0].command, (0x02, 0x01))

        with self.assertRaises(SoundcoreError):
            SoundcoreClient().connect("not-a-mac")

        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "presets.json"
            bad_json = Path(tmp) / "bad.json"
            bad_json.write_text(
                json.dumps(
                    {
                        "presets": [
                            {"name": "BoolBad", "bands": [True, 0, 0, 0, 0, 0, 0, 0]},
                            {"name": "Good", "bands": [10, 0, 0, 0, 0, 0, 0, -10]},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            store = CustomPresetStore(store_path)
            imported = store.import_from(bad_json)
            self.assertEqual([p.name for p in imported], ["Good"])

            big = Path(tmp) / "big.json"
            big.write_bytes(b" " * (300 * 1024))
            with self.assertRaises(ValueError):
                store.import_from(big)


if __name__ == "__main__":
    unittest.main()
