#!/usr/bin/env python3
"""Generate the "Madz Knight" icon theme (original armour-plate icons).

Every icon is a chamfered gunmetal plate with a bevel, an amber signal edge and
an amber line glyph. Covers all Madz apps, the dock's everyday apps, folders
and the start button. Anything not drawn here falls back to WhiteSur-dark.

  python3 tools/branding/make_knight_icons.py config/includes.chroot/usr/share/icons/MadzKnight
"""
from __future__ import annotations

import os
import sys

AMBER = "#FFB81C"
EMBER = "#FF7A1A"

# 24x24 line glyphs (stroke = amber). "F:" prefix = filled path.
G = {
    "ai": ["M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z", "F:M12 7.5l1.3 3.2 3.2 1.3-3.2 1.3L12 16.5l-1.3-3.2L7.5 12l3.2-1.3z"],
    "android": ["M6 10h12v8H6z", "M8 10a4 4 0 0 1 8 0", "M8 5.5l1.5 2M16 5.5l-1.5 2", "F:M9.2 12.6h1.6v1.6H9.2zM13.2 12.6h1.6v1.6h-1.6z"],
    "box": ["M12 3l8 4.5v9L12 21l-8-4.5v-9z", "M4 7.5l8 4.5 8-4.5M12 12v9"],
    "caido": ["M12 4v4M12 16v4M4 12h4M16 12h4", "M12 7a5 5 0 1 0 .01 0", "F:M11 11h2v2h-2z"],
    "captions": ["M3.5 6h17v12h-17z", "M10 10.5H7.5v3H10M16.5 10.5H14v3h2.5"],
    "clip": ["M7 5h10v16H7z", "M9.5 3.5h5v3h-5z", "M9.5 11h5M9.5 14.5h5M9.5 18h3"],
    "ctf": ["M6 21V3.5", "M6 4h11l-2.5 4L17 12H6"],
    "easy": ["F:M10.6 3.6h2.8v2.8h-2.8z", "M5 8.5h14M12 8.5V14M12 14l-3.5 6.5M12 14l3.5 6.5"],
    "editor": ["M4 20l2-5L16 5l3 3L9 18z", "M14 7l3 3", "M4 20l5-2"],
    "faceunlock": ["M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4", "M9 10v1.5M15 10v1.5", "M9 15.5c1.8 1.4 4.2 1.4 6 0"],
    "gaming": ["M5 8h14l2 9-4 1-2.5-3h-5L7 18l-4-1z", "M8 11v3M6.5 12.5h3", "F:M15 11h1.6v1.6H15zM17 13h1.6v1.6H17z"],
    "hackpad": ["M8.5 6L3 12l5.5 6", "M15.5 6L21 12l-5.5 6", "M13.5 4l-3 16"],
    "hub": ["M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4z", "F:M13 13h7v7h-7z"],
    "mesh": ["M12 4L5 9v7l7 4 7-4V9z", "M12 4v16M5 9l14 7M19 9L5 16"],
    "nexus": ["M12 2.8a9.2 9.2 0 1 0 .01 0", "M12 6.5a5.5 5.5 0 1 0 .01 0", "F:M10.2 10.2h3.6v3.6h-3.6z"],
    "pentest": ["M12 3.5a8.5 8.5 0 1 0 .01 0", "M12 8a4 4 0 1 0 .01 0", "M12 1.5v5M12 17.5v5M1.5 12h5M17.5 12h5"],
    "phone": ["M7.5 2.5h9v19h-9z", "M10.5 18.5h3"],
    "recon": ["M12 3a9 9 0 1 0 .01 0", "M12 7.5a4.5 4.5 0 1 0 .01 0", "M12 12L18.4 5.6", "F:M15.2 14.6h1.8v1.8h-1.8z"],
    "remote": ["M3 4.5h18v12H3z", "M8 20.5h8M12 16.5v4", "M9 12.5l5-5M10.5 7.5H14V11"],
    "security": ["M12 2.5l8 3v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z", "M8.5 12l2.5 2.5 4.5-5"],
    "setup": ["M14.5 3.5a5 5 0 0 0-4.9 6.4L3.5 16v4.5H8l6.1-6.1a5 5 0 0 0 6.4-4.9l-3 3-3-3z"],
    "share": ["M6 12a2.5 2.5 0 1 0 .01 0M18 5a2.5 2.5 0 1 0 .01 0M18 19a2.5 2.5 0 1 0 .01 0", "M8.2 10.8l7.6-4.6M8.2 13.2l7.6 4.6"],
    "spotlight": ["M10.5 3.5a7 7 0 1 0 .01 0", "M15.5 15.5L21 21"],
    "terminal": ["M3 4h18v16H3z", "M6.5 9l3.5 3-3.5 3", "M12 15.5h5"],
    "theme": ["M12 2.5l9.5 9.5-9.5 9.5L2.5 12z", "F:M12 7l5 5-5 5z"],
    "timemachine": ["M4.5 12a7.5 7.5 0 1 0 2.2-5.3", "M3.5 4v4h4", "M12 8v4.5l3 2"],
    "update": ["M19.5 12a7.5 7.5 0 0 1-13.4 4.6", "M4.5 12a7.5 7.5 0 0 1 13.4-4.6", "M18.5 3v4.5H14M5.5 21v-4.5H10"],
    "vision": ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z", "M12 9a3 3 0 1 0 .01 0"],
    "voice": ["M9 3h6v10H9z", "M5.5 11a6.5 6.5 0 0 0 13 0", "M12 17.5V21M8.5 21h7"],
    "vpn": ["M12 2.5l8 3v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z", "M9 12h6v4.5H9z", "M10 12V10a2 2 0 0 1 4 0v2"],
    "widgets": ["M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z"],
    "control": ["M4 7h9M17 7h3M4 17h3M11 17h9", "M13 4.5h4v5h-4zM7 14.5h4v5H7z"],
    "jarvis": ["M12 3a9 9 0 1 0 .01 0", "M12 3v3M12 18v3M3 12h3M18 12h3", "F:M12 8.5l3.5 3.5-3.5 3.5-3.5-3.5z"],
    "read": ["M3 5h7a2 2 0 0 1 2 2v13a2 2 0 0 0-2-2H3z", "M21 5h-7a2 2 0 0 0-2 2v13a2 2 0 0 1 2-2h7z"],
    # everyday apps
    "folder": ["M3 6h6l2 2h10v11H3z"],
    "browser": ["M12 3a9 9 0 1 0 .01 0", "M3 12h18", "M12 3c-3 3-3 15 0 18M12 3c3 3 3 15 0 18"],
    "mail": ["M3 5.5h18v13H3z", "M3 6l9 7 9-7"],
    "settings": ["M12 8.5a3.5 3.5 0 1 0 .01 0",
                 "M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M18.7 5.3l-2.1 2.1M7.4 16.6l-2.1 2.1"],
    "music": ["M9 18V5l11-2v13", "M6 15.5a3 2.5 0 1 0 .01 0", "M17 13.5a3 2.5 0 1 0 .01 0"],
    "store": ["M4 8h16l-1.5 13h-13z", "M8.5 8V6.5a3.5 3.5 0 0 1 7 0V8"],
    "writer": ["M6 2.5h9l4 4v15H6z", "M15 2.5v4h4", "M9 11h7M9 14.5h7M9 18h4"],
    "camera": ["M3 7.5h4l2-3h6l2 3h4V19H3z", "M12 9.5a3.5 3.5 0 1 0 .01 0"],
    "video": ["M4 5h16v14H4z", "F:M10 9l5 3-5 3z"],
    "calc": ["M5 2.5h14v19H5z", "M8 6h8v3.5H8z", "F:M8 12h2v2H8zM11 12h2v2h-2zM14 12h2v2h-2zM8 16h2v2H8zM11 16h2v2h-2zM14 16h2v2h-2z"],
    "trash": ["M4 6.5h16", "M9 6.5V4h6v2.5", "M6 6.5l1.2 14h9.6L18 6.5", "M10 10v7M14 10v7"],
    "home": ["M3 11L12 3.5 21 11", "M5.5 9V20.5h13V9", "M10 20.5v-6h4v6"],
    "download": ["M12 3.5v12M7 11l5 5 5-5", "M4 20.5h16"],
    "docs": ["M6 2.5h9l4 4v15H6z", "M9 11h7M9 14.5h7"],
    "pictures": ["M3.5 4.5h17v15h-17z", "M3.5 16l5-5 4 4 2.5-2.5 5.5 5.5", "F:M15 7.5h2.4v2.4H15z"],
    "disk": ["M3 6h18v12H3z", "M3 13h18", "F:M16 15h2v1.5h-2z"],
    "network": ["M12 3v5M5 21v-4h14v4", "M12 8a2 2 0 1 0 .01 0", "M12 10v7"],
    "shark": ["M2.5 15c3 2 6 2 9 0s6-2 9 0", "M2.5 19c3 2 6 2 9 0s6-2 9 0", "M7 12c2-5 6-8 10-9-1.5 3-1.5 6 0 9"],
    # Kali 2026.4 parity tools (original glyphs)
    "crypto": ["M12 2.5l8 3v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z", "F:M12 8.8a2 2 0 0 0-1.1 3.7V15.2h2.2v-2.7A2 2 0 0 0 12 8.8z"],
    "koi": ["M3.5 8.5c4.5-1 6 1.5 8.5 1.5s4-2.5 8.5-1.5", "M3.5 15.5c4.5-1 6 1.5 8.5 1.5s4-2.5 8.5-1.5", "F:M6.5 6h1.6v1.6H6.5z", "F:M15.9 16.4h1.6v1.6h-1.6z"],
    "rekono": ["M6.8 7.8l5.2 3.7 5.2-3.7M12 11.5v6", "F:M4 5h3.3v3.3H4z", "F:M16.7 5h3.3v3.3h-3.3z", "F:M10.3 16h3.3v3.3h-3.3z"],
    "scrappy": ["M6 2.5h8l4 4v6", "M14 2.5v4h4", "M9 10h4", "M13 14.8a3.4 3.4 0 1 0 .01 0", "M15.5 17.4l3.3 3.4"],
    "zed": ["M7 7l-4 5 4 5M17 7l4 5-4 5", "F:M13.2 5.5l-3.4 7.3h2.5l-1.1 5 5-8.3h-2.8l1.4-4z"],
    "rdp": ["M3 5.5h11v8H3z", "M6.5 16.5h4M8.5 13.5v3", "M12.5 9.5h8.5v10h-8.5z", "M14.5 12.5h4.5M14.5 15h4.5"],
}

