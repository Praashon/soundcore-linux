"""Tests for local ambient soundscape WAV synthesis."""

from __future__ import annotations

import tempfile
import unittest
import wave
from pathlib import Path

from soundcore_linux.audio import SOUNDSCAPE_TRACKS, ensure_track_wav


class TestWhiteNoise(unittest.TestCase):
    def test_all_tracks_synthesize_valid_wav(self) -> None:
        self.assertEqual(len(SOUNDSCAPE_TRACKS), 8)
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            for track in SOUNDSCAPE_TRACKS:
                wav_path = ensure_track_wav(track.track_id, cache_dir=cache, sample_rate=8000, seconds=1)
                self.assertTrue(wav_path.exists())
                with wave.open(str(wav_path), "rb") as wf:
                    self.assertEqual(wf.getnchannels(), 1)
                    self.assertEqual(wf.getsampwidth(), 2)
                    self.assertEqual(wf.getframerate(), 8000)
                    self.assertGreater(wf.getnframes(), 4000)

    def test_rejects_path_traversal_track_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                ensure_track_wav("../../etc/passwd", cache_dir=Path(tmp))


if __name__ == "__main__":
    unittest.main()
