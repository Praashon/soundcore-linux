"""Soundcore 8-band EQ Dynamic Range Compensation (DRC) matrix."""

from __future__ import annotations

from collections.abc import Sequence

MIN_VOLUME = -120
MAX_VOLUME = 134

_SMALLER_COEFFICIENT = 0.85
_LARGER_COEFFICIENT = 0.95

_BAND_COEFFICIENTS: tuple[tuple[float, ...], ...] = (
    # Band 0 (100 Hz)
    (
        1.26,
        -0.71 * _SMALLER_COEFFICIENT,
        0.177,
        -0.0494,
        0.0345,
        -0.0197,
        0.0075,
        -0.00217,
    ),
    # Band 1 (200 Hz)
    (
        -0.71 * _SMALLER_COEFFICIENT,
        1.73 * _LARGER_COEFFICIENT,
        0.0,  # uses lows_subtraction
        0.204,
        -0.068,
        0.045,
        -0.0235,
        0.0075,
    ),
    # Band 2 (400 Hz)
    (
        0.177,
        -0.81 * _SMALLER_COEFFICIENT,
        1.73 * _LARGER_COEFFICIENT,
        -0.81 * _SMALLER_COEFFICIENT,
        0.208,
        -0.07,
        0.045,
        -0.0197,
    ),
    # Band 3 (800 Hz)
    (
        -0.0494,
        0.204,
        0.0,  # uses lows_subtraction
        1.73 * _LARGER_COEFFICIENT,
        -0.82 * _SMALLER_COEFFICIENT,
        0.208,
        -0.068,
        0.0345,
    ),
    # Band 4 (1.6 kHz)
    (
        0.0345,
        -0.068,
        0.208,
        -0.82 * _SMALLER_COEFFICIENT,
        1.73 * _LARGER_COEFFICIENT,
        0.0,  # uses highs_subtraction
        0.204,
        -0.0494,
    ),
    # Band 5 (3.2 kHz)
    (
        -0.0197,
        0.045,
        -0.07,
        0.208,
        -0.81 * _SMALLER_COEFFICIENT,
        1.73 * _LARGER_COEFFICIENT,
        -0.81 * _SMALLER_COEFFICIENT,
        0.177,
    ),
    # Band 6 (6.4 kHz)
    (
        0.0075,
        -0.0235,
        0.045,
        -0.068,
        0.204,
        0.0,  # uses highs_subtraction
        1.83 * _LARGER_COEFFICIENT,
        -0.71 * _SMALLER_COEFFICIENT,
    ),
    # Band 7 (12.8 kHz)
    (
        -0.00217,
        0.0075,
        -0.0197,
        0.0345,
        -0.0494,
        0.177,
        -0.71 * _SMALLER_COEFFICIENT,
        1.5,
    ),
)

_DEFAULT_EXTRA_BANDS: tuple[int, ...] = (0, -120)


def _round_half_away_from_zero(value: float) -> int:
    """Match Rust f64::round() semantics (half away from zero)."""
    if value >= 0:
        return int(value + 0.5)
    return int(value - 0.5)


def clamp_adjustment(value: int) -> int:
    return max(MIN_VOLUME, min(MAX_VOLUME, int(value)))


def apply_drc(bands_tenths_db: Sequence[int]) -> list[int]:
    """Apply Soundcore's 8-band DRC filter matrix.

    Input values are in tenths of a dB (e.g., 40 means +4.0 dB, -60 means -6.0 dB).
    Returns a 10-element list matching Soundcore's 10-band EQ packet layout,
    with bands 9 and 10 fixed at [0, -120].
    """
    if len(bands_tenths_db) < 8:
        raise ValueError(f"Expected at least 8 EQ bands, got {len(bands_tenths_db)}")

    adjustments = [clamp_adjustment(v) / 10.0 for v in bands_tenths_db[:8]]
    lows_subtraction = adjustments[2] * 0.81 * _SMALLER_COEFFICIENT
    highs_subtraction = adjustments[5] * 0.81 * _SMALLER_COEFFICIENT

    result: list[int] = []
    for band_idx in range(8):
        coeffs = _BAND_COEFFICIENTS[band_idx]
        acc = 0.0
        for j in range(8):
            if band_idx in (1, 3) and j == 2:
                acc -= lows_subtraction
            elif band_idx in (4, 6) and j == 5:
                acc -= highs_subtraction
            else:
                acc += adjustments[j] * coeffs[j]
        scaled = (acc / 10.0) * 10.0
        result.append(clamp_adjustment(_round_half_away_from_zero(scaled)))

    result.extend(_DEFAULT_EXTRA_BANDS)
    return result


def encode_bands(bands_tenths_db: Sequence[int]) -> bytes:
    """Encode signed tenths-of-dB bands into wire bytes (offset by +120)."""
    return bytes(clamp_adjustment(v) - MIN_VOLUME for v in bands_tenths_db)


def decode_bands(raw: bytes) -> list[int]:
    """Decode wire bytes into signed tenths-of-dB values."""
    return [b + MIN_VOLUME for b in raw]
