"""Active decoder orchestration."""

from __future__ import annotations

import time
from dataclasses import asdict
from typing import Any, Dict, List, Optional

import numpy as np

from .cw import CwDecoder
from .ft8 import Ft8FamilyDecoder
from .rtty import RttyDecoder
from .sstv import SstvDecoder


class DecoderManager:
    def __init__(self, audio_rate: int) -> None:
        self.audio_rate = audio_rate
        self.active: Optional[str] = None
        self._cw = CwDecoder(audio_rate)
        self._rtty = RttyDecoder(audio_rate)
        self._ft8 = Ft8FamilyDecoder(audio_rate, "FT8")
        self._ft4 = Ft8FamilyDecoder(audio_rate, "FT4")
        self._sstv = SstvDecoder(audio_rate)
        self.last_payload: Dict[str, Any] = {}

    def set_active(self, name: Optional[str]) -> None:
        name = name.upper() if name else None
        if name == self.active:
            return
        self.active = name
        self._cw.reset()
        self._rtty.reset()
        self._ft8.reset()
        self._ft4.reset()
        self._sstv.reset()
        self.last_payload = {"mode": name, "status": "armed" if name else "off"}

    def process(self, audio: np.ndarray) -> Optional[Dict[str, Any]]:
        if not self.active:
            return None
        utc = time.strftime("%H%M%S", time.gmtime())
        mode = self.active
        if mode == "CW":
            r = self._cw.process(audio)
            if r:
                self.last_payload = {"mode": "CW", **asdict(r)}
                return self.last_payload
        elif mode == "RTTY":
            r = self._rtty.process(audio)
            if r:
                self.last_payload = {"mode": "RTTY", **asdict(r)}
                return self.last_payload
        elif mode == "FT8":
            r = self._ft8.process(audio, utc)
            if r is not None:
                self.last_payload = {
                    "mode": "FT8",
                    "decodes": [asdict(x) for x in r],
                }
                return self.last_payload
        elif mode == "FT4":
            r = self._ft4.process(audio, utc)
            if r is not None:
                self.last_payload = {
                    "mode": "FT4",
                    "decodes": [asdict(x) for x in r],
                }
                return self.last_payload
        elif mode == "SSTV":
            r = self._sstv.process(audio)
            if r:
                self.last_payload = {"mode": "SSTV", **asdict(r)}
                return self.last_payload
        return None

    def status(self) -> Dict[str, Any]:
        return {"active": self.active, "last": self.last_payload}
