"""
Everything Jarvis can DO on your laptop. The LLM decides which tool to call.

Add your own: write a function, decorate it with @tool(...), done.
Mark anything destructive with dangerous=True and Jarvis will ask before doing it.
"""
import os
import re
import subprocess
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from urllib.parse import quote_plus

# Set by jarvis.py at startup
MEMORY = None
SPEAK = None   # callable(text) used by timers/reminders

_REGISTRY: dict = {}


def tool(description: str, params: dict | None = None, required: list | None = None,
         dangerous: bool = False):
    def wrap(fn):
        _REGISTRY[fn.__name__] = {
            "fn": fn,
            "dangerous": dangerous,
            "schema": {
                "type": "function",
                "function": {
                    "name": fn.__name__,
                    "description": description,
                    "parameters": {
                        "type": "object",
                        "properties": params or {},
                        "required": required or [],
                    },
                },
            },
        }
        return fn
    return wrap


def schemas(names: list | None = None) -> list:
    """All tool schemas, or only the named ones (fewer tools = faster, fewer mistakes)."""
    return [t["schema"] for n, t in _REGISTRY.items() if names is None or n in names]


def run(name: str, args: dict, confirm) -> str:
    """Execute a tool. `confirm(question) -> bool` is asked first for dangerous tools."""
    entry = _REGISTRY.get(name)
    if not entry:
        return f"Error: no tool named {name}."
    if entry["dangerous"] and not confirm(f"This will {name.replace('_', ' ')}. Shall I proceed?"):
        return "User declined. Action cancelled."
    try:
        return str(entry["fn"](**(args or {})))
    except TypeError as e:
        return f"Error: bad arguments for {name}: {e}"
    except Exception as e:  # tools should never crash the assistant
        return f"Error while running {name}: {e}"


# ---------------------------------------------------------------------------
# Info
# ---------------------------------------------------------------------------
@tool("Get the current date and time.")
def get_datetime():
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


@tool("Get laptop health: CPU, RAM, disk and battery.")
def system_status():
    import psutil
    out = [f"CPU {psutil.cpu_percent(interval=0.5)}%",
           f"RAM {psutil.virtual_memory().percent}%",
           f"Disk C: {psutil.disk_usage('C:/' if os.name == 'nt' else '/').percent}% used"]
    b = psutil.sensors_battery()
    if b:
        out.append(f"Battery {b.percent:.0f}% ({'charging' if b.power_plugged else 'on battery'})")
    return ", ".join(out)


# ---------------------------------------------------------------------------
# Apps & web
# ---------------------------------------------------------------------------
APP_ALIASES = {
    "chrome": "chrome", "browser": "chrome", "edge": "msedge",
    "notepad": "notepad", "calculator": "calc", "calc": "calc",
    "vscode": "code", "vs code": "code", "code": "code",
    "file explorer": "explorer", "explorer": "explorer", "files": "explorer",
    "settings": "ms-settings:", "task manager": "taskmgr",
    "terminal": "wt", "cmd": "cmd", "command prompt": "cmd",
    "spotify": "spotify:", "whatsapp": "whatsapp:", "camera": "microsoft.windows.camera:",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt", "discord": "discord:",
    "teams": "msteams:", "vlc": "vlc", "paint": "mspaint",
}

# process names for closing apps
PROCESS_NAMES = {
    "chrome": "chrome.exe", "google chrome": "chrome.exe", "browser": "chrome.exe",
    "edge": "msedge.exe", "notepad": "notepad.exe", "calculator": "CalculatorApp.exe",
    "calc": "CalculatorApp.exe", "vscode": "Code.exe", "vs code": "Code.exe", "code": "Code.exe",
    "spotify": "Spotify.exe", "whatsapp": "WhatsApp.exe", "task manager": "Taskmgr.exe",
    "terminal": "WindowsTerminal.exe", "cmd": "cmd.exe", "command prompt": "cmd.exe",
    "word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE",
    "discord": "Discord.exe", "teams": "ms-teams.exe", "vlc": "vlc.exe", "paint": "mspaint.exe",
    "settings": "SystemSettings.exe", "camera": "WindowsCamera.exe",
}
PROTECTED = {"explorer.exe", "python.exe", "pythonw.exe", "ollama.exe", "ollama app.exe",
             "svchost.exe", "winlogon.exe", "csrss.exe", "lsass.exe", "dwm.exe"}


@tool("Open an application on the laptop.",
      {"name": {"type": "string", "description": "App name, e.g. 'chrome', 'vscode', 'spotify'"}},
      ["name"])
def open_app(name: str = ""):
    if not name.strip():
        return "Error: which app? Pass its name."
    target = APP_ALIASES.get(name.lower().strip(), name.strip())
    if re.search(r'[&|<>^"%]', target):
        return "Refused: suspicious characters in app name."
    subprocess.Popen(f'start "" "{target}"', shell=True)
    return f"Opened {name}."


@tool("Open a website, or search Google if given a search phrase.",
      {"query": {"type": "string", "description": "A URL like youtube.com, or words to search"}},
      ["query"])
def open_website(query: str):
    q = query.strip()
    if re.match(r"^(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?$", q):
        url = q if q.startswith("http") else "https://" + q
    else:
        url = "https://www.google.com/search?q=" + q.replace(" ", "+")
    webbrowser.open(url)
    return f"Opened {url}"


