import { h } from "../dom.js";

async function noticesText(): Promise<string> {
  const res = await fetch("/api/notices", { headers: { "x-dam-local": "1" } });
  if (!res.ok) throw new Error(res.statusText);
  return res.text();
}

export function thirdPartyNotices(): HTMLElement {
  const text = h("pre", { class: "settings-notices-text", tabindex: 0 }, "Loading the notices...");
  const section = h("details", { class: "settings-notices" }, h("summary", {}, "Third-party notices"), text);
  let asked = false;
  section.addEventListener("toggle", () => {
    if (!(section as HTMLDetailsElement).open || asked) return;
    asked = true;
    noticesText()
      .then((body) => { text.textContent = body; })
      .catch(() => {
        asked = false;
        text.textContent = "The notices could not be loaded. THIRD-PARTY-NOTICES.txt beside the app holds the same text.";
      });
  });
  return section;
}
