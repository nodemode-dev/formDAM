export interface AudioSpec {
  audio_codec?: string | null;
  sample_rate?: number | null;
  channels?: number | null;
  bit_depth?: number | null;
  bitrate?: number | null;
}

const CODEC_NAMES: Record<string, string> = {
  mp3: "MP3", aac: "AAC", alac: "ALAC", flac: "FLAC", vorbis: "Vorbis", opus: "Opus",
  wmav1: "WMA", wmav2: "WMA", wmapro: "WMA Pro", wmalossless: "WMA Lossless",
};

export function codecLabel(codec: string | null | undefined): string {
  if (!codec) return "";
  const key = codec.toLowerCase();
  if (key.startsWith("pcm_")) return "PCM";
  return CODEC_NAMES[key] ?? key.toUpperCase();
}

export function channelLabel(channels: number | null | undefined): string {
  if (!channels) return "";
  if (channels === 1) return "Mono";
  if (channels === 2) return "Stereo";
  return `${channels} channels`;
}

export function rateLabel(rate: number | null | undefined): string {
  if (!rate) return "";
  const khz = rate / 1000;
  return `${Number.isInteger(khz) ? khz.toFixed(0) : khz.toFixed(1)} kHz`;
}

export function audioSpecLine(spec: AudioSpec): string {
  const parts = [codecLabel(spec.audio_codec), rateLabel(spec.sample_rate), channelLabel(spec.channels)];
  if (spec.bit_depth) parts.push(`${spec.bit_depth}-bit`);
  if (spec.bitrate) parts.push(`${Math.round(spec.bitrate / 1000)} kbps`);
  return parts.filter(Boolean).join(" · ");
}

export function resamplePeaks(peaks: number[], buckets: number): number[] {
  if (buckets <= 0 || peaks.length === 0) return [];
  const out: number[] = [];
  for (let i = 0; i < buckets; i++) {
    const lo = Math.floor((i * peaks.length) / buckets);
    const hi = Math.max(lo + 1, Math.floor(((i + 1) * peaks.length) / buckets));
    let top = 0;
    for (let j = lo; j < hi && j < peaks.length; j++) top = Math.max(top, peaks[j]);
    out.push(top);
  }
  return out;
}

export function seekFraction(clientX: number, left: number, width: number): number {
  if (width <= 0) return 0;
  return Math.min(1, Math.max(0, (clientX - left) / width));
}

export function clampVolume(value: number): number {
  if (!Number.isFinite(value)) return 1;
  return Math.min(1, Math.max(0, value));
}

export type AudioKeyAction = "toggle" | "back" | "forward" | "loop" | "mute" | "louder" | "quieter" | null;

export function audioKeyAction(key: string, shiftKey: boolean): AudioKeyAction {
  if (key === " " || key === "k" || key === "K") return "toggle";
  if (key === "j" || key === "J") return "back";
  if (key === "l" || key === "L") return shiftKey ? "loop" : "forward";
  if (key === "m" || key === "M") return "mute";
  if (key === "ArrowUp") return "louder";
  if (key === "ArrowDown") return "quieter";
  return null;
}
