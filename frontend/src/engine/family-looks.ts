// The 26 looks every form app has, in the family's order: page, panel, field, line, strong line, main, soft and faint text.
export interface FamilyLook {
  id: string;
  label: string;
  light?: boolean;
  black?: boolean;
  tones: readonly [string, string, string, string, string, string, string, string];
}

export const FAMILY_LOOKS: readonly FamilyLook[] = [
  { id: "form-dark", label: "FORM-DARK", black: true, tones: ["#000000", "#000000", "#141414", "#262626", "#3a3a3a", "#ededed", "#a6a6a6", "#858585"] },
  { id: "studio", label: "Studio Dark", tones: ["#111111", "#17151b", "#222127", "#2a2a2a", "#34333a", "#f7f7f7", "#a4a4a4", "#717072"] },
  { id: "nodemode-dark", label: "NodeMode Dark", tones: ["#0a0a0a", "#121218", "#1a1a24", "#2a2a35", "#3a3a48", "#e8e8ee", "#a8a8b8", "#6a6a7a"] },
  { id: "light", label: "Light", light: true, tones: ["#ecebe6", "#f7f6f1", "#e2e0d8", "#d1cdc1", "#beb9aa", "#26241d", "#4c4a40", "#8b887a"] },
  { id: "github-dark", label: "Harbor Dark", tones: ["#0d1117", "#161b22", "#21262d", "#30363d", "#3d444d", "#e6edf3", "#9198a1", "#656c76"] },
  { id: "midnight", label: "Midnight Blue", tones: ["#0b1020", "#101830", "#182242", "#25325c", "#324274", "#e4e9f7", "#9fabd0", "#63709a"] },
  { id: "forest", label: "Forest", tones: ["#0c130e", "#121c15", "#1a281e", "#2a4030", "#375441", "#e4efe7", "#a4bdac", "#6a8674"] },
  { id: "ember", label: "Ember", tones: ["#140d0a", "#1d1310", "#2a1c16", "#452e22", "#5a3d2e", "#f2e8e2", "#c7ab9c", "#8f7263"] },
  { id: "violet", label: "Violet Haze", tones: ["#100b1c", "#171129", "#221a3c", "#382c5e", "#493b78", "#ece6f9", "#b3a6d8", "#7a6da3"] },
  { id: "slate", label: "Slate", tones: ["#101418", "#171d23", "#212a32", "#32404c", "#415260", "#e7edf2", "#a3b2bf", "#6b7a87"] },
  { id: "mono", label: "Mono Ink", tones: ["#0e0e0e", "#161616", "#202020", "#333333", "#454545", "#f0f0f0", "#ababab", "#6e6e6e"] },
  { id: "sand", label: "Sand", light: true, tones: ["#efe8da", "#f8f3e9", "#e6dcc8", "#d4c7ab", "#c2b28e", "#2a2418", "#59503c", "#8d8168"] },
  { id: "ocean", label: "Deep Ocean", tones: ["#06131c", "#0a1c29", "#10293c", "#1d425e", "#285578", "#e2eef7", "#96b6cc", "#5b7d94"] },
  { id: "rose", label: "Rose Noir", tones: ["#170b10", "#211117", "#301a22", "#4d2b38", "#653a49", "#f5e7ec", "#cfa5b3", "#966b7b"] },
  { id: "terminal", label: "Terminal Green", tones: ["#050d05", "#0a140a", "#102010", "#1f3d1f", "#2b522b", "#d8f5d8", "#8fce8f", "#568a56"] },
  { id: "contrast", label: "High Contrast", tones: ["#000000", "#0a0a0a", "#161616", "#555555", "#777777", "#ffffff", "#d8d8d8", "#9a9a9a"] },
  { id: "amoled", label: "AMOLED Black", black: true, tones: ["#000000", "#000000", "#0d0d0d", "#1f1f1f", "#333333", "#f2f2f2", "#a6a6a6", "#7a7a7a"] },
  { id: "paper", label: "Paper", light: true, tones: ["#f4f4f2", "#ffffff", "#ebebe8", "#dadad6", "#c6c6c1", "#1d1d1b", "#46463f", "#85857c"] },
  { id: "mist", label: "Mist", light: true, tones: ["#e6eaef", "#f3f6f9", "#dbe1e8", "#c7d0da", "#b2bcc8", "#1c232b", "#3f4955", "#7a8592"] },
  { id: "sage", label: "Sage", light: true, tones: ["#e5ebe2", "#f3f7f1", "#d9e1d5", "#c4cfbf", "#afbca9", "#1d261b", "#3f4b3c", "#7a8676"] },
  { id: "blossom", label: "Blossom", light: true, tones: ["#f1e6e8", "#fbf4f5", "#e8dadd", "#dbc6cb", "#c9b0b6", "#2a1d21", "#523f44", "#8f7a80"] },
  { id: "graphite", label: "Graphite", tones: ["#16171a", "#1c1d21", "#26282d", "#30333a", "#3d4048", "#eceef1", "#a3a7af", "#71757d"] },
  { id: "dusk", label: "Dusk", tones: ["#15121c", "#1c1826", "#272236", "#352e4a", "#443b5c", "#f0ecf7", "#aaa2bd", "#776f8c"] },
  { id: "fjord", label: "Fjord", tones: ["#1b212b", "#222936", "#2c3544", "#384356", "#465268", "#e9eef5", "#a7b2c2", "#76839a"] },
  { id: "aurora", label: "Aurora", tones: ["#0a1716", "#0f1f1e", "#172d2b", "#21403d", "#2c524e", "#e7f5f3", "#9dbdb8", "#6a8c87"] },
  { id: "cocoa", label: "Cocoa", tones: ["#1a1411", "#221a16", "#2e241f", "#3d3029", "#4d3d34", "#f4ece7", "#b9a89e", "#87766c"] },
];

