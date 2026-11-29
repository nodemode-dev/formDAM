import { h } from "../dom.js";
import { openModal } from "../modal.js";

export interface Flattenable { id: number; name: string }

const SHOWN = 8;

export function flattenText(count: number): string {
  const these = count === 1 ? "This PDF" : `These ${count} PDFs`;
  return `${these} could not be cleaned of location: formDAM met something inside that it cannot rebuild safely. `
    + "Flattening turns every page into a picture (150 dpi) in a new PDF with no metadata. "
    + "Text in a flattened PDF can no longer be selected, copied or searched, and links and form fields are gone. "
    + "The PDF in your library is not changed.";
}

export function offerFlatten(items: Flattenable[]): Promise<boolean> {
  if (items.length === 0) return Promise.resolve(false);
  return new Promise((resolve) => {
    let answered = false;
    const modal = openModal("Flatten PDFs to images?", 460, () => { if (!answered) resolve(false); });
    const names = items.slice(0, SHOWN).map((item) => h("li", {}, item.name));
    if (items.length > SHOWN) names.push(h("li", {}, `and ${items.length - SHOWN} more`));
    const leave = h("button", { class: "btn", type: "button" }, "Leave Them Out");
    const go = h("button", { class: "btn primary", type: "button" }, "Flatten to Images");
    leave.addEventListener("click", () => modal.close());
    go.addEventListener("click", () => {
      answered = true;
      resolve(true);
      modal.close();
    });
    modal.body.append(h("p", { class: "settings-hint" }, flattenText(items.length)), h("ul", { class: "flatten-list" }, ...names),
      h("div", { class: "modal-actions" }, leave, go));
  });
}
