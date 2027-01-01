"""Madz voice intents: turn a spoken (or typed) command into an action on this PC.

Fully offline and instant: a small rule-based parser handles the everyday
commands (apps, files, folders, volume, brightness, lock, screenshot, wifi...).
Anything it does not understand falls back to the local AI (madz_ai), which may
propose ONE shell command -- that one is only run after the user approves it.

English, Tanglish and a little Tamil are understood, e.g.
  "open firefox" / "firefox open pannu" / "close spotify"
  "open downloads folder" / "show my documents"
  "find file resume" / "open file budget.xlsx"
  "create folder projects" / "delete file notes.txt" (goes to Trash, asks first)
  "volume up" / "mute" / "brightness down" / "lock screen" / "take screenshot"
"""
from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path.home()

FOLDERS = {
    "home": HOME, "downloads": HOME / "Downloads", "download": HOME / "Downloads",
    "documents": HOME / "Documents", "document": HOME / "Documents", "docs": HOME / "Documents",
    "pictures": HOME / "Pictures", "photos": HOME / "Pictures", "images": HOME / "Pictures",
    "music": HOME / "Music", "songs": HOME / "Music", "videos": HOME / "Videos", "movies": HOME / "Videos",
    "desktop": HOME / "Desktop", "trash": None,
}

# Friendly names people say -> words found in the app's .desktop Name
ALIASES = {
    "files": "dolphin", "file manager": "dolphin", "explorer": "dolphin", "file explorer": "dolphin",
    "browser": "firefox", "internet": "firefox", "web": "firefox", "chrome": "chromium",
    "terminal": "konsole", "settings": "system settings", "control panel": "system settings",
    "calculator": "kcalc", "task manager": "system monitor", "app store": "discover", "store": "discover",
    "word": "libreoffice writer", "excel": "libreoffice calc", "powerpoint": "libreoffice impress",
    "notepad": "kate", "editor": "kate", "text editor": "kate", "code": "visual studio code",
    "vs code": "visual studio code", "vscode": "visual studio code", "camera": "kamoso",
    "music player": "elisa", "video player": "vlc", "jarvis": "madz ai", "assistant": "madz ai",
}

# Tanglish / Tamil verbs -> English verb
_VERBS = [
    (r"\b(thira|thiravu|thirakku|open pannu|open panu|open pannunga|kaattu|kaatu|show pannu|launch pannu)\b", "open"),
    (r"\b(moodu|mudu|close pannu|close panu|niruthu|stop pannu|kill pannu)\b", "close"),
    (r"\b(thedu|thedi|find pannu|search pannu|kandupidi)\b", "find"),
    (r"\b(azhi|delete pannu|remove pannu|thookku|thooku)\b", "delete"),
    (r"\b(create pannu|uruvaakku|new folder podu|folder podu)\b", "create"),
    (r"\b(sathama|satham koodu|volume koodu|volume ethu)\b", "volume up"),
    (r"\b(satham korai|volume korai|volume irakku)\b", "volume down"),
    ("திற", "open"), ("மூடு", "close"), ("தேடு", "find"),
]

FILLER = re.compile(r"\b(please|pls|plz|can you|could you|would you|for me|the|my|a|an|app|application|"
                    r"program|now|da|di|bro|machi|nga|ah|madz|hey|ok|okay)\b")


@dataclass
class Intent:
    kind: str                       # open_app, close_app, open_folder, find_file, open_file, create_folder,
                                    # trash_file, volume, brightness, lock, screenshot, vision, phone, wifi,
                                    # gaming, time, access (Madz Easy switch), help, ai
    arg: str = ""
    extra: dict = field(default_factory=dict)


def _wants_screen(text: str) -> bool:
    try:
        from vision import wants_screen
    except ImportError:
        return False
    return wants_screen(text)


