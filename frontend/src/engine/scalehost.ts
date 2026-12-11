import { api } from "./api.js";

export interface ScaleHost {
  scale: number;
  shell: boolean;
}

export async function scaleHost(): Promise<ScaleHost> {
  try {
    return await api<ScaleHost>("/system/ui-scale");
  } catch {
    return { scale: 1, shell: false };
  }
}

export async function shellScale(cmd: string, args?: Record<string, unknown>): Promise<unknown> {
  if (cmd === "ui_scale_set") {
    return (await api<{ scale: number }>("/system/ui-scale", { method: "POST", body: JSON.stringify({ scale: args?.scale }) })).scale;
  }
  return (await scaleHost()).scale;
}
