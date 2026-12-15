"""The agent dock (CONTRACTS.md C3): which agent programs this computer has, how to install the missing ones, and
starting one in a terminal window on the library folder. The providers entry and Ollama by its address come from
providers.py. On Android the dock lists the providers and Ollama by address only; agents in Termux are found and
started by the Android app itself (Termux.kt), never by the engine."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..config import is_android, library_root
from . import providers


@dataclass(frozen=True)
class Agent:
    id: str
    label: str
    programs: tuple
    install: str
    install_windows: str
    editor: tuple = ()


AGENTS = (
    Agent("claude-code", "Claude Code", ("claude",), "curl -fsSL https://claude.ai/install.sh | bash", "irm https://claude.ai/install.ps1 | iex"),
    Agent("codex", "Codex", ("codex",), "npm install -g @openai/codex", "npm install -g @openai/codex"),
    Agent("opencode", "OpenCode", ("opencode",), "curl -fsSL https://opencode.ai/install | bash", "npm install -g opencode-ai"),
    Agent("grok-build", "Grok Build", ("grok",), "curl -fsSL https://x.ai/cli/install.sh | bash", "irm https://x.ai/cli/install.ps1 | iex"),
    Agent("cursor", "Cursor", ("cursor-agent", "cursor"), "curl https://cursor.com/install -fsS | bash", "irm 'https://cursor.com/install?win32=true' | iex", ("cursor",)),
    Agent("antigravity", "Antigravity", ("antigravity", "agy"), "curl -fsSL https://antigravity.google/cli/install.sh | bash",
          "irm https://antigravity.google/cli/install.ps1 | iex", ("antigravity",)),
    Agent("ollama", "Ollama", ("ollama",), "curl -fsSL https://ollama.com/install.sh | sh", "irm https://ollama.com/install.ps1 | iex"),
)
LINUX_TERMINALS = (
    ("x-terminal-emulator", ("-e",)), ("gnome-terminal", ("--",)), ("konsole", ("-e",)), ("xfce4-terminal", ("-x",)),
    ("mate-terminal", ("-x",)), ("tilix", ("-e",)), ("kitty", ()), ("alacritty", ("-e",)), ("foot", ()),
    ("wezterm", ("start", "--")), ("xterm", ("-e",)),
)


class AgentError(RuntimeError):
    def __init__(self, message: str, status: int = 409) -> None:
        super().__init__(message)
        self.status = status


def _search_path() -> str:
    home = os.path.expanduser("~")
    extra = [os.path.join(home, p) for p in (".local/bin", ".npm-global/bin", ".bun/bin", ".opencode/bin", ".cargo/bin", ".grok/bin")]
    extra += ["/opt/homebrew/bin", "/usr/local/bin"]
    if os.name == "nt":
        extra += [os.path.join(os.environ.get("APPDATA", home), "npm"),
                  os.path.join(os.environ.get("LOCALAPPDATA", home), "Programs", "Ollama")]
    parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return os.pathsep.join(parts + [p for p in extra if p not in parts])


def find(agent: Agent) -> Optional[str]:
    where = _search_path()
    for name in agent.programs:
        found = shutil.which(name, path=where)
        if found:
            return found
    return None


def _ollama_entry() -> Optional[dict]:
    return providers.find(providers.load(), "ollama")


def listing() -> Dict[str, object]:
    ollama = _ollama_entry() or {}
    address = str(ollama.get("base_url") or "")
    serving = bool(address) and providers.answers(address)
    rows: List[dict] = []
    if is_android():
        rows.append({"id": "ollama", "label": "Ollama", "found": serving, "server": serving, "address": address, "path": None,
                     "install": "", "model": ollama.get("model") or ""})
        return {"platform": "android", "agents": rows, "providers": providers.load()["active"], "folder": library_root()}
    windows = os.name == "nt"
    for agent in AGENTS:
        path = find(agent)
        row = {"id": agent.id, "label": agent.label, "found": bool(path), "path": path, "server": False,
               "install": "" if path else (agent.install_windows if windows else agent.install)}
        if agent.id == "ollama":
            row.update(found=bool(path) or serving, server=serving, address=address, model=ollama.get("model") or "",
                       install="" if (path or serving) else row["install"])
        rows.append(row)
    return {"platform": sys.platform, "agents": rows, "providers": providers.load()["active"], "folder": library_root()}


def _clean_env() -> Dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(("FORMDAM_", "DAM_", "DAMP_"))}


def _terminal(argv: List[str], folder: str) -> None:
    env = _clean_env()
    if sys.platform == "darwin":
        line = "cd " + shlex.quote(folder) + " && " + " ".join(shlex.quote(a) for a in argv)
        quoted = line.replace("\\", "\\\\").replace('"', '\\"')
        subprocess.Popen(["osascript", "-e", 'tell application "Terminal" to activate',
                          "-e", f'tell application "Terminal" to do script "{quoted}"'],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        subprocess.Popen(["cmd.exe", "/k", *argv], cwd=folder, env=env, creationflags=flags)
        return
    wanted = os.environ.get("TERMINAL", "")
    choices = ([(wanted, ("-e",))] if wanted else []) + list(LINUX_TERMINALS)
    for name, flag in choices:
        program = shutil.which(name)
        if program:
            subprocess.Popen([program, *flag, *argv], cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return
    raise AgentError("No terminal program was found on this computer (looked for x-terminal-emulator, GNOME Terminal, Konsole, "
                     "Xfce Terminal, kitty, Alacritty, foot, WezTerm and xterm). Set TERMINAL to the one you use.")


def start(agent_id: str) -> Dict[str, str]:
    if is_android():
        raise AgentError("On Android, agent programs start in Termux from the dock, not from the engine")
    agent = next((a for a in AGENTS if a.id == agent_id), None)
    if agent is None:
        raise AgentError("No such agent", 404)
    path = find(agent)
    if not path:
        raise AgentError(f"{agent.label} is not installed. Install it with: {agent.install_windows if os.name == 'nt' else agent.install}")
    folder = library_root()
    if not os.path.isdir(folder):
        raise AgentError(f"The library folder {folder} is not there")
    argv = [path]
    if agent.id == "ollama":
        model = str((_ollama_entry() or {}).get("model") or "")
        if not model:
            raise AgentError(f"Choose a model for Ollama in {providers.WHERE} first")
        argv = [path, "run", model]
    try:
        if os.path.splitext(os.path.basename(path))[0].lower() in agent.editor:
            subprocess.Popen([path, folder], cwd=folder, env=_clean_env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=os.name != "nt")
            return {"started": agent.label, "how": "editor"}
        _terminal(argv, folder)
    except OSError as exc:
        raise AgentError(f"{agent.label} could not be started: {exc}") from None
    return {"started": agent.label, "how": "terminal"}