def normalise(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"^((please|pls|can you|could you|would you|hey madz|hey mads|madz|mads|okay|ok)\s+)+", "", t)
    for pat, rep in _VERBS:
        t = re.sub(pat, rep, t)
    # "firefox open" (Tamil word order) -> "open firefox"
    m = re.match(r"^(.+?)\s+(open|close|find|delete)$", t)
    if m:
        t = f"{m.group(2)} {m.group(1)}"
    return re.sub(r"\s+", " ", t).strip(" .,!?")


def _clean(arg: str) -> str:
    return re.sub(r"\s+", " ", FILLER.sub(" ", arg)).strip(" .,!?")


def parse(text: str) -> Intent:
    t = normalise(text)
    if not t:
        return Intent("none")

    # --- system controls
    if re.search(r"\b(unmute)\b", t):
        return Intent("volume", "unmute")
    if re.search(r"\b(mute|silence|silent)\b", t):
        return Intent("volume", "mute")
    m = re.search(r"\b(volume|sound)\b.*\b(up|down|increase|decrease|louder|lower|higher|max|full)\b|"
                  r"\b(louder|quieter)\b", t)
    if m:
        up = re.search(r"\b(up|increase|louder|higher|max|full)\b", t) is not None
        return Intent("volume", "up" if up else "down")
    m = re.search(r"\bbrightness\b.*\b(up|down|increase|decrease|higher|lower|max|full|dim)\b|\b(brighter|dimmer|dim)\b", t)
    if m:
        up = re.search(r"\b(up|increase|higher|max|full|brighter)\b", t) is not None
        return Intent("brightness", "up" if up else "down")
    if re.search(r"\block (the )?(screen|computer|pc)\b|^lock$", t):
        return Intent("lock")
    if re.search(r"\b(screenshot|screen shot|capture (the )?screen)\b", t):
        return Intent("screenshot")
    if _wants_screen(text) or _wants_screen(t):
        return Intent("vision", text.strip())
    if re.search(r"\b(find|ring|where is|where'?s|call|search) (my |en )?(phone|mobile|iphone)\b|"
                 r"\b(phone|mobile) (enga|engey|kanom|kaanom|ring pannu)\b", t):
        return Intent("phone", "ring")
    m = re.search(r"\b(wifi|wi-fi|wi fi|internet)\b.*\b(on|off)\b|\bturn (on|off) (the )?(wifi|wi-fi|wi fi)\b", t)
    if m:
        return Intent("wifi", "on" if re.search(r"\bon\b", t) else "off")
    m = re.search(r"\b(gaming|game|gamer)\s*mode\b", t)
    if m:
        off = re.search(r"\b(off|stop|disable|exit|close)\b", t) is not None
        return Intent("gaming", "off" if off else "on")
    if re.search(r"\bwhat('?s| is) the time\b|\btime (enna|ippo)\b|^time$", t):
        return Intent("time")

    # --- Madz Easy: comfort switches ("bigger text", "text periya pannu", "zoom on") and plain help
    try:
        import easy
        # "open zoom" is the Zoom app, not the magnifier
        hit = None if re.match(r"^(open|launch|start|run|close|quit|exit|kill|find|search)\b", t) else easy.switch_for(text)
    except Exception:
        hit = None
    if hit:
        return Intent("access", hit[0], {"on": hit[1]})
    if re.search(r"^(how (do|can) i|how to|help( me)?( with)?)\b|\b(eppadi|epdi|yeppadi)\b|"
                 r"எப்படி", t):
        return Intent("help", text.strip())

    # --- files and folders
    m = re.match(r"^(create|make|new)\s+(a\s+)?(new\s+)?folder\s+(called\s+|named\s+)?(.+)$", t)
    if m:
        return Intent("create_folder", _clean(m.group(5)) or "New Folder")
    m = re.match(r"^(delete|remove|trash)\s+(the\s+)?(file|folder)?\s*(called\s+|named\s+)?(.+)$", t)
    if m:
        return Intent("trash_file", _clean(m.group(5)))
    m = re.match(r"^(find|search|search for|where is|locate)\s+(the\s+|my\s+)?(file|files|document)?\s*(called\s+|named\s+)?(.+)$", t)
    if m:
        return Intent("find_file", _clean(m.group(5)))
    m = re.match(r"^(open|show|go to)\s+(the\s+|my\s+)?file\s+(called\s+|named\s+)?(.+)$", t)
    if m:
        return Intent("open_file", _clean(m.group(4)))
    m = re.match(r"^(open|show|go to)\s+(the\s+|my\s+)?(.+?)(\s+folder|\s+directory)?$", t)
    if m:
        name = _clean(m.group(3))
        if name in FOLDERS or m.group(4):
            return Intent("open_folder", name)
        # "open budget.xlsx" -> a file, not an app
        if re.search(r"\.[a-z0-9]{2,5}$", name):
            return Intent("open_file", name)
        return Intent("open_app", name)
    m = re.match(r"^(launch|start|run)\s+(.+)$", t)
    if m:
        return Intent("open_app", _clean(m.group(2)))
    m = re.match(r"^(close|quit|exit|kill|stop)\s+(.+)$", t)
    if m:
        return Intent("close_app", _clean(m.group(2)))
    return Intent("ai", text.strip())


