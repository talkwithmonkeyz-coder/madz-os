"""Madz NEXUS core: the agent brain behind the NEXUS control system.

You say what you want, in English, Tanglish or a mix -- NEXUS understands it,
turns it into a plan of concrete steps on this PC, shows the plan, and carries
it out step by step:

  "firefox open pannu, apram volume up and set a 5 minute timer"
  "dark mode podu and play music"
  "my pc eppadi irukku?"            -> live system status, answered in Tanglish
  "install vlc"                     -> AI plans `sudo apt-get install -y vlc`, asks before running

Pipeline:  request -> plan (instant rules first, local AI for anything else)
           -> risk gate per step (safe / confirm / blocked) -> execute -> report.

Safety is enforced HERE, never by the model: every step's risk is computed by
`classify()` from the tool and its arguments. Blocked steps never run; confirm
steps run only after the user approves them (GUI button, y/N, or --yes).

Only the standard library is needed (plus voice_intents / madz_ai from Madz OS).
"""
from __future__ import annotations

import configparser
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.parse
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

sys.path.insert(0, "/usr/lib/madz")
import voice_intents as vi  # noqa: E402

SAFE, CONFIRM, BLOCKED = "safe", "confirm", "blocked"

NEXUS_DEFAULTS = {
    "mode": "overdrive",     # overdrive = crimson, intense | sentinel = calm azure
    "voice": "on",           # speak the result (madz-say)
    "max_rounds": "4",       # agent loop: how many plan -> act -> observe rounds the AI may take
    "auto_approve": "no",    # yes = run "confirm" steps without asking (blocked steps never run)
}


def load_nexus_config() -> dict:
    cp = configparser.ConfigParser()
    cp.read(["/etc/madz/madz.conf", str(Path.home() / ".config/madz/madz.conf")])
    cfg = dict(NEXUS_DEFAULTS)
    if cp.has_section("nexus"):
        cfg.update({k: v for k, v in cp.items("nexus")})
    return cfg


# --------------------------------------------------------------------------- data

@dataclass
class Step:
    tool: str
    args: dict = field(default_factory=dict)
    say: str = ""                 # human label, e.g. "Open Firefox"
    risk: str = SAFE
    why: str = ""                 # reason for confirm / block
    status: str = "pending"       # pending | running | done | failed | skipped | blocked
    result: str = ""


@dataclass
class Plan:
    request: str
    steps: list[Step] = field(default_factory=list)
    reply: str = ""               # what NEXUS says before/after acting (from the AI planner)
    source: str = "rules"         # rules | ai | none
    lang: str = "en"              # en | tanglish
    more: bool = False            # AI wants to see the results and plan another round

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, indent=2)


# --------------------------------------------------------------------------- language

TANGLISH = re.compile(r"\b(pannu|pannunga|panu|podu|poda|da|di|machi|enna|epdi|eppadi|irukku|iruku|"
                      r"thira|moodu|thedu|apram|aprom|appuram|apuram|piragu|venum|vendam|konjam|ippo|"
                      r"sollu|kaattu|kaatu|boss|nanba|nalla|seri|sari|aama|illa|ethu|korai|koodu)\b")
TAMIL = re.compile(r"[஀-௿]")


def detect_lang(text: str) -> str:
    return "tanglish" if TANGLISH.search(text.lower()) or TAMIL.search(text) else "en"


LINES = {
    "en": {"done": "Done. {n} of {t} steps complete.", "none": "Nothing to do.",
           "partial": "{n} of {t} steps done, {f} need attention.", "denied": "Understood. I left that alone.",
           "blocked": "Blocked: that is destructive to the system, so I will not run it.",
           "noai": "My AI core is offline, so I handled only what I understood directly."},
    "tanglish": {"done": "Mudinjiduchu boss. {t} la {n} steps complete.", "none": "Seyya onnum illa boss.",
                 "partial": "{t} la {n} steps mudinjidhu, {f} ku un attention venum.",
                 "denied": "Seri boss, adha thodala.",
                 "blocked": "Idhu system ah azhikkum, adhanala block panniten.",
                 "noai": "AI core offline ah irukku, puriyara varaikum mattum panniten."},
}


def line(lang: str, key: str, **kw) -> str:
    return LINES.get(lang, LINES["en"])[key].format(**kw)


# --------------------------------------------------------------------------- tools

