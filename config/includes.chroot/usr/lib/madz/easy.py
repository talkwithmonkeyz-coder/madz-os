"""Madz Easy - the backend that makes Madz OS comfortable for everyone.

Two jobs:
  1. Accessibility + comfort switches (bigger text, bigger pointer, screen
     reader, zoom, colour filters, sticky keys, on-screen keyboard...). Each
     one writes the real KDE/GTK setting and applies it live where Plasma
     allows, so nobody has to dig through System Settings.
  2. A plain-language help catalogue (English + Tamil) of "How do I...?"
     tasks, each with simple steps and a "Do it for me" action.

Used by the Madz Easy window (easy_gui.py), the `madz-easy` command, voice
("Hey Madz, text periya pannu") and Madz AI. No Qt in here so it is testable.

    madz-easy                       open the window
    madz-easy list                  show every switch and whether it is on
    madz-easy set big_text on       turn a switch on/off
    madz-easy preset easy           one tap: bigger text + pointer + single click + calm motion
    madz-easy find "wifi"           search the help (English/Tamil/Tanglish)
    madz-easy do connect_wifi       run a help task's "Do it for me"
"""
from __future__ import annotations

import configparser
import json
import os
import re
import shutil
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path

HOME = Path.home()
CFG_DIR = HOME / ".config"
MADZ_CONF = CFG_DIR / "madz" / "madz.conf"
HELP_JSON = Path(os.environ.get("MADZ_HELP_JSON", "/usr/share/madz/help/tasks.json"))

# Madz defaults (must match /etc/xdg/kdeglobals, kcminputrc)
BASE_FONT_PT = {"font": 10, "menuFont": 10, "toolBarFont": 9, "smallestReadableFont": 8}
BASE_TITLE_PT = 10
BASE_CURSOR = 24
BASE_ANIM = "0.5"
FONT_TAIL = "-1,5,{w},0,0,0,0,0,0,0,0,0,0,1"


# --------------------------------------------------------------------- runner
class Runner:
    """Runs commands for real, or just records them (dry run / tests)."""

    def __init__(self, dry: bool = False):
        self.dry = dry or os.environ.get("MADZ_EASY_DRY") == "1"
        self.log: list[list[str]] = []

    def run(self, cmd: list[str], bg: bool = False) -> bool:
        self.log.append(cmd)
        if self.dry:
            return True
        if not shutil.which(cmd[0]):
            return False
        try:
            if bg:
                subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            return subprocess.run(cmd, check=False, timeout=20, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False


# ------------------------------------------------------------ ini read/write
def _ini(path: Path) -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.optionxform = str  # KDE keys are case sensitive
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError):
        pass
    return cp


def kread(file: str, group: str, key: str, default: str = "") -> str:
    """Read a KDE setting: user file wins over the system /etc/xdg default."""
    for p in (CFG_DIR / file, Path("/etc/xdg") / file):
        cp = _ini(p)
        if cp.has_option(group, key):
            return cp.get(group, key)
    return default


def kwrite(r: Runner, file: str, group: str, key: str, value: str) -> None:
    """Write a KDE setting with kwriteconfig6, or directly when it is missing (tests)."""
    if shutil.which("kwriteconfig6") and not r.dry:
        r.run(["kwriteconfig6", "--file", file, "--group", group, "--key", key, value])
        return
    r.log.append(["kwriteconfig6", "--file", file, "--group", group, "--key", key, value])
    path = CFG_DIR / file
    path.parent.mkdir(parents=True, exist_ok=True)
    cp = _ini(path)
    if not cp.has_section(group):
        cp.add_section(group)
    cp.set(group, key, value)
    with open(path, "w", encoding="utf-8") as f:
        cp.write(f, space_around_delimiters=False)


def truthy(v: str | bool | None) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def madz_get(key: str, default: str = "") -> str:
    return _ini(MADZ_CONF).get("access", key, fallback=default)


