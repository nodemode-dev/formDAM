import { describe, expect, it } from "vitest";
import { audioKeyAction, audioSpecLine, channelLabel, clampVolume, codecLabel, rateLabel, resamplePeaks, seekFraction } from "../src/engine/audiofmt.js";
import type { LibrarySummary, Media, MediaKind } from "../src/engine/types.js";

describe("audio formatting", () => {
  it("names codecs, rates and channels", () => {
    expect(codecLabel("pcm_s24le")).toBe("PCM");
    expect(codecLabel("flac")).toBe("FLAC");
    expect(codecLabel("wmav2")).toBe("WMA");
    expect(codecLabel("")).toBe("");
    expect(rateLabel(44100)).toBe("44.1 kHz");
    expect(rateLabel(48000)).toBe("48 kHz");
    expect(channelLabel(1)).toBe("Mono");
    expect(channelLabel(2)).toBe("Stereo");
    expect(channelLabel(6)).toBe("6 channels");
  });

  it("joins only the known parts of a spec", () => {
    expect(audioSpecLine({ audio_codec: "mp3", sample_rate: 44100, channels: 2, bitrate: 192000 })).toBe("MP3 · 44.1 kHz · Stereo · 192 kbps");
    expect(audioSpecLine({ audio_codec: "pcm_s16le", sample_rate: 8000, channels: 1, bit_depth: 16 })).toBe("PCM · 8 kHz · Mono · 16-bit");
    expect(audioSpecLine({})).toBe("");
  });
});

describe("waveform and transport", () => {
  it("max-pools peaks to the bar count", () => {
    expect(resamplePeaks([0.1, 0.9, 0.2, 0.4], 2)).toEqual([0.9, 0.4]);
    expect(resamplePeaks([0.5], 3)).toEqual([0.5, 0.5, 0.5]);
    expect(resamplePeaks([], 4)).toEqual([]);
    expect(resamplePeaks([0.3, 0.7], 0)).toEqual([]);
  });

  it("clamps seek fractions and volume", () => {
    expect(seekFraction(150, 100, 200)).toBe(0.25);
    expect(seekFraction(50, 100, 200)).toBe(0);
    expect(seekFraction(400, 100, 200)).toBe(1);
    expect(seekFraction(10, 0, 0)).toBe(0);
    expect(clampVolume(1.4)).toBe(1);
    expect(clampVolume(-0.2)).toBe(0);
    expect(clampVolume(Number.NaN)).toBe(1);
  });

  it("maps the player keys", () => {
    expect(audioKeyAction(" ", false)).toBe("toggle");
    expect(audioKeyAction("k", false)).toBe("toggle");
    expect(audioKeyAction("j", false)).toBe("back");
    expect(audioKeyAction("l", false)).toBe("forward");
    expect(audioKeyAction("L", true)).toBe("loop");
    expect(audioKeyAction("m", false)).toBe("mute");
    expect(audioKeyAction("ArrowUp", false)).toBe("louder");
    expect(audioKeyAction("ArrowDown", false)).toBe("quieter");
    expect(audioKeyAction("ArrowLeft", false)).toBeNull();
    expect(audioKeyAction("3", false)).toBeNull();
  });
});

describe("audio types", () => {
  it("accepts audio as a media kind with its counts", () => {
    const kind: MediaKind = "audio";
    const item: Pick<Media, "kind" | "artist" | "sample_rate"> = { kind, artist: "Field", sample_rate: 48000 };
    const summary: Pick<LibrarySummary, "audio" | "videos"> = { audio: 2, videos: 1 };
    expect(item.kind).toBe("audio");
    expect(summary.audio).toBe(2);
  });
});
