import { api } from "../engine/api.js";
import { onAndroid, startAndroid } from "../engine/android.js";
import { countFmt } from "../engine/format.js";
import { invalidateMedia, pollJob, refreshSummary } from "../engine/store.js";
import { h } from "./dom.js";
import { toast } from "./toast.js";

function importShared(paths: readonly string[]): void {
  if (!paths.length) return;
  void api<{ job_id: string }>("/import", { method: "POST", body: JSON.stringify({ path: paths[0], paths, move: true }) })
    .then((res) => {
      toast(paths.length === 1 ? "Adding the shared item to the library..." : `Adding ${countFmt(paths.length)} shared items to the library...`);
      pollJob(res.job_id, (job) => {
        if (job.phase === "error") {
          toast(job.error, "error");
          return;
        }
        const c = job.counts;
        toast(`Added ${countFmt(c.imported ?? 0)} to the library · ${countFmt(c.duplicates ?? 0)} exact duplicates skipped`);
        invalidateMedia();
        void refreshSummary();
      });
    })
    .catch((err: Error) => toast(err.message, "error"));
}

export function mountAndroid(): void {
  if (onAndroid()) startAndroid(importShared);
}

export function androidPane(): HTMLElement[] {
  if (!onAndroid()) return [];
  const list = h("ul", { class: "agent-steps" });
  const note = h("p", { class: "settings-hint" }, "Checking what this device can do...");
  void api<{ android: boolean; missing: Array<{ message: string }> }>("/system/android").then((res) => {
    note.textContent = res.missing.length
      ? "formDAM on Android carries the library, albums, people you named, places, the viewer, most of the editor and the vault. These need packages that have no Android build:"
      : "Everything formDAM does on a computer is here.";
    list.replaceChildren(...res.missing.map((m) => h("li", {}, m.message)));
  }).catch((err: Error) => { note.textContent = `This device's features could not be read: ${err.message}`; });
  return [h("p", { class: "settings-section" }, "On Android"), note, list];
}
