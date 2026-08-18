"""Load host station.json — which bands / frequency ranges are offered."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings

log = logging.getLogger(__name__)

DEFAULT_BANDS: List[Dict[str, Any]] = [
    {"name": "20m", "freq": 14_074_000, "start_hz": 14_000_000, "end_hz": 14_350_000, "mode": "USB"},
]


@dataclass
class Band:
    name: str
    freq: float
    start_hz: float
    end_hz: float
    mode: Optional[str] = None

    def contains(self, hz: float) -> bool:
        return self.start_hz <= hz <= self.end_hz

    def as_dict(self) -> Dict[str, Any]:
        d: Dict[str, Any] = {
            "name": self.name,
            "freq": self.freq,
            "start_hz": self.start_hz,
            "end_hz": self.end_hz,
        }
        if self.mode:
            d["mode"] = self.mode
        return d


@dataclass
class StationConfig:
    station_name: str
    station_location: str
    default_freq: float
    default_mode: str
    bands: List[Band]
    path: Path

    def allowed(self, hz: float) -> bool:
        if not self.bands:
            return True
        return any(b.contains(hz) for b in self.bands)

    def clamp(self, hz: float) -> float:
        """Keep frequency inside an allowed range; pick nearest edge if outside."""
        if not self.bands or self.allowed(hz):
            return float(hz)
        best_edge = self.bands[0].freq
        best_dist = abs(hz - best_edge)
        for b in self.bands:
            edge = b.start_hz if hz < b.start_hz else b.end_hz
            dist = abs(hz - edge)
            if dist < best_dist:
                best_dist = dist
                best_edge = edge
        return float(best_edge)

    def band_for(self, hz: float) -> Optional[Band]:
        for b in self.bands:
            if b.contains(hz):
                return b
        return None

    def find_band(self, name: str) -> Optional[Band]:
        key = name.strip().lower()
        for b in self.bands:
            if b.name.lower() == key:
                return b
        return None


def _parse_band(raw: Dict[str, Any]) -> Optional[Band]:
    name = str(raw.get("name", "")).strip()
    if not name:
        return None
    freq = float(raw.get("freq", 0) or 0)
    start = raw.get("start_hz", raw.get("min_hz"))
    end = raw.get("end_hz", raw.get("max_hz"))
    if start is None or end is None:
        # Point preset → small ±5 kHz window around freq
        if freq <= 0:
            return None
        start = freq - 5_000
        end = freq + 5_000
    start_f = float(start)
    end_f = float(end)
    if end_f < start_f:
        start_f, end_f = end_f, start_f
    if freq <= 0:
        freq = (start_f + end_f) / 2
    mode = raw.get("mode")
    return Band(
        name=name,
        freq=freq,
        start_hz=start_f,
        end_hz=end_f,
        mode=str(mode).upper() if mode else None,
    )


def load_station_config(path: Optional[Path] = None) -> StationConfig:
    cfg_path = path or settings.station_config
    station_name = settings.station_name
    station_location = settings.station_location
    default_freq = float(settings.default_freq)
    default_mode = settings.default_mode
    bands: List[Band] = []

    if cfg_path.exists():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            station_name = str(data.get("station_name", station_name))
            station_location = str(data.get("station_location", station_location))
            if data.get("default_freq") is not None:
                default_freq = float(data["default_freq"])
            if data.get("default_mode"):
                default_mode = str(data["default_mode"]).upper()
            for raw in data.get("bands", []):
                if isinstance(raw, dict):
                    band = _parse_band(raw)
                    if band:
                        bands.append(band)
            log.info("Loaded station config %s (%d bands)", cfg_path, len(bands))
        except Exception:
            log.exception("Failed to parse %s — using defaults", cfg_path)
    else:
        log.warning("Station config not found at %s — using built-in defaults", cfg_path)

    if not bands:
        bands = [_parse_band(b) for b in DEFAULT_BANDS]  # type: ignore
        bands = [b for b in bands if b]

    # Ensure default freq is allowed
    cfg = StationConfig(
        station_name=station_name,
        station_location=station_location,
        default_freq=default_freq,
        default_mode=default_mode,
        bands=bands,
        path=cfg_path,
    )
    cfg.default_freq = cfg.clamp(cfg.default_freq)
    return cfg
