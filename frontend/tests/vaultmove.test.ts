import { describe, expect, it } from "vitest";
import { state } from "../src/engine/store.js";
import type { Media } from "../src/engine/types.js";
import { confirmVaultMove, referencedCount } from "../src/ui/components/vaultmove.js";

describe("moving referenced originals into the vault", () => {
  it("counts only items added in place", () => {
    state.byId.set(1, { id: 1, referenced: 1 } as Media);
    state.byId.set(2, { id: 2, referenced: 0 } as Media);
    expect(referencedCount([1, 2])).toBe(1);
    expect(referencedCount([2, 3])).toBe(1);
    expect(referencedCount([2, 3], [{ id: 3, referenced: 1 }])).toBe(1);
    expect(referencedCount([1], [{ id: 1, referenced: 0 }])).toBe(0);
  });

  it("asks nothing when no original lives outside the library", async () => {
    await expect(confirmVaultMove([2], "Hiding")).resolves.toBe(true);
    expect(document.querySelector(".modal-backdrop")).toBeNull();
  });

  it("asks before moving and treats closing as no", async () => {
    const asked = confirmVaultMove([1], "Hiding");
    const dialog = document.querySelector(".modal-backdrop") as HTMLElement;
    expect(dialog).not.toBeNull();
    (dialog.querySelector(".btn.primary") as HTMLButtonElement).click();
    await expect(asked).resolves.toBe(true);
    const declined = confirmVaultMove([1], "Deleting");
    const second = [...document.querySelectorAll(".modal-backdrop")].pop() as HTMLElement;
    (second.querySelector(".btn:not(.primary)") as HTMLButtonElement).click();
    await new Promise((done) => setTimeout(done, 250));
    await expect(declined).resolves.toBe(false);
  });
});