export const familyLook = (id: string | undefined): FamilyLook | undefined => FAMILY_LOOKS.find((look) => look.id === id);

type Rgb = [number, number, number];
export const rgb = (hex: string): Rgb => [1, 3, 5].map((at) => parseInt(hex.slice(at, at + 2), 16)) as Rgb;
const light = (hex: string): number => {
  const [r, g, b] = rgb(hex).map((c) => { const s = c / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contrast = (a: string, b: string): number => {
  const [low, high] = [light(a), light(b)].sort((x, y) => x - y);
  return (high + 0.05) / (low + 0.05);
};
const mix = (a: string, b: string, share: number): string => {
  const to = rgb(b);
  return `#${rgb(a).map((c, i) => Math.round(c + (to[i] - c) * share).toString(16).padStart(2, "0")).join("")}`;
};
/** The colour moved towards `towards` only as far as it must to read at 4.5:1 on every surface. */
export function readable(colour: string, towards: string, surfaces: readonly string[]): string {
  for (let step = 0; step <= 20; step += 1) {
    const tried = mix(colour, towards, step / 20);
    if (surfaces.every((surface) => contrast(tried, surface) >= 4.5)) return tried;
  }
  return towards;
}
export const inkOn = (colour: string): string => (contrast(colour, "#0a0c12") >= contrast(colour, "#ffffff") ? "#0a0c12" : "#ffffff");

/** The app's own colour names for one look, for the root element. */
export function lookVars(look: FamilyLook): Record<string, string> {
  const [page, panel, field, line, strong, main, soft, faint] = look.tones;
  const on = [page, panel, field];
  const veil = look.light ? "0, 0, 0" : "255, 255, 255";
  return {
    "--bg": page, "--bg-elev": panel, "--tile-bg": field, "--pop-bg": panel,
    "--text": main, "--text-muted": readable(soft, main, on), "--text-faint": readable(faint, main, on),
    "--border": line, "--border-strong": strong, "--glass-border": line,
    "--glass-bg-2": `rgba(${veil}, ${look.light ? 0.045 : 0.055})`, "--glass-hover": `rgba(${veil}, ${look.light ? 0.07 : 0.1})`,
    "--icon-plate-bg": `rgba(${veil}, 0.03)`, "--icon-plate-outline": `rgba(${veil}, 0.08)`,
  };
}
export const LOOK_VARS = Object.keys(lookVars(FAMILY_LOOKS[0]));
