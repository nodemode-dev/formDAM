import { h } from "./dom.js";

let host: HTMLElement | null = null;

function ensureHost(): HTMLElement {
  if (!host) {
    host = h("div", { class: "toast-host" });
    document.body.append(host);
  }
  return host;
}

export interface ToastAction {
  label: string;
  run: () => void;
}

export function toast(message: string, tone: "info" | "error" = "info", action?: ToastAction, ms = 3400): void {
  const node = h("div", { class: `toast toast-${tone} pop-surface` }, message);
  const close = () => {
    node.classList.remove("toast-in");
    setTimeout(() => node.remove(), 260);
  };
  if (action) {
    const button = h("button", { class: "btn toast-action", type: "button" }, action.label);
    button.addEventListener("click", () => {
      action.run();
      close();
    });
    node.classList.add("has-action");
    node.append(button);
  }
  ensureHost().append(node);
  requestAnimationFrame(() => node.classList.add("toast-in"));
  setTimeout(close, ms);
}
