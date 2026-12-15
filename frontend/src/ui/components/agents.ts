import { api } from "../../engine/api.js";
import { ask, bridge, onAndroid, termux, type TermuxState } from "../../engine/android.js";
import { h } from "../dom.js";
import { openModal } from "../modal.js";
import { toast } from "../toast.js";
import { openAssistant } from "./assistant.js";
import { loadProviders } from "./providers.js";
import { openSettings } from "./settings.js";

interface AgentRow {
  id: string;
  label: string;
  found: boolean;
  path: string | null;
  server: boolean;
  install: string;
  address?: string;
  model?: string;
}

interface Listing { platform: string; agents: AgentRow[]; providers: string; folder: string }

interface Row { root: HTMLElement; note: HTMLElement; actions: HTMLElement }

function row(holder: Map<string, Row>, list: HTMLElement, id: string, title: string): Row {
  let found = holder.get(id);
  if (!found) {
    const note = h("div", { class: "agent-note" });
    const actions = h("div", { class: "agent-actions" });
    const root = h("div", { class: "agent-row" }, h("div", { class: "agent-main" }, h("div", { class: "agent-name" }, title), note), actions);
    found = { root, note, actions };
    holder.set(id, found);
  }
  if (found.root.parentElement !== list) list.append(found.root);
  return found;
}

function button(text: string, act: () => void, primary = false): HTMLElement {
  const btn = h("button", { class: primary ? "btn primary" : "btn", type: "button" }, text);
  btn.addEventListener("click", act);
  return btn;
}

function copyLine(text: string): HTMLElement {
  return button("Copy", () => {
    void navigator.clipboard.writeText(text).then(() => toast("Install command copied")).catch(() => toast("The clipboard could not be written", "error"));
  });
}

async function useOllama(): Promise<void> {
  const state = await loadProviders();
  state.providers.active = "ollama";
  await api("/providers", { method: "PUT", body: JSON.stringify({ providers: state.providers }) });
  if (state.assistant.enabled) openAssistant();
  else openSettings("providers");
}

