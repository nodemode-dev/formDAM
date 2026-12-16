import { api } from "../../engine/api.js";
import { forAssistant, run } from "../../engine/commands.js";
import { h } from "../dom.js";
import { openModal } from "../modal.js";
import { loadProviders } from "./providers.js";
import { openSettings } from "./settings.js";

interface Call { id: string; name: string; args: { id?: unknown } }
interface Turn { id: string; text: string; calls: Call[] }

const ROUNDS = 8;

function tools(): Array<{ name: string; description: string; schema: Record<string, unknown> }> {
  const known = forAssistant();
  return [{
    name: "run_command",
    description: `Runs one formDAM menu command, exactly as choosing it from the menu does. Commands: ${known.map((c) => `${c.id} (${c.menu} > ${c.label})`).join("; ")}.`,
    schema: { type: "object", properties: { id: { type: "string", enum: known.map((c) => c.id) } }, required: ["id"] },
  }];
}

export function openAssistant(): void {
  const modal = openModal("Assistant", 560);
  const log = h("div", { class: "assistant-log", role: "log", "aria-live": "polite" });
  const input = h("textarea", { class: "field-input assistant-input", rows: "3", placeholder: "Ask formDAM, for example: open my albums" }) as HTMLTextAreaElement;
  const send = h("button", { class: "btn primary", type: "button" }, "Ask") as HTMLButtonElement;
  const note = h("p", { class: "settings-hint" }, "");
  input.addEventListener("keydown", (event) => {
    event.stopPropagation();
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      send.click();
    }
  });
  modal.body.append(note, log, input, h("div", { class: "modal-actions" }, send));

  const say = (who: "you" | "assistant" | "ran" | "error", text: string): void => {
    if (!text.trim()) return;
    log.append(h("p", { class: `assistant-line ${who}` }, text));
    log.scrollTop = log.scrollHeight;
  };

  void loadProviders().then((state) => {
    if (state.assistant.enabled) {
      const active = state.providers.list.find((p) => p.id === state.providers.active);
      note.textContent = `Answers come from ${active?.name ?? "the chosen provider"}${active?.model ? ` (${active.model})` : ""}. It can run formDAM's menu commands for you.`;
      input.focus();
      return;
    }
    note.textContent = "The Assistant is off. Turn it on and choose a provider in Settings > Providers.";
    input.disabled = true;
    send.disabled = true;
    const open = h("button", { class: "btn", type: "button" }, "Open Settings > Providers");
    open.addEventListener("click", () => { modal.close(); openSettings("providers"); });
    note.append(" ", open);
  }).catch((err: Error) => { note.textContent = `Providers could not be read: ${err.message}`; });

  send.addEventListener("click", () => {
    const question = input.value.trim();
    if (!question) return;
    input.value = "";
    say("you", question);
    send.disabled = true;
    void (async () => {
      let turn = await api<Turn>("/assistant", { method: "POST", body: JSON.stringify({ question, tools: tools() }) });
      for (let round = 0; round < ROUNDS; round += 1) {
        say("assistant", turn.text);
        if (!turn.calls.length) break;
        const results: Record<string, string> = {};
        for (const call of turn.calls) {
          const id = typeof call.args.id === "string" ? call.args.id : "";
          const known = forAssistant().find((c) => c.id === id);
          if (call.name !== "run_command" || !known) {
            results[call.id] = "That command is not offered here.";
            continue;
          }
          const ok = run(id);
          results[call.id] = ok ? `Ran ${known.menu} > ${known.label}.` : `${known.label} is not available right now.`;
          say("ran", results[call.id]);
        }
        turn = await api<Turn>(`/assistant/${encodeURIComponent(turn.id)}`, { method: "POST", body: JSON.stringify({ results }) });
      }
      void api(`/assistant/${encodeURIComponent(turn.id)}`, { method: "DELETE" }).catch(() => undefined);
    })().catch((err: Error) => say("error", err.message)).finally(() => {
      send.disabled = false;
      input.focus();
    });
  });
}
