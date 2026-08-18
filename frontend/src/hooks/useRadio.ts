import { useCallback, useEffect, useRef, useState } from "react";
import type { DecodePayload, RadioState, SpectrumData } from "../types";

const MODES = ["USB", "LSB", "CW", "AM", "NFM", "WFM"] as const;

function wsUrl() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${location.host}/ws`;
}

export function useRadio() {
  const [connected, setConnected] = useState(false);
  const [state, setState] = useState<RadioState | null>(null);
  const [spectrum, setSpectrum] = useState<SpectrumData | null>(null);
  const [decode, setDecode] = useState<DecodePayload | null>(null);
  const [ftLog, setFtLog] = useState<NonNullable<DecodePayload["decodes"]>>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const nextTimeRef = useRef(0);
  const gainRef = useRef<GainNode | null>(null);

  const ensureAudio = useCallback(async () => {
    if (!audioCtxRef.current) {
      const ctx = new AudioContext({ sampleRate: 12000 });
      const gain = ctx.createGain();
      gain.gain.value = 1;
      gain.connect(ctx.destination);
      audioCtxRef.current = ctx;
      gainRef.current = gain;
      nextTimeRef.current = ctx.currentTime + 0.05;
    }
    if (audioCtxRef.current.state === "suspended") {
      await audioCtxRef.current.resume();
    }
  }, []);

  const playPcm = useCallback((pcm: Int16Array) => {
    const ctx = audioCtxRef.current;
    const gain = gainRef.current;
    if (!ctx || !gain) return;
    const f32 = new Float32Array(pcm.length);
    for (let i = 0; i < pcm.length; i++) f32[i] = pcm[i] / 32768;
    const buf = ctx.createBuffer(1, f32.length, ctx.sampleRate);
    buf.copyToChannel(f32, 0);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(gain);
    const start = Math.max(ctx.currentTime + 0.02, nextTimeRef.current);
    src.start(start);
    nextTimeRef.current = start + buf.duration;
  }, []);

  useEffect(() => {
    let closed = false;
    let retry: number | undefined;

    const connect = () => {
      const ws = new WebSocket(wsUrl());
      ws.binaryType = "arraybuffer";
      wsRef.current = ws;

      ws.onopen = () => {
        if (!closed) setConnected(true);
      };
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = window.setTimeout(connect, 1500);
      };
      ws.onerror = () => ws.close();
      ws.onmessage = (ev) => {
        if (typeof ev.data !== "string") {
          const view = new Uint8Array(ev.data as ArrayBuffer);
          if (view[0] === 1) {
            const pcm = new Int16Array(view.buffer, view.byteOffset + 1);
            playPcm(pcm);
          }
          return;
        }
        const msg = JSON.parse(ev.data);
        if (msg.type === "hello" || (msg.type === "state" && msg.data?.state)) {
          setState(msg.type === "hello" ? msg.state : msg.data.state);
        } else if (msg.type === "state" && msg.data?.ok && msg.data.state) {
          setState(msg.data.state);
        } else if (msg.type === "spectrum") {
          setSpectrum(msg.data);
        } else if (msg.type === "decode") {
          setDecode(msg.data);
          if (msg.data?.decodes?.length) {
            setFtLog((prev) => [...msg.data.decodes, ...prev].slice(0, 200));
          }
        }
      };
    };

    connect();
    return () => {
      closed = true;
      if (retry) clearTimeout(retry);
      wsRef.current?.close();
    };
  }, [playPcm]);

  const sendControl = useCallback(async (payload: Record<string, unknown>) => {
    await ensureAudio();
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ type: "control", ...payload }));
  }, [ensureAudio]);

  return {
    connected,
    state,
    spectrum,
    decode,
    ftLog,
    modes: MODES,
    ensureAudio,
    sendControl,
    setFtLog,
  };
}
