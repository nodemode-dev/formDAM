import { api, fileUrl } from "../../engine/api.js";
import { formatDuration } from "../../engine/format.js";
import { patchMedia, state as store } from "../../engine/store.js";
import type { Media } from "../../engine/types.js";
import { h } from "../dom.js";
import { setText } from "../keyed.js";
import { toast } from "../toast.js";
import { createAudioPlayer } from "./audioplayer.js";

let trimming = false;

export function isTrimming(): boolean {
  return trimming;
}

function trimSurface(item: Media): { el: HTMLElement; media: HTMLMediaElement; dispose: () => void } {
  if (item.kind === "audio") {
    const player = createAudioPlayer(item, false);
    player.el.classList.add("trim-audio");
    return { el: player.el, media: player.audio, dispose: player.dispose };
  }
  const video = h("video", { src: fileUrl(item.id), controls: true, playsinline: true, class: "trim-video" }) as HTMLVideoElement;
  return {
    el: video,
    media: video,
    dispose: () => {
      video.pause();
      video.removeAttribute("src");
      video.load();
    },
  };
}

export function openTrim(item: Media): void {
  trimming = true;
  document.querySelectorAll("audio, video").forEach((playing) => (playing as HTMLMediaElement).pause());
  const surface = trimSurface(item);
  const media = surface.media;
  const inRange = h("input", { type: "range", min: "0", max: "1000", value: "0", class: "ed-range" }) as HTMLInputElement;
  const outRange = h("input", { type: "range", min: "0", max: "1000", value: "1000", class: "ed-range" }) as HTMLInputElement;
  const inVal = h("span", { class: "ed-val" }, "0:00");
  const outVal = h("span", { class: "ed-val" }, "0:00");
  let duration = item.duration ?? 0;
  const t = (r: HTMLInputElement) => (Number(r.value) / 1000) * duration;
  const sync = () => {
    setText(inVal, formatDuration(t(inRange)));
    setText(outVal, formatDuration(t(outRange)));
  };
  media.addEventListener("loadedmetadata", () => {
    duration = media.duration || duration;
    if (item.trim_in) inRange.value = String(Math.round((item.trim_in / duration) * 1000));
    if (item.trim_out) outRange.value = String(Math.round((item.trim_out / duration) * 1000));
    sync();
  });
  for (const [r, isIn] of [[inRange, true], [outRange, false]] as const) {
    r.addEventListener("input", () => {
      if (Number(inRange.value) >= Number(outRange.value) - 5) r.value = isIn ? String(Number(outRange.value) - 5) : String(Number(inRange.value) + 5);
      media.currentTime = t(r);
      sync();
    });
  }
  const loud = h("input", { type: "checkbox" }) as HTMLInputElement;
  const loudRow = h("label", { class: "field-check" }, loud, "Normalise loudness in the new clip");
  const cancel = h("button", { class: "btn", type: "button" }, "Cancel");
  const reset = h("button", { class: "btn", type: "button" }, "Reset Trim");
  const asNew = h("button", { class: "btn", type: "button" }, "Save as New Clip");
  const done = h("button", { class: "btn primary", type: "button" }, "Done");
  const rows = h("div", { class: "trim-rows glass-panel" }, h("label", { class: "ed-row" }, h("span", { class: "ed-label" }, "Start"), inVal, inRange),
    h("label", { class: "ed-row" }, h("span", { class: "ed-label" }, "End"), outVal, outRange));
  if (item.kind === "audio") rows.append(loudRow);
  const root = h("div", { class: "editor" },
    h("div", { class: "ed-top" }, cancel, h("span", { class: "head-spacer" }), h("span", { class: "ed-title" }, `Trim ${item.name}`), h("span", { class: "head-spacer" }), reset, asNew, done),
    h("div", { class: "trim-main" }, surface.el, rows));
  document.body.append(root);
  requestAnimationFrame(() => root.classList.add("open"));
  const escape = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.stopPropagation();
    event.preventDefault();
    close();
  };
  window.addEventListener("keydown", escape, true);
  const close = () => {
    trimming = false;
    surface.dispose();
    window.removeEventListener("keydown", escape, true);
    root.classList.remove("open");
    setTimeout(() => root.remove(), 180);
  };
  const save = async (): Promise<boolean> => {
    const tin = t(inRange);
    const tout = t(outRange);
    const body = { trim_in: tin > 0.05 ? tin : null, trim_out: tout < duration - 0.05 ? tout : null };
    await api(`/media/${item.id}/trim`, { method: "POST", body: JSON.stringify(body) });
    patchMedia([item.id], body as Partial<Media>);
    return Boolean(body.trim_in || body.trim_out);
  };
  cancel.addEventListener("click", close);
  reset.addEventListener("click", () => { inRange.value = "0"; outRange.value = "1000"; sync(); });
  done.addEventListener("click", async () => {
    try {
      await save();
      toast("Trim saved");
      close();
    } catch (err) {
      toast(String((err as Error).message), "error");
    }
  });
  asNew.addEventListener("click", async () => {
    if (!(await save())) { toast("Move the start or end first"); return; }
    try {
      const query = item.kind === "audio" && loud.checked ? "?normalise=true" : "";
      await api<{ id: number }>(`/media/${item.id}/trim/export${query}`, { method: "POST" });
      toast("Saved the trimmed clip as a new item");
      close();
    } catch (err) {
      toast(String((err as Error).message), "error");
    }
  });
}

export function honorTrim(media: HTMLMediaElement, id: number): void {
  const item = store.byId.get(id);
  if (!item || (!item.trim_in && !item.trim_out)) return;
  media.addEventListener("loadedmetadata", () => { if (item.trim_in) media.currentTime = item.trim_in; }, { once: true });
  media.addEventListener("timeupdate", () => {
    if (item.trim_out && media.currentTime >= item.trim_out) {
      if (media.loop) {
        media.currentTime = item.trim_in ?? 0;
        return;
      }
      media.pause();
      media.currentTime = item.trim_in ?? 0;
    }
  });
}