@tool("Search YouTube and open the results.",
      {"query": {"type": "string", "description": "What to search for on YouTube"}}, ["query"])
def youtube_search(query: str):
    webbrowser.open("https://www.youtube.com/results?search_query=" + quote_plus(query.strip()))
    return f"Opened YouTube results for '{query}'."


@tool("Search Google and open the results.",
      {"query": {"type": "string"}}, ["query"])
def google_search(query: str):
    webbrowser.open("https://www.google.com/search?q=" + quote_plus(query.strip()))
    return f"Opened Google results for '{query}'."


@tool("Close a running application.",
      {"name": {"type": "string", "description": "App name, e.g. 'chrome', 'spotify'"},
       "force": {"type": "boolean", "description": "Force-kill if it won't close normally (may lose unsaved work)"}},
      ["name"])
def close_app(name: str = "", force: bool = False):
    if not name.strip():
        return "Error: which app? Pass its name."
    key = name.lower().strip()
    exe = PROCESS_NAMES.get(key) or (key if key.endswith(".exe") else key.replace(" ", "") + ".exe")
    if not re.fullmatch(r"[\w .-]+\.exe", exe, re.I):
        return "Refused: suspicious process name."
    if exe.lower() in PROTECTED:
        return "Refused: that's a system process I shouldn't close."
    cmd = ["taskkill", "/IM", exe, "/T"] + (["/F"] if force else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout + r.stderr).lower()
    if r.returncode == 0:
        return f"Closed {name}."
    if "not found" in out:
        return f"{name} isn't running."
    if "forcefully" in out and not force:
        return f"Error: {name} refused to close normally. It can be force-closed (unsaved work may be lost)."
    return f"Error: couldn't close {name}."


@tool("Control media playback and volume.",
      {"action": {"type": "string",
                  "enum": ["play_pause", "next", "previous", "volume_up", "volume_down", "mute"]},
       "steps": {"type": "integer", "description": "How many volume steps (default 5)"}},
      ["action"])
def media_control(action: str, steps: int = 5):
    import pyautogui
    keys = {"play_pause": "playpause", "next": "nexttrack", "previous": "prevtrack",
            "volume_up": "volumeup", "volume_down": "volumedown", "mute": "volumemute"}
    presses = max(1, min(int(steps), 25)) if action.startswith("volume") else 1
    pyautogui.press(keys[action], presses=presses)
    return f"Done: {action}."


@tool("Take a screenshot and save it to Pictures/Jarvis.")
def take_screenshot():
    import pyautogui
    folder = Path.home() / "Pictures" / "Jarvis"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"screenshot_{datetime.now():%Y%m%d_%H%M%S}.png"
    pyautogui.screenshot().save(path)
    return f"Saved to {path}"


@tool("Search for files by name in Desktop, Documents and Downloads.",
      {"query": {"type": "string", "description": "Part of the file name"}}, ["query"])
def search_files(query: str):
    q = query.lower()
    hits = []
    for base in ("Desktop", "Documents", "Downloads"):
        root = Path.home() / base
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and d != "node_modules"]
            for f in filenames:
                if q in f.lower():
                    hits.append(str(Path(dirpath) / f))
                    if len(hits) >= 10:
                        return "\n".join(hits)
    return "\n".join(hits) if hits else "No matching files found."


@tool("Open a file or folder by its full path.",
      {"path": {"type": "string"}}, ["path"])
def open_path(path: str):
    p = Path(path)
    if not p.exists():
        return "That path doesn't exist."
    os.startfile(str(p))  # Windows
    return f"Opened {p.name}."


# ---------------------------------------------------------------------------
# Time
# ---------------------------------------------------------------------------
@tool("Set a timer or reminder that Jarvis will announce out loud.",
      {"minutes": {"type": "number"},
       "label": {"type": "string", "description": "What the reminder is for"}},
      ["minutes"])
def set_timer(minutes: float, label: str = "Timer"):
    def ring():
        if SPEAK:
            SPEAK(f"Reminder: {label}. Your {minutes:g} minutes are up.")
    t = threading.Timer(float(minutes) * 60, ring)
    t.daemon = True
    t.start()
    return f"Timer set for {minutes:g} minutes: {label}."


# ---------------------------------------------------------------------------
# Memory
# ---------------------------------------------------------------------------
@tool("Save a lasting fact about the user (preferences, people, goals, routines). "
      "Use whenever the user shares something worth remembering.",
      {"fact": {"type": "string"}}, ["fact"])
def remember(fact: str):
    MEMORY.add_fact(fact)
    return "Stored."


@tool("Forget stored facts containing a keyword.",
      {"keyword": {"type": "string"}}, ["keyword"])
def forget(keyword: str):
    n = MEMORY.forget(keyword)
    return f"Forgot {n} fact(s)."


# ---------------------------------------------------------------------------
# System (dangerous, always confirmed)
# ---------------------------------------------------------------------------
@tool("Lock the laptop screen.")
def lock_pc():
    subprocess.Popen("rundll32.exe user32.dll,LockWorkStation", shell=True)
    return "Locked."


@tool("Shut down the laptop.", dangerous=True)
def shutdown_pc():
    subprocess.Popen("shutdown /s /t 15", shell=True)
    return "Shutting down in 15 seconds."


@tool("Restart the laptop.", dangerous=True)
def restart_pc():
    subprocess.Popen("shutdown /r /t 15", shell=True)
    return "Restarting in 15 seconds."
