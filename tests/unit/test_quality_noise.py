"""System noise by the method of the rule pack yyt2029 (quality.noise; RP-06, A-120, AF-5): known signals give
known values, and the band of the noise floor keeps clear of the line harmonics."""

from __future__ import annotations

import math

import numpy as np
import pytest

from neurogrid.quality import noise

RATE = 500.0
N = int(2 * RATE)  # a Welch segment of 2 s, as the streaming pass uses


def _summed_power(values: np.ndarray) -> tuple[np.ndarray, int]:
    segments = values[: len(values) // N * N].reshape(-1, N)
    segments = segments - segments.mean(axis=1, keepdims=True)
    spectrum = np.abs(np.fft.rfft(segments * noise.periodic_hann(N), axis=1)) ** 2
    return spectrum.sum(axis=0), segments.shape[0]


def test_sinusoid_gives_its_peak_to_peak_amplitude_and_density() -> None:
    t = np.arange(int(RATE * 60)) / RATE
    power, count = _summed_power(10.0 * np.sin(2 * np.pi * 50 * t) + 3.0 * np.sin(2 * np.pi * 150 * t))
    found = noise.line_noise(power, count, N, RATE, 50.0)
    assert found is not None
    assert found.uvpp == pytest.approx(20.0, rel=1e-9) and found.uvpp_hz == 50.0
    # a sinusoid of power A²/2 = 50 µV² over the equivalent noise bandwidth of the Hann window
    # (1.5 bins of 0.5 Hz)
    assert found.uv2_per_hz == pytest.approx(50.0 / 0.75, rel=1e-9)
    assert found.harmonics == 4  # 50, 100, 150 and 200 Hz; 250 Hz ± 1 Hz reaches beyond the Nyquist frequency


def test_the_largest_harmonic_counts() -> None:
    t = np.arange(int(RATE * 20)) / RATE
    power, count = _summed_power(1.0 * np.sin(2 * np.pi * 50 * t) + 4.0 * np.sin(2 * np.pi * 100 * t))
    found = noise.line_noise(power, count, N, RATE, 50.0)
    assert found is not None and found.uvpp == pytest.approx(8.0, rel=1e-9) and found.uvpp_hz == 100.0


def test_white_noise_density_and_no_band_below_the_line_frequency() -> None:
    rng = np.random.default_rng(1)
    power, count = _summed_power(rng.normal(0.0, 1.0, int(RATE * 600)))
    found = noise.line_noise(power, count, N, RATE, 50.0)
    assert found is not None and found.uv2_per_hz == pytest.approx(2.0 / RATE, rel=0.25)  # one-sided σ²·2/fs
    assert noise.line_noise(power, count, N, 100.0, 50.0) is None  # 50 Hz ± 1 Hz lies above 100/2


@pytest.mark.parametrize(
    ("rate", "line", "band"),
    [
        (500.0, 50.0, (202.0, 237.5)),  # 200 Hz harmonic inside [187.5, 237.5]
        (256.0, 50.0, (102.0, 121.6)),
        (256.0, 60.0, (96.0, 118.0)),
        (1000.0, 60.0, (422.0, 475.0)),
    ],
)
def test_floor_band_avoids_the_harmonics(rate: float, line: float, band: tuple[float, float]) -> None:
    found = noise.floor_band(rate, line)
    assert found is not None and found == pytest.approx(band)
    harmonics = [k * line for k in range(1, int(rate / line) + 1)]
    assert all(
        h <= found[0] - noise.HARMONIC_GUARD_HZ or h >= found[1] + noise.HARMONIC_GUARD_HZ for h in harmonics
    )


def test_floor_rms_of_white_noise_and_a_restart_after_unusable_samples() -> None:
    rng = np.random.default_rng(2)
    flt = noise.floor_filter(RATE, 50.0)
    assert flt is not None
    state = noise.FloorState()
    values = rng.normal(0.0, 1.0, int(RATE * 600))
    block = int(RATE * 60)
    for start in range(0, len(values), block):
        state.feed(flt, values[start : start + block], usable=True)
    low, high = flt.band
    ideal = math.sqrt((high - low) / (RATE / 2))  # white noise of σ = 1 in a band of the full spectrum
    rms = state.rms()
    assert rms is not None and rms == pytest.approx(ideal, rel=0.05)
    state.feed(flt, np.full(10, np.nan), usable=False)
    assert state.zi is None and state.skipped == 10 and state.rms() == rms
    assert noise.FloorState().rms() is None


def test_floor_ignores_a_sinusoid_outside_the_band() -> None:
    flt = noise.floor_filter(RATE, 50.0)
    assert flt is not None
    t = np.arange(int(RATE * 60)) / RATE
    state = noise.FloorState()
    state.feed(flt, 100.0 * np.sin(2 * np.pi * 10 * t), usable=True)
    rms = state.rms()
    assert rms is not None and rms < 0.01  # 10 Hz lies far below the band
