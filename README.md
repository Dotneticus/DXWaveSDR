# HorizonSDR

Modern web-controlled SDR for the **SDRplay RSP1B** on a Raspberry Pi. Visitors tune, listen, decode digital modes, and save recordings from any browser.

## Features

- Live spectrum + waterfall with smooth tuning
- Modes: AM, NFM, WFM, USB, LSB, CW
- Digital decoders: **FT8, FT4, RTTY, SSTV, CW**
- One-click audio recording with downloadable WAV files
- Host-configurable bands / frequency ranges via `config/station.json`
- Mock IQ source for development without hardware
- SoapySDR / SDRplay path for the Pi + RSP1B

## Architecture

```
Browser (React)  --WebSocket-->  FastAPI (Pi)
                                      |
                              SoapySDR → RSP1B (USB)
                                      |
                         DSP → Audio / Spectrum / Decoders
```

## Quick start (development / mock mode)

### Backend

```bash
cd backend
# Windows: use the py launcher if `python` is not on PATH
py -3 -m venv .venv
.venv\Scripts\activate
# Linux/Pi:
# python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

With a production frontend build present (`frontend/dist`), you can also open http://localhost:8000 directly.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 — the Vite proxy forwards `/api` and `/ws` to the backend.

Set `SDR_SOURCE=mock` (default) to run without an RSP1B.

## Raspberry Pi + RSP1B

1. Install the [SDRplay API](https://www.sdrplay.com/downloads/) (3.15+).
2. Install SoapySDR + SoapySDRPlay3 (see `scripts/install-pi.sh`).
3. Verify: `SoapySDRUtil --probe="driver=sdrplay"`
4. Copy this project to the Pi, then:

```bash
export SDR_SOURCE=soapy
export SOAPY_ARGS="driver=sdrplay"
cd backend && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

5. Build the frontend and serve it (or use nginx):

```bash
cd frontend && npm install && npm run build
# serve frontend/dist via nginx, or:
# uvicorn with static mount (already enabled in production mode)
```

Optional systemd unit: `scripts/horizonsdr.service`.

## Station config (bands & frequency ranges)

Edit [`config/station.json`](config/station.json) to choose what visitors can use. Only listed bands appear in the UI, and tuning is clamped to those ranges.

```json
{
  "station_name": "HorizonSDR",
  "station_location": "Local",
  "default_freq": 14074000,
  "default_mode": "USB",
  "bands": [
    {
      "name": "20m",
      "freq": 14074000,
      "start_hz": 14000000,
      "end_hz": 14350000,
      "mode": "USB"
    },
    {
      "name": "2m",
      "freq": 144200000,
      "start_hz": 144000000,
      "end_hz": 148000000,
      "mode": "USB"
    }
  ]
}
```

| Field | Meaning |
|-------|---------|
| `name` | Button label in the UI |
| `freq` | Frequency jumped to when the band is selected (Hz) |
| `start_hz` / `end_hz` | Allowed tuning range for that band |
| `mode` | Optional mode applied on band select |

Remove any band you don’t want offered. After editing, restart the server or `POST /api/reload-config`.

Override path with env `STATION_CONFIG=/path/to/station.json`.

## Environment

| Variable       | Default              | Description                          |
|----------------|----------------------|--------------------------------------|
| `SDR_SOURCE`   | `mock`               | `mock` or `soapy`                    |
| `SOAPY_ARGS`   | `driver=sdrplay`     | SoapySDR device args                 |
| `SAMPLE_RATE`  | `2000000`            | IQ sample rate                       |
| `AUDIO_RATE`   | `12000`              | Demodulated audio rate               |
| `RECORDINGS_DIR` | `../recordings`    | Saved WAV files                      |
| `HOST` / `PORT`| `0.0.0.0` / `8000`   | HTTP bind                            |

## Decoders

| Mode | Engine |
|------|--------|
| FT8 / FT4 | Built-in Python demod (wsjt-style sync/decode pipeline) |
| RTTY | Baudot FSK decoder |
| CW   | Tone peak + Morse timing decoder |
| SSTV | Scottie / Martin / Robot vision decoder (image PNG) |

External tools (optional): if `jt9` / `wsjtx` binaries are on `PATH`, FT8/FT4 can use them for higher sensitivity (`DECODER_FT8_ENGINE=wsjtx`).

## License

MIT — for personal / club / educational use. Respect local spectrum regulations when operating a public receiver.
