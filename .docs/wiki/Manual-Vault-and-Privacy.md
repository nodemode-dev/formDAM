# Manual: the vault and privacy

## Hidden, Recently Deleted and private albums

- **Hide** (viewer or selection bar) moves items to **Hidden** (Utilities). They leave the library views and are encrypted in the vault.
- **Delete** or **Move to Recently Deleted** moves items to **Recently Deleted**, where they wait 30 days before permanent removal. Restore puts them back ("Restored to Library"); Delete forever and Empty Trash remove them now.
- A **private album** (tick "Private album (passkey required to open)" when you make it) is encrypted with its own passkey. Private albums are never shared or synced.

All three are encrypted at rest in the library's vault folder. To open Hidden or Recently Deleted, enter the **vault passkey**; the first time, **Set a vault passkey** and Set & Unlock. Settings > Vault & Keychain changes it (Current vault passkey, Update the saved passkey). After ten wrong tries in five minutes the vault waits before it accepts another.

## Files added in place

Files imported as **Referenced** stay in their own folders. When you hide, delete or make one private, formDAM asks first, encrypts the original into the vault, checks the encrypted copy against it, and only then removes the plain file (with a sidecar formDAM wrote). **Restore** puts it back where it was, or beside that place under a new name if the place is taken. **Delete forever** gives such a file back to its place rather than destroying it: formDAM never deletes a file it was only pointed at.

**Plain copies of protected items**: versions before this change left the original where it was. formDAM looks in the folders it has imported from or browsed (never the whole disk) for files that match protected items, and Settings > Vault & Keychain lists them (Show Plain Copies). Each moves into the vault (Move into the Vault) or is ignored, only when you choose. Scan Again repeats the search.

## Sharing without location

Exports, packages and web galleries leave location out unless you include it, and PDFs are rebuilt without their metadata (or flattened, only with your agreement) ([[Manual-Import-Export-and-Sharing]]).

## Automation Access

Settings > **Privacy**, **Automation Access (scripts, AI agents & MCP tools)**. Off (the default): only this window and the formDAM app can use the library. On: formDAM shows a token once; Copy Token gives it to a script or agent, New Token replaces it, and turning it off revokes it at once. Even with a token, Hidden, Recently Deleted and private albums stay closed to scripts.

## Nothing leaves your computer

The engine answers only connections from this computer. No photo, coordinate or search leaves it, places come from data bundled with formDAM, and the recognition models run on your machine. The only things that go out are what you send yourself and, if you turn on the Assistant, your questions to the provider you chose.

## Related

[[User-Manual]] · [[Manual-Settings]] · [[Vault-and-Security]]
