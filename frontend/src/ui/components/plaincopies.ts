import { api } from "../../engine/api.js";
import { countFmt } from "../../engine/format.js";
import { pollJob } from "../../engine/store.js";
import { h } from "../dom.js";
import { setText } from "../keyed.js";
import { openModal } from "../modal.js";
import { toast } from "../toast.js";
import { vaultGate } from "./trash.js";

interface PlainCopy { id: number; media_id: number; path: string; name: string; size: number }

function confirmMove(copy: PlainCopy): Promise<boolean> {
  return new Promise((resolve) => {
    let answered = false;
    const modal = openModal("Move this file into the vault?", 460, () => { if (!answered) resolve(false); });
    const cancel = h("button", { class: "btn", type: "button" }, "Cancel");
    const go = h("button", { class: "btn primary", type: "button" }, "Move into the Vault");
    cancel.addEventListener("click", () => modal.close());
    go.addEventListener("click", () => {
      answered = true;
      resolve(true);
      modal.close();
    });
    modal.body.append(
      h("p", { class: "settings-hint" }, `formDAM checks that ${copy.path} is the same file as the protected copy of ${copy.name}, then removes it from its folder. `
        + "Restoring the item later puts it back there."),
      h("div", { class: "modal-actions" }, cancel, go));
  });
}

export function plainCopiesPanel(): HTMLElement {
  const note = h("p", { class: "settings-hint" }, "Items protected before formDAM moved outside originals into the vault may have left a plain copy where you added them. Unlock to see what the scan found.");
  const list = h("div", { class: "plain-copies" });
  const scanBtn = h("button", { class: "btn", type: "button" }, "Scan Again") as HTMLButtonElement;
  const showBtn = h("button", { class: "btn", type: "button" }, "Show Plain Copies") as HTMLButtonElement;

  const render = (items: PlainCopy[], folders: number) => {
    setText(note, items.length
      ? `${countFmt(items.length)} plain file${items.length === 1 ? "" : "s"} match protected items (${countFmt(folders)} folders checked). Nothing moves until you choose.`
      : `No plain copies of protected items were found in the ${countFmt(folders)} folders formDAM knows about.`);
    list.replaceChildren(...items.map((copy) => {
      const move = h("button", { class: "btn", type: "button" }, "Move into Vault");
      const ignore = h("button", { class: "btn", type: "button" }, "Ignore");
      move.addEventListener("click", async () => {
        if (!(await confirmMove(copy))) return;
        try {
          await api(`/vault/plain-copies/${copy.id}/move`, { method: "POST" });
          toast("Moved into the vault");
        } catch (err) {
          toast((err as Error).message, "error");
        }
        void load();
      });
      ignore.addEventListener("click", async () => {
        await api(`/vault/plain-copies/${copy.id}/ignore`, { method: "POST" }).catch(() => undefined);
        void load();
      });
      return h("div", { class: "plain-copy" }, h("div", { class: "plain-copy-path" }, h("code", {}, copy.path), h("span", { class: "settings-hint" }, copy.name)),
        h("div", { class: "row-gap" }, move, ignore));
    }));
  };

  const load = async () => {
    if (!(await vaultGate())) return;
    const res = await api<{ items: PlainCopy[]; folders: number }>("/vault/plain-copies");
    render(res.items, res.folders);
  };

  showBtn.addEventListener("click", () => void load().catch((err) => toast((err as Error).message, "error")));
  scanBtn.addEventListener("click", async () => {
    if (!(await vaultGate())) return;
    scanBtn.disabled = true;
    const res = await api<{ job_id: string }>("/vault/plain-copies/scan", { method: "POST" });
    pollJob(res.job_id, () => {
      scanBtn.disabled = false;
      void load();
    });
  });
  return h("div", { class: "settings-plain" }, h("p", { class: "settings-section" }, "Plain copies of protected items"), note,
    h("div", { class: "row-gap" }, showBtn, scanBtn), list);
}
