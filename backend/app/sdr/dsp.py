"""Demodulation and spectrum helpers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal


MODES = ("AM", "NFM", "WFM", "USB", "LSB", "CW")


@dataclass
class ReceiverState:
    tune_freq: float = 14_074_000.0
    mode: str = "USB"
    bandwidth: float = 2700.0
    volume: float = 0.7
    squelch: float = -80.0  # dBFS
    agc: bool = True
    cw_pitch: float = 700.0


class DspEngine:
    def __init__(self, sample_rate: int, audio_rate: int, fft_size: int) -> None:
        self.sample_rate = sample_rate
        self.audio_rate = audio_rate
        self.fft_size = fft_size
        self.state = ReceiverState()
        self._audio_gain = 1.0
        self._fm_phase = 0.0
        self.window = np.hanning(fft_size).astype(np.float32)

    def set_state(self, **kwargs) -> None:
        for k, v in kwargs.items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)
        if self.state.mode not in MODES:
            self.state.mode = "USB"
        # Sensible default BW per mode
        if "mode" in kwargs and "bandwidth" not in kwargs:
            self.state.bandwidth = {
                "AM": 6000.0,
                "NFM": 10000.0,
                "WFM": 180000.0,
                "USB": 2700.0,
                "LSB": 2700.0,
                "CW": 400.0,
            }[self.state.mode]

    def spectrum(self, iq: np.ndarray, center_freq: float) -> dict:
        n = self.fft_size
        if len(iq) < n:
            pad = np.zeros(n, dtype=np.complex64)
            pad[: len(iq)] = iq
            block = pad
        else:
            block = iq[-n:]
        spec = np.fft.fftshift(np.fft.fft(block * self.window))
        power = 20 * np.log10(np.maximum(np.abs(spec), 1e-9))
        # Decimate for network: ~512 bins
        target = 512
        if len(power) > target:
            factor = len(power) // target
            power = power[: factor * target].reshape(target, factor).mean(axis=1)
        freqs = np.linspace(
            center_freq - self.sample_rate / 2,
            center_freq + self.sample_rate / 2,
            len(power),
            endpoint=False,
        )
        # Clip to displayed span around tune
        span = min(self.sample_rate, 200_000)
        mask = np.abs(freqs - self.state.tune_freq) <= span / 2
        if not np.any(mask):
            mask = slice(None)
            f_out = freqs
            p_out = power
        else:
            f_out = freqs[mask]
            p_out = power[mask]
        return {
            "freqs": f_out.astype(np.float64).tolist(),
            "power": p_out.astype(np.float32).tolist(),
            "center": center_freq,
            "tune": self.state.tune_freq,
        }

    def demodulate(self, iq: np.ndarray, center_freq: float) -> np.ndarray:
        """Return float32 mono audio at audio_rate."""
        offset = self.state.tune_freq - center_freq
        n = len(iq)
        t = np.arange(n, dtype=np.float64) / self.sample_rate
        shifted = iq * np.exp(-2j * np.pi * offset * t)

        bw = max(100.0, float(self.state.bandwidth))
        mode = self.state.mode

        if mode in ("USB", "LSB", "CW"):
            # Low-pass complex then take real (envelope of analytic SSB-ish)
            nyq = self.sample_rate / 2
            cutoff = min(bw / 2, nyq * 0.45)
            b, a = signal.butter(4, cutoff / nyq)
            filt = signal.lfilter(b, a, shifted)
            if mode == "LSB":
                audio = np.real(np.conj(filt))
            elif mode == "CW":
                # Mix to CW pitch
                audio = np.real(
                    filt * np.exp(2j * np.pi * self.state.cw_pitch * t)
                )
            else:
                audio = np.real(filt)
        elif mode == "AM":
            nyq = self.sample_rate / 2
            b, a = signal.butter(4, min(bw / 2, nyq * 0.45) / nyq)
            filt = signal.lfilter(b, a, shifted)
            audio = np.abs(filt)
            audio = audio - np.mean(audio)
        else:  # NFM / WFM
            # Polar discriminator
            prod = shifted[1:] * np.conj(shifted[:-1])
            demod = np.angle(prod)
            nyq = self.sample_rate / 2
            b, a = signal.butter(4, min(bw / 2, nyq * 0.45) / nyq)
            audio = signal.lfilter(b, a, demod)
            # pad to length n
            audio = np.concatenate([[audio[0]], audio])

        # Resample to audio rate
        if self.sample_rate != self.audio_rate:
            g = np.gcd(self.sample_rate, self.audio_rate)
            up = self.audio_rate // g
            down = self.sample_rate // g
            audio = signal.resample_poly(audio, up, down)

        audio = np.asarray(audio, dtype=np.float32)

        # Simple AGC
        if self.state.agc:
            rms = float(np.sqrt(np.mean(audio**2) + 1e-12))
            target = 0.2
            if rms > 1e-6:
                self._audio_gain = 0.95 * self._audio_gain + 0.05 * (target / rms)
            self._audio_gain = float(np.clip(self._audio_gain, 0.05, 50.0))
            audio *= self._audio_gain

        # Squelch
        level_db = 20 * np.log10(float(np.sqrt(np.mean(audio**2) + 1e-12)))
        if level_db < self.state.squelch:
            audio *= 0.0

        audio *= float(self.state.volume)
        return np.clip(audio, -1.0, 1.0).astype(np.float32)