TOOLS = {
    # name: (description for the AI planner, args)
    "app.open": ("open a desktop app", "name"),
    "app.close": ("close a running app", "name"),
    "folder.open": ("open a folder (downloads, documents, pictures, music, videos, desktop, home, trash or a name)",
                    "name"),
    "folder.create": ("create a folder on the desktop", "name"),
    "file.find": ("find a file in the home folder and reveal it", "query"),
    "file.open": ("find a file in the home folder and open it", "query"),
    "file.trash": ("move a file to Trash (asks first)", "query"),
    "volume": ("speaker volume", "level: up|down|mute|unmute|0-100"),
    "brightness": ("screen brightness", "level: up|down|0-100"),
    "wifi": ("Wi-Fi radio", "state: on|off"),
    "bluetooth": ("Bluetooth radio", "state: on|off"),
    "media": ("control the music/video player", "action: play|pause|toggle|next|previous|stop"),
    "theme": ("switch the desktop look", "look: dark|light|auto|knight|swing|silk"),
    "web.open": ("open a website", "url"),
    "web.search": ("search the web", "query, site: google|youtube|github|wiki (optional)"),
    "timer": ("set a countdown timer with a notification", "seconds, label"),
    "screen.lock": ("lock the screen", ""),
    "screen.shot": ("take a screenshot", ""),
    "screen.ask": ("look at the screen and answer a question about it (local vision AI)", "question"),
    "system.status": ("report CPU, RAM, disk, battery, network, top processes", ""),
    "power": ("shutdown, restart, sleep or log out (asks first)", "action: shutdown|restart|sleep|logout"),
    "notify": ("show a desktop notification", "text"),
    "shell": ("run ONE bash command (read-only commands run directly; anything that changes the system asks "
              "the user first)", "cmd"),
}

VI_TO_TOOL = {
    "open_app": ("app.open", "name"), "close_app": ("app.close", "name"), "open_folder": ("folder.open", "name"),
    "find_file": ("file.find", "query"), "open_file": ("file.open", "query"),
    "create_folder": ("folder.create", "name"), "trash_file": ("file.trash", "query"),
    "volume": ("volume", "level"), "brightness": ("brightness", "level"), "lock": ("screen.lock", ""),
    "screenshot": ("screen.shot", ""), "wifi": ("wifi", "state"), "time": ("time", ""),
}
TOOLS["time"] = ("tell the time", "")


# --------------------------------------------------------------------------- risk gate

DANGER = re.compile(
    r"--no-preserve-root|\brm\s+(-{1,2}[\w-]*\s+)*(/|/\*|~|~/|\$HOME|/home|/etc|/usr|/boot|/var)(\s|$)|"   # rm -rf / ~ system dirs
    r"\bmkfs(\.\w+)?\b|\bwipefs\b|\bdd\b[^|;&]*\bof=/dev/|>\s*/dev/(sd|nvme|vd|mmcblk)|"
    r":\(\)\s*\{|\bchmod\s+(-R\s+)?[0-7]*777\s+/(\s|$)|\bchown\s+-R\s+\S+\s+/(\s|$)|"
    r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(ba|z|da)?sh\b|"                               # pipe-to-shell
    r"\bshred\b[^|;&]*/dev/|\bfdisk\b|\bparted\b|\bsgdisk\b|"
    r"\bpasswd\s+-d\b|\buserdel\b|\bvisudo\b|/etc/(shadow|sudoers)\b|"
    r"\bsystemctl\s+(mask|disable)\s+(sddm|systemd-logind|networkmanager|dbus)")

READ_ONLY = {
    "ls", "cat", "df", "du", "free", "uptime", "uname", "whoami", "id", "date", "cal", "hostname",
    "hostnamectl", "ip", "ss", "ps", "pgrep", "pidof", "lsblk", "lscpu", "lsusb", "lspci", "lsmem", "nvidia-smi",
    "sensors", "which", "type", "echo", "printf", "head", "tail", "wc", "grep", "egrep", "sort", "uniq", "cut",
    "tr", "awk", "stat", "file", "find", "locate", "tree", "pwd", "env", "printenv", "journalctl", "dmesg",
    "ping", "dig", "nslookup", "host", "wpctl", "pactl", "flatpak", "apt", "apt-cache", "dpkg", "dpkg-query",
    "ollama", "fastfetch", "neofetch", "inxi", "upower", "acpi", "bluetoothctl", "nmcli", "systemctl",
    "loginctl", "timedatectl", "localectl", "xrandr", "kscreen-doctor", "lsmod", "top", "htop", "vmstat",
    "iostat", "w", "who", "last", "getent", "groups", "realpath", "basename", "dirname", "man", "tldr",
    "playerctl", "brightnessctl", "fc-list", "glxinfo", "vulkaninfo", "xdg-mime", "md5sum", "sha256sum",
}
# subcommands that turn an otherwise read-only tool into a change
WRITE_SUBCMD = {
    "systemctl": {"start", "stop", "restart", "reload", "enable", "disable", "mask", "unmask", "kill",
                  "poweroff", "reboot", "suspend", "hibernate", "isolate", "edit", "set-default", "daemon-reload"},
    "apt": {"install", "remove", "purge", "autoremove", "upgrade", "full-upgrade", "dist-upgrade", "update",
            "reinstall"},
    "flatpak": {"install", "uninstall", "update", "remove", "repair"},
    "ollama": {"rm", "pull", "push", "create", "cp", "run", "serve", "stop"},
    "nmcli": {"connect", "disconnect", "delete", "modify", "add", "up", "down", "radio", "off", "on"},
    "bluetoothctl": {"remove", "pair", "connect", "disconnect", "power", "trust", "untrust", "block"},
    "loginctl": {"terminate-session", "terminate-user", "kill-session", "kill-user", "lock-session",
                 "poweroff", "reboot"},
    "find": {"-delete", "-exec", "-execdir", "-ok", "-fprint"},
    "wpctl": {"set-volume", "set-mute", "set-default"},
    "pactl": {"set-sink-volume", "set-sink-mute", "unload-module", "load-module"},
    "playerctl": set(),
    "brightnessctl": {"set", "s"},
    "dpkg": {"-i", "--install", "-r", "--remove", "-P", "--purge", "--configure"},
    "timedatectl": {"set-time", "set-timezone", "set-ntp", "set-local-rtc"},
    "hostnamectl": {"set-hostname", "hostname"},
    "journalctl": {"--vacuum-size", "--vacuum-time", "--rotate", "--flush"},
    "kscreen-doctor": None,   # any argument changes the display; None = always a change when args given
    "xrandr": {"--output", "--auto", "--off", "--mode", "--rate", "--rotate"},
}
SEGMENT = re.compile(r"\|\||&&|[|;&\n]")


