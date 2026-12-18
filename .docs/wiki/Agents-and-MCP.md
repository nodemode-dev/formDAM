# Agents and MCP

formDAM has **no MCP server** of its own and claims none (no form-app manifest; formcompiler's `agents.mcp` is false for it). Agents and scripts reach a running formDAM through its loopback REST API with an Automation Access token. Inside the app, Window > Agents starts agent programs on the library folder, and Window > Assistant runs formDAM's own menu commands through a language model provider.

## Layout

| Path | What lives there |
| --- | --- |
| `backend/app/routers/automation.py`, `backend/app/security.py` | Automation Access: the token, its rotation, and the guard that refuses scripts until it is on |
| `backend/app/services/agents.py`, `backend/app/routers/agents.py` | The agent programs: Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity and Ollama; where each is found, its install command, and starting it in a terminal on the library folder |
| `frontend/src/ui/components/agents.ts` | Window > Agents |
| `backend/app/services/providers.py`, `backend/app/routers/assistant.py`, `frontend/src/ui/components/providers.ts`, `frontend/src/ui/components/assistant.ts` | Settings > Providers and Window > Assistant |
| `.claude/skills/formdam-automation/SKILL.md` | How an agent drives a running formDAM through the REST API |
| `.claude/skills/formdam-skillset/SKILL.md` | The map of the code, for agents changing formDAM |

## Transports

| Transport | How |
| --- | --- |
| REST over HTTP on 127.0.0.1 | Port 8000 from source; the desktop app picks a free port at each start; on Android the engine has its own loopback port. Every request carries `x-dam-automation: [token]`; every POST, PUT, PATCH or DELETE also `x-dam-local: 1` |
| MCP | Not available. An MCP-only client needs a bridge of its own to the REST API |

Useful routes (from the automation skill): `GET /api/health`, `GET /api/summary`, `GET /api/media/search?q=...`, `GET /api/media/{id}` and `GET /api/media/{id}/details`, `POST /api/import` (a job; copies unless `"move": true`), `GET /api/jobs/{job_id}`, `GET` and `POST /api/albums`, `POST /api/albums/{id}/items`, `GET` and `POST /api/keywords`, and on Android `GET /api/system/android`.

## Connecting each agent

| Agent | How |
| --- | --- |
| Claude Code, Codex, OpenCode, Grok Build | Window > Agents > Start opens it in a terminal on the library folder. Turn on Automation Access in Settings > Privacy and give it the token; the `formdam-automation` skill explains the routes |
| Cursor, Antigravity | Window > Agents > Start opens them as editors on the library folder; same token |
| Ollama | Listed when a server answers at the Ollama provider's address; Use in the Assistant |
| Any script | The token from Settings > Privacy, with the headers above |

Programs that are not installed are listed under Not found with their install command (copied with one click), never installed for you. On Android, Window > Agents offers Claude Code, Codex, OpenCode and Grok Build when Termux has them (Start in Termux), Ollama by its address, and Termux's two setup steps otherwise; Cursor and Antigravity never appear there.

## The contract

1. Agents get no path around Automation Access: off means refused.
2. Vault contents are never available to an agent; only the window unlocks them.
3. The Assistant sees no photos or file names unless the person types them, and runs only formDAM's own menu commands.

## Related

[[Vault-and-Security]] · [[Manual-AI-and-Agents]] · [[Android]]
