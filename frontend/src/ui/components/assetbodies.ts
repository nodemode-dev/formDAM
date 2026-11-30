import { api, fileUrl, thumbUrl } from "../../engine/api.js";
import { clockLabel, rotatePoint, swatchesOf } from "../../engine/assetkinds.js";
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
  void api<{ cues: Array<{ start: number; end: number; text: string }> }>(`/media/${item.id}/cues`, { signal }).then((body) => {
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
    api<Record<string, unknown>>(`/media/${item.id}/lottie`, { signal }),
  ]).then(([mod, data]) => {
    if (signal.aborted) return;
    const anim = mod.default.loadAnimation({ container: stage, renderer: "svg", loop: true, autoplay: true, animationData: data });
    signal.addEventListener("abort", () => anim.destroy());
  }).catch(() => stage.replaceChildren(h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768) })));
  return stage;
}

function pdfBody(item: Media, signal: AbortSignal): HTMLElement {
  const total = Math.max(1, item.pages ?? 1);
  let index = 0;
  const img = h("img", { class: "asset-preview", alt: item.name, draggable: "false" }) as HTMLImageElement;
  const label = h("span", { class: "asset-sub" });
  const prev = h("button", { class: "btn", type: "button", "aria-label": "Previous page" }, "Previous") as HTMLButtonElement;
  const next = h("button", { class: "btn", type: "button", "aria-label": "Next page" }, "Next") as HTMLButtonElement;
  const show = (to: number) => {
    index = Math.min(total - 1, Math.max(0, to));
    img.src = `/api/media/${item.id}/page/${index}?w=1536`;
    label.textContent = `Page ${index + 1} of ${total}`;
    prev.disabled = index === 0;
    next.disabled = index >= total - 1;
  };
  prev.addEventListener("click", () => show(index - 1), { signal });
  next.addEventListener("click", () => show(index + 1), { signal });
  img.addEventListener("error", () => { img.src = thumbUrl(item.id, 768); }, { once: true, signal });
  show(0);
  return h("div", { class: "asset-pages" }, img, h("div", { class: "asset-pager" }, prev, label, next));
}

function excerptBody(item: Media): HTMLElement {
  const text = (item as Media & { ocr_text?: string | null }).ocr_text ?? "";
  const preview = h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768), draggable: "false" });
  return text ? h("div", { class: "asset-doc" }, preview, h("div", { class: "asset-excerpt" }, text)) : preview;
}

interface ViewerMesh { positions: number[]; indices: number[]; points: boolean }

interface MeshInk { ground: string; face: [number, number, number] }

function rgbOf(ctx: CanvasRenderingContext2D, color: string): [number, number, number] {
  ctx.fillStyle = color;
  const value = String(ctx.fillStyle);
  if (value.startsWith("#") && value.length === 7) {
    return [parseInt(value.slice(1, 3), 16), parseInt(value.slice(3, 5), 16), parseInt(value.slice(5, 7), 16)];
  }
  const parts = value.match(/[\d.]+/g) ?? ["214", "204", "186"];
  return [Number(parts[0]), Number(parts[1]), Number(parts[2])];
}

function meshInk(canvas: HTMLCanvasElement, ctx: CanvasRenderingContext2D): MeshInk {
  const style = getComputedStyle(canvas);
  const ground = style.getPropertyValue("--glass-bg-2").trim() || style.backgroundColor;
  return { ground, face: rgbOf(ctx, style.getPropertyValue("--text").trim() || style.color) };
}

