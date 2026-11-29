import type { AssetFacts, Media, MediaKind } from "./types.js";

export const FILE_KINDS: readonly MediaKind[] = ["project", "document", "model", "resource", "sequence"];

export type KindIcon = "project" | "doc" | "cube" | "swatch" | "frames";

const KIND_ICONS: Record<string, KindIcon> = {
  project: "project", document: "doc", model: "cube", resource: "swatch", sequence: "frames",
};

const KIND_LABELS: Record<string, string> = {
  project: "Form project", document: "Document", model: "3D model", resource: "Design resource", sequence: "Image sequence",
};

const SUBKIND_LABELS: Record<string, string> = {
  font: "Font", lut: "Colour LUT", caption: "Captions", palette: "Palette", lottie: "Lottie animation",
};

const COUNT_LABELS: Record<string, [string, string]> = {
  pages: ["page", "pages"], frames: ["frame", "frames"], scenes: ["scene", "scenes"], slides: ["slide", "slides"],
  sheets: ["sheet", "sheets"], tracks: ["track", "tracks"], layers: ["layer", "layers"], clips: ["clip", "clips"],
};

export function isFileKind(kind: string | null | undefined): boolean {
  return !!kind && (FILE_KINDS as readonly string[]).includes(kind);
}

export function kindIcon(kind: string): KindIcon | null {
  return KIND_ICONS[kind] ?? null;
}

export function kindLabel(kind: string, subkind?: string | null): string {
  if (kind === "resource" && subkind && SUBKIND_LABELS[subkind]) return SUBKIND_LABELS[subkind];
  return KIND_LABELS[kind] ?? kind;
}

function str(facts: AssetFacts, key: string): string {
  const value = facts[key];
  return typeof value === "string" || typeof value === "number" ? String(value) : "";
}

export function countLine(counts: unknown): string {
  if (!counts || typeof counts !== "object") return "";
  const parts: string[] = [];
  for (const [key, value] of Object.entries(counts as Record<string, unknown>)) {
    if (typeof value !== "number" || !COUNT_LABELS[key]) continue;
    const [one, many] = COUNT_LABELS[key];
    parts.push(`${value} ${value === 1 ? one : many}`);
  }
  return parts.join(" · ");
}

export function appName(item: Pick<Media, "kind" | "app_id" | "asset">): string {
  if (item.kind !== "project") return "";
  return str(item.asset ?? {}, "app_name") || item.app_id || "";
}

export function openLabel(item: Pick<Media, "kind" | "app_id" | "asset">): string {
  const app = appName(item);
  return app ? `Open in ${app}` : "";
}

function stampLabel(value: unknown): string {
  if (typeof value !== "number" || !Number.isFinite(value) || value <= 0) return "";
  return new Date(value * 1000).toISOString().slice(0, 10);
}

export type FactRow = [string, string];

export function projectFacts(facts: AssetFacts): FactRow[] {
  return [
    ["App", str(facts, "app_name")],
    ["Format version", str(facts, "format_version")],
    ["Contents", countLine(facts.counts)],
    ["Created", stampLabel(facts.created)],
    ["Modified", stampLabel(facts.modified)],
    ["Preview", facts.preview === "embedded" ? "From the file" : facts.preview === "app_icon" ? "App icon (the file carries no preview)" : ""],
  ];
}

function num(facts: AssetFacts, key: string): number | null {
  const value = facts[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function sequenceFacts(facts: AssetFacts): FactRow[] {
  const first = num(facts, "first");
  const last = num(facts, "last");
  const frames = num(facts, "frames");
  const rate = num(facts, "rate");
  const missing = num(facts, "missing");
  return [
    ["Format", str(facts, "format")],
    ["Frames", first !== null && last !== null && frames !== null ? `${first} to ${last} (${frames} frames)` : ""],
    ["Missing frames", missing ? String(missing) : ""],
    ["Frame rate", rate !== null ? `${rate} fps${facts.rate_from === "default" ? " (assumed; the frames name none)" : ""}` : ""],
  ];
}

const FACTS: Readonly<Record<string, (facts: AssetFacts) => FactRow[]>> = {
  project: projectFacts,
  sequence: sequenceFacts,
};

export function assetFacts(item: Pick<Media, "kind" | "subkind" | "asset" | "pages">): FactRow[] {
  const facts = item.asset ?? {};
  const key = item.subkind && FACTS[`${item.kind}:${item.subkind}`] ? `${item.kind}:${item.subkind}` : item.kind;
  const rows = FACTS[key]?.(facts) ?? [];
  if (typeof facts.error === "string") rows.push(["Note", facts.error]);
  return rows.filter(([, value]) => value !== "");
}