def madz_set(key: str, value: str) -> None:
    MADZ_CONF.parent.mkdir(parents=True, exist_ok=True)
    cp = _ini(MADZ_CONF)
    if not cp.has_section("access"):
        cp.add_section("access")
    cp.set("access", key, value)
    with open(MADZ_CONF, "w", encoding="utf-8") as f:
        cp.write(f)


def text_scale() -> float:
    """1.0 normal, 1.25 bigger, 1.5 biggest. Madz apps (madz_style) follow this too."""
    try:
        return max(1.0, min(2.0, float(madz_get("text_scale", "1.0"))))
    except ValueError:
        return 1.0


# ------------------------------------------------------------- live reloads
def _qdbus() -> str:
    return "qdbus6" if shutil.which("qdbus6") else "qdbus"


def kwin_reconfigure(r: Runner) -> None:
    r.run([_qdbus(), "org.kde.KWin", "/KWin", "reconfigure"])


def kwin_effect(r: Runner, name: str, on: bool) -> None:
    kwrite(r, "kwinrc", "Plugins", f"{name}Enabled", "true" if on else "false")
    r.run([_qdbus(), "org.kde.KWin", "/Effects", "org.kde.kwin.Effects." + ("loadEffect" if on else "unloadEffect"), name])


def notify_kde_change(r: Runner) -> None:
    """Tell running KDE apps that fonts/settings changed (KGlobalSettings signals)."""
    r.run(["dbus-send", "--session", "--type=signal", "/KGlobalSettings",
           "org.kde.KGlobalSettings.notifyChange", "int32:2", "int32:0"])  # FontChanged
    r.run(["dbus-send", "--session", "--type=signal", "/KGlobalSettings",
           "org.kde.KGlobalSettings.notifyChange", "int32:3", "int32:0"])  # SettingsChanged


def restart_kaccess(r: Runner) -> None:
    r.run(["pkill", "-x", "kaccess"])
    for exe in ("/usr/bin/kaccess", "/usr/libexec/kaccess", "kaccess"):
        if r.dry or shutil.which(exe) or os.path.exists(exe):
            r.run([exe], bg=True)
            break


def gsettings(r: Runner, schema: str, key: str, value: str) -> None:
    r.run(["gsettings", "set", schema, key, value])


# ---------------------------------------------------------------- switches
@dataclass
class Switch:
    id: str
    title: str
    title_ta: str
    desc: str
    desc_ta: str
    icon: str
    group: str  # see | hear | type | move | calm


