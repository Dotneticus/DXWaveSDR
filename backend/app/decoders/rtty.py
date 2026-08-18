"""Baudot RTTY (45.45 baud, 170 Hz shift) decoder."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import numpy as np


LETTERS = {
    0b00011: "A",
    0b11001: "B",
    0b01110: "C",
    0b01001: "D",
    0b00001: "E",
    0b01101: "F",
    0b11010: "G",
    0b10100: "H",
    0b00110: "I",
    0b01011: "J",
    0b01111: "K",
    0b10010: "L",
    0b11100: "M",
    0b01100: "N",
    0b11000: "O",
    0b10110: "P",
    0b10111: "Q",
    0b01010: "R",
    0b00101: "S",
    0b10000: "T",
    0b00111: "U",
    0b11110: "V",
    0b10011: "W",
    0b11101: "X",
    0b10101: "Y",
    0b10001: "Z",
    0b01000: "\r",
    0b00010: "\n",
    0b00100: " ",
    0b11111: "[LTRS]",
    0b11011: "[FIGS]",
}

FIGURES = {
    0b00011: "-",
    0b11001: "?",
    0b01110: ":",
    0b01001: "$",
    0b00001: "3",
    0b01101: "!",
    0b11010: "&",
    0b10100: "#",
    0b00110: "8",
    0b01011: "'",
    0b01111: "(",
    0b10010: ")",
    0b11100: ".",
    0b01100: ",",
    0b11000: "9",
    0b10110: "0",
    0b10111: "1",
    0b01010: "4",
    0b00101: "\a",
    0b10000: "5",
    0b00111: "7",
    0b11110: ";",
    0b10011: "2",
    0b11101: "/",
    0b10101: "6",
    0b10001: '"',
    0b01000: "\r",
    0b00010: "\n",
    0b00100: " ",
    0b11111: "[LTRS]",
    0b11011: "[FIGS]",
}


@dataclass
class RttyResult:
    text: str
    baud: float


class RttyDecoder:
    def __init__(self, audio_rate: int = 12000, mark: float = 2125.0, space: float = 2295.0) -> None:
        self.audio_rate = audio_rate
        self.mark = mark
        self.space = space
        self.baud = 45.45
        self._buf = np.zeros(0, dtype=np.float32)
        self._text = ""
        self._figs = False
        self._bit_phase = 0.0

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float32)
        self._text = ""
        self._figs = False

    def process(self, audio: np.ndarray) -> Optional[RttyResult]:
        self._buf = np.concatenate([self._buf, audio.astype(np.float32)])
        samples_per_bit = self.audio_rate / self.baud
        # Need at least one character (start + 5 + stop ≈ 7.5 bits)
        need = int(samples_per_bit * 8)
        emitted = ""
        while len(self._buf) >= need:
            # Discriminate mark/space via two Goertzel energies
            win = self._buf[: int(samples_per_bit)]
            m = self._tone_energy(win, self.mark)
            s = self._tone_energy(win, self.space)
            # Hunt for start bit (space)
            if s <= m * 1.1:
                self._buf = self._buf[int(samples_per_bit / 4) :]
                continue
            # Read 5 data bits
            bits = 0
            ok = True
            for i in range(5):
                start = int((1.5 + i) * samples_per_bit)
                end = start + int(samples_per_bit)
                if end > len(self._buf):
                    ok = False
                    break
                chunk = self._buf[start:end]
                m = self._tone_energy(chunk, self.mark)
                s = self._tone_energy(chunk, self.space)
                bit = 1 if m > s else 0  # mark = 1
                bits |= bit << i
            if not ok:
                break
            char_map = FIGURES if self._figs else LETTERS
            ch = char_map.get(bits, "")
            if ch == "[LTRS]":
                self._figs = False
            elif ch == "[FIGS]":
                self._figs = True
            elif ch:
                emitted += ch
            self._buf = self._buf[int(7.5 * samples_per_bit) :]

        # Cap buffer
        if len(self._buf) > self.audio_rate * 2:
            self._buf = self._buf[-self.audio_rate :]

        if emitted:
            self._text = (self._text + emitted)[-2000:]
            return RttyResult(text=self._text, baud=self.baud)
        return None

    def _tone_energy(self, x: np.ndarray, freq: float) -> float:
        n = len(x)
        if n == 0:
            return 0.0
        t = np.arange(n) / self.audio_rate
        return float(np.abs(np.dot(x, np.exp(-2j * np.pi * freq * t))) / n)