def _segment_is_read_only(seg: str) -> bool:
    try:
        words = shlex.split(seg)
    except ValueError:
        return False
    if not words:
        return True
    while words and re.match(r"^\w+=", words[0]):       # FOO=bar cmd
        words = words[1:]
    if not words:
        return False
    cmd = os.path.basename(words[0])
    if cmd not in READ_ONLY:
        return False
    sub = WRITE_SUBCMD.get(cmd, set())
    if sub is None:
        return len(words) == 1
    return not any(w in sub or w.split("=")[0] in sub for w in words[1:])


def classify_shell(cmd: str) -> tuple[str, str]:
    c = cmd.strip()
    if not c:
        return BLOCKED, "empty command"
    if DANGER.search(c):
        return BLOCKED, "destructive to the system or your data"
    if re.search(r"\b(sudo|pkexec|doas|su)\b", c):
        return CONFIRM, "needs administrator rights"
    # output redirection into a file (but allow 2>/dev/null, >/dev/null)
    if re.search(r"(?<![0-9&])>>?\s*(?!/dev/null)\S|\b1>>?\s*(?!/dev/null)\S|\btee\b", c):
        return CONFIRM, "writes to a file"
    if re.search(r"\$\(|`", c):
        return CONFIRM, "runs a nested command"
    if all(_segment_is_read_only(s) for s in SEGMENT.split(c)):
        return SAFE, ""
    return CONFIRM, "changes something on this PC"


def classify(step: Step) -> Step:
    t, a = step.tool, step.args
    if t not in TOOLS:
        step.risk, step.why = BLOCKED, f"unknown tool {t}"
    elif t == "shell":
        step.risk, step.why = classify_shell(str(a.get("cmd", "")))
    elif t == "file.trash":
        step.risk, step.why = CONFIRM, "moves a file to Trash"
    elif t == "power" and str(a.get("action", "")) in ("shutdown", "restart", "logout", "reboot", "poweroff"):
        step.risk, step.why = CONFIRM, "closes all your apps"
    elif t == "web.open" and not re.match(r"^(https?://)?[\w.-]+\.[a-z]{2,}(/\S*)?$", str(a.get("url", "")), re.I):
        step.risk, step.why = BLOCKED, "not a web address"
    else:
        step.risk, step.why = SAFE, ""
    if step.risk == BLOCKED:
        step.status = "blocked"
    return step


# --------------------------------------------------------------------------- rule planner (instant, offline)

SPLIT_STRONG = re.compile(r"\s*(?:[,;]|\.\s|\band then\b|\bthen\b|\bafter that\b|\bapram\b|\baprom\b|\bappuram\b|"
                          r"\bapuram\b|\bpiragu\b|\bmudichittu\b|\bmudinjathum\b|அப்புறம்)\s*", re.I)
SPLIT_AND = re.compile(r"\s+(?:and|um|also)\s+", re.I)

WORDS_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20,
             "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "half": 0.5, "oru": 1, "rendu": 2, "moonu": 3,
             "naalu": 4, "anju": 5, "pathu": 10}


def _num(tok: str) -> float | None:
    try:
        return float(tok)
    except ValueError:
        return WORDS_NUM.get(tok)


