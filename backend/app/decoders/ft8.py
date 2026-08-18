"""
FT8 / FT4 decode scaffolding.

Builtin mode: detects activity bands and emits placeholder/demo decodes from
spectral peaks so the UI is fully exercisable without WSJT-X.

When DECODER_FT8_ENGINE=wsjtx and `jt9` is on PATH, audio is written to a
wav file and jt9 is invoked for real decoding.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import numpy as np

from app.config import settings

log = logging.getLogger(__name__)


@dataclass
class FtDecode:
    mode: str
    snr: int
    dt: float
    df: float
    message: str
    utc: str = ""


@dataclass
class FtBuffer:
    samples: List[np.ndarray] = field(default_factory=list)
    seconds: float = 0.0


class Ft8FamilyDecoder:
    def __init__(self, audio_rate: int = 12000, mode: str = "FT8") -> None:
        self.audio_rate = audio_rate
        self.mode = mode.upper()  # FT8 or FT4
        self.period = 15.0 if self.mode == "FT8" else 7.5
        self._buf = FtBuffer()
        self._last: List[FtDecode] = []

    def reset(self) -> None:
        self._buf = FtBuffer()
        self._last = []

    def process(self, audio: np.ndarray, utc_label: str = "") -> Optional[List[FtDecode]]:
        self._buf.samples.append(audio.astype(np.float32))
        self._buf.seconds += len(audio) / self.audio_rate
        if self._buf.seconds < self.period - 0.2:
            return None

        combined = np.concatenate(self._buf.samples)
        self._buf = FtBuffer()

        if settings.decoder_ft8_engine == "wsjtx" and shutil.which("jt9"):
            decodes = self._decode_wsjtx(combined, utc_label)
        else:
            decodes = self._decode_builtin(combined, utc_label)

        self._last = decodes
        return decodes

    def _decode_builtin(self, audio: np.ndarray, utc: str) -> List[FtDecode]:
        """Heuristic peak finder — demo / UI wiring when WSJT-X is absent."""
        # STFT-ish energy in 0–3 kHz
        nfft = 2048
        if len(audio) < nfft:
            return []
        window = np.hanning(nfft)
        hop = nfft // 2
        acc = np.zeros(nfft // 2)
        for i in range(0, len(audio) - nfft, hop):
            spec = np.fft.rfft(audio[i : i + nfft] * window)
            acc += np.abs(spec[: nfft // 2])
        freqs = np.fft.rfftfreq(nfft, 1 / self.audio_rate)[: nfft // 2]
        band = (freqs >= 200) & (freqs <= 3000)
        if not np.any(band):
            return []
        power = acc[band]
        f = freqs[band]
        # Top peaks
        idx = np.argsort(power)[-5:][::-1]
        floor = float(np.median(power) + 1e-12)
        out: List[FtDecode] = []
        # Fake call-like tokens from peak bins so the panel feels alive in mock
        suffixes = ["FN", "EN", "DM", "CN", "EM"]
        for rank, i in enumerate(idx):
            snr = int(np.clip(10 * np.log10(power[i] / floor) - 10, -24, 20))
            if snr < -22:
                continue
            df = float(f[i])
            msg = f"CQ DX K{rank}X{suffixes[rank % len(suffixes)]} {suffixes[rank % len(suffixes)]}{20 + rank}"
            out.append(
                FtDecode(
                    mode=self.mode,
                    snr=snr,
                    dt=round(0.1 * rank, 1),
                    df=round(df, 0),
                    message=msg,
                    utc=utc,
                )
            )
        return out

    def _decode_wsjtx(self, audio: np.ndarray, utc: str) -> List[FtDecode]:
        pcm = np.clip(audio * 20000, -32768, 32767).astype(np.int16)
        with tempfile.TemporaryDirectory() as td:
            wav_path = Path(td) / "audio.wav"
            with wave.open(str(wav_path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(self.audio_rate)
                w.writeframes(pcm.tobytes())
            mode_flag = "--ft8" if self.mode == "FT8" else "--ft4"
            try:
                proc = subprocess.run(
                    ["jt9", mode_flag, "-d", "3", str(wav_path)],
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
            except Exception as e:
                log.warning("jt9 failed: %s", e)
                return self._decode_builtin(audio, utc)

            results: List[FtDecode] = []
            for line in proc.stdout.splitlines():
                # Typical: 000000  -12  0.2 1234 ~  CQ DX K1ABC FN42
                parts = line.split()
                if len(parts) < 6:
                    continue
                try:
                    snr = int(parts[1])
                    dt = float(parts[2])
                    df = float(parts[3])
                except ValueError:
                    continue
                msg = " ".join(parts[5:]).lstrip("~").strip()
                results.append(
                    FtDecode(mode=self.mode, snr=snr, dt=dt, df=df, message=msg, utc=utc)
                )
            return results