SWITCHES: list[Switch] = [
    Switch("big_text", "Bigger text", "பெரிய எழுத்து", "Make all writing on screen easier to read.",
           "திரையில் உள்ள எழுத்துக்களை பெரிதாக்கும்.", "🔠", "see"),
    Switch("huge_text", "Biggest text", "மிகப் பெரிய எழுத்து", "Even larger text for low vision.",
           "பார்வை குறைவானவர்களுக்கு இன்னும் பெரிய எழுத்து.", "🔍", "see"),
    Switch("big_cursor", "Bigger mouse pointer", "பெரிய மவுஸ் குறி", "A large pointer that is easy to find.",
           "எளிதில் தெரியும் பெரிய மவுஸ் குறி.", "🖱️", "see"),
    Switch("zoom", "Screen magnifier", "திரை பெரிதாக்கி", "Zoom in with Meta + =, out with Meta + -.",
           "Meta + = அழுத்தி பெரிதாக்கவும், Meta + - அழுத்தி சிறிதாக்கவும்.", "🔎", "see"),
    Switch("high_contrast", "High contrast", "அதிக வேறுபாடு", "Strong black-and-white colours, sharper edges.",
           "தெளிவான கருப்பு-வெள்ளை நிறங்கள்.", "◐", "see"),
    Switch("invert", "Invert colours", "நிறங்களை மாற்று", "Swap light and dark (Meta + Ctrl + I).",
           "வெளிச்சம்/இருட்டை மாற்றும் (Meta + Ctrl + I).", "🌗", "see"),
    Switch("color_filter", "Colour-blind filter", "நிறக்குருடு வடிகட்டி",
           "Makes red/green (or blue/yellow) easier to tell apart.",
           "சிவப்பு/பச்சை நிறங்களை எளிதில் பிரித்தறிய உதவும்.", "🎨", "see"),
    Switch("night_light", "Night light", "இரவு ஒளி", "Warmer screen in the evening, easier on the eyes.",
           "மாலையில் கண்களுக்கு இதமான மஞ்சள் ஒளி.", "🌙", "see"),
    Switch("screen_reader", "Screen reader", "திரை வாசிப்பான்", "Reads everything on screen out loud (Orca).",
           "திரையில் உள்ள அனைத்தையும் சத்தமாக வாசிக்கும் (Orca).", "🗣️", "hear"),
    Switch("read_aloud", "Read selected text", "தேர்ந்த உரையை வாசி",
           "Select any text, press Meta + Alt + S and Madz reads it.",
           "எந்த உரையையும் தேர்ந்து Meta + Alt + S அழுத்தினால் Madz வாசிக்கும்.", "🔊", "hear"),
    Switch("visual_bell", "Flash screen for alerts", "எச்சரிக்கைக்கு திரை ஒளிரும்",
           "The screen flashes instead of beeping. Good if you cannot hear.",
           "ஒலிக்கு பதிலாக திரை ஒளிரும். காது கேளாதவர்களுக்கு உதவும்.", "💡", "hear"),
    Switch("captions", "Live captions", "நேரடி வசனங்கள்", "Subtitles for any sound or call (English/Tamil).",
           "எந்த ஒலிக்கும் வசனங்கள் (ஆங்கிலம்/தமிழ்).", "💬", "hear"),
    Switch("sticky_keys", "Sticky keys", "ஒட்டும் விசைகள்", "Press Ctrl, then C - no need to hold two keys together.",
           "Ctrl அழுத்தி பின் C - இரண்டையும் சேர்த்துப் பிடிக்க வேண்டாம்.", "⌨️", "type"),
    Switch("slow_keys", "Slow keys", "மெதுவான விசைகள்", "Ignores keys pressed by accident; hold a key to type it.",
           "தவறாக அழுத்திய விசைகளைப் புறக்கணிக்கும்.", "🐢", "type"),
    Switch("bounce_keys", "Bounce keys", "மீள் விசைகள்", "Ignores the same key pressed twice too fast (shaky hands).",
           "கை நடுக்கத்தால் இருமுறை அழுத்தியதை புறக்கணிக்கும்.", "↩️", "type"),
    Switch("osk", "On-screen keyboard", "திரை விசைப்பலகை", "Type by tapping or clicking a keyboard on the screen.",
           "திரையில் உள்ள விசைப்பலகையில் தொட்டு தட்டச்சு செய்யலாம்.", "📱", "type"),
    Switch("tamil_typing", "Type in Tamil", "தமிழில் தட்டச்சு",
           "Type 'vanakkam' and get வணக்கம். Switch with Ctrl + Space.",
           "'vanakkam' என்று தட்டச்சு செய்தால் வணக்கம் வரும். Ctrl + Space மூலம் மாற்றலாம்.", "அ", "type"),
    Switch("single_click", "Open with one click", "ஒரே கிளிக்கில் திற", "Files and folders open with a single click.",
           "கோப்புகள் ஒரே கிளிக்கில் திறக்கும்.", "👆", "move"),
    Switch("reduce_motion", "Reduce motion", "அசைவுகளைக் குறை", "Turns off animations. Calmer and faster.",
           "அனிமேஷன்களை நிறுத்தும். அமைதியாகவும் வேகமாகவும் இருக்கும்.", "🧘", "calm"),
]
SWITCH_IDS = {s.id for s in SWITCHES}

