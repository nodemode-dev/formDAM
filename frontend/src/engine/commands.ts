import list from "./commands.json";

export type Plat = "mac" | "linux" | "windows" | "android" | "browser";

export interface CommandItem {
  id?: string;
  label?: string;
  accel?: string;
  native?: string;
  only?: string[];
  check?: boolean;
}

interface MenuDef {
  id: string;
  label: string;
  only?: string[];
  items: CommandItem[];
}

export interface Handler {
  run: () => void;
  enabled?: () => boolean;
  checked?: () => boolean;
}

export interface ShownMenu {
  id: string;
  label: string;
  items: Array<CommandItem | "sep">;
}

const MENUS = (list as { menus: MenuDef[] }).menus;
const handlers = new Map<string, Handler>();
const NOT_FOR_ASSISTANT = new Set(["quit", "close", "minimize", "maximize", "undo", "redo", "cut", "copy", "paste", "select-all", "assistant", "desktop-titlebar"]);

interface ShellInfo { os: "mac" | "linux" | "windows"; chrome: "own" | "row" | "none" }

export function shellInfo(): ShellInfo | null {
  return (window as unknown as { __FORMDAM_SHELL__?: ShellInfo }).__FORMDAM_SHELL__ ?? null;
}

export function formFactor(): "desktop" | "tablet" | "phone" | null {
  const form = (window as unknown as { __FORM_PLATFORM__?: { os: string; form: "desktop" | "tablet" | "phone" } }).__FORM_PLATFORM__;
  return form?.os === "android" ? form.form : null;
}

export function platform(): Plat {
  if (formFactor()) return "android";
  return shellInfo()?.os ?? "browser";
}

function onApple(): boolean {
  return platform() === "mac" || (platform() === "browser" && /Mac|iPhone|iPad/.test(navigator.platform));
}

function shown(only: string[] | undefined, p: Plat): boolean {
  return !only || only.includes(p);
}

export function menusFor(p: Plat = platform()): ShownMenu[] {
  const out: ShownMenu[] = [];
  for (const menu of MENUS) {
    if (!shown(menu.only, p)) continue;
    const items: Array<CommandItem | "sep"> = [];
    for (const item of menu.items) {
      if (!shown(item.only, p)) continue;
      if (item.native === "separator") {
        if (items.length && items[items.length - 1] !== "sep") items.push("sep");
        continue;
      }
      if (item.id) items.push(item);
    }
    while (items[items.length - 1] === "sep") items.pop();
    if (items.length) out.push({ id: menu.id, label: menu.label, items });
  }
  return out;
}

export function register(id: string, handler: Handler): void {
  handlers.set(id, handler);
}

export function enabled(id: string): boolean {
  const handler = handlers.get(id);
  return !!handler && (handler.enabled ? handler.enabled() : true);
}

export function checked(id: string): boolean {
  return handlers.get(id)?.checked?.() ?? false;
}

export function run(id: string): boolean {
  const handler = handlers.get(id);
  if (!handler || (handler.enabled && !handler.enabled())) return false;
  handler.run();
  return true;
}

function find(id: string): CommandItem | undefined {
  for (const menu of MENUS) {
    const hit = menu.items.find((item) => item.id === id);
    if (hit) return hit;
  }
  return undefined;
}

export function label(id: string): string {
  return find(id)?.label ?? id;
}

const KEY_NAMES: Record<string, string> = { "=": "=", "-": "-", ",": ",", "0": "0" };

export function shortcutText(accel: string | undefined): string {
  if (!accel) return "";
  const parts = accel.split("+");
  const key = parts.pop() ?? "";
  const apple = onApple();
  const mods = parts.map((m) => {
    if (m === "CmdOrCtrl") return apple ? "Cmd" : "Ctrl";
    return m;
  });
  return [...mods, KEY_NAMES[key] ?? key.toUpperCase()].join("+");
}

export function matches(event: KeyboardEvent, accel: string): boolean {
  const parts = accel.split("+");
  const key = (parts.pop() ?? "").toLowerCase();
  const wantShift = parts.includes("Shift");
  const wantAlt = parts.includes("Alt");
  const primary = onApple() ? event.metaKey : event.ctrlKey;
  if (!parts.includes("CmdOrCtrl") || !primary || event.altKey !== wantAlt) return false;
  const pressed = event.key.toLowerCase();
  if (key === "=") return pressed === "=" || pressed === "+";
  if (key === "-") return pressed === "-" || pressed === "_";
  if (event.shiftKey !== wantShift) return false;
  return pressed === key || event.code === `Key${key.toUpperCase()}`;
}

export function bindKeys(): void {
  const nativeMenus = platform() === "mac";
  document.addEventListener("keydown", (event) => {
    if (nativeMenus || event.defaultPrevented) return;
    for (const menu of MENUS) {
      for (const item of menu.items) {
        if (!item.id || !item.accel || item.native) continue;
        if (!shown(item.only, platform()) || !shown(menu.only, platform())) continue;
        if (!matches(event, item.accel)) continue;
        if (run(item.id)) {
          event.preventDefault();
          event.stopPropagation();
        }
        return;
      }
    }
  });
  window.addEventListener("dam-menu", (event) => {
    const id = String((event as CustomEvent).detail ?? "");
    if (id) run(id);
  });
}

export function forAssistant(): Array<{ id: string; label: string; menu: string }> {
  const out: Array<{ id: string; label: string; menu: string }> = [];
  for (const menu of menusFor()) {
    for (const item of menu.items) {
      if (item === "sep" || !item.id || NOT_FOR_ASSISTANT.has(item.id) || !enabled(item.id)) continue;
      if (!out.some((seen) => seen.id === item.id)) out.push({ id: item.id, label: item.label ?? item.id, menu: menu.label });
    }
  }
  return out;
}
