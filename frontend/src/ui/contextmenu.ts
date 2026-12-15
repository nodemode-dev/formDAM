import { h } from "./dom.js";
import { iconEl, type IconName } from "./icons.js";

export interface CtxItem {
  label: string;
  icon?: IconName;
  danger?: boolean;
  selected?: boolean;
  hint?: string;
  disabled?: boolean;
  action: () => void;
}

export type CtxEntry = CtxItem | "sep";

const MENU_SHARE = 0.75, MENU_PAD = 4;
const menuCap = (top: number): number => Math.max(0, Math.min(Math.floor(window.innerHeight * MENU_SHARE), Math.floor(window.innerHeight - top - MENU_PAD)));
const MORE_SVG = '<svg viewBox="0 0 12 8"><path d="M1.5 1.5 6 6l4.5-4.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';

let current: HTMLElement | null = null;

export function contextMenuOpen(): boolean {
  return current !== null;
}

export function closeContextMenu(): void {
  current?.remove();
  current = null;
}

export function openContextMenu(x: number, y: number, entries: CtxEntry[], extraClass = ""): void {
  closeContextMenu();
  const list = h("div", { class: "ctx-menu-list" });
  const more = h("div", { class: "ctx-menu-more", "aria-hidden": "true" });
  more.innerHTML = MORE_SVG;
  const menu = h("div", { class: `ctx-menu pop-surface${extraClass ? ` ${extraClass}` : ""}` }, list, more);
  const showMore = (instant = false): void => {
    const rest = list.scrollHeight - list.clientHeight - list.scrollTop > 1;
    if (instant) menu.classList.add("no-fade");
    menu.classList.toggle("has-more", rest);
    if (instant) {
      void getComputedStyle(more).opacity;
      menu.classList.remove("no-fade");
    }
  };
  list.addEventListener("scroll", () => showMore(), { passive: true });
  for (const entry of entries) {
    if (entry === "sep") {
      list.append(h("div", { class: "ctx-sep" }));
      continue;
    }
    const item = h("button", { class: `ctx-item${entry.danger ? " danger" : ""}${entry.selected ? " selected" : ""}`, type: "button", disabled: !!entry.disabled },
      entry.icon ? iconEl(entry.icon) : h("span", { style: "width:15px" }),
      entry.label);
    if (entry.hint) item.append(h("span", { class: "ctx-hint" }, entry.hint));
    item.addEventListener("click", () => {
      closeContextMenu();
      entry.action();
    });
    list.append(item);
  }
  menu.style.visibility = "hidden";
  menu.style.maxHeight = `${menuCap(MENU_PAD)}px`;
  document.body.append(menu);
  const rect = menu.getBoundingClientRect();
  menu.style.left = `${Math.max(MENU_PAD, Math.min(x, window.innerWidth - rect.width - 8))}px`;
  menu.style.top = `${Math.max(MENU_PAD, Math.min(y, window.innerHeight - rect.height - 8))}px`;
  showMore(true);
  menu.style.visibility = "";
  current = menu;

  const dismiss = (event: Event) => {
    if (event instanceof KeyboardEvent && event.key !== "Escape") return;
    if (event instanceof PointerEvent && menu.contains(event.target as Node)) return;
    closeContextMenu();
    window.removeEventListener("pointerdown", dismiss, true);
    window.removeEventListener("keydown", dismiss, true);
    window.removeEventListener("blur", dismiss);
    window.removeEventListener("resize", dismiss);
  };
  window.addEventListener("pointerdown", dismiss, true);
  window.addEventListener("keydown", dismiss, true);
  window.addEventListener("blur", dismiss);
  window.addEventListener("resize", dismiss);
}
