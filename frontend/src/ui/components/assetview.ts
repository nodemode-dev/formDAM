import { api, fileUrl, thumbUrl } from "../../engine/api.js";
import { assetFacts, kindIcon, kindLabel, openLabel } from "../../engine/assetkinds.js";
import type { Media } from "../../engine/types.js";
import { h } from "../dom.js";
import { iconEl } from "../icons.js";
import { toast } from "../toast.js";

export interface AssetView {
  el: HTMLElement;
  dispose: () => void;
}

export type AssetBody = (item: Media, signal: AbortSignal) => HTMLElement | null;

const BODIES: Record<string, AssetBody> = {};

export function assetBody(key: string, body: AssetBody): void {
  BODIES[key] = body;
}

async function openInApp(item: Media): Promise<void> {
  try {
    const done = await api<{ app: string; via: string }>(`/media/${item.id}/open-in-app`, { method: "POST" });
    toast(`Opening in ${done.app}`);
  } catch (error) {
    toast(error instanceof Error && error.message ? error.message : "The app could not be opened", "error");
  }
}

function factsTable(item: Media): HTMLElement {
  const rows = assetFacts(item).map(([label, value]) =>
    h("div", { class: "asset-fact" }, h("span", { class: "asset-fact-k" }, label), h("span", { class: "asset-fact-v" }, value)));
  return h("div", { class: "asset-facts" }, ...rows);
}

export function createAssetView(item: Media): AssetView {
  const control = new AbortController();
  const icon = kindIcon(item.kind);
  const actions = h("div", { class: "asset-actions" });
  const open = openLabel(item);
  if (open) {
    const btn = h("button", { class: "btn primary", type: "button" }, iconEl("launch"), open) as HTMLButtonElement;
    btn.addEventListener("click", () => void openInApp(item), { signal: control.signal });
    actions.append(btn);
  }
  actions.append(h("a", { class: "btn", href: fileUrl(item.id), download: item.name }, iconEl("download"), "Download"));
  const body = (BODIES[`${item.kind}:${item.subkind ?? ""}`] ?? BODIES[item.kind])?.(item, control.signal) ?? null;
  const preview = body ?? h("img", { class: "asset-preview", alt: item.name, src: thumbUrl(item.id, 768), draggable: "false" });
  const head = h("div", { class: "asset-head" },
    icon ? h("span", { class: "asset-kind" }, iconEl(icon)) : h("span"),
    h("div", { class: "asset-meta" },
      h("div", { class: "asset-title" }, item.title || item.name),
      h("div", { class: "asset-sub" }, kindLabel(item.kind, item.subkind))));
  const el = h("div", { class: "asset-panel glass-panel" }, head, preview, factsTable(item), actions);
  return { el, dispose: () => control.abort() };
}
