"""Pure-Python seamless ambient soundscape synthesizer & QtMultimedia mixer.

Generates clean, royalty-free looping WAV files on demand in
~/.cache/soundcore-linux/soundscapes/ without copying copyrighted assets from the APK.
"""

from __future__ import annotations

import array
import math
import os
import random
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

CACHE_DIR = Path.home() / ".cache" / "soundcore-linux" / "soundscapes"
SAMPLE_RATE = 22050
LOOP_SECONDS = 8


@dataclass(frozen=True)
class SoundscapeTrack:
    track_id: str
    name: str
    description: str


SOUNDSCAPE_TRACKS: tuple[SoundscapeTrack, ...] = (
    SoundscapeTrack("white", "White Noise", "Balanced full-spectrum masking noise"),
    SoundscapeTrack("pink", "Pink Noise", "Softer 1/f noise for deep focus"),
    SoundscapeTrack("brown", "Brown Noise", "Warm low-frequency rumble"),
    SoundscapeTrack("rain", "Soft Rain", "Gentle steady rainfall with subtle droplets"),
    SoundscapeTrack("ocean", "Ocean Waves", "Rolling coastal surf swell"),
    SoundscapeTrack("wind", "Forest Wind", "Slowly sweeping breeze through leaves"),
    SoundscapeTrack("campfire", "Night Campfire", "Warm ember bed with soft crackles"),
    SoundscapeTrack("hum", "Deep Focus Hum", "Smooth harmonic drone for concentration"),
)
VALID_TRACK_IDS: frozenset[str] = frozenset(t.track_id for t in SOUNDSCAPE_TRACKS)

MIX_PRESETS: dict[str, dict[str, int]] = {
    "Rainy Night": {"rain": 75, "wind": 25, "brown": 20},
    "Ocean Focus": {"ocean": 70, "pink": 30, "wind": 15},
    "Deep Sleep": {"brown": 65, "pink": 25, "hum": 20},
    "Cozy Camp": {"campfire": 70, "wind": 35, "rain": 15},
    "Masking": {"white": 50, "pink": 35},
}


