"""Simple CW / Morse decoder from audio."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import List, Optional

import numpy as np


MORSE = {
    ".-": "A",
    "-...": "B",
    "-.-.": "C",
    "-..": "D",
    ".": "E",
    "..-.": "F",
    "--.": "G",
    "....": "H",
    "..": "I",
    ".---": "J",
    "-.-": "K",
    ".-..": "L",
    "--": "M",
    "-.": "N",
    "---": "O",
    ".--.": "P",
    "--.-": "Q",
    ".-.": "R",
    "...": "S",
    "-": "T",
    "..-": "U",
    "...-": "V",
    ".--": "W",
    "-..-": "X",
    "-.--": "Y",
    "--..": "Z",
    "-----": "0",
    ".----": "1",
    "..---": "2",
    "...--": "3",
    "....-": "4",
    ".....": "5",
    "-....": "6",
    "--...": "7",
    "---..": "8",
    "----.": "9",
    ".-.-.-": ".",
    "--..--": ",",
    "..--..": "?",
    "-.-.--": "!",
    "-....-": "-",
    "-.--.": "(",
    "-.--.-": ")",
    ".-...": "&",
    "---...": ":",
    "-.-.-.": ";",
    "-..-.": "/",
    "..--.-": "_",
    ".-.-.": "+",
    "...-..-": "$",
    ".--.-.": "@",
    "...---...": "SOS",
}


@dataclass
class CwResult:
    text: str
    wpm: float
    confidence: float


class CwDecoder:
    def __init__(self, audio_rate: int = 12000, pitch: float = 700.0) -> None:
        self.audio_rate = audio_rate
        self.pitch = pitch
        self._env = deque(maxlen=audio_rate * 4)
        self._text = ""
        self._symbol = ""
        self._unit_ms = 60.0  # adaptive dit length
        self._keyed = False
        self._run = 0
        self._idle = 0

    def reset(self) -> None:
        self._env.clear()
        self._text = ""
        self._symbol = ""
        self._keyed = False
        self._run = 0
        self._idle = 0

    def process(self, audio: np.ndarray) -> Optional[CwResult]:
        # Goertzel-ish energy around pitch
        n = len(audio)
        if n < 64:
            return None
        t = np.arange(n) / self.audio_rate
        tone = np.exp(-2j * np.pi * self.pitch * t)
        mag = float(np.abs(np.dot(audio, tone)) / n)
        thresh = 0.02
        on = mag > thresh
        ms_per_sample = 1000.0 / self.audio_rate
        # Process in ~10 ms blocks
        block = max(1, int(0.01 * self.audio_rate))
        emitted = ""
        for i in range(0, n, block):
            chunk = audio[i : i + block]
            if len(chunk) < block // 2:
                break
            m = float(np.abs(np.dot(chunk, np.exp(-2j * np.pi * self.pitch * np.arange(len(chunk)) / self.audio_rate))) / len(chunk))
            keyed = m > thresh
            dur = len(chunk) * ms_per_sample
            if keyed:
                if not self._keyed:
                    # rising edge — close gap
                    if self._idle > 0:
                        if self._idle > 3.5 * self._unit_ms:
                            # word space
                            if self._symbol:
                                emitted += MORSE.get(self._symbol, "")
                                self._symbol = ""
                            emitted += " "
                        elif self._idle > 1.5 * self._unit_ms:
                            if self._symbol:
                                emitted += MORSE.get(self._symbol, "")
                                self._symbol = ""
                    self._idle = 0
                    self._run = dur
                    self._keyed = True
                else:
                    self._run += dur
            else:
                if self._keyed:
                    # falling edge — emit dit/dah
                    if self._run < 2.0 * self._unit_ms:
                        self._symbol += "."
                        self._unit_ms = 0.9 * self._unit_ms + 0.1 * max(20.0, self._run)
                    else:
                        self._symbol += "-"
                        self._unit_ms = 0.9 * self._unit_ms + 0.1 * max(20.0, self._run / 3.0)
                    self._keyed = False
                    self._run = 0
                    self._idle = dur
                else:
                    self._idle += dur

        if emitted:
            self._text = (self._text + emitted)[-500:]
            wpm = 1200.0 / max(self._unit_ms, 1.0)
            return CwResult(text=self._text.strip(), wpm=round(wpm, 1), confidence=0.6)
        return None
