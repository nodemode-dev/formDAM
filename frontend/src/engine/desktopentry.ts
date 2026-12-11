import { api } from "./api.js";

export interface DesktopEntryStatus {
  outcome: "none" | "added" | "updated" | "kept" | "off" | "failed";
  appimage: boolean;
  enabled: boolean;
  path: string;
}

let current: DesktopEntryStatus = { outcome: "none", appimage: false, enabled: false, path: "" };

export function desktopEntry(): DesktopEntryStatus {
  return current;
}

export async function loadDesktopEntry(): Promise<DesktopEntryStatus> {
  try {
    current = await api<DesktopEntryStatus>("/system/desktop-entry");
  } catch {
    return current;
  }
  return current;
}

export async function setDesktopEntry(enabled: boolean): Promise<DesktopEntryStatus> {
  current = await api<DesktopEntryStatus>("/system/desktop-entry", { method: "POST", body: JSON.stringify({ enabled }) });
  return current;
}
