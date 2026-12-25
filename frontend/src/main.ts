import { hydrateStatePrefs, loadAlbums, navigate, on, refreshSummary, specKey, state, syncRoute } from "./engine/store.js";
import { api } from "./engine/api.js";
import { bindKeys, platform, register as registerCommand, shellInfo } from "./engine/commands.js";
import { mountChrome, windowAction } from "./ui/chrome.js";
import { mountAndroid } from "./ui/android-window.js";
import { openAgents } from "./ui/components/agents.js";
import { openAssistant } from "./ui/components/assistant.js";
import { openKeywordManager, registerOrganize } from "./ui/components/organize.js";
import { mountImportsPage, mountKeywordsPage } from "./ui/components/pages.js";
import { mountPlacesPage, mountTripsPage, registerPlaces } from "./ui/components/places.js";
import { mountPetsPage, mountSubjectsPage, registerDiscover } from "./ui/components/discover.js";
import { advancedFindFlow } from "./ui/components/find.js";
import { registerEditor } from "./ui/components/editor.js";
import { registerAssetBodies } from "./ui/components/assetbodies.js";
import { registerOutputs } from "./ui/components/outputs.js";
import { mountMemoriesPage, mountMemoryPage, registerCurate } from "./ui/components/curate.js";
import { mountSharedPage, registerSharing } from "./ui/components/sharing.js";
import { mountDiskPage, mountLibraryPage, registerLibraryDrops } from "./ui/components/libmanage.js";
import { initPrefs, prefGet } from "./engine/prefstore.js";
import { loadDesktopEntry, setDesktopEntry } from "./engine/desktopentry.js";
import { scaleHost, shellScale } from "./engine/scalehost.js";
import { bootScale, syncScale, useScaleBridge, zoomIn, zoomOut, zoomReset } from "./ui/ui-scale.js";
import { hideBrowserMenu } from "./ui/browser-menu.js";
import { toast } from "./ui/toast.js";
import { openSession, showLockout } from "./engine/session.js";
import { applyTheme, loadTheme } from "./engine/theme.js";
import { mountBackground } from "./theme/background.js";
import { openSettings, registerBackground } from "./ui/components/settings.js";
import { mountHiddenPage } from "./ui/components/hidden.js";
import { mountSearchPage } from "./ui/components/search.js";
import type { FilterName } from "./engine/types.js";
import { h } from "./ui/dom.js";
import { iconEl } from "./ui/icons.js";
import { mountAlbumDetail, mountAlbumsPage } from "./ui/components/albums.js";
import { mountCollections } from "./ui/components/collections.js";
import { mountDedupPage } from "./ui/components/dedup.js";
import { mountGrid, setPreloadHud } from "./ui/components/grid.js";
import { mountImportPage } from "./ui/components/importer.js";
import { mountLibrary } from "./ui/components/library.js";
import { mountPeoplePage, mountPersonPage } from "./ui/components/people.js";
import { mountSelectBar } from "./ui/components/selectbar.js";
import { mountSidebar } from "./ui/components/sidebar.js";
import { mountTrashPage } from "./ui/components/trash.js";
import { mountViewer } from "./ui/components/viewer.js";

hideBrowserMenu();
if (!(await openSession())) {
  showLockout(document.getElementById("app") as HTMLElement);
  await new Promise<never>(() => undefined);
}
const [, host] = await Promise.all([initPrefs(), scaleHost()]);
if (host.shell) {
  useScaleBridge(shellScale);
  await syncScale();
}
bootScale();
hydrateStatePrefs();
{
  const boot = loadTheme();
  // Restore the saved desktop blur & re-assert the transparent webview backdrop.
  const win = { blur: boot.winBlur, clear: true };
  // Hidden-until-painted reveal: the shell keeps the window invisible until the
  // first frame is actually painted (double rAF), so launch shows a finished
  // app & never a backdrop flash.
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      void fetch("/api/system/window", { method: "POST", headers: { "content-type": "application/json", "x-dam-local": "1" }, body: JSON.stringify({ ready: true }) }).catch(() => undefined);
    });
  });
  void fetch("/api/system/window", { method: "POST", headers: { "content-type": "application/json", "x-dam-local": "1" }, body: JSON.stringify(win) }).catch(() => undefined);
}
setPreloadHud(prefGet<boolean>("preloadHud", false));
const themePrefs = loadTheme();
applyTheme(themePrefs);

let disposeBackground: (() => void) | null = null;
let remountTimer: number | undefined;

function bgHost(): HTMLElement {
  const app = document.getElementById("app") as HTMLElement;
  let holder = document.getElementById("bg-holder");
  if (!holder) {
    holder = h("div", { id: "bg-holder" });
    app.insertBefore(holder, app.firstChild);
  }
  return holder as HTMLElement;
}

