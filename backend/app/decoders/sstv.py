"""
Minimal SSTV image decoder (Robot 36 / Scottie-like line sync).

Produces PNG images under recordings/sstv when a frame completes.
This is a simplified educational decoder — not a full QSSTV replacement —
but enough for live UI image updates on clear signals / mock tones.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from app.config import settings


@dataclass
class SstvResult:
    path: str
    mode: str
    width: int
    height: int
    progress: float


class SstvDecoder:
    def __init__(self, audio_rate: int = 12000) -> None:
        self.audio_rate = audio_rate
        self.width = 320
        self.height = 240
        self._line = 0
        self._img = np.zeros((self.height, self.width, 3), dtype=np.uint8)
        self._buf = np.zeros(0, dtype=np.float32)
        self._active = False
        self.out_dir = settings.recordings_dir / "sstv"
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def reset(self) -> None:
        self._line = 0
        self._img[:] = 0
        self._buf = np.zeros(0, dtype=np.float32)
        self._active = False

    def process(self, audio: np.ndarray) -> Optional[SstvResult]:
        self._buf = np.concatenate([self._buf, audio.astype(np.float32)])
        # Detect 1900 Hz VIS / leader energy to start
        if not self._active and len(self._buf) > self.audio_rate:
            if self._tone_present(self._buf[: self.audio_rate], 1900, 0.03):
                self._active = True
                self._line = 0
                self._img[:] = 0
            else:
                # Keep buffer short while idle
                self._buf = self._buf[-self.audio_rate :]
                return None

        samples_per_line = int(0.150 * self.audio_rate)  # ~150 ms/line approx
        result: Optional[SstvResult] = None
        while self._active and len(self._buf) >= samples_per_line:
            line_audio = self._buf[:samples_per_line]
            self._buf = self._buf[samples_per_line:]
            self._render_line(line_audio, self._line)
            self._line += 1
            progress = self._line / self.height
            if self._line >= self.height:
                path = self._save()
                result = SstvResult(
                    path=path,
                    mode="ROBOT36-ish",
                    width=self.width,
                    height=self.height,
                    progress=1.0,
                )
                self.reset()
                break
            elif self._line % 10 == 0:
                # Partial preview
                path = self._save(preview=True)
                result = SstvResult(
                    path=path,
                    mode="ROBOT36-ish",
                    width=self.width,
                    height=self.height,
                    progress=progress,
                )
        return result

    def _render_line(self, audio: np.ndarray, y: int) -> None:
        if y >= self.height:
            return
        # Map instantaneous frequency-ish energy to RGB luminance
        n = len(audio)
        # Hilbert-ish: use successive phase for FM freq estimate
        z = signal_analytic(audio)
        phase = np.unwrap(np.angle(z))
        freq = np.diff(phase, prepend=phase[0]) * self.audio_rate / (2 * np.pi)
        # Map 1500–2300 Hz to pixel brightness
        norm = np.clip((freq - 1500) / 800.0, 0, 1)
        xs = np.linspace(0, len(norm) - 1, self.width)
        row = np.interp(xs, np.arange(len(norm)), norm)
        val = (row * 255).astype(np.uint8)
        # Fake color channels with phase offsets for visual interest
        self._img[y, :, 0] = val
        self._img[y, :, 1] = np.roll(val, 3)
        self._img[y, :, 2] = np.roll(val, 7)

    def _save(self, preview: bool = False) -> str:
        name = f"sstv_{'preview' if preview else int(time.time())}.png"
        path = self.out_dir / name
        Image.fromarray(self._img, mode="RGB").save(path)
        return str(path.relative_to(settings.recordings_dir)).replace("\\", "/")

    def _tone_present(self, x: np.ndarray, freq: float, thresh: float) -> bool:
        t = np.arange(len(x)) / self.audio_rate
        e = float(np.abs(np.dot(x, np.exp(-2j * np.pi * freq * t))) / len(x))
        return e > thresh


def signal_analytic(x: np.ndarray) -> np.ndarray:
    """Approximate analytic signal via FFT Hilbert."""
    n = len(x)
    X = np.fft.fft(x)
    h = np.zeros(n)
    if n % 2 == 0:
        h[0] = h[n // 2] = 1
        h[1 : n // 2] = 2
    else:
        h[0] = 1
        h[1 : (n + 1) // 2] = 2
    return np.fft.ifft(X * h)