# Words people say -> switch id (English, Tanglish, Tamil). Used by voice + search.
SWITCH_WORDS = {
    "big_text": ["big text", "bigger text", "text bigger", "font bigger", "text smaller", "smaller text", "font smaller", "bigger font", "larger text", "large text", "font size", "text size", "ezhuthu", "periya ezhuthu",
                 "text periya", "font periya", "எழுத்து", "பெரிய எழுத்து", "can't read", "cannot read", "hard to read"],
    "huge_text": ["biggest text", "huge text", "very big text", "romba periya"],
    "big_cursor": ["cursor", "pointer", "mouse big", "mouse pointer", "cursor periya", "மவுஸ்"],
    "zoom": ["zoom", "magnify", "magnifier", "zoom pannu", "பெரிதாக்கு"],
    "high_contrast": ["contrast", "high contrast", "black and white"],
    "invert": ["invert", "negative colours", "negative colors"],
    "color_filter": ["colour blind", "color blind", "colorblind", "colourblind", "red green"],
    "night_light": ["night light", "night mode", "blue light", "eye strain", "kan valikuthu", "kann valikkudhu"],
    "screen_reader": ["screen reader", "orca", "i am blind", "read the screen", "read screen", "screen padichu"],
    "read_aloud": ["read aloud", "read selected", "speak text", "text to speech", "padichu kaattu"],
    "visual_bell": ["visual bell", "flash", "deaf", "can't hear", "cannot hear"],
    "captions": ["caption", "captions", "subtitle", "subtitles", "vasanam"],
    "sticky_keys": ["sticky keys", "one hand", "one finger"],
    "slow_keys": ["slow keys"],
    "bounce_keys": ["bounce keys", "shaky", "tremor", "double typing"],
    "osk": ["on screen keyboard", "on-screen keyboard", "virtual keyboard", "touch keyboard", "osk"],
    "tamil_typing": ["tamil typing", "type tamil", "tamil keyboard", "tamil la type", "தமிழ் தட்டச்சு", "தமிழில்"],
    "single_click": ["single click", "one click", "double click"],
    "reduce_motion": ["reduce motion", "animation", "animations", "motion sickness", "dizzy"],
}


def _font(pt: int, weight: int = 400) -> str:
    return f"Inter,{pt}," + FONT_TAIL.format(w=weight)


def _font_pt(val: str) -> int:
    try:
        return int(val.split(",")[1])
    except (IndexError, ValueError):
        return 0


def is_on(sid: str) -> bool:
    """Current state of a switch, read from the real settings."""
    if sid == "big_text":
        return text_scale() >= 1.2 and text_scale() < 1.45
    if sid == "huge_text":
        return text_scale() >= 1.45
    if sid == "big_cursor":
        try:
            return int(kread("kcminputrc", "Mouse", "cursorSize", str(BASE_CURSOR))) >= 40
        except ValueError:
            return False
    if sid in ("zoom", "invert", "color_filter"):
        name = {"zoom": "zoom", "invert": "invert", "color_filter": "colorblindnesscorrection"}[sid]
        return truthy(kread("kwinrc", "Plugins", f"{name}Enabled", "false"))
    if sid == "high_contrast":
        return truthy(madz_get("high_contrast", "no"))
    if sid == "night_light":
        return truthy(kread("kwinrc", "NightColor", "Active", "false"))
    if sid == "screen_reader":
        return truthy(kread("kaccessrc", "ScreenReader", "Enabled", "false"))
    if sid == "read_aloud":
        return truthy(madz_get("read_aloud", "yes"))
    if sid == "visual_bell":
        return truthy(kread("kaccessrc", "Bell", "VisibleBell", "false"))
    if sid == "captions":
        return subprocess.run(["pgrep", "-f", "captions_gui"], capture_output=True).returncode == 0 \
            if shutil.which("pgrep") else False
    if sid in ("sticky_keys", "slow_keys", "bounce_keys"):
        key = {"sticky_keys": "StickyKeys", "slow_keys": "SlowKeys", "bounce_keys": "BounceKeys"}[sid]
        return truthy(kread("kaccessrc", "Keyboard", key, "false"))
    if sid == "osk":
        return "maliit" in kread("kwinrc", "Wayland", "InputMethod", "").lower()
    if sid == "tamil_typing":
        return "fcitx" in kread("kwinrc", "Wayland", "InputMethod", "").lower()
    if sid == "single_click":
        return truthy(kread("kdeglobals", "KDE", "SingleClick", "false"))
    if sid == "reduce_motion":
        return kread("kdeglobals", "KDE", "AnimationDurationFactor", BASE_ANIM) in ("0", "0.0")
    raise KeyError(sid)