def parse_extra(clause: str) -> Step | None:
    """Commands voice_intents does not cover: media, theme, web, timers, power, status, screen questions."""
    t = vi.normalise(clause)
    t = re.sub(r"\b(pannu|pannunga|panu|podu|poda|vai|vaiyi|kudu|sollu|kaattu)\b", "", t).strip()
    t = re.sub(r"\s+", " ", t)
    if not t:
        return None
    m = re.search(r"\b(?:set\s+(?:a\s+)?)?(?:timer|alarm|remind me)\b.*?\b([\d.]+|\w+)\s*(sec|second|seconds|min|"
                  r"mins|minute|minutes|nimisham|hour|hours|mani)\b(?:.*?\b(?:to|for|ku)\s+(.+))?", t) or \
        re.search(r"\b([\d.]+|\w+)\s*(sec|second|seconds|min|mins|minute|minutes|nimisham|hour|hours|mani)\b\s*"
                  r"(?:timer|alarm)(?:.*?\b(?:to|for|ku)\s+(.+))?", t)
    if m and _num(m.group(1)) is not None:
        n = _num(m.group(1)) or 0
        unit = m.group(2)
        secs = n * (3600 if unit.startswith(("hour", "mani")) else 1 if unit.startswith("sec") else 60)
        label = (m.group(3) or "Timer").strip()
        return Step("timer", {"seconds": int(secs), "label": label}, f"Timer {_dur(int(secs))}")
    if re.search(r"\b(knight (mode|theme|look)|noir (mode|theme)|armou?r theme)\b", t):
        return Step("theme", {"look": "knight"}, "Madz Knight theme")
    if re.search(r"\b(swing (mode|theme|look)|spider (mode|theme)|web theme|red blue theme)\b", t):
        return Step("theme", {"look": "swing"}, "Madz Swing theme")
    if re.search(r"\b(silk (mode|theme|look)|normal theme|default theme)\b", t):
        return Step("theme", {"look": "silk"}, "Madz Silk theme")
    if re.search(r"\b(dark mode|dark theme|night mode|go dark)\b", t):
        return Step("theme", {"look": "dark"}, "Dark mode")
    if re.search(r"\b(light mode|light theme|day mode|white theme)\b", t):
        return Step("theme", {"look": "light"}, "Light mode")
    if re.search(r"\b(next (song|track)|skip( song| track)?|adutha (song|paatu))\b", t):
        return Step("media", {"action": "next"}, "Next track")
    if re.search(r"\b(previous (song|track)|last song|munnadi (song|paatu))\b", t):
        return Step("media", {"action": "previous"}, "Previous track")
    if re.search(r"\b(pause|stop) (the )?(music|song|video|paatu|media)\b|^pause$", t):
        return Step("media", {"action": "pause"}, "Pause media")
    if re.search(r"\b(play|resume|start) (some |the )?(music|songs?|paatu|media)\b|^(play|resume)$|\bpaatu\b", t):
        return Step("media", {"action": "play"}, "Play music")
    m = re.search(r"\b(?:play|search|find|look up|thedu)\s+(.+?)\s+(?:on|in|la|le)\s+(youtube|google|github|"
                  r"wikipedia|wiki)\b", t) or re.search(r"\b(youtube|google|github|wikipedia|wiki)\s+(?:la|le|"
                                                         r"on|in)?\s*(.+?)\s*(?:search|play|thedu)?$", t)
    if m:
        a, b = m.group(1), m.group(2)
        site, q = (b, a) if a not in ("youtube", "google", "github", "wikipedia", "wiki") else (a, b)
        return Step("web.search", {"query": q.strip(), "site": site}, f"Search {site}: {q.strip()}")
    m = re.search(r"\b(?:google|search the web for|search online for|web search)\s+(.+)$", t)
    if m:
        return Step("web.search", {"query": m.group(1)}, f"Search web: {m.group(1)}")
    m = re.search(r"\b(?:open|go to|visit)\s+((?:https?://)?[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|io|in|dev|ai|app|"
                  r"co|edu|gov|me|tv)(?:/\S*)?)", t)
    if m:
        return Step("web.open", {"url": m.group(1)}, f"Open {m.group(1)}")
    if re.search(r"\b(shut ?down|power off|switch off|turn off (the )?(pc|computer|laptop|system))\b", t):
        return Step("power", {"action": "shutdown"}, "Shut down")
    if re.search(r"\b(restart|reboot)\b", t):
        return Step("power", {"action": "restart"}, "Restart")
    if re.search(r"\b(sleep|suspend)\b", t) and not re.search(r"\btimer\b", t):
        return Step("power", {"action": "sleep"}, "Sleep")
    if re.search(r"\b(log ?out|sign ?out)\b", t):
        return Step("power", {"action": "logout"}, "Log out")
    m = re.search(r"\bbluetooth\b.*\b(on|off)\b|\bturn (on|off) bluetooth\b", t)
    if m:
        return Step("bluetooth", {"state": m.group(1) or m.group(2)}, f"Bluetooth {m.group(1) or m.group(2)}")
    if re.search(r"\b(system status|status report|pc status|system report|diagnostics|health check|"
                 r"(pc|system|computer|laptop) (eppadi|epdi|how)|how('?s| is) my (pc|system|computer|laptop)|"
                 r"cpu|ram usage|memory usage|battery( level)?|disk space)\b", t):
        return Step("system.status", {}, "System status")
    m = re.search(r"\b(?:what('?s| is) on (my |the )?screen|read (my |the )?screen|screen la enna|"
                  r"look at (my |the )?screen)\b(.*)$", t)
    if m:
        q = (m.group(4) or "").strip() or "Describe what is on this screen."
        return Step("screen.ask", {"question": q}, "Look at the screen")
    m = re.search(r"\bvolume\b.*?\b(\d{1,3})\s*(%|percent)?", t)
    if m:
        return Step("volume", {"level": str(min(100, int(m.group(1))))}, f"Volume {m.group(1)}%")
    m = re.search(r"\bbrightness\b.*?\b(\d{1,3})\s*(%|percent)?", t)
    if m:
        return Step("brightness", {"level": str(min(100, int(m.group(1))))}, f"Brightness {m.group(1)}%")
    return None


