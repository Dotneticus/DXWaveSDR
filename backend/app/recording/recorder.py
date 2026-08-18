"""WAV recorder for demodulated audio."""

from __future__ import annotations

import threading
import time
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import numpy as np

from app.config import settings


@dataclass
class RecordingInfo:
    id: str
    path: str
    filename: str
    size: int
    created: float
    duration_sec: float
    frequency: float
    mode: str


class Recorder:
    def __init__(self, audio_rate: int) -> None:
        self.audio_rate = audio_rate
        self.dir = settings.recordings_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._active = False
        self._frames: List[np.ndarray] = []
        self._meta = {"frequency": 0.0, "mode": "USB"}
        self._started = 0.0

    @property
    def is_recording(self) -> bool:
        return self._active

    def start(self, frequency: float, mode: str) -> dict:
        with self._lock:
            if self._active:
                return {"ok": False, "error": "already recording"}
            self._active = True
            self._frames = []
            self._meta = {"frequency": frequency, "mode": mode}
            self._started = time.time()
        return {"ok": True, "recording": True}

    def write(self, audio: np.ndarray) -> None:
        if not self._active:
            return
        with self._lock:
            self._frames.append(audio.astype(np.float32).copy())

    def stop(self) -> Optional[RecordingInfo]:
        with self._lock:
            if not self._active:
                return None
            self._active = False
            frames = self._frames
            self._frames = []
            meta = dict(self._meta)
            started = self._started

        if not frames:
            return None
        audio = np.concatenate(frames)
        pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
        ts = time.strftime("%Y%m%d_%H%M%S")
        freq_k = int(meta["frequency"] / 1000)
        filename = f"{ts}_{freq_k}kHz_{meta['mode']}.wav"
        path = self.dir / filename
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(self.audio_rate)
            w.writeframes(pcm.tobytes())
        info = RecordingInfo(
            id=filename,
            path=str(path),
            filename=filename,
            size=path.stat().st_size,
            created=started,
            duration_sec=len(pcm) / self.audio_rate,
            frequency=meta["frequency"],
            mode=meta["mode"],
        )
        return info

    def list(self) -> List[RecordingInfo]:
        items: List[RecordingInfo] = []
        for p in sorted(self.dir.glob("*.wav"), key=lambda x: x.stat().st_mtime, reverse=True):
            # duration from size
            size = p.stat().st_size
            duration = max(0.0, (size - 44) / (2 * self.audio_rate))
            # parse meta from name when possible
            parts = p.stem.split("_")
            mode = parts[-1] if parts else "USB"
            freq = 0.0
            for part in parts:
                if part.endswith("kHz"):
                    try:
                        freq = float(part.replace("kHz", "")) * 1000
                    except ValueError:
                        pass
            items.append(
                RecordingInfo(
                    id=p.name,
                    path=str(p),
                    filename=p.name,
                    size=size,
                    created=p.stat().st_mtime,
                    duration_sec=duration,
                    frequency=freq,
                    mode=mode,
                )
            )
        return items

    def delete(self, filename: str) -> bool:
        path = (self.dir / Path(filename).name).resolve()
        if not str(path).startswith(str(self.dir.resolve())):
            return False
        if path.exists() and path.suffix == ".wav":
            path.unlink()
            return True
        return False

    def resolve(self, filename: str) -> Optional[Path]:
        path = (self.dir / Path(filename).name).resolve()
        if str(path).startswith(str(self.dir.resolve())) and path.exists():
            return path
        return None
