import { describe, expect, it } from "vitest";
import { offerFlatten } from "../src/ui/components/flatten.js";

describe("offering to flatten PDFs", () => {
  it("never asks or flattens when nothing needs it", async () => {
    await expect(offerFlatten([])).resolves.toBe(false);
    expect(document.querySelector(".modal-backdrop")).toBeNull();
  });

  it("flattens only after the person agrees", async () => {
    const agreed = offerFlatten([{ id: 4, name: "plan.pdf" }]);
    const dialog = [...document.querySelectorAll(".modal-backdrop")].pop() as HTMLElement;
    expect(dialog.textContent).toContain("plan.pdf");
    (dialog.querySelector(".btn.primary") as HTMLButtonElement).click();
    await expect(agreed).resolves.toBe(true);
    const declined = offerFlatten([{ id: 5, name: "map.pdf" }]);
    const second = [...document.querySelectorAll(".modal-backdrop")].pop() as HTMLElement;
    (second.querySelector(".btn:not(.primary)") as HTMLButtonElement).click();
    await new Promise((done) => setTimeout(done, 250));
    await expect(declined).resolves.toBe(false);
  });
});
