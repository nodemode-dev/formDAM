import { prefGet, prefSet } from "../engine/prefstore.js";
import { h } from "./dom.js";
import { iconEl } from "./icons.js";

const NS = "http://www.w3.org/2000/svg";

/** The floating rail beside the Settings window, the line that joins them, moving the window by its head, and the keys. */
export function wireSettings(panel: HTMLElement, nav: HTMLElement, close: () => void): { redraw: () => void; opened: () => void } {
  const head = panel.querySelector<HTMLElement>(".modal-head")!;
  const tabs = [...nav.querySelectorAll<HTMLElement>("button")];
  const list = h("div", { class: "settings-tabs", role: "tablist", "aria-orientation": "vertical", "aria-label": "Settings" }, ...tabs);
  const fold = h("button", { class: "settings-fold", type: "button" }, iconEl("back"));
  const svg = document.createElementNS(NS, "svg");
  const shade = svg.appendChild(document.createElementNS(NS, "path"));
  const line = svg.appendChild(document.createElementNS(NS, "path"));
  const port = h("span", { class: "settings-port", "aria-hidden": "true" });
  svg.setAttribute("class", "settings-wire");
  svg.setAttribute("aria-hidden", "true");
  nav.replaceChildren(list, fold);
  nav.classList.add("pop-surface");
  panel.classList.add("settings-wired");
  panel.append(nav, svg, port);

  let offset = { x: 0, y: 0 };
  let drawn = "";
  let queued = 0;
  const draw = (): void => {
    queued = 0;
    const tab = tabs.find((node) => node.classList.contains("active"));
    const box = panel.getBoundingClientRect();
    if (!tab || !box.width || getComputedStyle(port).display === "none") return;
    const scale = box.width / panel.offsetWidth || 1;
    const room = list.getBoundingClientRect();
    let at = tab.getBoundingClientRect();
    if (at.top < room.top || at.bottom > room.bottom) {
      list.scrollTop += (at.top < room.top ? at.top - room.top - 6 : at.bottom - room.bottom + 6) / scale;
      at = tab.getBoundingClientRect();
    }
    const from = Math.round((at.right - box.left) / scale), y = Math.round((at.top + at.height / 2 - box.top) / scale);
    const edge = (nav.getBoundingClientRect().right - box.left) / scale, trunk = Math.round(edge * 0.55);
    const end = Math.round((head.getBoundingClientRect().bottom - box.top) / scale);
    const gap = end - y, r = 10, way = gap > 0 ? 1 : -1;
    const path = Math.abs(gap) < 2 * r
      ? `M ${from} ${y} H ${trunk} V ${end} H -7`
      : `M ${from} ${y} H ${trunk - r} a ${r} ${r} 0 0 ${way > 0 ? 1 : 0} ${r} ${way * r} V ${end - way * r} a ${r} ${r} 0 0 ${way > 0 ? 0 : 1} ${r} ${way * r} H -7`;
    if (path === drawn) return;
    drawn = path;
    shade.setAttribute("d", path);
    line.setAttribute("d", path);
    port.style.transform = `translateY(${end}px)`;
  };
  const redraw = (): void => { if (!queued) queued = requestAnimationFrame(draw); };
  const move = (x: number, y: number): void => {
    const box = panel.getBoundingClientRect();
    const left = box.left - offset.x, top = box.top - offset.y;
    const bar = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--chrome-h")) || 0;
    offset = {
      x: Math.min(Math.max(x, 48 - box.width - left), window.innerWidth - 48 - left),
      y: Math.min(Math.max(y, bar - top), window.innerHeight - 44 - top),
    };
    panel.style.translate = offset.x || offset.y ? `${offset.x}px ${offset.y}px` : "";
  };
  const setFold = (on: boolean): void => {
    nav.classList.toggle("folded", on);
    fold.title = on ? "Expand the rail" : "Collapse the rail";
    fold.setAttribute("aria-label", fold.title);
    fold.setAttribute("aria-expanded", String(!on));
    redraw();
  };
  setFold(prefGet<boolean>("settingsFold", false));
  fold.addEventListener("click", () => {
    const on = !nav.classList.contains("folded");
    setFold(on);
    prefSet("settingsFold", on);
  });
  head.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || (event.target as Element).closest("button, input")) return;
    const start = { ...offset }, x = event.clientX, y = event.clientY;
    head.setPointerCapture(event.pointerId);
    const drag = (next: PointerEvent): void => move(start.x + next.clientX - x, start.y + next.clientY - y);
    const done = (): void => {
      head.removeEventListener("pointermove", drag);
      head.removeEventListener("pointerup", done);
      head.removeEventListener("pointercancel", done);
      prefSet("settingsSpot", offset);
    };
    head.addEventListener("pointermove", drag);
    head.addEventListener("pointerup", done);
    head.addEventListener("pointercancel", done);
  });
  list.addEventListener("scroll", redraw, { passive: true });
  list.addEventListener("keydown", (event) => {
    const at = tabs.indexOf(event.target as HTMLElement);
    const next = event.key === "ArrowDown" ? at + 1 : event.key === "ArrowUp" ? at - 1 : event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : -2;
    if (at < 0 || next === -2) return;
    event.preventDefault();
    const tab = tabs[(next + tabs.length) % tabs.length];
    tab.click();
    tab.focus();
  });
  panel.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); close(); }
    if (event.key === "Tab") {
      const stops = [...panel.querySelectorAll<HTMLElement>("button, input, select, textarea, a[href], summary")].filter((node) => node.offsetParent !== null && node.tabIndex >= 0 && !(node as HTMLButtonElement).disabled);
      const at = stops.indexOf(document.activeElement as HTMLElement);
      if (event.shiftKey ? at <= 0 : at === stops.length - 1) { event.preventDefault(); stops[event.shiftKey ? stops.length - 1 : 0]?.focus(); }
    }
    if (!event.ctrlKey && !event.metaKey) event.stopPropagation();
  });
  const watch = new ResizeObserver(redraw);
  watch.observe(panel);
  const resized = (): void => {
    if (!panel.isConnected) { window.removeEventListener("resize", resized); watch.disconnect(); return; }
    move(offset.x, offset.y);
    redraw();
  };
  window.addEventListener("resize", resized);
  return {
    redraw,
    opened() {
      const spot = prefGet<{ x: number; y: number } | null>("settingsSpot", null);
      if (spot && Number.isFinite(spot.x) && Number.isFinite(spot.y)) move(spot.x, spot.y);
      draw();
    },
  };
}
