import { useMemo } from "react";
import Waterfall from "./components/Waterfall";
import DecoderPanel from "./components/DecoderPanel";
import RecordingsPanel from "./components/RecordingsPanel";
import { useRadio } from "./hooks/useRadio";
import { useTheme } from "./hooks/useTheme";

function formatFreq(hz: number) {
  if (hz >= 1e6) return `${(hz / 1e6).toFixed(3)} MHz`;
  if (hz >= 1e3) return `${(hz / 1e3).toFixed(2)} kHz`;
  return `${hz.toFixed(0)} Hz`;
}

export default function App() {
  const { connected, state, spectrum, decode, ftLog, modes, ensureAudio, sendControl } =
    useRadio();
  const { theme, toggleTheme } = useTheme();

  const tune = state?.tune_freq ?? 14074000;
  const mode = state?.mode ?? "USB";

  const steps = useMemo(
    () => [
      { label: "-1k", d: -1000 },
      { label: "-100", d: -100 },
      { label: "-10", d: -10 },
      { label: "+10", d: 10 },
      { label: "+100", d: 100 },
      { label: "+1k", d: 1000 },
    ],
    []
  );

  return (
    <div className="app" onPointerDown={() => ensureAudio()}>
      <header className="topbar">
        <div className="brand">
          <h1>
            Horizon<span>SDR</span>
          </h1>
          <p>
            {state?.station ?? "HorizonSDR"} · {state?.location ?? "Local"} · RSP1B web receiver
          </p>
        </div>
        <div className="status-pills">
          <button
            type="button"
            className="theme-toggle"
            onClick={toggleTheme}
            aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
            title={theme === "dark" ? "Light theme" : "Dark theme"}
          >
            {theme === "dark" ? "Light" : "Dark"}
          </button>
          <span className={`pill ${connected ? "ok" : "warn"}`}>
            {connected ? "Live" : "Reconnecting…"}
          </span>
          <span className="pill">{state?.source?.source ?? "…"}</span>
          <span className="pill">{state?.clients ?? 0} listeners</span>
          {state?.recording && <span className="pill warn">REC</span>}
        </div>
      </header>

      <section className="display">
        <div className="panel">
          <div className="panel-head">
            <h2>Spectrum & Waterfall</h2>
            <span className="hint">Click to tune</span>
          </div>
          <Waterfall
            spectrum={spectrum}
            tuneFreq={tune}
            bandwidth={state?.bandwidth ?? 2700}
            onTune={(freq) => sendControl({ action: "tune", freq })}
          />
        </div>

        <div className="panel">
          <div className="freq-readout">
            <div className="freq-big">{formatFreq(tune)}</div>
            <div className="freq-meta">
              <span>
                Mode <strong>{mode}</strong>
              </span>
              <span>
                BW <strong>{Math.round(state?.bandwidth ?? 0)} Hz</strong>
              </span>
              <span>
                IF <strong>{formatFreq(state?.center_freq ?? tune)}</strong>
              </span>
            </div>
          </div>
          <div className="tune-row">
            {steps.map((s) => (
              <button
                key={s.label}
                onClick={() => sendControl({ action: "tune", freq: tune + s.d })}
              >
                {s.label}
              </button>
            ))}
          </div>
          <div className="panel-head" style={{ borderTop: "1px solid var(--line)" }}>
            <h2>Bands</h2>
          </div>
          <div className="bands">
            {(state?.bands ?? []).length === 0 && (
              <p className="hint">No bands configured in station.json</p>
            )}
            {(state?.bands ?? []).map((b) => {
              const active = tune >= b.start_hz && tune <= b.end_hz;
              return (
                <button
                  key={b.name}
                  className={active ? "active" : ""}
                  title={`${(b.start_hz / 1e6).toFixed(3)}–${(b.end_hz / 1e6).toFixed(3)} MHz`}
                  onClick={() => sendControl({ action: "band", name: b.name, freq: b.freq })}
                >
                  {b.name}
                </button>
              );
            })}
          </div>
        </div>
      </section>

      <section className="controls">
        <div className="panel">
          <div className="panel-head">
            <h2>Receiver</h2>
          </div>
          <div className="modes">
            {modes.map((m) => (
              <button
                key={m}
                className={mode === m ? "active" : ""}
                onClick={() => sendControl({ action: "mode", mode: m })}
              >
                {m}
              </button>
            ))}
          </div>
          <div className="sliders">
            <label className="slider-row">
              <span>Volume</span>
              <input
                type="range"
                min={0}
                max={1}
                step={0.01}
                value={state?.volume ?? 0.7}
                onChange={(e) =>
                  sendControl({ action: "volume", volume: Number(e.target.value) })
                }
              />
              <span>{Math.round((state?.volume ?? 0) * 100)}</span>
            </label>
            <label className="slider-row">
              <span>RF Gain</span>
              <input
                type="range"
                min={0}
                max={59}
                step={1}
                value={state?.gain ?? 40}
                onChange={(e) => sendControl({ action: "gain", gain: Number(e.target.value) })}
              />
              <span>{Math.round(state?.gain ?? 0)}</span>
            </label>
            <label className="slider-row">
              <span>Squelch</span>
              <input
                type="range"
                min={-100}
                max={0}
                step={1}
                value={state?.squelch ?? -80}
                onChange={(e) =>
                  sendControl({ action: "squelch", squelch: Number(e.target.value) })
                }
              />
              <span>{Math.round(state?.squelch ?? 0)}</span>
            </label>
            <label className="slider-row">
              <span>Bandwidth</span>
              <input
                type="range"
                min={100}
                max={mode === "WFM" ? 200000 : 16000}
                step={50}
                value={state?.bandwidth ?? 2700}
                onChange={(e) =>
                  sendControl({ action: "bandwidth", bandwidth: Number(e.target.value) })
                }
              />
              <span>{Math.round(state?.bandwidth ?? 0)}</span>
            </label>
            <label className="slider-row">
              <span>AGC</span>
              <input
                type="checkbox"
                checked={state?.agc ?? true}
                onChange={(e) => sendControl({ action: "agc", agc: e.target.checked })}
              />
              <span>{state?.agc ? "On" : "Off"}</span>
            </label>
          </div>
        </div>

        <div className="side">
          <DecoderPanel
            active={state?.decoder ?? null}
            decode={decode}
            ftLog={ftLog}
            onSelect={(d) => sendControl({ action: "decoder", decoder: d })}
          />
          <RecordingsPanel
            recording={!!state?.recording}
            onStart={() => sendControl({ action: "record_start" })}
            onStop={() => sendControl({ action: "record_stop" })}
          />
        </div>
      </section>

      <footer className="footer">
        HorizonSDR · click anywhere to enable audio · SDRplay RSP1B on Raspberry Pi
      </footer>
    </div>
  );
}
