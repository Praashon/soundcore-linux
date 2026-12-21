<p align="center">
  <img src="assets/soundcore-linux.svg" width="76" alt="Soundcore Linux icon">
</p>

<h1 align="center">Soundcore Linux</h1>

<p align="center">
  Control your Anker Soundcore headphones on Linux with no phone needed.
</p>

<p align="center">
  <a href="https://github.com/Praashon/soundcore-linux/releases/latest">Releases</a> ·
  <a href="#install">Install</a> ·
  <a href="#command-line">CLI</a> ·
  <a href="analysis/REPORT.md">Protocol Notes</a>
</p>

<br>

<table>
  <tr>
    <td align="center">
      <img src="docs/screenshots/dark-controls.png" alt="Dark mode controls">
      <br><sub>Dark mode (Controls)</sub>
    </td>
    <td align="center">
      <img src="docs/screenshots/light-equalizer.png" alt="Light mode equalizer">
      <br><sub>Light mode (Equalizer)</sub>
    </td>
  </tr>
</table>

## Features

- **Noise Control:** Switch between Noise Cancellation, Normal, and Transparency, and pick which modes the headphone button cycles through.
- **Equalizer:** Use all 22 built-in Soundcore presets, drag the curve directly, or tweak the 8 sliders. Save, import, and export custom profiles.
- **Dual Connections:** Toggle multipoint on or off, see paired devices, and connect, disconnect, or forget them.
- **Soundscapes:** Mix rain, ocean waves, wind, campfire, and white, pink, or brown noise with a sleep timer. Audio is generated locally on your computer.
- **System Tray:** Check battery percentage and charging status at a glance, with quick actions for modes and EQ presets.
- **Light, Dark, and Auto Themes:** Matches your desktop theme automatically or lets you pick Light or Dark from the sidebar.
- **Auto Power Off:** Turn idle shutoff on or off and set it to 10, 30, 60, or 120 minutes.

## Supported Headphones

- **soundcore Q20i (A3004):** Tested directly on real hardware.
- Other Anker Soundcore models using the same Bluetooth control protocol may also work, though available options can vary by model.

## Install

### Arch, CachyOS, EndeavourOS, Manjaro

Download `soundcore-linux-1.0.1-1-any.pkg.tar.zst` from the [Releases](https://github.com/Praashon/soundcore-linux/releases) page and install it:

```bash
sudo pacman -U ./soundcore-linux-1.0.1-1-any.pkg.tar.zst
```

Open **Soundcore Linux** from your app launcher, or run `soundcore-linux` in a terminal. To uninstall later, run `sudo pacman -R soundcore-linux`.

Or build and install directly with `makepkg`:

```bash
git clone https://github.com/Praashon/soundcore-linux.git
cd soundcore-linux/packaging/arch
makepkg -si
```

### Debian, Ubuntu, Linux Mint, Pop!\_OS

Grab `soundcore-linux_1.0.1_all.deb` from the [Releases](https://github.com/Praashon/soundcore-linux/releases) page and install it:

```bash
sudo apt install ./soundcore-linux_1.0.1_all.deb
```

Open **Soundcore Linux** from your app menu, or run `soundcore-linux` in a terminal.

### Fedora or from source

Install Python 3, PyQt6 (with `QtMultimedia`), and BlueZ, then run:

```bash
git clone https://github.com/Praashon/soundcore-linux.git
cd soundcore-linux
./run-gui.sh
```

To preview the app without headphones connected:

```bash
./run-gui.sh --demo
```

## Command Line

`soundcore-ctl` is bundled for shortcuts and scripts:

```bash
soundcore-ctl status
soundcore-ctl mode anc
soundcore-ctl mode transparency
soundcore-ctl mode normal
soundcore-ctl eq preset "Bass Booster"
soundcore-ctl dual list
```

When running from source, use `./run-ctl.sh` instead of `soundcore-ctl`.

## Troubleshooting

- **Headphones do not appear:** Pair and connect them in your desktop Bluetooth settings first, then click **Scan**.
- **Cannot reconnect immediately:** Wait one or two seconds after disconnecting and click **Connect** again.

## License

[MIT](LICENSE)