# --------------------------------------------------------------------------- apps

def _desktop_dirs() -> list[Path]:
    return [Path("/usr/share/applications"), Path("/var/lib/flatpak/exports/share/applications"),
            HOME / ".local/share/flatpak/exports/share/applications", HOME / ".local/share/applications"]


def app_index() -> dict[str, dict]:
    """name(lower) -> {id, name, exec} for every visible desktop app."""
    out: dict[str, dict] = {}
    for d in _desktop_dirs():
        for f in sorted(d.glob("*.desktop")) if d.is_dir() else []:
            name = gname = exe = ""
            hidden = False
            in_main = False
            try:
                for line in f.read_text(errors="ignore").splitlines():
                    if line.startswith("["):
                        in_main = line.strip() == "[Desktop Entry]"
                        continue
                    if not in_main:
                        continue
                    if line.startswith("Name=") and not name:
                        name = line[5:].strip()
                    elif line.startswith("GenericName=") and not gname:
                        gname = line[12:].strip()
                    elif line.startswith("Exec=") and not exe:
                        exe = line[5:].strip()
                    elif line.strip() in ("NoDisplay=true", "Hidden=true"):
                        hidden = True
            except OSError:
                continue
            if name and not hidden:
                entry = {"id": f.stem, "name": name, "exec": exe}
                out.setdefault(name.lower(), entry)
                if gname:
                    out.setdefault(gname.lower(), entry)
    return out


def find_app(query: str, index: dict[str, dict] | None = None) -> dict | None:
    index = app_index() if index is None else index
    q = ALIASES.get(query.lower().strip(), query.lower().strip())
    if not q:
        return None
    if q in index:
        return index[q]
    # word containment ("writer" -> "LibreOffice Writer")
    hits = [k for k in index if q in k or all(w in k for w in q.split())]
    if hits:
        return index[min(hits, key=len)]
    by_id = {v["id"].lower().split(".")[-1]: v for v in index.values()}
    if q.replace(" ", "") in by_id:
        return by_id[q.replace(" ", "")]
    close = difflib.get_close_matches(q, list(index) + list(by_id), n=1, cutoff=0.72)
    if close:
        return index.get(close[0]) or by_id.get(close[0])
    return None


def _exec_binary(exe: str) -> str:
    parts = [p for p in exe.split() if not p.startswith("%") and "=" not in p]
    if not parts:
        return ""
    if parts[0].endswith("flatpak") and len(parts) > 2:
        return parts[-1].split(".")[-1]
    return os.path.basename(parts[0])


# --------------------------------------------------------------------------- files

