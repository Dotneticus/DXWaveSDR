"""HorizonSDR FastAPI application."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.radio import radio

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("horizonsdr")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio

    radio.start(asyncio.get_running_loop())
    log.info("HorizonSDR online — source=%s", settings.sdr_source)
    yield
    radio.stop()


app = FastAPI(title="HorizonSDR", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/status")
async def status():
    return radio.snapshot()


@app.post("/api/reload-config")
async def reload_config():
    """Reload config/station.json without restarting the process."""
    station = radio.reload_station_config()
    return {
        "ok": True,
        "bands": len(station.bands),
        "path": str(station.path),
        "state": radio.snapshot(),
    }


@app.get("/api/recordings")
async def list_recordings():
    return [r.__dict__ for r in radio.recorder.list()]


@app.delete("/api/recordings/{filename}")
async def delete_recording(filename: str):
    ok = radio.recorder.delete(filename)
    return {"ok": ok}


@app.get("/api/recordings/{filename}")
async def download_recording(filename: str):
    path = radio.recorder.resolve(filename)
    if not path:
        return {"ok": False, "error": "not found"}
    return FileResponse(path, media_type="audio/wav", filename=path.name)


@app.get("/api/sstv/{path:path}")
async def get_sstv(path: str):
    full = (settings.recordings_dir / path).resolve()
    if not str(full).startswith(str(settings.recordings_dir.resolve())) or not full.exists():
        return {"ok": False, "error": "not found"}
    return FileResponse(full, media_type="image/png")


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    if len(radio._clients) >= settings.max_clients:
        await ws.send_json({"type": "error", "message": "Receiver is full. Try again later."})
        await ws.close()
        return

    radio.register(ws)
    await ws.send_json({"type": "hello", "state": radio.snapshot()})
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "control":
                result = radio.apply_control(msg)
                await ws.send_json({"type": "state", "data": result})
            elif msg.get("type") == "ping":
                await ws.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("WebSocket error")
    finally:
        radio.unregister(ws)


# Serve built frontend in production
if settings.static_dir.exists():
    app.mount("/", StaticFiles(directory=str(settings.static_dir), html=True), name="static")


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()
