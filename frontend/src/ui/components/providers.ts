import { api } from "../../engine/api.js";
import { h } from "../dom.js";
import { toast } from "../toast.js";

export interface Provider {
  id: string;
  kind: "preset" | "custom";
  name: string;
  base_url: string;
  model: string;
  key_ref: string;
}

interface KeyView { id: string; present: boolean; last4: string | null; kept: "keychain" | "file" | null; error: string | null }

export interface ProvidersState {
  providers: { active: string; list: Provider[] };
  assistant: { enabled: boolean };
  keys: KeyView[];
  presets: string[];
}

const LOCAL = new Set(["ollama", "lmstudio"]);

export async function loadProviders(): Promise<ProvidersState> {
  return api<ProvidersState>("/providers");
}

function keyLine(view: KeyView | undefined): string {
  if (!view) return "";
  if (view.error) return `The saved key cannot be read: ${view.error}`;
  if (!view.present) return "No key saved.";
  const where = view.kept === "keychain" ? "in the system keychain" : "in an encrypted file only you can read";
  return view.last4 ? `A key ending in ${view.last4} is saved ${where}.` : `A key is saved ${where}.`;
}

export function providersPane(): HTMLElement {
  let data: ProvidersState | null = null;
  let editing = "";
  const status = h("p", { class: "settings-hint" }, "Loading providers...");
  const assistantCheck = h("input", { type: "checkbox" }) as HTMLInputElement;
  const pick = h("select", { class: "field-input", "aria-label": "Provider" }) as HTMLSelectElement;
  const activeCheck = h("input", { type: "checkbox" }) as HTMLInputElement;
  const nameInput = h("input", { class: "field-input", type: "text", placeholder: "Name", "aria-label": "Name" }) as HTMLInputElement;
  const urlInput = h("input", { class: "field-input", type: "text", spellcheck: "false", placeholder: "https://example.com/v1", "aria-label": "Address" }) as HTMLInputElement;
  const modelInput = h("input", { class: "field-input", type: "text", spellcheck: "false", list: "dam-provider-models", placeholder: "Model id", "aria-label": "Model" }) as HTMLInputElement;
  const modelList = h("datalist", { id: "dam-provider-models" });
  const listBtn = h("button", { class: "btn", type: "button" }, "List Models") as HTMLButtonElement;
  const keyInput = h("input", { class: "field-input", type: "password", autocomplete: "off", spellcheck: "false", placeholder: "Paste a key", "aria-label": "Key" }) as HTMLInputElement;
  const keySave = h("button", { class: "btn", type: "button" }, "Save Key") as HTMLButtonElement;
  const keyRemove = h("button", { class: "btn", type: "button" }, "Remove Key") as HTMLButtonElement;
  const keyState = h("p", { class: "settings-hint" }, "");
  const addBtn = h("button", { class: "btn", type: "button" }, "Add Your Own Provider") as HTMLButtonElement;
  const saveBtn = h("button", { class: "btn primary", type: "button" }, "Save") as HTMLButtonElement;
  const nameRow = h("label", { class: "field" }, h("span", { class: "field-label" }, "Name"), nameInput);

  const current = (): Provider | undefined => data?.providers.list.find((p) => p.id === editing);

  function fill(): void {
    if (!data) return;
    const p = current();
    if (!p) return;
    activeCheck.checked = data.providers.active === p.id;
    nameInput.value = p.name;
    nameRow.classList.toggle("hidden", p.kind !== "custom");
    urlInput.value = p.base_url;
    urlInput.disabled = p.kind === "preset" && !LOCAL.has(p.id);
    modelInput.value = p.model;
    modelList.replaceChildren();
    keyInput.value = "";
    keyState.textContent = keyLine(data.keys.find((k) => k.id === p.id));
  }

  function options(): void {
    if (!data) return;
    const have = new Map([...pick.options].map((opt) => [opt.value, opt]));
    data.providers.list.forEach((p, index) => {
      const text = p.kind === "custom" ? `${p.name || "Unnamed"} (your own)` : p.name;
      const opt = have.get(p.id) ?? (h("option", { value: p.id }) as HTMLOptionElement);
      have.delete(p.id);
      if (opt.textContent !== text) opt.textContent = text;
      if (pick.options[index] !== opt) pick.insertBefore(opt, pick.options[index] ?? null);
    });
    for (const gone of have.values()) gone.remove();
    pick.value = editing;
  }

  function take(next: ProvidersState): void {
    data = next;
    if (!data.providers.list.some((p) => p.id === editing)) editing = data.providers.active;
    assistantCheck.checked = data.assistant.enabled;
    status.textContent = "";
    options();
    fill();
  }

  function edits(): void {
    const p = current();
    if (!p || !data) return;
    p.name = nameInput.value.trim();
    p.base_url = urlInput.value.trim();
    p.model = modelInput.value.trim();
    if (activeCheck.checked) data.providers.active = p.id;
  }

  async function save(extra: Record<string, unknown> = {}): Promise<void> {
    if (!data) return;
    edits();
    try {
      take(await api<ProvidersState>("/providers", { method: "PUT", body: JSON.stringify({ providers: data.providers, ...extra }) }));
      toast("Providers saved");
    } catch (err) {
      toast((err as Error).message, "error");
    }
  }

  pick.addEventListener("change", () => {
    edits();
    editing = pick.value;
    fill();
  });
  assistantCheck.addEventListener("change", () => {
    void api<ProvidersState>("/providers", { method: "PUT", body: JSON.stringify({ assistant_enabled: assistantCheck.checked }) })
      .then((next) => { if (data) data.assistant = next.assistant; })
      .catch((err: Error) => {
        assistantCheck.checked = !assistantCheck.checked;
        toast(err.message, "error");
      });
  });
  listBtn.addEventListener("click", () => {
    const p = current();
    if (!p) return;
    listBtn.disabled = true;
    void save().then(() => api<{ models: Array<{ id: string }> }>(`/providers/${encodeURIComponent(p.id)}/models`))
      .then((res) => {
        modelList.replaceChildren(...res.models.map((m) => h("option", { value: m.id })));
        toast(`${res.models.length} models listed; pick one in Model`);
      })
      .catch((err: Error) => toast(err.message, "error"))
      .finally(() => { listBtn.disabled = false; });
  });
  keySave.addEventListener("click", () => {
    const p = current();
    if (!p || !keyInput.value.trim()) return;
    void api<ProvidersState & { kept: string }>(`/providers/${encodeURIComponent(p.id)}/key`, { method: "PUT", body: JSON.stringify({ key: keyInput.value }) })
      .then((next) => { take(next); toast("Key saved"); })
      .catch((err: Error) => toast(err.message, "error"));
  });
  keyRemove.addEventListener("click", () => {
    const p = current();
    if (!p) return;
    void api<ProvidersState>(`/providers/${encodeURIComponent(p.id)}/key`, { method: "DELETE" })
      .then((next) => { take(next); toast("Key removed"); })
      .catch((err: Error) => toast(err.message, "error"));
  });
  addBtn.addEventListener("click", () => {
    if (!data) return;
    edits();
    let n = 1;
    while (data.providers.list.some((p) => p.id === `custom-${n}`)) n += 1;
    const id = `custom-${n}`;
    data.providers.list.push({ id, kind: "custom", name: "My provider", base_url: "", model: "", key_ref: `provider:${id}` });
    editing = id;
    options();
    fill();
    nameInput.focus();
  });
  saveBtn.addEventListener("click", () => void save());

  void loadProviders().then(take).catch((err: Error) => { status.textContent = `Providers could not be read: ${err.message}`; });

  return h("div", { class: "providers-pane" },
    h("p", { class: "settings-section" }, "Assistant"),
    h("label", { class: "field-check" }, assistantCheck, "Turn on the Assistant (Window > Assistant)"),
    h("p", { class: "settings-hint" }, "The Assistant sends your question to the provider chosen below and can run formDAM's own menu commands for you, such as opening Albums or Advanced Find. It sees no photos and no file names unless you type them. It is off until you turn it on."),
    h("p", { class: "settings-section" }, "Providers"),
    status,
    h("label", { class: "field" }, h("span", { class: "field-label" }, "Provider"), pick),
    h("label", { class: "field-check" }, activeCheck, "Use this provider for the Assistant"),
    nameRow,
    h("label", { class: "field" }, h("span", { class: "field-label" }, "Address"), urlInput),
    h("label", { class: "field" }, h("span", { class: "field-label" }, "Model"), modelInput),
    modelList,
    h("div", { class: "modal-actions", style: "justify-content:flex-start" }, listBtn),
    h("label", { class: "field" }, h("span", { class: "field-label" }, "Key"), keyInput),
    keyState,
    h("div", { class: "modal-actions", style: "justify-content:flex-start" }, keySave, keyRemove),
    h("p", { class: "settings-hint" }, "Keys are kept in the system keychain, or where there is none in an encrypted file only you can read, and are sent only to that provider's address. Ollama and LM Studio run on your own computer or network and need no key."),
    h("div", { class: "modal-actions", style: "justify-content:flex-start" }, addBtn, saveBtn),
  );
}
