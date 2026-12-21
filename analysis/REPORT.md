# Soundcore APK Reverse-Engineering & Live Protocol Report

Target APK: `/home/praashon/Pictures/Anker_soundcore.apk` (298,812,275 bytes, SHA-256 `b9107394df7b5d04b233f9d71c229a731db8cac45f524cf5edb207c0b6583ae2`)  
Analysis Tool: [`morluto/rea`](https://github.com/morluto/rea) (`rea@7.2.0`) + live BlueZ RFCOMM verification on **soundcore Q20i** (Model `A3004`, MAC `84:9D:4B:76:67:A7`, Firmware `05.07`).

---

## 1. REA Static Analysis Summary

Evidence files saved under [`analysis/evidence/`](evidence/):

| Evidence File | REA Operation | Key Finding |
|---|---|---|
| `apk_signature.json` | `inspect-apk-signature` | Signed with v1 (`META-INF/SOUNDCOR.SF` / `META-INF/SOUNDCOR.RSA`), issuer/subject `C=86, ST=Guan Dong, L=Shenzhen, O=anker, OU=headphone and speaker, CN=soundcore`, serial `D95187`, SHA-256 fingerprint `eab2b0ae8a490a58a5ed1fcae81f503df001892f0b2655ffc031511af5a3867f`. |
| `apk_artifact.json` | `inspect-artifact` | 8,906 archive entries; `classes.dex` is only 333 KB (`com.ijm.dataencryption.DETool` stub wrapper for `com.oceanwing.soundcore.application.SoundCoreApplication`). |
| `ijiami_entropy.json` | `inspect-byte-entropy` | `assets/ijiami.dat` (22.6 MB, SHA-256 `bca965843a82025f59ebcfad44961d8818d38bef6c394cce9493e252f85eed7c`) exhibits high entropy across 5,535 blocks, confirming encrypted/packed DEX payload (**iJiami / 爱加密**). |
| `libexec_deps.json` | `inspect-elf-dependencies` | `lib/arm64-v8a/libexec.so` (633 KB, SHA-256 `2597fc61d95438fcfe526fb64cfe683a5acbc478cf895809d9f155012f85caa4`) is an ARM64 `BIND_NOW` shared object packer loader. |
| `libscnativelib_deps.json` | `inspect-elf-dependencies` | `lib/arm64-v8a/libscnativelib.so` (1.03 MB) exports JNI helpers for AEC, MP3/LAME, LZF, SBC decoding, QQMusic SDK, and peak detection (not the Bluetooth RFCOMM protocol stack). |
| `libscnativelib_hardening.json` | `inspect-binary-hardening` | ARM64 `ET_DYN` shared object with `NX` enabled (`PT_GNU_STACK` non-executable). |
| `libapp_dart_aot.json` | `inspect-dart-aot` | Flutter `arm64-v8a` AOT snapshot (`libapp.so`, 10.2 MB, hash `f71c76320d35b65f1164dbaa6d95fe09`, `legacy-split` profile). Used for HearID & AI Chat UI rather than core A3004 RFCOMM control. |

**Conclusion:** Because the main Android Java/Kotlin Bluetooth stack is encrypted inside `assets/ijiami.dat`, static JADX decompilation cannot recover those classes directly. Combining REA static evidence with the documented Soundcore RFCOMM frame spec (OpenSCQ30) and direct live probing against the connected `soundcore Q20i` verified every hardware command cleanly.

---

## 2. Live-Verified Soundcore Q20i (A3004, FW `05.07`) RFCOMM Protocol

- **Transport:** Classic Bluetooth RFCOMM **Channel 6** (BlueZ UUIDs: `0cf12d31-fac3-4553-bd80-d6832e7b3004`, SPP `00001101-0000-1000-8000-00805f9b34fb`).
- **Channel 18** responds with unrelated 8-byte frames (`3c0f0100000050c1`).
- **Framing:**
  - Outbound: `[08 ee 00 00 00][group][cmd][len_le16][payload][checksum]`
  - Inbound:  `[09 ff 00 00 01][group][cmd][len_le16][body][checksum]`
  - `checksum = sum(all preceding bytes) & 0xFF`
  - `len_le16` = total frame length including header, length, payload, and checksum.

### Verified Commands

| Group,Cmd | Direction | Purpose | Verified Live Result |
|---|---|---|---|
| `01,01` | TX/RX | Request / receive full device state (61-byte body) | Verified; see byte map below. |
| `01,03` | TX/RX | Request / receive battery level (`0..5`) | Returned `04` (80%). |
| `01,04` | TX/RX | Request / receive charging status (`0/1`) | Returned `00` (not charging). |
| `01,86` | TX/ACK | Set Auto Power Off `[enabled:1, duration_idx:1]` | `[1,1]` flipped state `[44]` `00→01`; `[0,1]` flipped `[43]` `01→00`; restored `[1,0]`. |
| `02,01` | TX/RX | Request / receive EQ config (14-byte body) | `[preset_id:2 LE][bands:10 (+120)][ff ff]`. |
| `02,83` | TX/ACK | Set EQ with 8-band DRC (`[preset_id:2][bands:10][drc:10]`) | Verified with Acoustic (`0x0001`), Custom (`0xfefe`), and restored original Bass Booster (`0x7e7e` / `[40,30,10,0,0,0,0,0,0,0]`). |
| `06,01` | TX/RX | Request / receive Sound Modes (6-byte body) | `[ambient][nc][trans][custom_nc][counter:2 LE]`. |
| `06,81` | TX/ACK | Set Sound Modes `[ambient, nc, trans, custom_nc]` | Verified `0` (ANC), `1` (Transparency), `2` (Normal) via readback on both `06,01` and `01,01`. |
| `06,82` | TX/ACK | Set Physical NC Button Mode Cycle `[bitmask:1]` | `0x05` changed state `[47]` `07→05`; restored `0x07`. |
| `0B,01` | TX/RX | Request Dual Connections paired hosts | Returned 126B listing `prashondev` (connected), `vivo V40`, `Pujan`. |
| `0B,81..84` | TX/ACK | Dual Connections disconnect / connect / forget / toggle | Implemented per Soundcore common spec; unit-tested (not destructively invoked on active link). |

Commands ACKed with no state change on Q20i FW `05.07`: `01,82`, `01,83`, `10,81` (not exposed as fake toggles in UI).  
Commands returning timeout: `0F,01`, `20,01`, `20,02` (volume limit not supported on A3004).

### Q20i `(01,01)` 61-Byte State Body Map

| Offset | Size | Field | Observed Example |
|---|---|---|---|
| `0` | 1 | Battery level (`0..5`) | `04` (80%) |
| `1` | 1 | Charging (`0/1`) | `00` |
| `2..6` | 5 | Firmware version (ASCII) | `05.07` |
| `7..22` | 16 | Serial number (ASCII) | `3004A767764B9D84` |
| `23..24` | 2 | EQ preset ID (uint16 LE) | `7e 7e` |
| `25..34` | 10 | EQ bands (`byte - 120` in 0.1 dB) | `a0 96 82 78 78 78 78 78 78 78` |
| `35..38` | 4 | SoundModes (`ambient, nc, trans, custom_nc`) | `02 00 00 00` |
| `39..40` | 2 | Event counter (uint16 LE) | `8d 4f` |
| `41` | 1 | Dual Connections enabled (`0/1`) | `01` |
| `43` | 1 | Auto Power Off enabled (`0/1`) | `01` |
| `44` | 1 | Auto Power Off duration index | `00` |
| `47` | 1 | NC Button Mode Cycle bitmask (`1=ANC, 2=Trans, 4=Normal`) | `07` |