SKIP_DIRS = {".cache", ".local", ".var", "node_modules", ".git", "__pycache__", ".mozilla", ".npm", ".cargo"}


def find_files(query: str, root: Path = HOME, limit: int = 8, max_scan: int = 60000) -> list[Path]:
    """Case-insensitive name search under $HOME, best matches first."""
    q = query.lower().replace(" ", "")
    words = query.lower().split()
    exact, partial = [], []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for n in filenames + dirnames:
            scanned += 1
            low = n.lower()
            stem = low.rsplit(".", 1)[0]
            if low == q or stem == q or stem.replace(" ", "") == q:
                exact.append(Path(dirpath) / n)
            elif all(w in low for w in words):
                partial.append(Path(dirpath) / n)
        if scanned > max_scan or len(exact) >= limit:
            break
    return (exact + sorted(partial, key=lambda p: len(p.name)))[:limit]


# --------------------------------------------------------------------------- doing it

def _run(cmd: list[str]) -> bool:
    if not shutil.which(cmd[0]):
        return False
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def _confirm(question: str) -> bool:
    if shutil.which("kdialog") and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return subprocess.run(["kdialog", "--title", "Madz AI", "--yesno", question]).returncode == 0
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes", "aama", "ama")
    except EOFError:
        return False


def execute(intent: Intent, dry_run: bool = False) -> str:
    """Carry out an intent. Returns the sentence Madz should say back."""
    k, a = intent.kind, intent.arg
    if k == "gaming":
        if not dry_run:
            _run(["madz-game", a])
        return "Gaming mode on. Have fun!" if a == "on" else "Gaming mode off."
    if k == "vision":
        # Madz Vision: look at the screen with the local vision model and say the answer
        if dry_run:
            return "(would look at the screen)"
        try:
            r = subprocess.run(["/usr/local/bin/madz-vision", "--text", a], capture_output=True, text=True, timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            return "I could not look at the screen right now."
        answer = re.sub(r"```.*?```", " ", r.stdout, flags=re.S).strip()
        if answer:
            notify("Madz Vision", answer[:400])
        return answer[:500] or "I could not look at the screen right now."
    if k == "open_app":
        app = find_app(a)
        if not app:
            return f"I could not find an app called {a}."
        if not dry_run:
            _run(["gtk-launch", app["id"]]) or _run(["kstart", "--application", app["id"]]) \
                or _run(["sh", "-c", re.sub(r"\s%[a-zA-Z]", "", app["exec"])])
        return f"Opening {app['name']}."
    if k == "close_app":
        app = find_app(a)
        binary = _exec_binary(app["exec"]) if app else a.replace(" ", "")
        if not dry_run:
            subprocess.run(["pkill", "-x", binary], check=False)
        return f"Closing {app['name'] if app else a}."
    if k == "open_folder":
        if a == "trash":
            target = "trash:/"
        else:
            p = FOLDERS.get(a)
            if p is None:
                hits = [h for h in find_files(a) if h.is_dir()]
                if not hits:
                    return f"I could not find a folder called {a}."
                p = hits[0]
            target = str(p)
        if not dry_run:
            _run(["xdg-open", target]) or _run(["dolphin", target])
        return f"Opening {a}."
    if k in ("find_file", "open_file"):
        hits = find_files(a)
        if not hits:
            return f"No file named {a} in your home folder."
        if not dry_run:
            if k == "open_file":
                _run(["xdg-open", str(hits[0])])
            else:
                _run(["dolphin", "--select", str(hits[0])]) or _run(["xdg-open", str(hits[0].parent)])
        more = f" and {len(hits) - 1} more" if len(hits) > 1 else ""
        verb = "Opening" if k == "open_file" else "Found"
        return f"{verb} {hits[0].name}{more}."
    if k == "create_folder":
        base = HOME / "Desktop" if (HOME / "Desktop").is_dir() else HOME
        p = base / a
        if not dry_run:
            p.mkdir(parents=True, exist_ok=True)
            _run(["dolphin", "--select", str(p)])
        return f"Created folder {a} on your {'desktop' if base.name == 'Desktop' else 'home folder'}."
    if k == "trash_file":
        hits = find_files(a, limit=2)
        if not hits:
            return f"No file named {a} in your home folder."
        if dry_run:
            return f"Would move {hits[0].name} to Trash."
        if not _confirm(f"Move {hits[0]} to Trash?"):
            return "Okay, I left it alone."
        ok = subprocess.run(["gio", "trash", str(hits[0])], check=False).returncode == 0 if shutil.which("gio") \
            else subprocess.run(["kioclient", "move", str(hits[0]), "trash:/"], check=False).returncode == 0
        return f"Moved {hits[0].name} to Trash." if ok else f"Could not move {hits[0].name} to Trash."
    if k == "volume":
        cmds = {"up": ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "10%+"],
                "down": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "10%-"],
                "mute": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "1"],
                "unmute": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"]}
        if not dry_run:
            subprocess.run(cmds[a], check=False) if shutil.which("wpctl") else None
        return {"up": "Volume up.", "down": "Volume down.", "mute": "Muted.", "unmute": "Sound is back."}[a]
    if k == "brightness":
        if not dry_run and shutil.which("brightnessctl"):
            subprocess.run(["brightnessctl", "set", "10%+" if a == "up" else "10%-"], check=False)
        return "Brighter." if a == "up" else "Dimmer."
    if k == "lock":
        if not dry_run:
            _run(["loginctl", "lock-session"])
        return "Locking the screen."
    if k == "screenshot":
        if not dry_run:
            _run(["spectacle", "-b", "-n", "-f"])
        return "Screenshot saved to Pictures."
    if k == "phone":
        if not dry_run:
            _run(["/usr/local/bin/madz-phone", "ring"])
        return "Ringing your phone."
    if k == "wifi":
        if not dry_run:
            subprocess.run(["nmcli", "radio", "wifi", a], check=False)
        return f"Wi-Fi {a}."
    if k == "access":
        import easy
        if dry_run:
            return f"(would turn {a} {'on' if intent.extra.get('on') else 'off'})"
        return easy.set_switch(a, bool(intent.extra.get("on", True)))
    if k == "help":
        if not dry_run:
            subprocess.Popen(["/usr/local/bin/madz-easy", "--search", a], start_new_session=True)
        return "Here is how to do that."
    if k == "time":
        import time as _t
        return _t.strftime("It is %I:%M %p.").replace(" 0", " ")
    return ""


