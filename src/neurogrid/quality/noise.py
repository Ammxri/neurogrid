"""System noise of a recording by the method of YY/T 2029—2026 8.2.2 (requirement 5.2.6; RP-06, A-120, AF-5).

The norm measures two quantities on the signal and compares them with the value the dataset's maker states
(the comparison is checks.yyt2029):

- **a) Line noise** (8.2.2 a): the peak amplitude at the fundamental (50 Hz or 60 Hz) and its harmonics, or
  their power spectral density. NeuroGrid takes the Welch spectrum of the streaming pass (the segments of
  M07: 2-s windows, periodic Hann window, no overlap, mean removed, segments with unusable samples left out)
  averaged over the whole recording, and at every harmonic k·f0 whose band f0·k ± 1 Hz lies below the
  Nyquist frequency the largest bin of that band. A sinusoid of amplitude A gives the bin power
  (A·Σw/2)², so the peak-to-peak amplitude is 4·√P / Σw (µVpp) and the one-sided density 2·P / (fs·Σw²)
  (µV²/Hz). The value of a channel is the largest over the harmonics, in each unit.
- **b) Noise floor** (8.2.2 b): the root mean square of the signal after a band-pass in an interval near half
  the sampling rate that avoids the line harmonics. NeuroGrid takes the widest interval in
  [FLOOR_LOW, FLOOR_HIGH] · fs/2 that keeps HARMONIC_GUARD_HZ away from every harmonic (at least
  FLOOR_MIN_WIDTH_HZ wide; none: not checkable) and a Butterworth band-pass of order FLOOR_ORDER (second-order
  sections, scipy), run over the whole recording block by block with its state carried on and started in the
  steady state of the first sample; a block with unusable samples restarts the filter after it and is not
  counted. The value is √(Σy² / n) in µVrms.

The interval, the filter and the harmonic band are the readings of NeuroGrid (interpretation question of
clause 8.2.2); the norm names neither.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

LINE_HALF_WIDTH_HZ = 1.0  # the band searched around each harmonic (as M07)
FLOOR_LOW = 0.75  # share of the Nyquist frequency where the noise floor interval may start
FLOOR_HIGH = 0.95  # ... and where it must end (a band-pass needs its upper edge below Nyquist)
HARMONIC_GUARD_HZ = 2.0  # distance kept from every line harmonic
FLOOR_MIN_WIDTH_HZ = 1.0
FLOOR_ORDER = 4


@dataclass(frozen=True)
class LineNoise:
    """The largest line component over the fundamental and the harmonics, in both units of 8.2.2 a."""

    uvpp: float
    uvpp_hz: float  # the harmonic where the peak-to-peak amplitude is largest
    uv2_per_hz: float
    uv2_per_hz_hz: float
    harmonics: int  # number of harmonics measured (the fundamental included)


def periodic_hann(n: int) -> np.ndarray:
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)


def line_noise(power_sum: np.ndarray, segments: int, n: int, rate: float, line_hz: float) -> LineNoise | None:
    """8.2.2 a from the summed Welch power |X|² of ``segments`` segments of ``n`` samples; None when no
    harmonic band lies below the Nyquist frequency."""
    if segments <= 0:
        return None
    power = power_sum / segments
    freqs = np.fft.rfftfreq(n, 1.0 / rate)
    window = periodic_hann(n)
    sum_w = float(window.sum())
    sum_w2 = float((window**2).sum())
    best_pp: tuple[float, float] | None = None
    best_psd: tuple[float, float] | None = None
    harmonics = 0
    k = 1
    while k * line_hz + LINE_HALF_WIDTH_HZ <= rate / 2:
        target = k * line_hz
        band = np.flatnonzero(np.abs(freqs - target) <= LINE_HALF_WIDTH_HZ)
        k += 1
        if not len(band):
            continue
        index = int(band[np.argmax(power[band])])
        peak = float(power[index])
        harmonics += 1
        pp = 4.0 * math.sqrt(peak) / sum_w
        psd = 2.0 * peak / (rate * sum_w2)
        if best_pp is None or pp > best_pp[0]:
            best_pp = (pp, target)
        if best_psd is None or psd > best_psd[0]:
            best_psd = (psd, target)
    if best_pp is None or best_psd is None:
        return None
    return LineNoise(best_pp[0], best_pp[1], best_psd[0], best_psd[1], harmonics)


def floor_band(rate: float, line_hz: float) -> tuple[float, float] | None:
    """8.2.2 b: the widest interval in [FLOOR_LOW, FLOOR_HIGH] · fs/2 at least HARMONIC_GUARD_HZ away from
    every line harmonic (the lower one on a tie), or None when none is FLOOR_MIN_WIDTH_HZ wide."""
    nyquist = rate / 2
    low, high = FLOOR_LOW * nyquist, FLOOR_HIGH * nyquist
    intervals: list[tuple[float, float]] = []
    start = low
    k = 1
    while k * line_hz - HARMONIC_GUARD_HZ < high:
        harmonic = k * line_hz
        k += 1
        if harmonic + HARMONIC_GUARD_HZ <= start:
            continue
        if harmonic - HARMONIC_GUARD_HZ > start:
            intervals.append((start, harmonic - HARMONIC_GUARD_HZ))
        start = max(start, harmonic + HARMONIC_GUARD_HZ)
    if start < high:
        intervals.append((start, high))
    best: tuple[float, float] | None = None
    for interval in intervals:
        if best is None or interval[1] - interval[0] > best[1] - best[0]:
            best = interval
    if best is None or best[1] - best[0] < FLOOR_MIN_WIDTH_HZ:
        return None
    return best


@dataclass(frozen=True)
class FloorFilter:
    """The band-pass of one sampling rate: band, second-order sections and their steady-state start."""

    band: tuple[float, float]
    sos: np.ndarray
    zi: np.ndarray


def floor_filter(rate: float, line_hz: float) -> FloorFilter | None:
    band = floor_band(rate, line_hz)
    if band is None:
        return None
    # imported here, not at module level: a worker imports this module before NeuroGrid's start-up keeps
    # scipy from asking WMI (kernel/processes.py, avoid_wmi; tests/integration/test_worker_console.py)
    from scipy import signal as sp_signal

    sos = sp_signal.butter(FLOOR_ORDER, band, btype="bandpass", fs=rate, output="sos")
    return FloorFilter(band=band, sos=sos, zi=sp_signal.sosfilt_zi(sos))


@dataclass
class FloorState:
    """The running noise floor of one channel."""

    zi: np.ndarray | None = None
    sum_squares: float = 0.0
    count: int = 0
    skipped: int = 0

    def feed(self, flt: FloorFilter, values: np.ndarray, usable: bool) -> None:
        if not usable:
            self.zi = None  # the filter restarts after an unusable block
            self.skipped += len(values)
            return
        if not len(values):
            return
        if self.zi is None:
            self.zi = flt.zi * float(values[0])
        from scipy import signal as sp_signal  # imported on use (see floor_filter)

        out, self.zi = sp_signal.sosfilt(flt.sos, values, zi=self.zi)
        self.sum_squares += float(np.dot(out, out))
        self.count += len(out)

    def rms(self) -> float | None:
        if not self.count:
            return None
        value = math.sqrt(self.sum_squares / self.count)
        return value if math.isfinite(value) else None
