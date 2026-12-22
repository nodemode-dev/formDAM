import { api } from "../engine/api.js";
import { checked, enabled, menusFor, run, shortcutText, type ShownMenu } from "../engine/commands.js";
import { contextMenuOpen, openContextMenu, type CtxEntry } from "./contextmenu.js";
import { h } from "./dom.js";
import { iconEl } from "./icons.js";
import { toast } from "./toast.js";

type WindowAction = "minimize" | "maximize" | "close" | "drag" | "quit";

export function windowAction(action: WindowAction): void {
  void api("/system/window", { method: "POST", body: JSON.stringify({ action }) })
    .catch((err: Error) => toast(err.message, "error"));
}

function entries(menu: ShownMenu): CtxEntry[] {
  return menu.items.map((item) => {
    if (item === "sep") return "sep";
    const id = item.id as string;
    const on = item.check ? checked(id) : false;
    return {
      label: item.label ?? id,
      hint: shortcutText(item.accel),
      disabled: !enabled(id),
      selected: on,
      icon: item.check ? (on ? "check" : undefined) : undefined,
      action: () => void run(id),
    };
  });
}

/** Alt or F10 reaches the menus, Alt and a letter opens one, and the arrows move along them. */
function barKeys(menus: ShownMenu[], buttons: Map<string, HTMLElement>, open: (menu: ShownMenu) => void): void {
  let alone = false;
  let back: HTMLElement | null = null;
  const root = document.documentElement;
  const seen = new Set<string>();
  const letters = menus.map((menu) => {
    const letter = menu.label.charAt(0).toLowerCase();
    const own = seen.has(letter) ? "" : letter;
    seen.add(letter);
    buttons.get(menu.id)!.toggleAttribute("data-letter", own !== "");
    return own;
  });
  const list = menus.map((menu) => buttons.get(menu.id)!);
  const blocked = (): boolean => contextMenuOpen() || !!document.querySelector(".modal-backdrop, .editor, .slideshow, .compare");
  const enter = (): void => {
    const now = document.activeElement;
    if (now instanceof HTMLElement && now !== document.body && !list.includes(now)) back = now;
    list[0].focus();
  };
  window.addEventListener("pointerdown", () => { alone = false; back = null; }, true);
  window.addEventListener("blur", () => { alone = false; root.classList.remove("shows-letters"); });
  document.addEventListener("keyup", (event) => {
    if (event.key !== "Alt") return;
    root.classList.remove("shows-letters");
    if (!alone || blocked()) return;
    alone = false;
    event.preventDefault();
    enter();
  }, true);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Alt") {
      alone = !event.repeat && !event.ctrlKey && !event.metaKey && !event.shiftKey && !blocked();
      root.classList.toggle("shows-letters", alone);
      return;
    }
    alone = false;
    if (event.ctrlKey || event.metaKey || event.shiftKey || blocked()) return;
    const at = list.indexOf(document.activeElement as HTMLElement);
    if (event.altKey) {
      const hit = letters.indexOf(event.code.replace("Key", "").toLowerCase());
      if (hit < 0 || !/^Key[A-Z]$/.test(event.code)) return;
      open(menus[hit]);
    } else if (event.key === "F10") open(menus[0]);
    else if (at < 0) return;
    else if (event.key === "ArrowRight") list[(at + 1) % list.length].focus();
    else if (event.key === "ArrowLeft") list[(at - 1 + list.length) % list.length].focus();
    else if (event.key === "Home") list[0].focus();
    else if (event.key === "End") list[list.length - 1].focus();
    else if (["ArrowDown", "ArrowUp", "Enter", " "].includes(event.key)) open(menus[at]);
    else if (event.key === "Escape") {
      if (back?.isConnected) back.focus();
      else list[at].blur();
      back = null;
    } else return;
    event.preventDefault();
    event.stopPropagation();
  }, true);
}

export function mountChrome(): void {
  const mode = document.documentElement.dataset.chrome;
  if (mode !== "own" && mode !== "row") return;
  const nav = h("nav", { class: "chrome-menus", "aria-label": "Menus" });
  const bar = h("header", { class: "chrome" });
  let openId: string | null = null;
  let swallow = false;
  const buttons = new Map<string, HTMLElement>();

  const menus = menusFor();
  const mark = (): void => {
    for (const [id, btn] of buttons) {
      const on = id === openId && contextMenuOpen();
      btn.classList.toggle("open", on);
      btn.setAttribute("aria-expanded", String(on));
    }
  };
  const show = (menu: ShownMenu, btn: HTMLElement, first = false): void => {
    const rect = btn.getBoundingClientRect();
    openContextMenu(rect.left, rect.bottom + 2, entries(menu), "from-chrome", {
      first,
      across: (by) => {
        const next = menus[(menus.indexOf(menu) + by + menus.length) % menus.length];
        show(next, buttons.get(next.id)!, true);
      },
      closed: () => requestAnimationFrame(() => {
        if (!contextMenuOpen()) openId = null;
        mark();
      }),
    });
    openId = menu.id;
    mark();
  };
  for (const menu of menus) {
    const btn = h("button", { class: "chrome-menu", type: "button", "aria-haspopup": "menu", "aria-expanded": "false" }, menu.label);
    buttons.set(menu.id, btn);
    btn.addEventListener("pointerdown", (event) => {
      swallow = btn.classList.contains("open") || event.pointerType === "mouse";
      if (event.button !== 0 || event.pointerType !== "mouse" || btn.classList.contains("open")) return;
      event.preventDefault();
      show(menu, btn);
    });
    btn.addEventListener("click", (event) => {
      if (swallow && event.detail > 0) {
        swallow = false;
        return;
      }
      swallow = false;
      show(menu, btn, event.detail === 0);
    });
    btn.addEventListener("pointerenter", () => {
      if (openId && openId !== menu.id && contextMenuOpen()) show(menu, btn);
    });
    nav.append(btn);
  }
  window.addEventListener("pointerup", () => requestAnimationFrame(mark));
  barKeys(menus, buttons, (menu) => show(menu, buttons.get(menu.id)!, true));

  if (mode === "own") {
    const title = h("div", { class: "chrome-title", translate: "no" }, "formDAM");
    const control = (name: "winMin" | "winMax" | "winClose", label: string, action: WindowAction): HTMLElement => {
      const btn = h("button", { class: `chrome-ctl${action === "close" ? " close" : ""}`, type: "button", "aria-label": label, title: label }, iconEl(name));
      btn.addEventListener("click", () => windowAction(action));
      return btn;
    };
    bar.append(
      h("img", { class: "chrome-icon", src: "/formDAM-icon.png", alt: "" }),
      nav,
      title,
      h("div", { class: "chrome-ctls" }, control("winMin", "Minimize", "minimize"), control("winMax", "Maximize or restore", "maximize"), control("winClose", "Close", "close")),
    );
    const empty = (target: EventTarget | null): boolean => target === bar || target === title || (target instanceof HTMLElement && target.classList.contains("chrome-icon"));
    bar.addEventListener("pointerdown", (event) => {
      if (event.button === 0 && event.detail < 2 && empty(event.target)) windowAction("drag");
    });
    bar.addEventListener("dblclick", (event) => {
      if (empty(event.target)) windowAction("maximize");
    });
  } else {
    bar.append(nav);
  }
  document.body.prepend(bar);
}