def _set_text_scale(r: Runner, scale: float) -> None:
    madz_set("text_scale", f"{scale:g}")
    for key, pt in BASE_FONT_PT.items():
        kwrite(r, "kdeglobals", "General", key, _font(round(pt * scale)))
    kwrite(r, "kdeglobals", "WM", "activeFont", _font(round(BASE_TITLE_PT * scale), 600))
    gsettings(r, "org.gnome.desktop.interface", "text-scaling-factor", f"{scale:g}")
    notify_kde_change(r)


FILTER_MODES = {"protanopia": "0", "deuteranopia": "1", "tritanopia": "2"}

FCITX_PROFILE = """[Groups/0]
Name=Default
Default Layout=us
DefaultIM=m17n_ta_phonetic

[Groups/0/Items/0]
Name=keyboard-us
Layout=

[Groups/0/Items/1]
Name=m17n_ta_phonetic
Layout=

[GroupOrder]
0=Default
"""


def set_switch(sid: str, on: bool, r: Runner | None = None, mode: str = "deuteranopia") -> str:
    """Turn one switch on/off. Returns a short friendly sentence for the user."""
    r = r or Runner()
    if sid not in SWITCH_IDS:
        raise KeyError(sid)
    sw = next(s for s in SWITCHES if s.id == sid)

    if sid in ("big_text", "huge_text"):
        _set_text_scale(r, (1.25 if sid == "big_text" else 1.5) if on else 1.0)
    elif sid == "big_cursor":
        size = "48" if on else str(BASE_CURSOR)
        kwrite(r, "kcminputrc", "Mouse", "cursorSize", size)
        theme = kread("kcminputrc", "Mouse", "cursorTheme", "WhiteSur-cursors")
        r.run(["plasma-apply-cursortheme", theme, "--size", size])
        gsettings(r, "org.gnome.desktop.interface", "cursor-size", size)
    elif sid == "zoom":
        kwin_effect(r, "zoom", on)
    elif sid == "invert":
        kwin_effect(r, "invert", on)
    elif sid == "color_filter":
        kwrite(r, "kwinrc", "Effect-colorblindnesscorrection", "Mode", FILTER_MODES.get(mode, "1"))
        kwin_effect(r, "colorblindnesscorrection", on)
    elif sid == "high_contrast":
        madz_set("high_contrast", "yes" if on else "no")
        # Light, strong scheme + no translucency; Madz apps also switch to their high-contrast palette.
        if on:
            if not madz_get("hc_prev_look", ""):
                madz_set("hc_prev_look", _ini(MADZ_CONF).get("desktop", "appearance", fallback="dark"))
            r.run(["madz-appearance", "light"])
            kwrite(r, "kwinrc", "Plugins", "blurEnabled", "false")
            kwrite(r, "kwinrc", "Plugins", "contrastEnabled", "false")
        else:
            r.run(["madz-appearance", madz_get("hc_prev_look", "dark") or "dark"])
            madz_set("hc_prev_look", "")
            kwrite(r, "kwinrc", "Plugins", "blurEnabled", "true")
            kwrite(r, "kwinrc", "Plugins", "contrastEnabled", "true")
        kwin_reconfigure(r)
    elif sid == "night_light":
        kwrite(r, "kwinrc", "NightColor", "Active", "true" if on else "false")
        kwrite(r, "kwinrc", "NightColor", "Mode", "Times")
        kwrite(r, "kwinrc", "NightColor", "EveningBeginFixed", "1900")
        kwrite(r, "kwinrc", "NightColor", "MorningBeginFixed", "0630")
        kwrite(r, "kwinrc", "NightColor", "NightTemperature", "3800")
        kwin_reconfigure(r)
    elif sid == "screen_reader":
        kwrite(r, "kaccessrc", "ScreenReader", "Enabled", "true" if on else "false")
        gsettings(r, "org.gnome.desktop.a11y.applications", "screen-reader-enabled", "true" if on else "false")
        if on:
            r.run(["orca", "--replace"], bg=True)
        else:
            r.run(["pkill", "-x", "orca"])
    elif sid == "read_aloud":
        madz_set("read_aloud", "yes" if on else "no")
    elif sid == "visual_bell":
        kwrite(r, "kaccessrc", "Bell", "VisibleBell", "true" if on else "false")
        kwrite(r, "kaccessrc", "Bell", "SystemBell", "false" if on else "true")
        restart_kaccess(r)
    elif sid == "captions":
        if on:
            r.run(["madz-captions"], bg=True)
        else:
            r.run(["pkill", "-f", "captions_gui"])
    elif sid in ("sticky_keys", "slow_keys", "bounce_keys"):
        key = {"sticky_keys": "StickyKeys", "slow_keys": "SlowKeys", "bounce_keys": "BounceKeys"}[sid]
        kwrite(r, "kaccessrc", "Keyboard", key, "true" if on else "false")
        if sid == "sticky_keys":
            kwrite(r, "kaccessrc", "Keyboard", "StickyKeysLatch", "true")
        restart_kaccess(r)
    elif sid == "osk":
        im = "/usr/share/applications/com.github.maliit.keyboard.desktop" if on else ""
        kwrite(r, "kwinrc", "Wayland", "InputMethod", im)
        kwin_reconfigure(r)
        r.run([_qdbus(), "org.kde.KWin", "/VirtualKeyboard", "org.freedesktop.DBus.Properties.Set",
               "org.kde.kwin.VirtualKeyboard", "enabled", "true" if on else "false"])
    elif sid == "tamil_typing":
        if on:
            prof = CFG_DIR / "fcitx5" / "profile"
            prof.parent.mkdir(parents=True, exist_ok=True)
            prof.write_text(FCITX_PROFILE, encoding="utf-8")
            kwrite(r, "kwinrc", "Wayland", "InputMethod", "/usr/share/applications/org.fcitx.Fcitx5.desktop")
            kwin_reconfigure(r)
            r.run(["fcitx5", "-d", "--replace"], bg=True)
        else:
            kwrite(r, "kwinrc", "Wayland", "InputMethod", "")
            kwin_reconfigure(r)
            r.run(["pkill", "-x", "fcitx5"])
    elif sid == "single_click":
        kwrite(r, "kdeglobals", "KDE", "SingleClick", "true" if on else "false")
        notify_kde_change(r)
    elif sid == "reduce_motion":
        kwrite(r, "kdeglobals", "KDE", "AnimationDurationFactor", "0" if on else BASE_ANIM)
        gsettings(r, "org.gnome.desktop.interface", "enable-animations", "false" if on else "true")
        notify_kde_change(r)
        kwin_reconfigure(r)

    state = "on" if on else "off"
    return f"{sw.title} is {state}."


