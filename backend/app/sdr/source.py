"""IQ sources: mock generator and SoapySDR (RSP1B)."""

from __future__ import annotations

import logging
import threading
import time
from abc import ABC, abstractmethod
from typing import Callable, Optional

import numpy as np

from app.config import settings

log = logging.getLogger(__name__)

IqCallback = Callable[[np.ndarray], None]


class SdrSource(ABC):
    def __init__(self) -> None:
        self.center_freq = float(settings.default_freq)
        self.sample_rate = int(settings.sample_rate)
        self.gain = 40.0
        self.running = False
        self._cb: Optional[IqCallback] = None
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()

    def set_callback(self, cb: IqCallback) -> None:
        self._cb = cb

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def set_frequency(self, hz: float) -> None: ...

    @abstractmethod
    def set_gain(self, gain: float) -> None: ...

    def status(self) -> dict:
        return {
            "source": self.__class__.__name__,
            "running": self.running,
            "center_freq": self.center_freq,
            "sample_rate": self.sample_rate,
            "gain": self.gain,
        }


class MockSource(SdrSource):
    """Synthetic IQ with carriers + noise for UI development."""

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="mock-iq")
        self._thread.start()
        log.info("Mock SDR source started @ %.3f MHz", self.center_freq / 1e6)

    def stop(self) -> None:
        self.running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def set_frequency(self, hz: float) -> None:
        with self._lock:
            self.center_freq = float(hz)

    def set_gain(self, gain: float) -> None:
        self.gain = float(np.clip(gain, 0, 59))

    def _run(self) -> None:
        chunk = 8192
        t0 = time.time()
        phase = 0.0
        while self.running:
            with self._lock:
                cf = self.center_freq
                g = self.gain
            t = (np.arange(chunk) + phase) / self.sample_rate
            phase = (phase + chunk) % self.sample_rate

            # Noise floor
            noise = (np.random.randn(chunk) + 1j * np.random.randn(chunk)) * 0.02

            # Carriers relative to center (kHz offsets)
            sig = np.zeros(chunk, dtype=np.complex64)
            for offset_hz, amp, mod in (
                (0.0, 0.35, "tone"),
                (1500.0, 0.25, "ssb"),
                (-2500.0, 0.2, "am"),
                (3500.0, 0.15, "nfm"),
                (-800.0, 0.12, "cw"),
            ):
                carrier = np.exp(2j * np.pi * offset_hz * t)
                if mod == "tone":
                    sig += amp * carrier
                elif mod == "ssb":
                    audio = 0.5 * np.sin(2 * np.pi * 700 * t) + 0.3 * np.sin(
                        2 * np.pi * 1200 * t
                    )
                    sig += amp * carrier * (1 + 0.8 * audio)
                elif mod == "am":
                    audio = 0.6 * np.sin(2 * np.pi * 440 * t)
                    sig += amp * carrier * (1 + audio)
                elif mod == "nfm":
                    audio = np.sin(2 * np.pi * 800 * t)
                    fm = np.exp(1j * 2.5 * audio)
                    sig += amp * carrier * fm
                elif mod == "cw":
                    # Simple on/off keyed tone bursts
                    key = ((np.sin(2 * np.pi * 2.5 * t) > 0).astype(np.float32))
                    sig += amp * carrier * key

            # Slow wander so waterfall looks alive
            drift = 0.05 * np.sin(2 * np.pi * 0.07 * (time.time() - t0))
            iq = ((sig + noise) * (g / 40.0) * (1 + drift)).astype(np.complex64)

            if self._cb:
                self._cb(iq)
            time.sleep(chunk / self.sample_rate)


class SoapySource(SdrSource):
    def __init__(self) -> None:
        super().__init__()
        self._sdr = None
        self._stream = None

    def start(self) -> None:
        if self.running:
            return
        try:
            import SoapySDR  # type: ignore
            from SoapySDR import SOAPY_SDR_CF32, SOAPY_SDR_RX  # type: ignore
        except ImportError as e:
            raise RuntimeError(
                "SoapySDR Python bindings not installed. Use SDR_SOURCE=mock or install SoapySDR."
            ) from e

        self._SOAPY_SDR_CF32 = SOAPY_SDR_CF32
        self._SOAPY_SDR_RX = SOAPY_SDR_RX
        self._sdr = SoapySDR.Device(settings.soapy_args)
        self._sdr.setSampleRate(SOAPY_SDR_RX, 0, self.sample_rate)
        self._sdr.setFrequency(SOAPY_SDR_RX, 0, self.center_freq)
        try:
            self._sdr.setGain(SOAPY_SDR_RX, 0, self.gain)
        except Exception:
            log.warning("Could not set gain; using device default")

        self._stream = self._sdr.setupStream(SOAPY_SDR_RX, SOAPY_SDR_CF32)
        self._sdr.activateStream(self._stream)
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="soapy-iq")
        self._thread.start()
        log.info("SoapySDR source started (%s)", settings.soapy_args)

    def stop(self) -> None:
        self.running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._sdr and self._stream is not None:
            try:
                self._sdr.deactivateStream(self._stream)
                self._sdr.closeStream(self._stream)
            except Exception:
                pass
        self._stream = None
        self._sdr = None

    def set_frequency(self, hz: float) -> None:
        with self._lock:
            self.center_freq = float(hz)
            if self._sdr is not None:
                from SoapySDR import SOAPY_SDR_RX  # type: ignore

                self._sdr.setFrequency(SOAPY_SDR_RX, 0, self.center_freq)

    def set_gain(self, gain: float) -> None:
        self.gain = float(np.clip(gain, 0, 59))
        if self._sdr is not None:
            try:
                from SoapySDR import SOAPY_SDR_RX  # type: ignore

                self._sdr.setGain(SOAPY_SDR_RX, 0, self.gain)
            except Exception:
                pass

    def _run(self) -> None:
        import SoapySDR  # type: ignore

        buff = np.empty(8192, np.complex64)
        while self.running and self._sdr and self._stream is not None:
            sr = self._sdr.readStream(self._stream, [buff], len(buff), timeoutUs=1_000_000)
            if sr.ret > 0 and self._cb:
                self._cb(buff[: sr.ret].copy())
            elif sr.ret == -1:  # timeout
                continue
            elif sr.ret < 0:
                log.error("SoapySDR readStream error: %s", SoapySDR.errToStr(sr.ret))
                time.sleep(0.05)


def create_source() -> SdrSource:
    kind = settings.sdr_source.lower().strip()
    if kind == "soapy":
        return SoapySource()
    return MockSource()
