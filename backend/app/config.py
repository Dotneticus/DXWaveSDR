from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    host: str = "0.0.0.0"
    port: int = 8000
    sdr_source: str = "mock"  # mock | soapy
    soapy_args: str = "driver=sdrplay"
    sample_rate: int = 2_000_000
    audio_rate: int = 12_000
    fft_size: int = 2048
    spectrum_hz: int = 200_000  # displayed RF span
    default_freq: float = 14_074_000.0  # 20m FT8
    default_mode: str = "USB"
    max_clients: int = 8
    recordings_dir: Path = Path(__file__).resolve().parents[2] / "recordings"
    static_dir: Path = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    station_config: Path = Path(__file__).resolve().parents[2] / "config" / "station.json"
    decoder_ft8_engine: str = "builtin"  # builtin | wsjtx
    station_name: str = "HorizonSDR"
    station_location: str = "Local"


settings = Settings()
settings.recordings_dir.mkdir(parents=True, exist_ok=True)