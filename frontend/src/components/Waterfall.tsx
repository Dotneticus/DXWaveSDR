import { useEffect, useRef, type MouseEvent } from "react";
import type { SpectrumData } from "../types";

type Props = {
  spectrum: SpectrumData | null;
  tuneFreq: number;
  bandwidth: number;
  onTune: (freq: number) => void;
};

function heat(v: number, min: number, max: number): [number, number, number] {
  const t = Math.max(0, Math.min(1, (v - min) / (max - min + 1e-9)));
  // deep blue → teal → amber → white
  if (t < 0.33) {
    const u = t / 0.33;
    return [8 + 20 * u, 20 + 80 * u, 40 + 120 * u];
  }
  if (t < 0.66) {
    const u = (t - 0.33) / 0.33;
    return [28 + 180 * u, 100 + 80 * u, 160 - 80 * u];
  }
  const u = (t - 0.66) / 0.34;
  return [208 + 47 * u, 180 + 75 * u, 80 + 175 * u];
}

export default function Waterfall({ spectrum, tuneFreq, bandwidth, onTune }: Props) {
  const spectrumRef = useRef<HTMLCanvasElement>(null);
  const waterfallRef = useRef<HTMLCanvasElement>(null);
  const historyRef = useRef<ImageData | null>(null);

  useEffect(() => {
    if (!spectrum || !spectrumRef.current || !waterfallRef.current) return;
    const sc = spectrumRef.current;
    const wc = waterfallRef.current;
    const sw = sc.width;
    const sh = sc.height;
    const ww = wc.width;
    const wh = wc.height;
    const sctx = sc.getContext("2d")!;
    const wctx = wc.getContext("2d")!;

    const { freqs, power } = spectrum;
    if (!freqs.length) return;
    const minP = -95;
    const maxP = -20;

    // Spectrum
    sctx.fillStyle = "#05080b";
    sctx.fillRect(0, 0, sw, sh);
    sctx.beginPath();
    for (let i = 0; i < power.length; i++) {
      const x = (i / (power.length - 1)) * sw;
      const y = sh - ((power[i] - minP) / (maxP - minP)) * sh;
      if (i === 0) sctx.moveTo(x, y);
      else sctx.lineTo(x, y);
    }
    sctx.strokeStyle = "#3ecfbf";
    sctx.lineWidth = 1.5;
    sctx.stroke();
    sctx.lineTo(sw, sh);
    sctx.lineTo(0, sh);
    sctx.closePath();
    const grad = sctx.createLinearGradient(0, 0, 0, sh);
    grad.addColorStop(0, "rgba(62,207,191,0.35)");
    grad.addColorStop(1, "rgba(62,207,191,0.02)");
    sctx.fillStyle = grad;
    sctx.fill();

    // Passband + tune cursor
    const f0 = freqs[0];
    const f1 = freqs[freqs.length - 1];
    const span = f1 - f0 || 1;
    const xTune = ((tuneFreq - f0) / span) * sw;
    const halfBw = (bandwidth / span) * sw * 0.5;
    sctx.fillStyle = "rgba(240,162,58,0.15)";
    sctx.fillRect(xTune - halfBw, 0, halfBw * 2, sh);
    sctx.strokeStyle = "#f0a23a";
    sctx.beginPath();
    sctx.moveTo(xTune, 0);
    sctx.lineTo(xTune, sh);
    sctx.stroke();

    // Waterfall scroll
    if (!historyRef.current || historyRef.current.width !== ww) {
      historyRef.current = wctx.createImageData(ww, wh);
    }
    const img = historyRef.current;
    // shift down 1px
    img.data.copyWithin(ww * 4, 0, ww * (wh - 1) * 4);
    for (let x = 0; x < ww; x++) {
      const i = Math.floor((x / ww) * (power.length - 1));
      const [r, g, b] = heat(power[i], minP, maxP);
      const o = x * 4;
      img.data[o] = r;
      img.data[o + 1] = g;
      img.data[o + 2] = b;
      img.data[o + 3] = 255;
    }
    wctx.putImageData(img, 0, 0);
  }, [spectrum, tuneFreq, bandwidth]);

  const handleClick = (e: MouseEvent<HTMLCanvasElement>) => {
    if (!spectrum?.freqs.length) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = (e.clientX - rect.left) / rect.width;
    const f0 = spectrum.freqs[0];
    const f1 = spectrum.freqs[spectrum.freqs.length - 1];
    onTune(f0 + x * (f1 - f0));
  };

  return (
    <div className="viz">
      <canvas ref={spectrumRef} width={900} height={120} onClick={handleClick} />
      <canvas ref={waterfallRef} width={900} height={160} onClick={handleClick} />
    </div>
  );
}