# icon name -> glyph (madz apps use the same names as /usr/share/madz/icons)
APPS = {
    "madz-ai": "ai", "madz-android": "android", "madz-box": "box", "madz-caido": "caido",
    "madz-captions": "captions", "madz-clip": "clip", "madz-ctf": "ctf", "madz-easy": "easy",
    "madz-editor": "editor", "madz-faceunlock": "faceunlock", "madz-gaming": "gaming",
    "madz-hackpad": "hackpad", "madz-hub": "hub", "madz-mesh": "mesh", "madz-nexus": "nexus",
    "madz-pentest": "pentest", "madz-phone": "phone", "madz-recon": "recon", "madz-remote": "remote",
    "madz-security": "security", "madz-setup": "setup", "madz-share": "share", "madz-spotlight": "spotlight",
    "madz-terminal": "terminal", "madz-theme": "theme", "madz-timemachine": "timemachine",
    "madz-update": "update", "madz-vision": "vision", "madz-voice": "voice", "madz-vpn": "vpn",
    "madz-widgets": "widgets", "madz-jarvis": "jarvis", "madz-read": "read", "madz-control": "control",
    "madz-crypto": "crypto", "madz-koi": "koi", "madz-rekono": "rekono", "madz-scrappy": "scrappy",
    "madz-zed": "zed", "madz-rdp": "rdp",
    # everyday apps on the dock / menu
    "org.kde.dolphin": "folder", "system-file-manager": "folder",
    "firefox": "browser", "firefox-esr": "browser", "web-browser": "browser", "internet-web-browser": "browser",
    "thunderbird": "mail", "internet-mail": "mail", "mail-client": "mail",
    "systemsettings": "settings", "preferences-system": "settings", "org.kde.systemsettings": "settings",
    "org.kde.elisa": "music", "multimedia-audio-player": "music",
    "org.kde.discover": "store", "system-software-install": "store", "plasmadiscover": "store",
    "libreoffice-writer": "writer", "accessories-text-editor": "editor", "org.kde.kate": "editor",
    "org.kde.konsole": "terminal", "utilities-terminal": "terminal", "org.kde.spectacle": "camera",
    "vlc": "video", "org.kde.haruna": "video", "accessories-calculator": "calc", "org.kde.kcalc": "calc",
    "org.kde.partitionmanager": "disk", "gnome-disks": "disk", "org.wireshark.Wireshark": "shark",
    "wireshark": "shark", "org.kde.plasma-nm": "network",
}

