import { api } from "../engine/api.js";
import { checked, enabled, menusFor, run, shortcutText, type ShownMenu } from "../engine/commands.js";
import { closeContextMenu, contextMenuOpen, openContextMenu, type CtxEntry } from "./contextmenu.js";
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

export function mountChrome(): void {
  const mode = document.documentElement.dataset.chrome;
  if (mode !== "own" && mode !== "row") return;
  const nav = h("nav", { class: "chrome-menus", "aria-label": "Menus" });
  const bar = h("header", { class: "chrome" });
  let openId: string | null = null;
  let swallow = false;
  const buttons = new Map<string, HTMLElement>();

  const mark = (): void => {
    for (const [id, btn] of buttons) btn.classList.toggle("open", id === openId && contextMenuOpen());
  };
  const show = (menu: ShownMenu, btn: HTMLElement): void => {
    const rect = btn.getBoundingClientRect();
    openContextMenu(rect.left, rect.bottom + 2, entries(menu), "from-chrome");
    openId = menu.id;
    mark();
  };
  for (const menu of menusFor()) {
    const btn = h("button", { class: "chrome-menu", type: "button", "aria-haspopup": "menu" }, menu.label);
    buttons.set(menu.id, btn);
    btn.addEventListener("pointerdown", () => {
      swallow = openId === menu.id && !contextMenuOpen();
    });
    btn.addEventListener("click", () => {
      if (swallow) {
        swallow = false;
        openId = null;
        mark();
        return;
      }
      show(menu, btn);
    });
    btn.addEventListener("pointerenter", () => {
      if (openId && openId !== menu.id && contextMenuOpen()) show(menu, btn);
    });
    nav.append(btn);
  }
  window.addEventListener("pointerup", () => requestAnimationFrame(mark));
  window.addEventListener("keyup", (event) => {
    if (event.key === "Escape") {
      closeContextMenu();
      mark();
    }
  });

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