PRESETS = {
    # one tap from the Setup wizard / Madz Easy "Make everything easy"
    "easy": {"big_text": True, "big_cursor": True, "single_click": True, "reduce_motion": True},
    "vision": {"huge_text": True, "big_cursor": True, "zoom": True, "high_contrast": True, "read_aloud": True},
    "hearing": {"visual_bell": True, "captions": True},
    "motor": {"sticky_keys": True, "slow_keys": True, "bounce_keys": True, "single_click": True, "big_cursor": True},
    "reset": {"big_text": False, "huge_text": False, "big_cursor": False, "zoom": False, "high_contrast": False,
              "invert": False, "color_filter": False, "screen_reader": False, "visual_bell": False,
              "sticky_keys": False, "slow_keys": False, "bounce_keys": False, "osk": False,
              "single_click": False, "reduce_motion": False},
}


def apply_preset(name: str, r: Runner | None = None) -> list[str]:
    r = r or Runner()
    out = []
    for sid, on in PRESETS[name].items():
        if sid == "huge_text" and not on and PRESETS[name].get("big_text") is False:
            continue  # reset: big_text False already restores 1.0
        out.append(set_switch(sid, on, r))
    return out


# -------------------------------------------------------------------- help
def _fold(s: str) -> str:
    s = unicodedata.normalize("NFKC", s.lower())
    return re.sub(r"[^\w஀-௿ ]+", " ", s)