PLACES = {
    "folder": None, "inode-directory": None, "user-home": "home", "folder-home": "home",
    "folder-downloads": "download", "folder-download": "download", "folder-documents": "docs",
    "folder-pictures": "pictures", "folder-music": "music", "folder-videos": "video",
    "user-desktop": "hub", "folder-desktop": "hub", "user-trash": "trash", "user-trash-full": "trash",
}


def defs(uid):
    return f"""<defs>
<linearGradient id="p{uid}" x1="0" y1="0" x2="0" y2="1">
 <stop offset="0" stop-color="#2A2E35"/><stop offset="0.5" stop-color="#16181C"/><stop offset="1" stop-color="#0A0B0D"/>
</linearGradient>
<linearGradient id="b{uid}" x1="0" y1="0" x2="1" y2="1">
 <stop offset="0" stop-color="#C8D0DC" stop-opacity="0.55"/><stop offset="0.45" stop-color="#C8D0DC" stop-opacity="0.06"/>
 <stop offset="1" stop-color="#000" stop-opacity="0.4"/>
</linearGradient>
<linearGradient id="a{uid}" x1="0" y1="0" x2="1" y2="1">
 <stop offset="0" stop-color="#FFD36B"/><stop offset="0.6" stop-color="{AMBER}"/><stop offset="1" stop-color="{EMBER}"/>
</linearGradient>
<filter id="g{uid}" x="-30%" y="-30%" width="160%" height="160%">
 <feGaussianBlur stdDeviation="2.2" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="s{uid}" x="-20%" y="-20%" width="140%" height="150%">
 <feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#000" flood-opacity="0.55"/>
</filter>
</defs>"""


