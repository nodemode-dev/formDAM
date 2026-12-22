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
let from: HTMLElement | null = null;
let release: () => void = () => undefined;

export function contextMenuOpen(): boolean {
  return current !== null;
}

/** Closes the menu; when the keyboard was in it, the focus goes back to where it came from. */
export function closeContextMenu(): void {
  if (!current) return;
  const inside = current.contains(document.activeElement);
  current.remove();
  current = null;
  release();
  if (inside && from?.isConnected) from.focus();
}

export interface MenuKeys {
  /** Opened from the keyboard: the first row takes the focus. */
  first?: boolean;
  /** Left and Right in a title bar menu: open the one beside it. */
  across?: (by: number) => void;
  closed?: () => void;
}

export function openContextMenu(x: number, y: number, entries: CtxEntry[], extraClass = "", keys: MenuKeys = {}): void {
  const was = document.activeElement;
  if (was instanceof HTMLElement && was !== document.body && !current?.contains(was)) from = was;
  else if (!current) from = null;
  current?.remove();
  current = null;
  release();
  const list = h("div", { class: "ctx-menu-list" });
  const more = h("div", { class: "ctx-menu-more", "aria-hidden": "true" });
  more.innerHTML = MORE_SVG;
  const menu = h("div", { class: `ctx-menu pop-surface${extraClass ? ` ${extraClass}` : ""}`, role: "menu" }, list, more);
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
    const item = h("button", { class: `ctx-item${entry.danger ? " danger" : ""}${entry.selected ? " selected" : ""}`, type: "button", role: "menuitem", disabled: !!entry.disabled },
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

  const rows = [...list.querySelectorAll<HTMLButtonElement>(".ctx-item:not(:disabled)")];
  let word = "";
  let typed = 0;
  const press = (event: KeyboardEvent): void => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const at = rows.indexOf(document.activeElement as HTMLButtonElement);
    const go = (index: number): void => rows[(index + rows.length) % rows.length]?.focus();
    if (event.key === "Escape" || event.key === "Tab") closeContextMenu();
    else if (event.key === "ArrowDown") go(at + 1);
    else if (event.key === "ArrowUp") go(at < 0 ? -1 : at - 1);
    else if (event.key === "Home") go(0);
    else if (event.key === "End") go(-1);
    else if (event.key === "ArrowRight" && keys.across) keys.across(1);
    else if (event.key === "ArrowLeft" && keys.across) keys.across(-1);
    else if ((event.key === "Enter" || event.key === " ") && at >= 0) rows[at].click();
    else if (event.key.length === 1 && /\S/.test(event.key)) {
      const now = performance.now();
      word = now - typed < 700 ? word + event.key.toLowerCase() : event.key.toLowerCase();
      typed = now;
      const start = word.length === 1 ? at + 1 : Math.max(0, at);
      rows.map((_, k) => rows[(start + k) % rows.length]).find((row) => (row.textContent ?? "").trim().toLowerCase().startsWith(word))?.focus();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  };
  const dismiss = (event: Event): void => {
    if (event instanceof PointerEvent && menu.contains(event.target as Node)) return;
    closeContextMenu();
  };
  window.addEventListener("pointerdown", dismiss, true);
  window.addEventListener("keydown", press, true);
  window.addEventListener("blur", dismiss);
  window.addEventListener("resize", dismiss);
  release = () => {
    release = () => undefined;
    window.removeEventListener("pointerdown", dismiss, true);
    window.removeEventListener("keydown", press, true);
    window.removeEventListener("blur", dismiss);
    window.removeEventListener("resize", dismiss);
    keys.closed?.();
  };
  if (keys.first) rows[0]?.focus();
}
