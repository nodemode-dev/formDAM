# Vault and Security

formDAM keeps every original safe and refuses every connection that is not from this computer. This page covers the local-only guard, the window session, Automation Access, the vault, files added in place, and keys.

## Layout

| Path | What lives there |
| --- | --- |
| `backend/app/security.py` | The local-only guard (`local_only_guard`): loopback hosts and the window's origins only, the `x-dam-local: 1` header on every write, the session and the automation token |
| `backend/app/routers/automation.py` | `POST /api/session` (the per-launch key traded for an HttpOnly cookie) and Automation Access: `GET /api/system/automation`, `POST /api/system/automation/rotate` |
| `backend/app/routers/guard.py` | Reads the vault token from the `x-dam-vault` header |
| `backend/app/vault.py` | The vault passkey: scrypt hashing, unlock tokens that last 30 minutes, at most ten failed tries in five minutes |
| `backend/app/vaultcrypt.py` | Encryption at rest: an X25519 key pair per vault and per private album, files encrypted in streamed parts, the private key wrapped by the passkey |
| `backend/app/services/vaultrefs.py`, `backend/app/services/plainscan.py`, `backend/app/routers/plaincopies.py` | Files added in place that became protected, and the scan for plain copies left by older versions |
| `backend/app/form_secrets.py`, `backend/app/services/keys.py` | Provider keys: the system keychain first, else an encrypted secrets file with its key kept apart (the family's shared store, never edited here) |
| `backend/app/services/gpsscrub.py`, `backend/app/services/pdfstrip.py`, `backend/app/services/pdfflatten.py` | Sharing without location: metadata removed from exports, PDFs rebuilt, or flattened only when the person agrees |

## How it works

- **Local only.** The engine answers only loopback hosts. The window proves itself with the per-launch key, traded once for a session cookie; scripts are refused until Automation Access is turned on in Settings > Privacy, which shows a token once (Copy Token, New Token). Turning it off revokes the token at once.
- **The vault.** Hidden, Recently Deleted and private albums are encrypted in the library's vault folder. Only the window unlocks them, with the vault passkey; a script or agent never can. Recently Deleted keeps items for 30 days (`FORMDAM_TRASH_DAYS`).
- **Files added in place.** They stay in their own folders until you hide, delete or make one private. Then formDAM asks first, encrypts the original into the vault, checks the encrypted copy against it and only then removes the plain file; a sidecar formDAM wrote goes with it. Restoring puts the file back where it was (or beside it under a new name). Delete forever gives a file added in place back to its place rather than destroying it.
- **Plain copies from older versions.** Before this change, protecting a file added in place left the original where it was. formDAM scans the folders it has imported from or browsed (never the whole disk) for files whose SHA-256 matches a protected item; Settings > Vault & Keychain lists them, and each moves into the vault or is ignored only when you choose.

## The contract

1. No route that changes anything is reachable without the local header and a session or token.
2. Vault contents are decrypted only for the window, after the passkey.
3. formDAM never deletes a file it was only pointed at.
4. Nothing leaves the machine unless the person sends it: no telemetry, no map tiles, no model calls except the provider the person chose for the Assistant.

## Related

[[Engine]] · [[Agents-and-MCP]] · [[Manual-Vault-and-Privacy]]