function drawMesh(canvas: HTMLCanvasElement, mesh: ViewerMesh, yaw: number, pitch: number, ink: MeshInk): void {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const w = canvas.width, hgt = canvas.height, scale = Math.min(w, hgt) * 0.8;
  const [fr, fg, fb] = ink.face;
  ctx.clearRect(0, 0, w, hgt);
  ctx.fillStyle = ink.ground;
  ctx.fillRect(0, 0, w, hgt);
  const p = mesh.positions;
  const proj: Array<[number, number, number]> = [];
  for (let i = 0; i < p.length; i += 3) proj.push(rotatePoint(p[i], p[i + 1], p[i + 2], yaw, pitch));
  const sx = (v: [number, number, number]) => w / 2 + v[0] * scale;
  const sy = (v: [number, number, number]) => hgt / 2 - v[1] * scale;
  if (mesh.points || mesh.indices.length === 0) {
    ctx.fillStyle = `rgb(${fr}, ${fg}, ${fb})`;
    for (const v of proj) ctx.fillRect(sx(v), sy(v), 1.5, 1.5);
    return;
  }
  const tris: Array<[number, number, number, number]> = [];
  for (let i = 0; i + 2 < mesh.indices.length; i += 3) {
    const a = mesh.indices[i], b = mesh.indices[i + 1], c = mesh.indices[i + 2];
    tris.push([a, b, c, (proj[a][2] + proj[b][2] + proj[c][2]) / 3]);
  }
  tris.sort((m, n) => m[3] - n[3]);
  for (const [a, b, c] of tris) {
    const A = proj[a], B = proj[b], C = proj[c];
    const ux = B[0] - A[0], uy = B[1] - A[1], uz = B[2] - A[2];
    const vx = C[0] - A[0], vy = C[1] - A[1], vz = C[2] - A[2];
    const nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    const len = Math.hypot(nx, ny, nz) || 1;
    const shade = 0.28 + 0.72 * Math.abs((nx * 0.35 + ny * 0.55 + nz * 0.76) / len);
    ctx.fillStyle = `rgb(${Math.round(fr * shade)}, ${Math.round(fg * shade)}, ${Math.round(fb * shade)})`;
    ctx.beginPath();
    ctx.moveTo(sx(A), sy(A));
    ctx.lineTo(sx(B), sy(B));
    ctx.lineTo(sx(C), sy(C));
    ctx.closePath();
    ctx.fill();
  }
}

function modelBody(item: Media, signal: AbortSignal): HTMLElement {
  const canvas = h("canvas", { class: "asset-turntable", width: "960", height: "640", "aria-label": "Turntable: drag to turn" }) as HTMLCanvasElement;
  const still = h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768), draggable: "false" });
  const box = h("div", { class: "asset-model" }, still);
  let yaw = 0.62, pitch = 0.42, spinning = true, frame = 0;
  void api<ViewerMesh>(`/media/${item.id}/mesh`, { signal }).then((mesh) => {
    if (signal.aborted) return;
    box.replaceChildren(canvas);
    const ctx = canvas.getContext("2d");
    const ink = ctx ? meshInk(canvas, ctx) : { ground: "transparent", face: [214, 204, 186] as [number, number, number] };
    const tick = () => {
      if (signal.aborted) return;
      if (spinning) yaw += 0.01;
      drawMesh(canvas, mesh, yaw, pitch, ink);
      frame = requestAnimationFrame(tick);
    };
    tick();
    canvas.addEventListener("pointerdown", (event) => {
      spinning = false;
      const startX = event.clientX, startY = event.clientY, y0 = yaw, p0 = pitch;
      canvas.setPointerCapture(event.pointerId);
      const move = (ev: PointerEvent) => {
        yaw = y0 + (ev.clientX - startX) / 150;
        pitch = Math.max(-1.5, Math.min(1.5, p0 + (ev.clientY - startY) / 150));
      };
      const end = () => {
        canvas.removeEventListener("pointermove", move);
        canvas.removeEventListener("pointerup", end);
        canvas.removeEventListener("pointercancel", end);
      };
      canvas.addEventListener("pointermove", move, { signal });
      canvas.addEventListener("pointerup", end, { signal });
      canvas.addEventListener("pointercancel", end, { signal });
    }, { signal });
    canvas.addEventListener("dblclick", () => { spinning = !spinning; }, { signal });
  }).catch(() => undefined);
  signal.addEventListener("abort", () => cancelAnimationFrame(frame));
  return box;
}

export function registerAssetBodies(): void {
  assetBody("model", modelBody);
  assetBody("document:pdf", pdfBody);
  assetBody("document", excerptBody);
  assetBody("resource:font", fontBody);
  assetBody("resource:palette", paletteBody);
  assetBody("resource:caption", captionBody);
  assetBody("resource:lottie", lottieBody);
}