def _dur(secs: int) -> str:
    if secs >= 3600:
        return f"{secs // 3600}h {secs % 3600 // 60}m" if secs % 3600 else f"{secs // 3600}h"
    if secs >= 60:
        return f"{secs // 60}m {secs % 60}s" if secs % 60 else f"{secs // 60} min"
    return f"{secs}s"


def clause_step(clause: str) -> Step | None:
    """One clause -> one step, or None if only the AI can understand it."""
    s = parse_extra(clause)
    if s:
        return s
    it = vi.parse(clause)
    if it.kind in ("ai", "none") or it.kind not in VI_TO_TOOL:
        return None
    tool, key = VI_TO_TOOL[it.kind]
    args = {key: it.arg} if key else {}
    labels = {"app.open": "Open {}", "app.close": "Close {}", "folder.open": "Open {} folder",
              "file.find": "Find {}", "file.open": "Open file {}", "folder.create": "Create folder {}",
              "file.trash": "Trash {}", "volume": "Volume {}", "brightness": "Brightness {}", "wifi": "Wi-Fi {}",
              "screen.lock": "Lock screen", "screen.shot": "Screenshot", "time": "Tell the time"}
    return Step(tool, args, labels[tool].format(it.arg.title() if tool.startswith("app") else it.arg))


def rule_plan(text: str) -> list[Step] | None:
    """All clauses understood by rules -> steps. Any clause not understood -> None (ask the AI)."""
    steps: list[Step] = []
    for clause in [c for c in SPLIT_STRONG.split(text) if c and c.strip()]:
        whole = clause_step(clause)
        parts = [p for p in SPLIT_AND.split(clause) if p.strip()]
        if len(parts) > 1:
            sub = [clause_step(p) for p in parts]
            if all(sub):
                steps.extend(s for s in sub if s)
                continue
        if whole is None:
            return None
        steps.append(whole)
    return steps or None


# --------------------------------------------------------------------------- AI planner

def _tool_doc() -> str:
    return "\n".join(f'- "{k}": {d}' + (f" -- args: {a}" if a else "") for k, (d, a) in TOOLS.items())


PLANNER_SYSTEM = """You are NEXUS, the control core of Madz OS (Debian 13, KDE Plasma 6, Wayland).
You understand English, Tamil and Tanglish (Tamil in English letters) and you operate this computer for the user.

Turn the user's request into a plan of tool calls. Reply with ONLY one JSON object, no prose, no markdown:
{"reply": "<one or two short sentences to the user, in the user's language style>",
 "steps": [{"tool": "<tool name>", "args": {...}, "say": "<3-6 word label>"}],
 "more": false}

Tools:
%s

Rules:
- Prefer the specific tools; use "shell" only when no tool fits. One command per shell step, no sudo unless needed.
- Use apt-get (non-interactive, -y) to install system packages; flatpak for Flathub apps.
- Never use destructive commands (rm -rf on system or home folders, mkfs, dd to disks, curl|sh). They are blocked.
- If you need to see command output before deciding the next steps, set "more": true; you will get the results.
- A pure question with no action needed: steps = [] and answer in "reply".
- Be decisive. Sound confident, sharp and a little intense; address the user as "boss".

Live system facts:
%s
"""


def _extract_json(text: str) -> dict | None:
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    while start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


