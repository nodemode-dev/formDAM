# Manual: the Assistant and agents

formDAM's recognition (people and pets, Look Up, Clean Up, text in photos, visual search) runs on your computer with local models and needs no provider. The Assistant and agent programs are optional extras.

## Providers

Settings > **Providers** (or Help > Providers...):

1. Pick a **Provider**: OpenCode, OpenCode Go, Anthropic, OpenAI, xAI, Google, OpenRouter, Ollama or LM Studio, or **Add Your Own Provider** for any OpenAI-compatible address (Name, Address).
2. Choose the **Model** (List Models fills the list when the provider answers, or type a Model id).
3. **Paste a key** and Save Key (Remove Key deletes it). Keys stay in the system keychain, or where there is none in an encrypted file only you can read, and go only to that provider's address.
4. Tick **Use this provider for the Assistant**, and Save.

## The Assistant

Window > **Assistant** (Ctrl or Cmd+Shift+J) is off until you turn it on in Providers. Ask in plain words; it sends your question to the chosen provider and can run formDAM's own menu commands for you, such as opening Albums or Advanced Find. It sees no photos or file names unless you type them. A command it is not allowed to run answers "That command is not offered here."

## Agents

Window > **Agents...** (Ctrl or Cmd+Shift+A) lists the agent programs this computer has: Claude Code, Codex, OpenCode, Grok Build, Cursor, Antigravity and Ollama.

- **Start** opens one in a terminal on the library folder (Cursor and Antigravity open as editors).
- Programs that are not installed are listed under **Not found** with their install command; copy it and run it yourself. formDAM never installs them for you. Check Again looks again.
- **Ollama** counts when a server answers at the Ollama provider's address; Use in the Assistant, or Set Address.
- To let an agent read or change the library, turn on **Automation Access** in Settings > Privacy and give it the token. formDAM has no MCP server; agents use its local REST API (developers: [[Agents-and-MCP]]).

## On Android

Window > Agents offers the Assistant's provider, Ollama by its address, and Claude Code, Codex, OpenCode and Grok Build when they are installed in Termux (Start in Termux). When Termux is not ready it shows the two setup steps: install Termux and allow Run commands in Termux (Allow).

## Related

[[User-Manual]] · [[Manual-Settings]] · [[Manual-Vault-and-Privacy]]
