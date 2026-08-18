import type { DecodePayload, FtDecode } from "../types";

const DECODERS = ["OFF", "FT8", "FT4", "RTTY", "CW", "SSTV"] as const;

type Props = {
  active: string | null;
  decode: DecodePayload | null;
  ftLog: FtDecode[];
  onSelect: (name: string | null) => void;
};

export default function DecoderPanel({ active, decode, ftLog, onSelect }: Props) {
  const current = active ?? "OFF";

  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Digital Decoders</h2>
        <span className="hint">{current === "OFF" ? "Idle" : `Listening · ${current}`}</span>
      </div>
      <div className="decoder-tabs">
        {DECODERS.map((d) => (
          <button
            key={d}
            className={current === d ? "active" : ""}
            onClick={() => onSelect(d === "OFF" ? null : d)}
          >
            {d}
          </button>
        ))}
      </div>
      <div className="decoder-body">
        {current === "OFF" && (
          <p className="hint">
            Pick a decoder to start. FT8/FT4 update each cycle; CW and RTTY stream text; SSTV builds an image.
          </p>
        )}
        {(current === "FT8" || current === "FT4") && (
          <div className="decode-log">
            {ftLog.length === 0 && <span className="hint">Waiting for cycle…</span>}
            {ftLog.map((row, i) => (
              <div className="row" key={`${row.utc}-${row.df}-${i}`}>
                <span>{row.utc || "----"}</span>
                <span className="snr">{row.snr}</span>
                <span>{Math.round(row.df)}</span>
                <span>{row.message}</span>
              </div>
            ))}
          </div>
        )}
        {(current === "CW" || current === "RTTY") && (
          <div className="decode-log">
            {decode?.mode === current ? decode.text || "…" : "Listening…"}
            {decode?.mode === "CW" && decode.wpm != null && (
              <div className="hint" style={{ marginTop: 8 }}>
                ~{decode.wpm} WPM
              </div>
            )}
          </div>
        )}
        {current === "SSTV" && (
          <div>
            {decode?.mode === "SSTV" && decode.path ? (
              <>
                <img
                  className="sstv-frame"
                  src={`/api/sstv/${decode.path}`}
                  alt="SSTV decode"
                />
                <p className="hint">
                  Progress {Math.round((decode.progress ?? 0) * 100)}% · {decode.mode}
                </p>
              </>
            ) : (
              <p className="hint">Waiting for SSTV sync tone (~1900 Hz)…</p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