def load_help(path: Path | None = None) -> dict:
    with open(path or HELP_JSON, encoding="utf-8") as f:
        return json.load(f)


def search(query: str, data: dict | None = None, limit: int = 8) -> list[dict]:
    """Rank help tasks for a plain-language question in English, Tamil or Tanglish."""
    data = data or load_help()
    q = _fold(query).strip()
    if not q:
        return data["tasks"][:limit]
    words = [w for w in q.split() if len(w) > 1 and w not in STOP]
    scored = []
    for t in data["tasks"]:
        hay_title = _fold(t["title"] + " " + t.get("title_ta", ""))
        hay = _fold(" ".join([t["title"], t.get("title_ta", ""), " ".join(t.get("keywords", [])),
                              t.get("category", "")]))
        s = 0.0
        if q in hay_title:
            s += 10
        if q in hay:
            s += 6
        for w in words:
            if re.search(r"\b" + re.escape(w), hay_title):
                s += 3
            elif re.search(r"\b" + re.escape(w), hay):
                s += 2
            elif not w.isascii() and w in hay:  # Tamil words glue suffixes on (தமிழில் ...)
                s += 0.5
        if s > 0:
            scored.append((s, t))
    scored.sort(key=lambda x: -x[0])
    return [t for _, t in scored[:limit]]


STOP = {"how", "do", "i", "to", "the", "a", "an", "my", "is", "can", "what", "where", "eppadi", "epdi", "pannanum",
        "pannuvathu", "panna", "enna", "please", "want", "need", "help", "me", "it", "on", "in", "of", "and",
        "with", "for", "venum", "vendum", "en", "na", "nan", "naan", "ah", "la", "le"}


def switch_for(text: str) -> tuple[str, bool] | None:
    """Spoken/typed request -> (switch id, on?) e.g. 'text periya pannu' -> ('big_text', True)."""
    t = _fold(text)
    off = re.search(r"\b(off|disable|stop|remove|normal|venam|vendam|niruthu|moodu|chinna|smaller|normal)\b", t)
    best = None
    for sid, words in SWITCH_WORDS.items():
        for w in words:
            fw = _fold(w).strip()
            if not fw:
                continue
            # whole words for Latin text ("zoom" must not hit "zoomcar"); plain substring for Tamil script
            hit = re.search(r"(?<![a-z0-9])" + re.escape(fw) + r"(?![a-z0-9])", t) if fw.isascii() else fw in t
            if hit and (best is None or len(fw) > best[1]):
                best = (sid, len(fw))
    if not best:
        return None
    sid = best[0]
    # "make text smaller / normal text" -> big_text off
    return sid, not bool(off)


def task_by_id(tid: str, data: dict | None = None) -> dict | None:
    data = data or load_help()
    return next((t for t in data["tasks"] if t["id"] == tid), None)


def do_task(task: dict, r: Runner | None = None) -> str:
    """Run a help task's 'Do it for me' action."""
    r = r or Runner()
    act = task.get("action") or {}
    kind = act.get("type")
    if kind == "switch":
        return set_switch(act["id"], bool(act.get("on", True)), r)
    if kind == "kcm":
        r.run(["systemsettings", act["kcm"]], bg=True)
        return f"Opening {task['title']} settings."
    if kind == "run":
        r.run(act["cmd"], bg=True)
        return f"Opening {task['title']}."
    if kind == "terminal":
        r.run(["konsole", "--hold", "-e"] + act["cmd"], bg=True)
        return f"Running {task['title']}."
    if kind == "fix":
        return run_fixer(act["id"], r)
    return ""


