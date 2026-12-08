"""Stereo PCM analysis for the desk visualizer."""

import cmath
import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache

SAMPLE_RATE = 48000
CHANNELS = 2
LOW_WINDOW = 4096
HIGH_WINDOW = 1024
_CROSSOVER = 300.0


@lru_cache(maxsize=2)
def _fft_setup(size: int) -> tuple[tuple[int, ...], tuple[float, ...], tuple[tuple[complex, ...], ...]]:
    stages = size.bit_length() - 1
    reversed_bits = tuple(int(f"{i:0{stages}b}"[::-1], 2) for i in range(size))
    window = tuple(0.5 - 0.5 * math.cos(2 * math.pi * i / size) for i in range(size))
    twiddles = tuple(
        tuple(cmath.exp(-2j * math.pi * i / width) for i in range(width // 2))
        for width in (2**stage for stage in range(1, stages + 1))
    )
    return reversed_bits, window, twiddles


def _stereo_spectrum(
    left: Sequence[float], right: Sequence[float], size: int
) -> tuple[tuple[float, ...], tuple[float, ...]]:
    reversed_bits, window, twiddles = _fft_setup(size)
    count = min(len(left), size)
    offset = size - count
    left, right = left[-count:], right[-count:]
    bins = [complex(left[i - offset], right[i - offset]) * window[i] if i >= offset else 0j for i in reversed_bits]
    for stage in twiddles:
        half = len(stage)
        for start in range(0, size, half * 2):
            for i, twiddle in enumerate(stage, start):
                low = bins[i]
                high = bins[i + half] * twiddle
                bins[i], bins[i + half] = low + high, low - high
    # For two real inputs packed into one complex transform, conjugate symmetry
    # recovers each channel separately from the positive and negative bins.
    factor = 2 / size
    pairs = [(bins[i], bins[-i].conjugate()) for i in range(size // 2 + 1)]
    return (
        tuple(abs(a + b) * factor for a, b in pairs),
        tuple(abs(a - b) * factor for a, b in pairs),
    )


def _tilt(frequency: float) -> float:
    return 10 ** (3.5 * math.log2(max(20.0, frequency) / 440) / 20)


def _power_at(bins: tuple[float, ...], position: float) -> float:
    left = int(position)
    right = min(len(bins) - 1, left + 1)
    part = position - left
    return (1 - part) * bins[left] ** 2 + part * bins[right] ** 2


@dataclass(frozen=True)
class Spectrum:
    """Amplitude bins with long windows below 300 Hz and short windows above it."""

    bass: tuple[float, ...]
    rest: tuple[float, ...]

    def energy(self, low: float, high: float) -> float:
        """Estimate tilted RMS in a frequency range, interpolating narrow bands."""
        energy = 0.0
        for bins, size, start, end in (
            (self.bass, LOW_WINDOW, low, min(high, _CROSSOVER)),
            (self.rest, HIGH_WINDOW, max(low, _CROSSOVER), high),
        ):
            if end <= start:
                continue
            step = SAMPLE_RATE / size
            first, last = start / step, end / step
            if last - first < 1:
                mid = (first + last) / 2
                # Never sample a band wider than the requested frequency span.
                energy += _power_at(bins, mid) * _tilt(mid * step) ** 2
            else:
                energy += sum((bins[i] * _tilt(i * step)) ** 2 for i in range(math.ceil(first), math.ceil(last)))
        return math.sqrt(energy)


@dataclass(frozen=True)
class AudioFrame:
    """Recent mono or stereo band energy, current RMS and peak, and transient state."""

    spectra: tuple[Spectrum, ...]
    level: tuple[float, ...]
    peak: tuple[float, ...]
    flash: bool


class DeskAudio:
    """Buffer signed 16-bit interleaved playback and detect short peaks."""

    def __init__(self) -> None:
        self._left: list[float] = []
        self._right: list[float] = []
        self._last_audio = -1.0
        self._below_peak = True
        self._flash_until = -1.0
        self._last_flash = -1.0
        self._spectra: tuple[Spectrum, ...] = ()
        self._mono = _SILENT
        self._peak: tuple[float, ...] = (0.0, 0.0)
        self._level: tuple[float, ...] = (0.0, 0.0)

    def analyze(self, pcm: bytes, elapsed: float, stereo: bool) -> AudioFrame:
        """Consume new PCM and calculate the requested channel representation."""
        if pcm:
            for left, right in struct.iter_unpack("<hh", pcm):
                self._left.append(left / 32768)
                self._right.append(right / 32768)
            self._left = self._left[-LOW_WINDOW:]
            self._right = self._right[-LOW_WINDOW:]
            self._last_audio = elapsed
            self._update(elapsed)
        if elapsed - self._last_audio > 0.2:
            self._left.clear()
            self._right.clear()
            self._below_peak = True
            self._flash_until = -1.0
            self._spectra = ()
            self._mono = _SILENT
            self._peak = self._level = (0.0, 0.0)
        spectra = (self._spectra or (_SILENT, _SILENT)) if stereo else (self._mono,)
        return AudioFrame(spectra, self._level, self._peak, elapsed < self._flash_until)

    def _update(self, elapsed: float) -> None:
        recent = (self._left[-HIGH_WINDOW:], self._right[-HIGH_WINDOW:])
        self._peak = tuple(max(map(abs, channel), default=0.0) for channel in recent)
        self._level = tuple(
            math.sqrt(sum(sample * sample for sample in channel) / len(channel)) if channel else 0.0
            for channel in recent
        )
        peak = max(self._peak)
        if self._below_peak and peak >= 0.85:
            if elapsed - self._last_flash >= 0.15:
                self._flash_until = elapsed + 0.065
                self._last_flash = elapsed
            self._below_peak = False
        elif peak < 0.65:
            self._below_peak = True

        lows = _stereo_spectrum(self._left, self._right, LOW_WINDOW)
        highs = _stereo_spectrum(self._left, self._right, HIGH_WINDOW)
        self._spectra = tuple(Spectrum(bass, rest) for bass, rest in zip(lows, highs))
        self._mono = Spectrum(
            tuple(math.hypot(left, right) / math.sqrt(2) for left, right in zip(*lows)),
            tuple(math.hypot(left, right) / math.sqrt(2) for left, right in zip(*highs)),
        )


_SILENT = Spectrum((0.0,) * (LOW_WINDOW // 2 + 1), (0.0,) * (HIGH_WINDOW // 2 + 1))