# --------------------------------------------------------------------------- full voice turn

DANGER = re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)|\bmkfs\b|\bdd\s+if=|:\(\)\{|>\s*/dev/sd|"
                    r"\bchmod\s+-R\s+777\s+/")
VOICE_SYSTEM = ("You are Madz AI, the voice assistant of Madz OS. Be very brief (one or two spoken sentences). "
                "If the user wants an action on this computer, reply exactly 'cmd: <one bash command>' and nothing "
                "else. Otherwise answer. The user may speak English, Tamil or Tanglish; reply in the same style.")


def say(text: str) -> None:
    if text:
        try:
            subprocess.run(["madz-say", text], timeout=60, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass


def notify(title: str, body: str = "") -> None:
    if shutil.which("notify-send"):
        subprocess.Popen(["notify-send", "-a", "Madz AI", "-i", "/usr/share/madz/icons/madz-voice.svg",
                          "-h", "string:x-canonical-private-synchronous:madz-voice", title, body],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ask_ai(text: str) -> str:
    """Fallback for anything the rules don't cover: local AI (auto-downloads its model on first use)."""
    import sys
    sys.path.insert(0, "/usr/lib/madz")
    import madz_ai as ai
    try:
        return ai.strip_thinking(ai.chat([{"role": "system", "content": VOICE_SYSTEM},
                                          {"role": "user", "content": text}], purpose="fast")).strip()
    except ai.AIError as e:
        notify("Madz AI is not ready", str(e)[:200])
        return "My AI brain is not ready yet. I am setting it up."


def _nexus_wants(text: str, intent: Intent) -> bool:
    """Multi-step requests ("open firefox and volume 40") and anything the simple rules
    can't do go to Madz NEXUS, the agentic control core."""
    try:
        import nexus_core as nx
    except ImportError:
        return False
    if nx.load_nexus_config().get("voice_route", "yes") != "yes":
        return False
    if intent.kind == "ai":
        return True
    steps = nx.rule_plan(text)
    return bool(steps) and len(steps) > 1


def _nexus(text: str, speak: bool, dry_run: bool) -> str:
    import nexus_core as nx
    gui = bool(os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")) and shutil.which("madz-nexus")
    if gui and not dry_run:
        # the HUD animates the plan, asks for authorization on risky steps and speaks the result itself
        _run(["madz-nexus", text])
        return ""

    class H(nx.Hooks):
        def confirm(self, step):
            lab = step.args.get("cmd") if step.tool == "shell" else step.say
            return _confirm(f"Madz NEXUS wants to:\n\n{lab}\n\n({step.why}) Allow it?")
    plan = nx.run(text, H(), dry_run=dry_run, use_ai=not dry_run)
    return plan.reply


def _pet(fn: str, *args) -> None:
    """Madzu, the desktop robot, acts out the command (no-op when the pet is not running)."""
    try:
        import madz_pet_link as pet
        getattr(pet, fn)(*args)
    except Exception:  # noqa: BLE001 - the pet must never break voice control
        pass


PET_KIND_ACTS = {"open_app": "point", "close_app": "point", "open_folder": "point", "open_file": "point",
                 "find_file": "think", "create_folder": "point", "trash_file": "point", "volume": "point",
                 "brightness": "point", "lock": "wink", "screenshot": "wink", "vision": "think",
                 "gaming": "excited", "time": "talk", "help": "hi", "ai": "think"}


def handle(text: str, speak: bool = True, dry_run: bool = False) -> tuple[Intent, str]:
    """One voice turn: parse -> act -> answer. Returns (intent, spoken reply)."""
    intent = parse(text)
    if not dry_run and intent.kind not in ("none",):
        _pet("react", PET_KIND_ACTS.get(intent.kind, "think"), "", 6)
    if intent.kind != "none" and _nexus_wants(text, intent):
        reply = _nexus(text, speak, dry_run)
        if reply and not dry_run:
            notify(f"“{text}”", reply)
            if speak:
                say(reply)
        return Intent("nexus", text), reply or "NEXUS is on it."
    if intent.kind == "none":
        reply = "Sorry, I did not catch that."
    elif intent.kind != "ai":
        reply = execute(intent, dry_run=dry_run)
    elif dry_run:
        reply = "(would ask the local AI)"
    else:
        out = ask_ai(intent.arg)
        if out.startswith("cmd:"):
            cmd = out[4:].strip().strip("`")
            if DANGER.search(cmd):
                reply = "That command looks dangerous, so I blocked it."
            elif _confirm(f"Madz AI wants to run:\n\n{cmd}\n\nRun it?"):
                safe = cmd.replace("'", "'\\''")
                _run(["konsole", "--separate", "-e", "sh", "-c",
                      f"echo '$ {safe}'; {cmd}; echo; read -n1 -r -p 'Press any key to close…'"])
                reply = "Running it now."
            else:
                reply = "Okay, cancelled."
        else:
            reply = out
    if not dry_run:
        bad = intent.kind == "none" or reply.startswith(("Sorry", "I could not", "No file", "Could not",
                                                           "That command looks dangerous"))
        _pet("outcome", not bad, reply)
        notify(f"“{text}”", reply)
        if speak:
            say(reply)
    return intent, reply
