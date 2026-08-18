export type RadioState = {
  station: string;
  location: string;
  tune_freq: number;
  center_freq: number;
  mode: string;
  bandwidth: number;
  volume: number;
  squelch: number;
  agc: boolean;
  cw_pitch: number;
  gain: number;
  sample_rate: number;
  audio_rate: number;
  decoder: string | null;
  recording: boolean;
  clients: number;
  bands: BandInfo[];
  source?: { source: string; running: boolean };
};

export type BandInfo = {
  name: string;
  freq: number;
  start_hz: number;
  end_hz: number;
  mode?: string;
};

export type SpectrumData = {
  freqs: number[];
  power: number[];
  center: number;
  tune: number;
};

export type FtDecode = {
  mode: string;
  snr: number;
  dt: number;
  df: number;
  message: string;
  utc?: string;
};

export type DecodePayload = {
  mode: string;
  text?: string;
  wpm?: number;
  baud?: number;
  decodes?: FtDecode[];
  path?: string;
  progress?: number;
  status?: string;
};

export type RecordingInfo = {
  id: string;
  filename: string;
  size: number;
  created: number;
  duration_sec: number;
  frequency: number;
  mode: string;
};
