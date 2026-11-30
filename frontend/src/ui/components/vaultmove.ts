import { state } from "../../engine/store.js";
import { h } from "../dom.js";
import { openModal } from "../modal.js";

interface Placed { id: number; referenced?: number }

export function referencedCount(ids: number[], known: Placed[] = []): number {
  const given = new Map(known.map((item) => [item.id, item.referenced]));
  return ids.filter((id) => {
    if (given.has(id)) return Boolean(given.get(id));
    const known = state.byId.get(id);
    return known === undefined || Boolean(known.referenced);
  }).length;
}

export function vaultMoveText(count: number, verb: string): string {
  const files = count === 1 ? "This item's original file is" : `${count} of these items' original files are`;
  const them = count === 1 ? "it" : "them";
  return `${files} kept outside the library, where you added ${them} in place. ${verb} moves ${them} into the vault: `
    + `formDAM encrypts ${them}, checks the encrypted copy and only then removes the plain file from its folder. `
    + `Restoring puts ${them} back where ${count === 1 ? "it was" : "they were"}, or beside that place under a new name if it is taken.`;
}

export function confirmVaultMove(ids: number[], verb: string, known: Placed[] = []): Promise<boolean> {
  const count = referencedCount(ids, known);
  if (count === 0) return Promise.resolve(true);
  return new Promise((resolve) => {
    let answered = false;
    const modal = openModal("Move originals into the vault?", 460, () => { if (!answered) resolve(false); });
    const cancel = h("button", { class: "btn", type: "button" }, "Cancel");
    const go = h("button", { class: "btn primary", type: "button" }, "Move into the Vault");
    cancel.addEventListener("click", () => modal.close());
    go.addEventListener("click", () => {
      answered = true;
      resolve(true);
      modal.close();
    });
    modal.body.append(h("p", { class: "settings-hint" }, vaultMoveText(count, verb)), h("div", { class: "modal-actions" }, cancel, go));
  });
}