def glyph_svg(name, uid, tx=34, ty=34, sc=2.5):
    parts = []
    for d in G[name]:
        if d.startswith("F:"):
            parts.append(f'<path d="{d[2:]}" fill="url(#a{uid})" stroke="none"/>')
        else:
            parts.append(f'<path d="{d}"/>')
    return (f'<g transform="translate({tx} {ty}) scale({sc})" fill="none" stroke="url(#a{uid})" '
            f'stroke-width="1.7" stroke-linecap="square" stroke-linejoin="miter" filter="url(#g{uid})">'
            + "".join(parts) + "</g>")


# chamfered armour plate (128 grid): cut top-left and bottom-right corners
PLATE = "M30 10H118V94L94 118H10V30Z"
PLATE_IN = "M32.5 14H114V92.5L92.5 114H14V32.5Z"


def app_icon(glyph, uid="x"):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs(uid)}
<path d="{PLATE}" fill="url(#p{uid})" filter="url(#s{uid})"/>
<path d="{PLATE}" fill="none" stroke="url(#b{uid})" stroke-width="2"/>
<path d="{PLATE_IN}" fill="none" stroke="#000" stroke-opacity="0.55" stroke-width="1.2"/>
<path d="M10 30L30 10H62" fill="none" stroke="{AMBER}" stroke-width="3" stroke-linecap="square"/>
<path d="M118 94L94 118" fill="none" stroke="{AMBER}" stroke-opacity="0.45" stroke-width="2"/>
<g stroke="#000" stroke-opacity="0.35" stroke-width="1"><path d="M20 106h2M106 20h2"/></g>
{glyph_svg(glyph, uid)}
</svg>
"""


FOLDER = "M8 30L18 20H50L58 28H120V108L110 118H8Z"


def folder_icon(glyph, uid="f"):
    g = glyph_svg(glyph, uid, 44, 52, 1.7) if glyph else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs(uid)}
<path d="M10 28L18 20H50L58 28Z" fill="{AMBER}"/>
<path d="{FOLDER}" transform="translate(0 6)" fill="url(#p{uid})" filter="url(#s{uid})"/>
<path d="{FOLDER}" transform="translate(0 6)" fill="none" stroke="url(#b{uid})" stroke-width="2"/>
<path d="M8 40H120" stroke="{AMBER}" stroke-opacity="0.8" stroke-width="2"/>
{g}
</svg>
"""


