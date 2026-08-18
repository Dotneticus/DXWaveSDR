"""Central radio service: IQ → spectrum/audio/decoders → clients."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Dict, Optional, Set

import numpy as np

from app.config import settings
from app.decoders import DecoderManager
from app.recording import Recorder
from app.sdr.dsp import DspEngine
from app.sdr.source import SdrSource, create_source
from app.station_config import StationConfig, load_station_config

log = logging.getLogger(__name__)


class RadioService:
    def __init__(self) -> None:
        self.station: StationConfig = load_station_config()
        self.source: SdrSource = create_source()
        self.dsp = DspEngine(settings.sample_rate, settings.audio_rate, settings.fft_size)
        self.dsp.set_state(
            tune_freq=self.station.default_freq,
            mode=self.station.default_mode,
        )
        self.decoders = DecoderManager(settings.audio_rate)
        self.recorder = Recorder(settings.audio_rate)
        self._clients: Set[Any] = set()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._iq_lock = threading.Lock()
        self._latest_iq: Optional[np.ndarray] = None
        self._spectrum_every = 0.05
        self._last_spectrum = 0.0
        self._worker: Optional[threading.Thread] = None
        self._running = False
        self.center_freq = float(self.station.default_freq)

    def reload_station_config(self) -> StationConfig:
        self.station = load_station_config()
        # Keep current tune if still legal; otherwise clamp
        tuned = self.station.clamp(self.dsp.state.tune_freq)
        self.dsp.set_state(tune_freq=tuned)
        if abs(tuned - self.center_freq) > settings.sample_rate * 0.35:
            self.center_freq = tuned
            self.source.set_frequency(tuned)
        return self.station

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.source.set_callback(self._on_iq)
        self.source.set_frequency(self.dsp.state.tune_freq)
        self.center_freq = self.dsp.state.tune_freq
        self.source.start()
        self._running = True
        self._worker = threading.Thread(target=self._process_loop, daemon=True, name="radio-dsp")
        self._worker.start()
        log.info(
            "Radio service started — %d bands from %s",
            len(self.station.bands),
            self.station.path,
        )

    def stop(self) -> None:
        self._running = False
        self.source.stop()
        if self._worker:
            self._worker.join(timeout=2.0)

    def register(self, ws) -> None:
        self._clients.add(ws)

    def unregister(self, ws) -> None:
        self._clients.discard(ws)

    def snapshot(self) -> dict:
        st = self.dsp.state
        return {
            "station": self.station.station_name,
            "location": self.station.station_location,
            "tune_freq": st.tune_freq,
            "center_freq": self.center_freq,
            "mode": st.mode,
            "bandwidth": st.bandwidth,
            "volume": st.volume,
            "squelch": st.squelch,
            "agc": st.agc,
            "cw_pitch": st.cw_pitch,
            "gain": self.source.gain,
            "sample_rate": settings.sample_rate,
            "audio_rate": settings.audio_rate,
            "decoder": self.decoders.active,
            "recording": self.recorder.is_recording,
            "source": self.source.status(),
            "bands": [b.as_dict() for b in self.station.bands],
            "clients": len(self._clients),
        }

    def _set_tune(self, freq: float, *, retune_center: bool = False, mode: Optional[str] = None) -> float:
        freq = self.station.clamp(float(freq))
        kwargs: Dict[str, Any] = {"tune_freq": freq}
        if mode:
            kwargs["mode"] = mode
        self.dsp.set_state(**kwargs)
        if retune_center or abs(freq - self.center_freq) > settings.sample_rate * 0.35:
            self.center_freq = freq
            self.source.set_frequency(freq)
        return freq

    def apply_control(self, msg: Dict[str, Any]) -> dict:
        action = msg.get("action")
        if action == "tune":
            self._set_tune(float(msg["freq"]))
        elif action == "mode":
            self.dsp.set_state(mode=str(msg["mode"]).upper())
        elif action == "bandwidth":
            self.dsp.set_state(bandwidth=float(msg["bandwidth"]))
        elif action == "volume":
            self.dsp.set_state(volume=float(msg["volume"]))
        elif action == "squelch":
            self.dsp.set_state(squelch=float(msg["squelch"]))
        elif action == "agc":
            self.dsp.set_state(agc=bool(msg["agc"]))
        elif action == "gain":
            self.source.set_gain(float(msg["gain"]))
        elif action == "cw_pitch":
            self.dsp.set_state(cw_pitch=float(msg["cw_pitch"]))
        elif action == "decoder":
            self.decoders.set_active(msg.get("decoder"))
        elif action == "record_start":
            return self.recorder.start(self.dsp.state.tune_freq, self.dsp.state.mode)
        elif action == "record_stop":
            info = self.recorder.stop()
            return {"ok": True, "recording": False, "file": info.__dict__ if info else None}
        elif action == "band":
            # Prefer band name lookup so freq cannot jump outside configured list
            band = None
            if msg.get("name"):
                band = self.station.find_band(str(msg["name"]))
            if band is None and msg.get("freq") is not None:
                # Match closest configured preset freq
                target = float(msg["freq"])
                band = min(self.station.bands, key=lambda b: abs(b.freq - target), default=None)
            if band is None:
                return {"ok": False, "error": "band not allowed", "state": self.snapshot()}
            self._set_tune(band.freq, retune_center=True, mode=band.mode)
        return {"ok": True, "state": self.snapshot()}

    def _on_iq(self, iq: np.ndarray) -> None:
        with self._iq_lock:
            self._latest_iq = iq

    def _process_loop(self) -> None:
        while self._running:
            with self._iq_lock:
                iq = self._latest_iq
                self._latest_iq = None
            if iq is None:
                time.sleep(0.005)
                continue
            try:
                audio = self.dsp.demodulate(iq, self.center_freq)
                self.recorder.write(audio)
                now = time.time()
                spectrum = None
                if now - self._last_spectrum >= self._spectrum_every:
                    spectrum = self.dsp.spectrum(iq, self.center_freq)
                    self._last_spectrum = now
                decode = self.decoders.process(audio)
                if self._loop and self._clients:
                    asyncio.run_coroutine_threadsafe(
                        self._broadcast(audio, spectrum, decode),
                        self._loop,
                    )
            except Exception:
                log.exception("DSP error")
                time.sleep(0.01)

    async def _broadcast(
        self,
        audio: np.ndarray,
        spectrum: Optional[dict],
        decode: Optional[dict],
    ) -> None:
        pcm = np.clip(audio * 32767, -32768, 32767).astype(np.int16)
        audio_msg = b"\x01" + pcm.tobytes()

        dead = []
        for ws in list(self._clients):
            try:
                await ws.send_bytes(audio_msg)
                if spectrum is not None:
                    await ws.send_json({"type": "spectrum", "data": spectrum})
                if decode is not None:
                    await ws.send_json({"type": "decode", "data": decode})
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)


radio = RadioService()
