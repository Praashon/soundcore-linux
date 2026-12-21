# Soundcore Linux

A desktop app for controlling Anker Soundcore headphones on Linux — no phone required. Switch noise cancellation modes, adjust the equalizer, manage connected devices, and check your battery right from your desktop or system tray.

![Soundcore Linux Dark Controls](docs/screenshots/dark-controls.png)

![Soundcore Linux Light Equalizer](docs/screenshots/light-equalizer.png)

## What it does

- **Noise Control** — Switch between Noise Cancellation, Normal, and Transparency modes. You can also choose which modes the physical button on your headphones cycles through.
- **Equalizer** — Pick from all 22 built-in Soundcore presets, drag the curve directly, or fine-tune each of the 8 sliders. Save, import, and export your own custom presets.
- **Dual Connections** — Turn multipoint on or off, see which devices are paired to your headphones, and connect, disconnect, or forget them.
- **Soundscapes** — Mix gentle background audio like rain, ocean waves, wind, campfire, and white/pink/brown noise with a sleep timer. All audio is generated locally on your computer.
- **Battery & Tray Icon** — See your battery percentage and charging status in the window and right in your system tray, with quick shortcuts for modes and presets.
- **Light, Dark & Auto Theme** — Follows your desktop theme automatically, or pick Light or Dark from the sidebar.
- **Auto Power Off** — Turn idle shutoff on or off and choose the delay (10, 30, 60, or 120 minutes).

## Supported Headphones

- **soundcore Q20i (A3004)** — tested directly on real hardware.
- Other Anker Soundcore headphones that use the same Bluetooth control protocol may also work, though some model-specific options can vary.

## Install

### Ubuntu, Debian, Linux Mint, Pop!\_OS

Download `soundcore-linux_1.0.0_all.deb` from the [Releases](https://github.com/Praashon/soundcore-linux/releases) page, then run:

```bash
sudo apt install ./soundcore-linux_1.0.0_all.deb
```

Launch **Soundcore Linux** from your app menu, or run `soundcore-linux` in a terminal.

### Arch, CachyOS, Fedora, or from source

Make sure Python 3, PyQt6 (with `QtMultimedia`), and BlueZ are installed, then:

```bash
git clone https://github.com/Praashon/soundcore-linux.git
cd soundcore-linux
./run-gui.sh
```

Want to try the app without headphones connected? Run:

```bash
./run-gui.sh --demo
```

## Optional Command-Line Use

If you want to bind shortcuts or script your headphones, `soundcore-ctl` is included:

```bash
soundcore-ctl status
soundcore-ctl mode anc
soundcore-ctl mode transparency
soundcore-ctl mode normal
soundcore-ctl eq preset "Bass Booster"
soundcore-ctl dual list
```

When running from source, replace `soundcore-ctl` with `./run-ctl.sh`.

## Troubleshooting

- **Headphones don't show up:** Pair and connect them in your desktop Bluetooth settings first, then click **Scan** inside the app.
- **Won't connect right after disconnecting:** Give the headphones a second or two and click **Connect** again.

## Developer Notes

Protocol reverse-engineering notes and captured packet details are documented in [analysis/REPORT.md](analysis/REPORT.md).

## License

[MIT](LICENSE)