function bgConfig(bg: { radius: number; glow: number; bloom: number }): Record<string, unknown> {
  const glow = Math.min(200, Math.max(0, bg.glow));
  const bloom = Math.min(200, Math.max(0, bg.bloom));
  return {
    pattern: "hexes",
    fillCells: false,
    cell: 46,
    corner: 5,
    lineWidth: 1.6,
    radius: bg.radius,
    strokeAlpha: Math.min(1, glow / 100),
    glowWidth: 1 + (Math.max(0, glow - 100) / 100) * 1.4,
    washAlpha: (bloom / 100) * 0.13,
  };
}

const backgroundControl = {
  enable(): void {
    if (!disposeBackground) {
      disposeBackground = mountBackground(bgHost(), bgConfig(loadTheme().bg)) as () => void;
    }
  },
  disable(): void {
    disposeBackground?.();
    disposeBackground = null;
  },
  update(bg: { radius: number; glow: number; bloom: number }): void {
    window.clearTimeout(remountTimer);
    remountTimer = window.setTimeout(() => {
      if (!disposeBackground) return;
      disposeBackground();
      disposeBackground = mountBackground(bgHost(), bgConfig(bg)) as () => void;
    }, 140);
  },
};
registerBackground(backgroundControl);
if (themePrefs.background) backgroundControl.enable();

let lastField: HTMLInputElement | HTMLTextAreaElement | HTMLElement | null = null;
document.addEventListener("focusin", (event) => {
  const target = event.target as HTMLElement;
  if (target.closest("input, textarea, [contenteditable=\"true\"]")) lastField = target;
});
const fieldReady = (): boolean => !!lastField && lastField.isConnected;
const editCommand = (name: string) => (): void => {
  if (!lastField) return;
  lastField.focus();
  if (name !== "paste") {
    document.execCommand(name);
    return;
  }
  void navigator.clipboard.readText()
    .then((text) => { document.execCommand("insertText", false, text); })
    .catch(() => toast("formDAM was not allowed to read the clipboard here; press Ctrl+V in the field instead", "error"));
};
const noModal = (): boolean => !document.querySelector(".modal-backdrop");
const go = (hash: string) => ({ run: () => navigate(hash) });
const desktopWindow = (): boolean => host.shell && platform() !== "android";
registerCommand("settings", { run: () => openSettings() });
registerCommand("import", go("#/import"));
registerCommand("libraries", go("#/libraries"));
registerCommand("disk", go("#/disk"));
registerCommand("quit", { run: () => windowAction("quit"), enabled: desktopWindow });
for (const [id, name] of [["undo", "undo"], ["redo", "redo"], ["cut", "cut"], ["copy", "copy"], ["paste", "paste"], ["select-all", "selectAll"]]) {
  registerCommand(id, { run: editCommand(name), enabled: fieldReady });
}
registerCommand("go-library", go("#/library"));
registerCommand("go-collections", go("#/collections"));
registerCommand("go-albums", go("#/albums"));
registerCommand("go-people", go("#/people"));
registerCommand("go-places", go("#/places"));
registerCommand("go-dedup", go("#/dedup"));
registerCommand("go-hidden", go("#/hidden"));
registerCommand("go-trash", go("#/trash"));
registerCommand("find", { run: () => advancedFindFlow(), enabled: noModal });
registerCommand("keywords", { run: () => openKeywordManager() });
registerCommand("zoom-in", { run: () => void zoomIn() });
registerCommand("zoom-out", { run: () => void zoomOut() });
registerCommand("zoom-reset", { run: () => void zoomReset() });
let desktopTitlebar = shellInfo()?.chrome === "row";
registerCommand("desktop-titlebar", {
  checked: () => desktopTitlebar,
  enabled: () => shellInfo()?.os === "linux",
  run: () => {
    const on = !desktopTitlebar;
    desktopTitlebar = on;
    void api("/system/window", { method: "POST", body: JSON.stringify({ desktop_titlebar: on }) })
      .then(() => toast(on ? "formDAM uses the desktop's titlebar from its next start" : "formDAM draws its own titlebar from its next start"))
      .catch((err: Error) => {
        desktopTitlebar = !on;
        toast(err.message, "error");
      });
  },
});
registerCommand("minimize", { run: () => windowAction("minimize"), enabled: desktopWindow });
registerCommand("maximize", { run: () => windowAction("maximize"), enabled: desktopWindow });
registerCommand("close", { run: () => windowAction("close"), enabled: desktopWindow });
registerCommand("agents", { run: () => openAgents() });
registerCommand("assistant", { run: () => openAssistant() });
registerCommand("about", { run: () => openSettings("app") });
registerCommand("providers", { run: () => openSettings("providers") });
registerCommand("notices", { run: () => openSettings("app") });
bindKeys();
mountChrome();
mountAndroid();

window.addEventListener("dragover", (event) => event.preventDefault());
window.addEventListener("drop", (event) => event.preventDefault());

const app = document.getElementById("app")!;
const content = h("main", { class: "content" });
mountSidebar(app);
app.append(content);
mountViewer(document.body);
registerOrganize();
registerPlaces();
registerDiscover();
registerEditor();
registerAssetBodies();
registerOutputs();
registerCurate();
registerSharing();
registerLibraryDrops();
mountSelectBar(document.body);