def _crossfade_loop(samples: list[float], fade_len: int) -> list[float]:
    """Make a buffer loop seamlessly by crossfading tail into head."""
    n = len(samples)
    fade_len = min(fade_len, n // 4)
    if fade_len <= 0:
        return samples
    out = list(samples)
    for i in range(fade_len):
        t = i / fade_len
        # Equal-power crossfade between start and wrapped tail
        w_in = math.sin(t * math.pi * 0.5)
        w_out = math.cos(t * math.pi * 0.5)
        out[i] = out[i] * w_in + out[n - fade_len + i] * w_out
    return out[: n - fade_len]


def _normalize_to_int16(samples: list[float], peak: float = 0.72) -> array.array:
    max_abs = max((abs(s) for s in samples), default=1.0) or 1.0
    scale = (32767.0 * peak) / max_abs
    pcm = array.array("h", (max(-32767, min(32767, int(s * scale))) for s in samples))
    return pcm


def synthesize_track_pcm(
    track_id: str,
    sample_rate: int = SAMPLE_RATE,
    seconds: int = LOOP_SECONDS,
) -> array.array:
    """Synthesize a seamless looping 16-bit mono PCM buffer for the given track."""
    rng = random.Random(hash(("soundcore_linux", track_id)) & 0xFFFFFFFF)
    fade_len = sample_rate // 2
    n = sample_rate * seconds + fade_len
    samples: list[float] = [0.0] * n

    if track_id == "white":
        for i in range(n):
            samples[i] = rng.uniform(-1.0, 1.0)

    elif track_id == "pink":
        # Paul Kellet's refined pink noise filter
        b0 = b1 = b2 = b3 = b4 = b5 = b6 = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            b0 = 0.99886 * b0 + w * 0.0555179
            b1 = 0.99332 * b1 + w * 0.0750759
            b2 = 0.96900 * b2 + w * 0.1538520
            b3 = 0.86650 * b3 + w * 0.3104856
            b4 = 0.55000 * b4 + w * 0.5329522
            b5 = -0.7616 * b5 - w * 0.0168980
            samples[i] = b0 + b1 + b2 + b3 + b4 + b5 + b6 + w * 0.5362
            b6 = w * 0.115926

    elif track_id == "brown":
        last = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            last = (last + 0.028 * w) / 1.028
            samples[i] = last

    elif track_id == "rain":
        lp = 0.0
        hp_prev = 0.0
        hp_out = 0.0
        drop_env = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            lp = lp + 0.18 * (w - lp)
            hp_out = 0.92 * (hp_out + lp - hp_prev)
            hp_prev = lp
            if rng.random() < 0.0012:
                drop_env = rng.uniform(0.35, 0.95)
            drop_env *= 0.992
            droplet = rng.uniform(-1.0, 1.0) * drop_env * 0.45
            samples[i] = hp_out * 0.85 + lp * 0.35 + droplet

    elif track_id == "ocean":
        lp = 0.0
        cycle = max(1, sample_rate * seconds)
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            lp = lp + 0.045 * (w - lp)
            phase = (2.0 * math.pi * i) / cycle
            swell = 0.32 + 0.68 * (0.5 * (1.0 + math.sin(phase))) ** 1.6
            samples[i] = lp * swell

    elif track_id == "wind":
        lp1 = 0.0
        lp2 = 0.0
        cycle = max(1, sample_rate * seconds)
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            phase = (2.0 * math.pi * i) / cycle
            cutoff = 0.03 + 0.055 * (0.5 * (1.0 + math.sin(phase + 0.8)))
            lp1 = lp1 + cutoff * (w - lp1)
            lp2 = lp2 + (cutoff * 0.7) * (lp1 - lp2)
            mod = 0.6 + 0.4 * math.sin(phase * 2.0 + 0.3)
            samples[i] = lp2 * mod

    elif track_id == "campfire":
        lp = 0.0
        crackle = 0.0
        for i in range(n):
            w = rng.uniform(-1.0, 1.0)
            lp = lp + 0.03 * (w - lp)
            if rng.random() < 0.0007:
                crackle = rng.uniform(0.8, 1.6) * (1.0 if rng.random() > 0.5 else -1.0)
            crackle *= 0.965
            samples[i] = lp * 0.55 + crackle * 0.35

    elif track_id == "hum":
        # Smooth chord harmonic drone synced to loop duration for exact periodicity
        f1 = round(110.0 * seconds) / seconds
        f2 = round(164.81 * seconds) / seconds
        f3 = round(220.0 * seconds) / seconds
        lp = 0.0
        for i in range(n):
            t = i / sample_rate
            tone = (
                0.55 * math.sin(2.0 * math.pi * f1 * t)
                + 0.25 * math.sin(2.0 * math.pi * f2 * t)
                + 0.14 * math.sin(2.0 * math.pi * f3 * t)
            )
            w = rng.uniform(-1.0, 1.0)
            lp = lp + 0.025 * (w - lp)
            samples[i] = tone * 0.7 + lp * 0.3

    else:
        raise ValueError(f"Unknown soundscape track: {track_id!r}")

    looped = _crossfade_loop(samples, fade_len)
    return _normalize_to_int16(looped)


def ensure_track_wav(
    track_id: str,
    cache_dir: Path = CACHE_DIR,
    sample_rate: int = SAMPLE_RATE,
    seconds: int = LOOP_SECONDS,
) -> Path:
    """Return path to cached WAV file, synthesizing it on first use."""
    if track_id not in VALID_TRACK_IDS:
        raise ValueError(f"Unknown soundscape track: {track_id!r}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    wav_path = cache_dir / f"{track_id}.wav"
    if wav_path.exists() and wav_path.stat().st_size > 1024:
        return wav_path

    pcm = synthesize_track_pcm(track_id, sample_rate=sample_rate, seconds=seconds)
    fd, tmp_name = tempfile.mkstemp(dir=cache_dir, prefix=f".{track_id}.", suffix=".tmp")
    os.close(fd)
    try:
        with wave.open(tmp_name, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm.tobytes())
        os.replace(tmp_name, wav_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return wav_path


class SoundscapeEngine:
    """Multi-layer ambient audio player using PyQt6.QtMultimedia.QSoundEffect."""

    def __init__(self, cache_dir: Path = CACHE_DIR) -> None:
        self.cache_dir = cache_dir
        self._effects: dict[str, object] = {}
        self._volumes: dict[str, float] = {t.track_id: 0.0 for t in SOUNDSCAPE_TRACKS}
        self._master: float = 0.7
        self._playing: bool = False

    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def master_volume(self) -> float:
        return self._master

    def _get_effect(self, track_id: str):
        effect = self._effects.get(track_id)
        if effect is not None:
            return effect
        from PyQt6.QtCore import QUrl
        from PyQt6.QtMultimedia import QSoundEffect

        wav_path = ensure_track_wav(track_id, cache_dir=self.cache_dir)
        eff = QSoundEffect()
        eff.setSource(QUrl.fromLocalFile(str(wav_path)))
        eff.setLoopCount(QSoundEffect.Loop.Infinite.value)
        eff.setVolume(0.0)
        self._effects[track_id] = eff
        return eff

    def set_track_volume(self, track_id: str, percent: int) -> None:
        level = max(0.0, min(1.0, percent / 100.0))
        self._volumes[track_id] = level
        if self._playing:
            self._sync_track(track_id)

    def set_master_volume(self, percent: int) -> None:
        self._master = max(0.0, min(1.0, percent / 100.0))
        if self._playing:
            for tid in self._volumes:
                self._sync_track(tid)

    def apply_scale(self, factor: float) -> None:
        """Apply a temporary fade multiplier (0.0..1.0) without changing sliders."""
        f = max(0.0, min(1.0, factor))
        for tid, vol in self._volumes.items():
            eff = self._effects.get(tid)
            if eff is not None:
                eff.setVolume(vol * self._master * f)

    def _sync_track(self, track_id: str) -> None:
        target = self._volumes.get(track_id, 0.0) * self._master
        if target > 0.001:
            eff = self._get_effect(track_id)
            eff.setVolume(target)
            if not eff.isPlaying():
                eff.play()
        elif track_id in self._effects:
            eff = self._effects[track_id]
            eff.setVolume(0.0)
            eff.stop()

    def play(self) -> None:
        self._playing = True
        for tid in self._volumes:
            self._sync_track(tid)

    def stop(self) -> None:
        self._playing = False
        for eff in self._effects.values():
            eff.setVolume(0.0)
            eff.stop()

    def toggle(self) -> bool:
        if self._playing:
            self.stop()
        else:
            self.play()
        return self._playing
