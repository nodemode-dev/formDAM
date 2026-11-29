import { api, fileUrl, thumbUrl } from "../../engine/api.js";
import { clockLabel, swatchesOf } from "../../engine/assetkinds.js";
import type { Media } from "../../engine/types.js";
import { h } from "../dom.js";
import { assetBody } from "./assetview.js";

const SAMPLE = "The quick brown fox jumps over the lazy dog";

function fontBody(item: Media, signal: AbortSignal): HTMLElement {
  const family = `dam-font-${item.id}`;
  const input = h("input", { class: "asset-input", type: "text", value: SAMPLE, "aria-label": "Sample text" }) as HTMLInputElement;
  const sizes = [48, 32, 20, 14];
  const lines = sizes.map((px) => h("div", { class: "font-line", style: `font-family: "${family}"; font-size: ${px}px` }, SAMPLE));
  const box = h("div", { class: "asset-font" }, input, ...lines);
  input.addEventListener("input", () => lines.forEach((line) => { line.textContent = input.value || SAMPLE; }), { signal });
  const face = new FontFace(family, `url(${fileUrl(item.id)})`);
  face.load().then((loaded) => {
    if (!signal.aborted) document.fonts.add(loaded);
  }).catch(() => box.replaceChildren(h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768) })));
  signal.addEventListener("abort", () => document.fonts.delete(face));
  return box;
}

function paletteBody(item: Media): HTMLElement {
  const cells = swatchesOf(item.asset ?? {}).map((s) =>
    h("div", { class: "swatch", title: `${s.name} ${s.hex}` },
      h("span", { class: "swatch-chip", style: `background: ${s.hex}` }),
      h("span", { class: "swatch-name" }, s.name || s.hex),
      h("span", { class: "swatch-hex" }, s.hex.toUpperCase())));
  return h("div", { class: "asset-swatches" }, ...cells);
}

function captionBody(item: Media, signal: AbortSignal): HTMLElement {
  const listBox = h("div", { class: "asset-cues" }, h("div", { class: "asset-sub" }, "Loading cues..."));
  void api<{ cues: Array<{ start: number; end: number; text: string }> }>(`/media/${item.id}/cues`).then((body) => {
    if (signal.aborted) return;
    listBox.replaceChildren(...body.cues.slice(0, 2000).map((cue) =>
      h("div", { class: "cue" }, h("span", { class: "cue-at" }, `${clockLabel(cue.start)} to ${clockLabel(cue.end)}`),
        h("span", { class: "cue-text" }, cue.text))));
  }).catch(() => listBox.replaceChildren(h("div", { class: "asset-sub" }, "The cues could not be read")));
  return listBox;
}

function lottieBody(item: Media, signal: AbortSignal): HTMLElement {
  const stage = h("div", { class: "asset-lottie" });
  void Promise.all([
    import("lottie-web/build/player/lottie_light"),
    api<Record<string, unknown>>(`/media/${item.id}/lottie`),
  ]).then(([mod, data]) => {
    if (signal.aborted) return;
    const anim = mod.default.loadAnimation({ container: stage, renderer: "svg", loop: true, autoplay: true, animationData: data });
    signal.addEventListener("abort", () => anim.destroy());
  }).catch(() => stage.replaceChildren(h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768) })));
  return stage;
}

export function registerAssetBodies(): void {
  assetBody("resource:font", fontBody);
  assetBody("resource:palette", paletteBody);
  assetBody("resource:caption", captionBody);
  assetBody("resource:lottie", lottieBody);
}
