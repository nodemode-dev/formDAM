import { describe, expect, it } from "vitest";
import { assetFacts, countLine, isFileKind, kindIcon, kindLabel, openLabel } from "../src/engine/assetkinds";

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
