# Interface

The window is vanilla TypeScript and Vite in `frontend/src/`, with inline `currentColor` icons and no interface framework. It renders what the engine answers and dispatches changes; it never holds a second copy of the catalog. The engine can serve the built window itself after `npm run build`.

## Layout

| Path | What lives there |
| --- | --- |
| `frontend/src/main.ts` | Boot: the session, the store, the chrome, the components |
| `frontend/src/engine/api.ts`, `frontend/src/engine/session.ts` | Engine calls with the local header; the per-launch key traded for the session cookie |
| `frontend/src/engine/store.ts`, `frontend/src/engine/types.ts` | The window's state: the current view, the selection, the viewer |
| `frontend/src/engine/commands.json`, `frontend/src/engine/commands.ts` | The one command list: menus, labels, shortcuts and which platforms show each item. The menus, the macOS menu bar, the Assistant and Android's menu row all read it |
| `frontend/src/ui/chrome.ts` | The titlebar and menu row on Linux, Windows and Android; nothing drawn on macOS |
| `frontend/src/ui/components/` | The panes: `sidebar.ts`, `library.ts`, `grid.ts`, `viewer.ts`, `infopanel.ts`, `editor.ts`, `albums.ts`, `people.ts`, `places.ts`, `map.ts`, `search.ts`, `find.ts`, `organize.ts`, `importer.ts`, `outputs.ts`, `sharing.ts`, `packages.ts`, `trash.ts`, `hidden.ts`, `dedup.ts`, `settings.ts`, `privacy.ts`, `providers.ts`, `assistant.ts`, `agents.ts` and the rest |
| `frontend/src/ui/contextmenu.ts`, `frontend/src/ui/modal.ts`, `frontend/src/ui/prompt.ts`, `frontend/src/ui/toast.ts` | Right-click menus (at most three quarters of the window tall, with a more-below hint), dialogs, prompts, notices |
| `frontend/src/ui/browser-menu.ts` | Hides the browser's own right-click menu everywhere but in text fields |
| `frontend/src/ui/ui-scale.ts`, `frontend/src/engine/scalehost.ts` | Interface size, 50 to 200%, kept by the app and applied before the library paints |
| `frontend/src/theme/` | `tokens.css`, the Glass look (`glass.css`), AMOLED Black (`amoled.css`), the animated background and the icon set |
| `frontend/src/ui/android-window.ts`, `frontend/src/styles/android.css`, `frontend/src/engine/android.ts` | The window on Android: form factor, the touch-sized menu row, the Termux bridge |

## How it works

The sidebar chooses a view (Library, Collections, Albums, People, Places and the utilities); the grid loads thumbnails lazily into space it reserved, so nothing jumps as images arrive. Selecting shows the selection bar with the actions for the chosen items. The viewer opens one item full size with its info panel; the editor works on a copy of the settings and saves them as one change.

## The contract

1. Every container exists in its final layout before the first paint; lists are patched by key, never rebuilt (`frontend/src/ui/keyed.ts`).
2. A new menu item goes into `frontend/src/engine/commands.json`, with its `only` platforms when it does not apply everywhere.
3. Colours and spacing come from `frontend/src/theme/tokens.css`; icons are inline SVG from `frontend/src/ui/icons.ts` and `icons-extra.ts`.
4. Single-key shortcuts (ratings, labels, reject, favourite, keyword shortcuts) do nothing while a field has focus; menu shortcuts all carry Ctrl or Cmd. On macOS the system menu bar handles the menu shortcuts, so `bindKeys` in `frontend/src/engine/commands.ts` does not.

## Checks

`cd frontend && npm test` runs the vitest suite in `frontend/tests/`; `npm run build` type-checks and builds; CI's window smoke runs `frontend/tests/window` with Playwright.

## Related

[[Architecture]] · [[Engine]] · [[User-Manual]]