def ai_plan(text: str, history: list[dict] | None = None, chat: Callable | None = None) -> Plan:
    """Ask the local AI for a plan. `chat(messages) -> str` can be injected (tests)."""
    plan = Plan(text, source="ai", lang=detect_lang(text))
    if chat is None:
        import madz_ai as ai

        def chat(msgs):
            return ai.strip_thinking(ai.chat(msgs, purpose="chat"))
        try:
            facts = "\n".join(f"- {k}: {v}" for k, v in ai.system_snapshot().items())
        except Exception:
            facts = "(unavailable)"
    else:
        facts = "(test)"
    msgs = [{"role": "system", "content": PLANNER_SYSTEM % (_tool_doc(), facts)}]
    msgs += history or []
    msgs.append({"role": "user", "content": text})
    raw = chat(msgs)
    data = _extract_json(raw)
    if data is None:
        plan.reply = raw.strip()[:800]
        return plan
    plan.reply = str(data.get("reply", "")).strip()
    plan.more = bool(data.get("more"))
    for s in data.get("steps") or []:
        if not isinstance(s, dict):
            continue
        tool = str(s.get("tool", "")).strip()
        args = s.get("args") if isinstance(s.get("args"), dict) else {}
        plan.steps.append(Step(tool, args, str(s.get("say") or tool)[:60]))
    return plan


def make_plan(text: str, use_ai: bool = True, chat: Callable | None = None) -> Plan:
    text = text.strip()
    plan = Plan(text, lang=detect_lang(text))
    if not text:
        plan.source = "none"
        return plan
    steps = rule_plan(text)
    if steps:
        plan.steps = steps
    elif use_ai:
        try:
            plan = ai_plan(text, chat=chat)
        except Exception as e:          # AI offline: salvage whatever clauses the rules understand
            plan.source = "none"
            plan.steps = [s for s in (clause_step(c) for c in SPLIT_STRONG.split(text) if c.strip()) if s]
            plan.reply = line(plan.lang, "noai") + f" ({str(e).splitlines()[0][:120]})"
    else:
        plan.source = "none"
    for s in plan.steps:
        classify(s)
    return plan


# --------------------------------------------------------------------------- executor

def _bg(cmd: list[str]) -> bool:
    return vi._run(cmd)


def _out(cmd: list[str] | str, timeout: int = 120) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), executable="/bin/bash" if isinstance(cmd, str) else None,
                           capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)


def status_report() -> str:
    try:
        import madz_ai as ai
        snap = ai.system_snapshot()
        lines = [f"{k}: {v}" for k, v in snap.items()]
    except Exception:
        lines = []
    if not lines:
        load = os.getloadavg()[0] if hasattr(os, "getloadavg") else 0
        lines.append(f"load: {load:.2f}")
        try:
            mem = dict(ln.split(":", 1) for ln in open("/proc/meminfo").read().splitlines() if ":" in ln)
            tot, av = int(mem["MemTotal"].split()[0]), int(mem["MemAvailable"].split()[0])
            lines.append(f"ram: {(tot - av) / 1048576:.1f} / {tot / 1048576:.1f} GB")
        except (OSError, KeyError, ValueError):
            pass
        du = shutil.disk_usage(str(Path.home()))
        lines.append(f"disk free: {du.free / 1e9:.0f} GB of {du.total / 1e9:.0f} GB")
    rc, top = _out("ps -eo comm,%cpu --sort=-%cpu | sed -n 2,4p")
    if rc == 0 and top:
        lines.append("top: " + ", ".join(" ".join(x.split()) + "%" for x in top.splitlines()))
    return "\n".join(lines)


