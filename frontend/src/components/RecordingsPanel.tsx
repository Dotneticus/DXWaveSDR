import { useCallback, useEffect, useState } from "react";
import type { RecordingInfo } from "../types";

type Props = {
  recording: boolean;
  onStart: () => void;
  onStop: () => void;
};

export default function RecordingsPanel({ recording, onStart, onStop }: Props) {
  const [items, setItems] = useState<RecordingInfo[]>([]);

  const refresh = useCallback(async () => {
    const res = await fetch("/api/recordings");
    if (res.ok) setItems(await res.json());
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 4000);
    return () => clearInterval(id);
  }, [refresh, recording]);

  const remove = async (filename: string) => {
    await fetch(`/api/recordings/${encodeURIComponent(filename)}`, { method: "DELETE" });
    refresh();
  };

  return (
    <div className="panel">
      <div className="panel-head">
        <h2>Recordings</h2>
        <button
          className={recording ? "recording" : ""}
          onClick={() => (recording ? onStop() : onStart())}
        >
          {recording ? "Stop" : "Record"}
        </button>
      </div>
      <div className="recordings">
        {items.length === 0 && <p className="hint">No recordings yet. Hit Record while listening.</p>}
        {items.map((r) => (
          <div className="rec-item" key={r.id}>
            <div>
              <div>{r.filename}</div>
              <small>
                {r.duration_sec.toFixed(1)}s · {(r.frequency / 1e6).toFixed(3)} MHz · {r.mode}
              </small>
            </div>
            <div className="rec-actions">
              <a href={`/api/recordings/${encodeURIComponent(r.filename)}`}>
                <button type="button">Save</button>
              </a>
              <button type="button" onClick={() => remove(r.filename)}>
                Del
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
