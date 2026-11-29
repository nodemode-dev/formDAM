import { api, fileUrl, thumbUrl } from "../../engine/api.js";
import { type AudioKeyAction, audioKeyAction, audioSpecLine, clampVolume, resamplePeaks, seekFraction } from "../../engine/audiofmt.js";
import { formatDuration } from "../../engine/format.js";
import { prefGet, prefSet } from "../../engine/prefstore.js";
import type { Media } from "../../engine/types.js";
import { h } from "../dom.js";
import { iconInto, iconEl } from "../icons.js";

export interface AudioPlayer {
  el: HTMLElement;
  audio: HTMLAudioElement;
  key: (event: KeyboardEvent) => boolean;
  dispose: () => void;
}

const SEEK_STEP = 5;
const VOLUME_STEP = 0.1;
const BAR_STRIDE = 3;

function listenUrl(id: number): string {
  return `/api/media/${id}/listen`;
}

function cssColor(el: HTMLElement, name: string, fallback: string): string {
  return getComputedStyle(el).getPropertyValue(name).trim() || fallback;
}

export function createAudioPlayer(item: Media, autoplay = true): AudioPlayer {
  const audio = h("audio", { src: fileUrl(item.id), preload: "metadata" }) as HTMLAudioElement;
  audio.autoplay = autoplay;
  audio.volume = clampVolume(prefGet<number>("audioVolume", 1));
  let fellBack = false;
  audio.addEventListener("error", () => {
    if (fellBack) return;
    fellBack = true;
    audio.src = listenUrl(item.id);
    if (autoplay) void audio.play().catch(() => undefined);
  });

  const canvas = h("canvas", { class: "wave-canvas", "aria-hidden": "true" }) as HTMLCanvasElement;
  const wave = h("div", { class: "wave-track", role: "slider", tabindex: "0", "aria-label": "Seek", "aria-valuemin": "0", "aria-valuemax": "100" }, canvas);
  const cover = h("img", { class: "audio-cover", alt: "", src: thumbUrl(item.id, 768), draggable: "false" });
  const title = h("div", { class: "audio-title" }, item.title || item.name);
  const sub = h("div", { class: "audio-sub" }, [item.artist, item.album_title].filter(Boolean).join(" · "));
  const spec = h("div", { class: "audio-spec" }, audioSpecLine(item));
  const playBtn = h("button", { class: "icon-btn audio-play", type: "button", "aria-label": "Play (Space)" }, iconEl("play")) as HTMLButtonElement;
  const loopBtn = h("button", { class: "icon-btn", type: "button", "aria-label": "Loop (Shift+L)", "aria-pressed": "false" }, iconEl("loop")) as HTMLButtonElement;
  const muteBtn = h("button", { class: "icon-btn", type: "button", "aria-label": "Mute (M)" }, iconEl("volume")) as HTMLButtonElement;
  const volume = h("input", { class: "audio-volume", type: "range", min: "0", max: "1", step: "0.01", value: String(audio.volume), "aria-label": "Volume" }) as HTMLInputElement;
  const clock = h("span", { class: "audio-clock" }, `0:00 / ${formatDuration(item.duration ?? 0)}`);
  const controls = h("div", { class: "audio-controls" }, playBtn, clock, h("span", { class: "head-spacer" }), loopBtn, muteBtn, volume);
  const el = h("div", { class: "audio-player glass-panel" },
    h("div", { class: "audio-head" }, cover, h("div", { class: "audio-meta" }, title, sub, spec)), wave, controls);

  let peaks: number[] = [];
  let frame = 0;
  let alive = true;

  const duration = () => (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : item.duration ?? 0);

  function draw(): void {
    frame = 0;
    const width = Math.max(1, wave.clientWidth);
    const height = Math.max(1, wave.clientHeight);
    const ratio = window.devicePixelRatio || 1;
    if (canvas.width !== Math.round(width * ratio)) canvas.width = Math.round(width * ratio);
    if (canvas.height !== Math.round(height * ratio)) canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const played = duration() ? audio.currentTime / duration() : 0;
    const bars = resamplePeaks(peaks.length ? peaks : [0.02], Math.max(1, Math.floor(width / BAR_STRIDE)));
    const middle = height / 2;
    const ahead = cssColor(el, "--wave-ahead", getComputedStyle(el).color);
    const behind = cssColor(el, "--wave-played", getComputedStyle(el).color);
    bars.forEach((value, i) => {
      const x = i * BAR_STRIDE;
      const span = Math.max(1, value * height * 0.46);
      ctx.fillStyle = x / width <= played ? behind : ahead;
      ctx.fillRect(x, middle - span, BAR_STRIDE - 1, span * 2);
    });
    wave.setAttribute("aria-valuenow", String(Math.round(played * 100)));
    const total = formatDuration(duration());
    clock.textContent = `${formatDuration(audio.currentTime)} / ${total}`;
  }

  function redraw(): void {
    if (!frame && alive) frame = requestAnimationFrame(draw);
  }

  function syncButtons(): void {
    iconInto(playBtn, audio.paused ? "play" : "pause");
    playBtn.setAttribute("aria-label", audio.paused ? "Play (Space)" : "Pause (Space)");
    loopBtn.classList.toggle("active", audio.loop);
    loopBtn.setAttribute("aria-pressed", String(audio.loop));
    iconInto(muteBtn, audio.muted || audio.volume === 0 ? "mute" : "volume");
  }

  function toggle(): void {
    if (audio.paused) void audio.play().catch(() => undefined);
    else audio.pause();
  }

  function seekTo(seconds: number): void {
    const total = duration();
    if (!total) return;
    audio.currentTime = Math.min(total, Math.max(0, seconds));
    redraw();
  }

  function setVolume(value: number): void {
    audio.volume = clampVolume(value);
    audio.muted = false;
    volume.value = String(audio.volume);
    prefSet("audioVolume", audio.volume);
    syncButtons();
  }

  function act(action: AudioKeyAction): boolean {
    if (action === null) return false;
    if (action === "toggle") toggle();
    if (action === "back") seekTo(audio.currentTime - SEEK_STEP);
    if (action === "forward") seekTo(audio.currentTime + SEEK_STEP);
    if (action === "loop") audio.loop = !audio.loop;
    if (action === "mute") audio.muted = !audio.muted;
    if (action === "louder") setVolume(audio.volume + VOLUME_STEP);
    if (action === "quieter") setVolume(audio.volume - VOLUME_STEP);
    syncButtons();
    return true;
  }

  wave.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.stopPropagation();
    wave.setPointerCapture(event.pointerId);
    const jump = (ev: PointerEvent) => {
      const rect = wave.getBoundingClientRect();
      seekTo(seekFraction(ev.clientX, rect.left, rect.width) * duration());
    };
    jump(event);
    const move = (ev: PointerEvent) => jump(ev);
    const up = () => {
      wave.removeEventListener("pointermove", move);
      wave.removeEventListener("pointerup", up);
      wave.removeEventListener("pointercancel", up);
    };
    wave.addEventListener("pointermove", move);
    wave.addEventListener("pointerup", up);
    wave.addEventListener("pointercancel", up);
  });
  el.addEventListener("click", (event) => event.stopPropagation());
  playBtn.addEventListener("click", toggle);
  loopBtn.addEventListener("click", () => act("loop"));
  muteBtn.addEventListener("click", () => act("mute"));
  volume.addEventListener("input", () => setVolume(Number(volume.value)));
  volume.addEventListener("keydown", (event) => event.stopPropagation());
  for (const name of ["play", "pause", "volumechange", "ended"]) audio.addEventListener(name, syncButtons);
  for (const name of ["timeupdate", "loadedmetadata", "seeked"]) audio.addEventListener(name, redraw);
  const resize = new ResizeObserver(redraw);
  resize.observe(wave);

  void api<{ peaks: number[] }>(`/media/${item.id}/waveform?n=1200`).then((res) => {
    peaks = res.peaks ?? [];
    redraw();
  }).catch(() => {
    el.classList.add("no-wave");
  });
  if (!item.has_cover) cover.classList.add("is-wave");
  syncButtons();
  el.append(audio);

  return {
    el,
    audio,
    key: (event) => {
      if (event.metaKey || event.ctrlKey || event.altKey) return false;
      if (document.querySelector(".modal-backdrop, .editor.open")) return false;
      const target = event.target as HTMLElement | null;
      if (target && target.closest("input, textarea, select, [contenteditable=\"true\"]")) return false;
      const handled = act(audioKeyAction(event.key, event.shiftKey));
      if (handled) event.preventDefault();
      return handled;
    },
    dispose: () => {
      alive = false;
      if (frame) cancelAnimationFrame(frame);
      resize.disconnect();
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
    },
  };
}