def execute_step(step: Step, dry_run: bool = False) -> str:
    """Run one (already approved) step. Returns a short result line."""
    t, a = step.tool, step.args
    vi_kind = {v[0]: k for k, v in VI_TO_TOOL.items()}
    if t in vi_kind and not (t in ("volume", "brightness") and str(a.get("level", "")).isdigit()):
        key = VI_TO_TOOL[vi_kind[t]][1]
        arg = str(a.get(key, "")) if key else ""
        if t == "file.trash":       # already approved by the risk gate: don't ask a second time
            hits = vi.find_files(arg, limit=1)
            if not hits:
                return f"No file named {arg}."
            if dry_run:
                return f"Would trash {hits[0].name}."
            ok = _out(["gio", "trash", str(hits[0])])[0] == 0
            return f"Moved {hits[0].name} to Trash." if ok else f"Could not trash {hits[0].name}."
        res = vi.execute(vi.Intent(vi_kind[t], arg), dry_run=dry_run)
        if re.match(r"^(I could not find|No file named|Could not)", res):
            raise RuntimeError(res)
        return res
    if dry_run:
        return f"(dry run) {step.say or t}"
    if t == "volume":
        _out(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{int(a['level'])}%"])
        return f"Volume {a['level']}%."
    if t == "brightness":
        _out(["brightnessctl", "set", f"{int(a['level'])}%"])
        return f"Brightness {a['level']}%."
    if t == "bluetooth":
        st = "on" if str(a.get("state")) == "on" else "off"
        _out(["bluetoothctl", "power", st]) if shutil.which("bluetoothctl") else None
        return f"Bluetooth {st}."
    if t == "media":
        act = {"toggle": "play-pause", "previous": "previous", "prev": "previous"}.get(str(a.get("action")),
                                                                                       str(a.get("action", "play")))
        if act == "play":
            rc, out = _out(["playerctl", "status"])
            if rc != 0 or "No players" in out:       # nothing running: start the music app
                app = vi.find_app("music player")
                if app:
                    _bg(["gtk-launch", app["id"]])
                    return f"Opening {app['name']}."
        _out(["playerctl", act])
        return {"play": "Playing.", "pause": "Paused.", "next": "Next track.", "previous": "Previous track.",
                "stop": "Stopped.", "play-pause": "Toggled playback."}.get(act, "Done.")
    if t == "theme":
        look = str(a.get("look", "dark"))
        ok = _bg(["madz-appearance", look]) or _bg(["plasma-apply-lookandfeel", "-a",
                                                     "org.kde.breezedark.desktop" if look == "dark"
                                                     else "org.kde.breeze.desktop"])
        if look in ("knight", "swing", "silk"):
            return f"Madz {look.title()} theme on." if ok else "Could not change the theme."
        return f"{look.title()} mode on." if ok else "Could not change the theme."
    if t == "web.open":
        url = str(a["url"])
        url = url if url.startswith("http") else "https://" + url
        _bg(["xdg-open", url])
        return f"Opening {url}."
    if t == "web.search":
        q = urllib.parse.quote_plus(str(a.get("query", "")))
        site = str(a.get("site", "")).lower()
        url = {"youtube": f"https://www.youtube.com/results?search_query={q}",
               "github": f"https://github.com/search?q={q}",
               "wiki": f"https://en.wikipedia.org/w/index.php?search={q}",
               "wikipedia": f"https://en.wikipedia.org/w/index.php?search={q}",
               "google": f"https://www.google.com/search?q={q}"}.get(site, f"https://duckduckgo.com/?q={q}")
        _bg(["xdg-open", url])
        return f"Searching {site or 'the web'} for {a.get('query')}."
    if t == "timer":
        secs = max(1, int(float(a.get("seconds", 60))))
        label = str(a.get("label") or "Timer").replace("'", "")
        _bg(["sh", "-c", f"sleep {secs}; notify-send -u critical -a 'Madz NEXUS' -i "
                         f"/usr/share/madz/icons/madz-nexus.svg 'NEXUS timer' '{label} -- time is up'; "
                         f"command -v madz-say >/dev/null && madz-say '{label}. Time is up.'"])
        return f"Timer set for {_dur(secs)}."
    if t == "screen.ask":
        if not shutil.which("madz-vision"):
            return "Screen vision is not installed."
        rc, out = _out(["madz-vision", str(a.get("question") or "Describe this screen.")], timeout=300)
        return out[-1500:] or "No answer from vision."
    if t == "system.status":
        return status_report()
    if t == "power":
        act = str(a.get("action"))
        cmd = {"shutdown": ["systemctl", "poweroff"], "poweroff": ["systemctl", "poweroff"],
               "restart": ["systemctl", "reboot"], "reboot": ["systemctl", "reboot"],
               "sleep": ["systemctl", "suspend"], "logout": ["qdbus6", "org.kde.Shutdown", "/Shutdown",
                                                             "logout"]}.get(act)
        if not cmd:
            return f"Unknown power action {act}."
        _bg(cmd)
        return f"{act.title()} now."
    if t == "notify":
        vi.notify("Madz NEXUS", str(a.get("text", "")))
        return "Notified."
    if t == "shell":
        cmd = str(a.get("cmd", "")).strip()
        if cmd.startswith("sudo "):
            cmd = "pkexec " + cmd[5:] if not os.environ.get("NEXUS_SUDO_N") else "sudo -n " + cmd[5:]
        rc, out = _out(cmd, timeout=900)
        out = out[-3000:] or "(no output)"
        if rc != 0:
            raise RuntimeError(f"exit {rc}: {out[-600:]}")
        return out
    return f"Unknown tool {t}."


# --------------------------------------------------------------------------- agent loop

class Hooks:
    """Callbacks for a UI. Override what you need."""

    def plan(self, plan: Plan) -> None: ...
    def step(self, i: int, step: Step) -> None: ...
    def confirm(self, step: Step) -> bool: return False
    def say(self, text: str) -> None: ...
    def thinking(self, on: bool) -> None: ...


def summarize(plan: Plan, chat: Callable | None = None) -> str:
    """Turn raw tool output into a short answer (question-style requests)."""
    outputs = "\n\n".join(f"[{s.say}] {s.result}" for s in plan.steps if s.result)
    sys_p = ("You are NEXUS, the Madz OS control core. Using the tool results, answer the user's request in at most "
             "three short sentences, in the same language style they used (English / Tanglish). Address them as "
             "boss. No markdown.")
    msgs = [{"role": "system", "content": sys_p},
            {"role": "user", "content": f"Request: {plan.request}\n\nResults:\n{outputs[:4000]}"}]
    if chat is None:
        import madz_ai as ai
        return ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip()
    return chat(msgs).strip()


def _pet(fn: str, *args) -> None:
    """Madzu (the desktop robot) acts out what NEXUS is doing. No-op when the pet is not running."""
    try:
        import madz_pet_link as pet
        getattr(pet, fn)(*args)
    except Exception:  # noqa: BLE001 - the pet must never break NEXUS
        pass


def run(text: str, hooks: Hooks | None = None, dry_run: bool = False, auto_approve: bool = False,
        use_ai: bool = True, chat: Callable | None = None, max_rounds: int = 4) -> Plan:
    hooks = hooks or Hooks()
    if not dry_run:
        _pet("react", "think", "", 30)
    hooks.thinking(True)
    plan = make_plan(text, use_ai=use_ai, chat=chat)
    hooks.thinking(False)
    history: list[dict] = []
    rounds = 0
    all_steps: list[Step] = []
    while True:
        rounds += 1
        hooks.plan(plan)
        if plan.reply:
            hooks.say(plan.reply)
        for i, s in enumerate(plan.steps):
            idx = len(all_steps) + i
            if s.risk == BLOCKED:
                s.status, s.result = "blocked", line(plan.lang, "blocked")
                hooks.step(idx, s)
                continue
            if s.risk == CONFIRM and not dry_run and not auto_approve and not hooks.confirm(s):
                s.status, s.result = "skipped", line(plan.lang, "denied")
                hooks.step(idx, s)
                continue
            s.status = "running"
            hooks.step(idx, s)
            if not dry_run:
                _pet("step", s.tool, s.say)
            try:
                s.result = execute_step(s, dry_run=dry_run)
                s.status = "done"
            except Exception as e:  # noqa: BLE001 - report every failure to the user
                s.result, s.status = str(e)[:600], "failed"
            hooks.step(idx, s)
        all_steps += plan.steps
        if not (plan.more and plan.source == "ai" and rounds < max_rounds and not dry_run):
            break
        results = "\n".join(f"- {s.say} [{s.status}]: {s.result[:800]}" for s in plan.steps)
        history += [{"role": "user", "content": plan.request},
                    {"role": "assistant", "content": json.dumps({"reply": plan.reply, "steps": [
                        {"tool": s.tool, "args": s.args} for s in plan.steps], "more": True})}]
        hooks.thinking(True)
        try:
            nxt = ai_plan(f"Results of those steps:\n{results}\nContinue the original request, or finish with "
                          f"steps [] and more false.", history=history, chat=chat)
        except Exception:
            hooks.thinking(False)
            break
        hooks.thinking(False)
        for s in nxt.steps:
            classify(s)
        nxt.request, nxt.lang = plan.request, plan.lang
        plan = nxt
    final = Plan(text, all_steps, plan.reply, plan.source, plan.lang)
    done = sum(s.status == "done" for s in all_steps)
    bad = sum(s.status in ("failed", "blocked", "skipped") for s in all_steps)
    asks = any(s.tool in ("system.status", "screen.ask") or (s.tool == "shell" and s.risk == SAFE)
               for s in all_steps if s.status == "done")
    if asks and use_ai and not dry_run:
        try:
            hooks.thinking(True)
            final.reply = summarize(final, chat=chat)
        except Exception:
            final.reply = "\n".join(s.result for s in all_steps if s.result)[:600]
        finally:
            hooks.thinking(False)
    elif all_steps:
        msg = line(final.lang, "done", n=done, t=len(all_steps)) if not bad else \
            line(final.lang, "partial", n=done, t=len(all_steps), f=bad)
        final.reply = (plan.reply + " " + msg).strip() if plan.reply and plan.source == "ai" and rounds > 1 else msg
    elif not final.reply:
        final.reply = line(final.lang, "none")
    if not dry_run:
        _pet("outcome", not bad, final.reply)
    hooks.say(final.reply)
    _log(final)
    return final


def _log(plan: Plan) -> None:
    try:
        d = Path.home() / ".local/share/madz"
        d.mkdir(parents=True, exist_ok=True)
        with open(d / "nexus.log", "a") as fh:
            fh.write(json.dumps({"t": time.time(), "request": plan.request, "source": plan.source,
                                 "steps": [[s.tool, s.args, s.status] for s in plan.steps]},
                                ensure_ascii=False) + "\n")
    except OSError:
        pass