# ------------------------------------------------------------ fixers
def run_fixer(fid: str, r: Runner | None = None) -> str:
    """One-click troubleshooters for the most common 'it does not work' moments."""
    r = r or Runner()
    if fid == "sound":
        r.run(["systemctl", "--user", "restart", "wireplumber", "pipewire", "pipewire-pulse"])
        r.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"])
        r.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.6"])
        r.run(["paplay", "/usr/share/sounds/freedesktop/stereo/complete.oga"], bg=True)
        return "Sound restarted, unmuted and set to 60%. You should hear a chime now."
    if fid == "internet":
        r.run(["nmcli", "networking", "off"])
        r.run(["nmcli", "networking", "on"])
        r.run(["nmcli", "radio", "wifi", "on"])
        return "Network restarted and Wi-Fi switched on. Give it 10 seconds to reconnect."
    if fid == "bluetooth":
        r.run(["rfkill", "unblock", "bluetooth"])
        r.run(["bluetoothctl", "power", "on"])
        return "Bluetooth is on. Open Bluetooth settings to pair your device."
    if fid == "slow":
        r.run(["plasma-systemmonitor"], bg=True)
        return "Opened System Monitor: sort by CPU or Memory and close what you do not need."
    if fid == "screen_frozen":
        r.run(["systemctl", "--user", "restart", "plasma-plasmashell"])
        return "Restarted the desktop shell. Your open apps are safe."
    if fid == "storage":
        r.run(["sh", "-c", "rm -rf ~/.cache/thumbnails/* ; flatpak uninstall --unused -y ; "
                           "journalctl --user --vacuum-size=50M"])
        r.run(["filelight", str(HOME)], bg=True)
        return "Cleared caches and unused app parts, and opened a map of what uses your space."
    raise KeyError(fid)


# -------------------------------------------------------------------- CLI
def _main(argv: list[str]) -> int:
    import sys
    if not argv or argv[0] in ("--comfort", "--search"):
        sys.path.insert(0, "/usr/lib/madz")
        import easy_gui  # noqa: PLC0415
        return easy_gui.run(argv)
    cmd, rest = argv[0], argv[1:]
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if cmd == "list":
        for s in SWITCHES:
            try:
                st = "on " if is_on(s.id) else "off"
            except Exception:
                st = "?  "
            print(f"{st}  {s.id:15} {s.title}")
        return 0
    if cmd == "set" and len(rest) >= 2:
        sid = rest[0].replace("-", "_")
        mode = rest[2] if len(rest) > 2 else "deuteranopia"
        print(set_switch(sid, truthy(rest[1]), mode=mode))
        return 0
    if cmd == "toggle" and rest:
        sid = rest[0].replace("-", "_")
        print(set_switch(sid, not is_on(sid)))
        return 0
    if cmd == "preset" and rest and rest[0] in PRESETS:
        print("\n".join(apply_preset(rest[0])))
        return 0
    if cmd == "find" and rest:
        for t in search(" ".join(rest)):
            print(f"{t['id']:22} {t['title']}")
        return 0
    if cmd == "do" and rest:
        t = task_by_id(rest[0])
        if not t:
            print("no such task"); return 1
        print(do_task(t))
        return 0
    if cmd == "fix" and rest:
        print(run_fixer(rest[0]))
        return 0
    if cmd == "say" and rest:
        hit = switch_for(" ".join(rest))
        if hit:
            print(set_switch(*hit)); return 0
        hits = search(" ".join(rest), limit=1)
        print(do_task(hits[0]) if hits else "Sorry, I did not understand.")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    import sys
    raise SystemExit(_main(sys.argv[1:]))
