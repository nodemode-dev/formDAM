import { prefGet, prefSet } from "../engine/prefstore.js";
import { h } from "./dom.js";
import { iconEl } from "./icons.js";

const NORMAL = 248, LEAST = 200, MOST = 420, SHUT = 120;

/** The side panel's seam: drag or arrow keys for its width, a tab to hide it and bring it back. Kept by the engine. */
export function mountSidePanel(host: HTMLElement): void {
  const root = document.documentElement;
  if (root.dataset.form === "phone") return;
  const seam = h("div", { class: "side-seam", role: "separator", "aria-orientation": "vertical", tabindex: "0", "aria-valuemin": String(LEAST), "aria-valuemax": String(MOST), "aria-label": "Resize the side panel", title: "Drag to resize, double-click to reset" });
  const hide = h("button", { class: "side-hide", type: "button", title: "Hide the side panel", "aria-label": "Hide the side panel" }, iconEl("back"));
  const show = h("button", { class: "side-show", type: "button", title: "Show the side panel", "aria-label": "Show the side panel" }, iconEl("back"));
  let width = NORMAL;
  let hidden = prefGet<boolean>("sideHidden", false);
  const paint = (): void => {
    root.classList.toggle("side-hidden", hidden);
    root.style.setProperty("--sidebar-w", hidden ? "0px" : `${width}px`);
    seam.setAttribute("aria-valuenow", String(width));
  };
  const size = (value: number): void => { width = Math.round(Math.max(LEAST, Math.min(MOST, value))); paint(); };
  const settled = (): void => { window.dispatchEvent(new Event("resize")); };
  const step = (value: number): void => { size(value); prefSet("sideWidth", width); settled(); };
  const fold = (on: boolean): void => { hidden = on; paint(); prefSet("sideHidden", on); settled(); };

  size(prefGet<number>("sideWidth", NORMAL));
  hide.addEventListener("click", () => { fold(true); show.focus(); });
  show.addEventListener("click", () => { fold(false); hide.focus(); });
  seam.addEventListener("dblclick", () => step(NORMAL));
  seam.addEventListener("keydown", (event) => {
    const by = event.shiftKey ? 32 : 8;
    const next = event.key === "ArrowLeft" ? width - by : event.key === "ArrowRight" ? width + by : event.key === "Home" ? LEAST : event.key === "End" ? MOST : event.key === "Enter" ? NORMAL : null;
    if (next === null) return;
    event.preventDefault();
    event.stopPropagation();
    step(next);
  });
  seam.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    event.preventDefault();
    const from = event.clientX, before = width;
    seam.setPointerCapture(event.pointerId);
    seam.classList.add("dragging");
    const end = (): void => {
      seam.classList.remove("dragging");
      seam.removeEventListener("pointermove", move);
      seam.removeEventListener("pointerup", done);
      seam.removeEventListener("pointercancel", done);
    };
    const move = (next: PointerEvent): void => {
      const wanted = before + next.clientX - from;
      if (wanted < SHUT) { size(before); end(); fold(true); return; }
      size(wanted);
    };
    const done = (): void => { end(); if (width !== before) step(width); };
    seam.addEventListener("pointermove", move);
    seam.addEventListener("pointerup", done);
    seam.addEventListener("pointercancel", done);
  });
  host.append(seam, hide, show);
}