export function openAgents(): void {
  const modal = openModal("Agents", 560);
  const status = h("p", { class: "settings-hint", role: "status" }, "Looking for agent programs...");
  const ready = h("div", { class: "agent-list" });
  const missingHead = h("p", { class: "settings-section hidden" }, "Not found");
  const missing = h("div", { class: "agent-list" });
  const termuxHead = h("p", { class: "settings-section hidden" }, "Termux");
  const termuxNote = h("p", { class: "settings-hint hidden" });
  const termuxSteps = h("ol", { class: "agent-steps hidden" });
  const termuxList = h("div", { class: "agent-list" });
  const again = button("Check Again", () => void refresh());
  const rows = new Map<string, Row>();
  modal.body.append(status, ready, missingHead, missing, termuxHead, termuxNote, termuxSteps, termuxList, h("div", { class: "modal-actions" }, again));

  const providerRow = async (): Promise<void> => {
    const r = row(rows, ready, "providers", "Providers");
    try {
      const state = await loadProviders();
      const active = state.providers.list.find((p) => p.id === state.providers.active);
      r.note.textContent = state.assistant.enabled
        ? `The Assistant uses ${active?.name ?? "no provider"}${active?.model ? ` (${active.model})` : ""}.`
        : "The Assistant is off; turn it on and choose a provider in Settings > Providers.";
      r.actions.replaceChildren(state.assistant.enabled ? button("Open the Assistant", () => { modal.close(); openAssistant(); }, true) : button("Set Up", () => { modal.close(); openSettings("providers"); }));
    } catch (err) {
      r.note.textContent = `Providers could not be read: ${(err as Error).message}`;
      r.actions.replaceChildren();
    }
  };

  const desktop = (listing: Listing): void => {
    let gone = 0;
    for (const agent of listing.agents) {
      const list = agent.found ? ready : missing;
      const r = row(rows, list, agent.id, agent.label);
      if (!agent.found) {
        gone += 1;
        r.note.replaceChildren(h("code", {}, agent.install));
        r.actions.replaceChildren(copyLine(agent.install));
        continue;
      }
      if (agent.id === "ollama" && !agent.path) {
        r.note.textContent = `A server answers at ${agent.address}.`;
        r.actions.replaceChildren(button("Use in the Assistant", () => void useOllama().catch((err: Error) => toast(err.message, "error"))));
        continue;
      }
      r.note.textContent = agent.id === "ollama" && !agent.model ? `${agent.path} (choose its model in Settings > Providers to start it)` : agent.path ?? "";
      r.actions.replaceChildren(button("Start", () => {
        void api<{ started: string }>(`/agents/${agent.id}/start`, { method: "POST" })
          .then((res) => toast(`${res.started} opened on the library folder`))
          .catch((err: Error) => toast(err.message, "error"));
      }, true));
    }
    missingHead.classList.toggle("hidden", gone === 0);
    status.textContent = `Agents start in a terminal on the library folder, ${listing.folder}.`;
  };

  const android = (listing: Listing, state: TermuxState): void => {
    const ollama = listing.agents.find((a) => a.id === "ollama");
    if (ollama) {
      const r = row(rows, ready, "ollama", "Ollama");
      r.note.textContent = ollama.server ? `A server answers at ${ollama.address}.` : `No Ollama server answers at ${ollama.address}. Set its address in Settings > Providers: another computer on your network, or Ollama in Termux.`;
      r.actions.replaceChildren(ollama.server ? button("Use in the Assistant", () => void useOllama().catch((err: Error) => toast(err.message, "error"))) : button("Set Address", () => { modal.close(); openSettings("providers"); }));
    }
    termuxHead.classList.remove("hidden");
    const said = !state.installed
      ? "Termux is not installed. Install it from F-Droid or GitHub to run Claude Code, Codex, OpenCode or Grok Build on this device."
      : state.note || (state.answered && !state.agents.length ? "Termux answered, and none of Claude Code, Codex, OpenCode or Grok Build is installed in it." : "");
    termuxNote.textContent = said;
    termuxNote.classList.toggle("hidden", !said);
    termuxSteps.replaceChildren(...state.steps.map((line) => h("li", {}, line)));
    termuxSteps.classList.toggle("hidden", !state.installed || !state.steps.length);
    const b = bridge();
    const wanted = new Set(state.agents.map((a) => `termux-${a.id}`));
    for (const [id, r] of rows) if (id.startsWith("termux-") && !wanted.has(id)) r.root.remove();
    if (state.installed && !state.permitted && b) {
      const r = row(rows, termuxList, "termux-allow", "Run commands in Termux");
      r.note.textContent = "formDAM asks Android for Termux's Run commands permission.";
      r.actions.replaceChildren(button("Allow", () => void ask((token) => b.termuxAllow(token)).then(() => refresh())));
    } else {
      rows.get("termux-allow")?.root.remove();
    }
    for (const agent of state.agents) {
      const r = row(rows, termuxList, `termux-${agent.id}`, agent.label);
      r.note.textContent = `Found in Termux as ${agent.program}.`;
      r.actions.replaceChildren(button("Start in Termux", () => {
        if (!b) return;
        void ask((token) => b.termuxStart(token, agent.id)).then((ok) => toast(ok ? `${agent.label} opened in Termux` : `Termux did not start ${agent.label}`, ok ? "info" : "error"));
      }, true));
    }
    status.textContent = "On Android, agent programs run inside Termux; Cursor and Antigravity have no Android build.";
  };

  async function refresh(): Promise<void> {
    status.textContent = "Looking for agent programs...";
    try {
      const listing = await api<Listing>("/agents");
      await providerRow();
      if (onAndroid()) android(listing, await termux());
      else desktop(listing);
    } catch (err) {
      status.textContent = `The agent list could not be read: ${(err as Error).message}`;
    }
  }
  void refresh();
}
