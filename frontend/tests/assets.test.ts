import { describe, expect, it } from "vitest";
import { assetFacts, clockLabel, countLine, isFileKind, kindIcon, kindLabel, openLabel, rotatePoint, swatchesOf } from "../src/engine/assetkinds";

describe("Form project files", () => {
  it("names the app to open in, only for projects", () => {
    expect(openLabel({ kind: "project", app_id: "formcad", asset: { app_name: "FormCAD" } })).toBe("Open in FormCAD");
    expect(openLabel({ kind: "project", app_id: "formwav", asset: {} })).toBe("Open in formwav");
    expect(openLabel({ kind: "document", app_id: null, asset: {} })).toBe("");
  });

  it("lists manifest facts and skips the empty ones", () => {
    const rows = assetFacts({
      kind: "project", subkind: "formcad", pages: 4,
      asset: { app_name: "FormCAD", format_version: 3, counts: { pages: 4, scenes: 1 }, created: 1767323045, preview: "app_icon" },
    });
    expect(rows).toEqual([
      ["App", "FormCAD"], ["Format version", "3"], ["Contents", "4 pages · 1 scene"], ["Created", "2026-01-02"],
      ["Preview", "App icon (the file carries no preview)"],
    ]);
    expect(countLine({ frames: 1, bogus: 3 })).toBe("1 frame");
  });

  it("knows which kinds are files", () => {
    expect(isFileKind("project")).toBe(true);
    expect(isFileKind("image")).toBe(false);
    expect(kindIcon("project")).toBe("project");
    expect(kindLabel("project")).toBe("Form project");
  });
});

describe("design resources and sequences", () => {
  it("shows the facts each resource carries", () => {
    const font = assetFacts({ kind: "resource", subkind: "font", pages: null, asset: { family: "Test Sans", style: "Bold", glyphs: 4, axes: ["wght"] } });
    expect(font).toEqual([["Family", "Test Sans"], ["Style", "Bold"], ["Glyphs", "4"], ["Variable axes", "wght"]]);
    const lut = assetFacts({ kind: "resource", subkind: "lut", pages: null, asset: { type: "3D", size: 33, format: "Cube" } });
    expect(lut).toContainEqual(["Grid", "33 x 33 x 33"]);
    const cap = assetFacts({ kind: "resource", subkind: "caption", pages: 2, asset: { cues: 2, duration: 3725, format: "SubRip" } });
    expect(cap).toContainEqual(["Runs", "1:02:05"]);
    const seq = assetFacts({ kind: "sequence", subkind: "exr", pages: 4, asset: { first: 1, last: 4, frames: 4, rate: 24, rate_from: "default" } });
    expect(seq).toContainEqual(["Frame rate", "24 fps (assumed; the frames name none)"]);
  });

  it("keeps only well-formed swatches", () => {
    expect(swatchesOf({ swatches: [{ name: "Red", hex: "#ff0000", model: "RGB" }, { name: "Bad", hex: "red", model: "RGB" }, 3] }))
      .toEqual([{ name: "Red", hex: "#ff0000", model: "RGB" }]);
    expect(clockLabel(65)).toBe("1:05");
  });
});

describe("documents", () => {
  it("lists the counts a document has", () => {
    const rows = assetFacts({ kind: "document", subkind: "xlsx", pages: 2, asset: { format: "Excel workbook", sheets: 2, sheet_names: ["Tides", "Notes"] } });
    expect(rows).toEqual([["Format", "Excel workbook"], ["Sheets", "2"], ["Sheet names", "Tides, Notes"]]);
  });
});

describe("3D models", () => {
  it("states polygons, bounds and materials", () => {
    const rows = assetFacts({ kind: "model", subkind: "glb", pages: null, asset: { format: "GLB", triangles: 12000, size: [2, 1, 0.25], units: "m", materials: ["Brass"] } });
    expect(rows).toEqual([["Format", "GLB"], ["Triangles", "12,000"], ["Bounding size", "2 x 1 x 0.25 m"], ["Materials", "Brass"]]);
  });

  it("turns points about the vertical axis", () => {
    const [x, y, z] = rotatePoint(1, 0, 0, Math.PI / 2, 0);
    expect(Math.abs(x) < 1e-9 && Math.abs(y) < 1e-9 && Math.abs(z + 1) < 1e-9).toBe(true);
  });
});