let teardown: (() => void) | null = null;

function plainShell(titleText: string): HTMLElement {
  const view = h("div", { class: "view" });
  const backBtn = h("button", { class: "icon-btn back-btn", type: "button", "aria-label": "Back" }, iconEl("back"));
  backBtn.addEventListener("click", () => {
    if (history.length > 1) history.back();
    else location.hash = "#/library";
  });
  content.append(
    h("div", { class: "topbar" }, backBtn, h("div", { class: "topbar-title" }, h("h1", {}, titleText)), h("span", { class: "topbar-spacer" })),
    view,
  );
  return view;
}

const scrollMemory = new Map<string, number>();
let lastRouteKey = "";

function saveScroll(): void {
  const scroller = content.querySelector<HTMLElement>(".view");
  if (lastRouteKey && scroller) scrollMemory.set(lastRouteKey, scroller.scrollTop);
}

function restoreScroll(key: string): void {
  lastRouteKey = key;
  const top = scrollMemory.get(key) ?? 0;
  requestAnimationFrame(() => {
    const scroller = content.querySelector<HTMLElement>(".view");
    if (scroller) scroller.scrollTop = top;
    requestAnimationFrame(() => {
      const again = content.querySelector<HTMLElement>(".view");
      if (again && Math.abs(again.scrollTop - top) > 2) again.scrollTop = top;
    });
  });
}

function render(): void {
  saveScroll();
  if (teardown) teardown();
  teardown = null;
  content.replaceChildren();
  const { view, param } = state.route;

  document.documentElement.classList.toggle("route-collections", view === "collections");
  if (view === "library" || view === "") {
    teardown = mountLibrary(content, "all", true);
  } else if (view === "f") {
    const filter = (param || "all") as FilterName;
    teardown = mountLibrary(content, filter, false);
  } else if (view === "collections") {
    teardown = mountCollections(plainShell("Collections"));
  } else if (view === "albums") {
    teardown = mountAlbumsPage(plainShell("Albums"), param ? Number(param) : null);
  } else if (view === "album") {
    teardown = mountAlbumDetail(plainShell("Album"), Number(param));
  } else if (view === "people") {
    teardown = mountPeoplePage(plainShell("People"));
  } else if (view === "person") {
    teardown = mountPersonPage(plainShell("People"), Number(param));
  } else if (view === "trash") {
    teardown = mountTrashPage(plainShell("Recently Deleted"));
  } else if (view === "hidden") {
    teardown = mountHiddenPage(plainShell("Hidden"));
  } else if (view === "search") {
    teardown = mountSearchPage(plainShell("Search"), param);
  } else if (view === "dedup") {
    teardown = mountDedupPage(plainShell("Duplicates"));
  } else if (view === "import") {
    teardown = mountImportPage(plainShell("Import"));
  } else if (view === "q") {
    let key: FilterName = "all";
    try {
      key = specKey(JSON.parse(param));
    } catch {
      key = "all";
    }
    teardown = mountLibrary(content, key, false);
  } else if (view === "imports") {
    teardown = mountImportsPage(plainShell("Imports"));
  } else if (view === "keywords") {
    teardown = mountKeywordsPage(plainShell("Keywords"));
  } else if (view === "places") {
    teardown = mountPlacesPage(plainShell("Places"));
  } else if (view === "trips") {
    teardown = mountTripsPage(plainShell("Trips"));
  } else if (view === "libraries") {
    teardown = mountLibraryPage(plainShell("Library"));
  } else if (view === "disk") {
    teardown = mountDiskPage(plainShell("Browse Disk"), param);
  } else if (view === "memories") {
    teardown = mountMemoriesPage(plainShell("Memories"));
  } else if (view === "memory") {
    teardown = mountMemoryPage(plainShell("Memory"), Number(param));
  } else if (view === "pets") {
    teardown = mountPetsPage(plainShell("Pets"));
  } else if (view === "subjects") {
    teardown = mountSubjectsPage(plainShell("Subjects & Content"));
  } else if (view === "shared") {
    teardown = mountSharedPage(plainShell("Sharing"));
  } else {
    const shell = plainShell("Library");
    teardown = mountGrid(shell, "all", true);
  }
  restoreScroll(location.hash || "#/library");
}

on("route", render);
window.addEventListener("hashchange", syncRoute);
syncRoute();
void refreshSummary();
void loadAlbums();
if (sessionStorage.getItem("dam.editsEnded")) {
  sessionStorage.removeItem("dam.editsEnded");
  toast("The open Edit With hand-over was ended. Changes saved in the other app will not come back.", "info", undefined, 7000);
}
void loadDesktopEntry().then((entry) => {
  if (entry.outcome !== "added") return;
  toast("formDAM was added to your applications menu. You can remove it now or turn this off at any time in Settings.", "info", {
    label: "Remove",
    run: () => {
      void setDesktopEntry(false).catch((err: Error) => toast(err.message, "error"));
    },
  }, 12000);
});
