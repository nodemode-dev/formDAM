import { formFactor } from "./commands.js";

export interface AndroidBridge {
  termuxProbe(token: string): void;
  termuxAllow(token: string): void;
  termuxStart(token: string, id: string): void;
  save(token: string, url: string, name: string, mime: string): void;
}

export interface TermuxState {
  installed: boolean;
  permitted: boolean;
  answered: boolean;
  agents: Array<{ id: string; program: string; label: string }>;
  steps: string[];
  note: string;
}

const waiting = new Map<string, (value: string) => void>();
let next = 0;

export function onAndroid(): boolean {
  return formFactor() !== null;
}

export function bridge(): AndroidBridge | null {
  const found = (window as unknown as { FormdamAndroid?: AndroidBridge }).FormdamAndroid;
  return onAndroid() && found ? found : null;
}

export function ask(send: (token: string) => void): Promise<string> {
  const token = `t${Date.now().toString(36)}${(next++).toString(36)}`;
  return new Promise((done) => {
    waiting.set(token, done);
    send(token);
  });
}

export async function termux(): Promise<TermuxState> {
  const b = bridge();
  if (!b) return { installed: false, permitted: false, answered: false, agents: [], steps: [], note: "This window is not inside the formDAM app for Android." };
  const text = await ask((token) => b.termuxProbe(token));
  try {
    return JSON.parse(text) as TermuxState;
  } catch {
    return { installed: true, permitted: true, answered: false, agents: [], steps: [], note: "Termux did not answer." };
  }
}

export function startAndroid(open: (paths: readonly string[]) => void): void {
  if (!onAndroid()) return;
  const holder = window as unknown as { __formdamAndroidDone?: (token: string, value: string) => void; __formdamOpen?: (paths: unknown) => void };
  holder.__formdamAndroidDone = (token, value) => {
    const done = waiting.get(token);
    waiting.delete(token);
    done?.(value);
  };
  holder.__formdamOpen = (paths) => {
    if (Array.isArray(paths)) open(paths.filter((p): p is string => typeof p === "string"));
  };
  window.addEventListener("form-platform", () => {
    const form = formFactor();
    if (form) document.documentElement.setAttribute("data-form", form);
  });
}