# Madz Knight start emblem: the Madz "M" monogram inside an angular ring (original mark)
START = f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs('s')}
<path d="M64 6L114 35V93L64 122L14 93V35Z" fill="url(#ps)" filter="url(#ss)"/>
<path d="M64 6L114 35V93L64 122L14 93V35Z" fill="none" stroke="url(#as)" stroke-width="4"/>
<path d="M38 88V44L64 70L90 44V88" fill="none" stroke="url(#as)" stroke-width="9" stroke-linecap="square"
 stroke-linejoin="miter" filter="url(#gs)"/>
</svg>
"""

INDEX = """[Icon Theme]
Name=Madz Knight
Comment=Madz OS noir armour icons (amber on gunmetal); falls back to WhiteSur-dark
Inherits=WhiteSur-dark,Papirus-Dark,breeze-dark,hicolor
Example=madz-ai
Directories=scalable/apps,scalable/places

[scalable/apps]
Size=128
MinSize=16
MaxSize=512
Type=Scalable
Context=Applications

[scalable/places]
Size=128
MinSize=16
MaxSize=512
Type=Scalable
Context=Places
"""


def main(out):
    apps = os.path.join(out, "scalable", "apps")
    places = os.path.join(out, "scalable", "places")
    os.makedirs(apps, exist_ok=True)
    os.makedirs(places, exist_ok=True)
    for name, glyph in APPS.items():
        with open(os.path.join(apps, name + ".svg"), "w") as f:
            f.write(app_icon(glyph, "k"))
    for name in ("start-here", "start-here-kde", "start-here-kde-plasma", "madz-start"):
        with open(os.path.join(places if name.startswith("start") else apps, name + ".svg"), "w") as f:
            f.write(START)
    for name, glyph in PLACES.items():
        with open(os.path.join(places, name + ".svg"), "w") as f:
            f.write(folder_icon(glyph, "f"))
    with open(os.path.join(out, "index.theme"), "w") as f:
        f.write(INDEX)
    print(len(APPS) + 4 + len(PLACES), "icons ->", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "MadzKnight")
