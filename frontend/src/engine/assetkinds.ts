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

export function clockLabel(seconds: number | null): string {
  if (seconds === null || seconds < 0) return "";
  const whole = Math.floor(seconds);
  const h = Math.floor(whole / 3600);
  const m = Math.floor((whole % 3600) / 60);
  const s = whole % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
}

function list(facts: AssetFacts, key: string): string {
  const value = facts[key];
  return Array.isArray(value) ? value.filter((v) => typeof v === "string").join(", ") : "";
}

export function fontFacts(facts: AssetFacts): FactRow[] {
  const glyphs = num(facts, "glyphs");
  return [
    ["Family", str(facts, "family")], ["Style", str(facts, "style")], ["Format", str(facts, "format")],
    ["Outlines", str(facts, "outlines")], ["Glyphs", glyphs !== null ? String(glyphs) : ""],
    ["Variable axes", list(facts, "axes")], ["Version", str(facts, "version")], ["Designer", str(facts, "designer")],
    ["Licence", str(facts, "licence")],
  ];
}

export function lutFacts(facts: AssetFacts): FactRow[] {
  const size = num(facts, "size");
  return [
    ["Title", str(facts, "title")], ["Format", str(facts, "format")],
    ["Grid", size !== null ? (facts.type === "3D" ? `${size} x ${size} x ${size}` : `${size} entries (1D)`) : ""],
  ];
}

export function captionFacts(facts: AssetFacts): FactRow[] {
  const cues = num(facts, "cues");
  const words = num(facts, "words");
  return [
    ["Format", str(facts, "format")], ["Cues", cues !== null ? String(cues) : ""], ["Runs", clockLabel(num(facts, "duration"))],
    ["Language", str(facts, "language")], ["Words", words !== null ? String(words) : ""],
  ];
}

export function paletteFacts(facts: AssetFacts): FactRow[] {
  const colours = num(facts, "colours");
  const groups = num(facts, "groups");
  return [
    ["Format", str(facts, "format")], ["Colours", colours !== null ? String(colours) : ""],
    ["Groups", groups ? String(groups) : ""], ["Colour models", list(facts, "models")],
  ];
}

export function lottieFacts(facts: AssetFacts): FactRow[] {
  const w = num(facts, "width");
  const h = num(facts, "height");
  const frames = num(facts, "frames");
  const rate = num(facts, "rate");
  return [
    ["Name", str(facts, "name")], ["Container", str(facts, "container")], ["Canvas", w && h ? `${w} x ${h}` : ""],
    ["Frames", frames !== null && rate ? `${frames} at ${rate} fps (${clockLabel(num(facts, "duration"))})` : ""],
    ["Layers", num(facts, "layers") !== null ? String(num(facts, "layers")) : ""], ["Version", str(facts, "version")],
  ];
}

export interface Swatch { name: string; hex: string; model: string }

export function swatchesOf(facts: AssetFacts): Swatch[] {
  const raw = facts.swatches;
  if (!Array.isArray(raw)) return [];
  return raw.filter((s): s is Swatch => !!s && typeof s === "object" && typeof (s as Swatch).hex === "string"
    && /^#[0-9a-f]{6}$/i.test((s as Swatch).hex));
}

export function documentFacts(facts: AssetFacts): FactRow[] {
  const count = (key: string, label: string): FactRow => {
    const value = num(facts, key);
    return [label, value !== null ? String(value) : ""];
  };
  const sheets = list(facts, "sheet_names");
  return [
    ["Format", str(facts, "format")], ["Title", str(facts, "title")], ["Author", str(facts, "author")],
    count("pages", "Pages"), count("slides", "Slides"), count("sheets", "Sheets"), ["Sheet names", sheets],
    count("rows", "Rows"), count("columns", "Columns"), count("words", "Words"), count("lines", "Lines"),
    ["Created with", str(facts, "creator") || str(facts, "application")], ["PDF version", str(facts, "version")],
  ];
}

function sizeLine(facts: AssetFacts): string {
  const size = facts.size;
  if (!Array.isArray(size) || size.length !== 3 || !size.every((v) => typeof v === "number")) return "";
  const unit = str(facts, "units");
  const fmt = (v: number) => (Math.abs(v) >= 100 ? v.toFixed(0) : Number(v.toPrecision(4)).toString());
  return `${size.map(fmt).join(" x ")}${unit ? ` ${unit}` : ""}`;
}

export function modelFacts(facts: AssetFacts): FactRow[] {
  const n = (key: string) => (num(facts, key) !== null ? (num(facts, key) as number).toLocaleString("en-US") : "");
  return [
    ["Format", str(facts, "format")], ["Triangles", n("triangles")], ["Vertices", n("vertices")], ["Points", n("points")],
    ["Bounding size", sizeLine(facts)], ["Meshes", n("meshes")], ["Materials", list(facts, "materials")],
    ["Solids", n("solids")], ["Faces", n("faces")], ["Entities", n("entities")], ["Schema", str(facts, "schema")],
    ["Made with", str(facts, "generator")], ["Note", str(facts, "note")],
  ];
}

export function rotatePoint(x: number, y: number, z: number, yaw: number, pitch: number): [number, number, number] {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
  const rx = cy * x + sy * z;
  const rz = -sy * x + cy * z;
  return [rx, cp * y - sp * rz, sp * y + cp * rz];
}

const FACTS: Readonly<Record<string, (facts: AssetFacts) => FactRow[]>> = {
  project: projectFacts,
  model: modelFacts,
  document: documentFacts,
  sequence: sequenceFacts,
  "resource:font": fontFacts,
  "resource:lut": lutFacts,
  "resource:caption": captionFacts,
  "resource:palette": paletteFacts,
  "resource:lottie": lottieFacts,
};

export function assetFacts(item: Pick<Media, "kind" | "subkind" | "asset" | "pages">): FactRow[] {
  const facts = item.asset ?? {};
  const key = item.subkind && FACTS[`${item.kind}:${item.subkind}`] ? `${item.kind}:${item.subkind}` : item.kind;
  const base = FACTS[key]?.(facts) ?? [];
  const rows: FactRow[] = typeof facts.error === "string" ? [...base, ["Note", facts.error]] : base;
  return rows.filter(([, value]) => value !== "");
}
