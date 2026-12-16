#!/usr/bin/env python3
"""Generate the "Madz Swing" icon theme (original crimson + midnight-blue icons).

Same glyph set and coverage as Madz Knight (make_knight_icons.py), drawn as
rounded midnight-blue glass tiles with fine web-strand linework in one corner,
a crimson glyph and a crimson/blue edge. Falls back to WhiteSur-dark.

  python3 tools/branding/make_swing_icons.py config/includes.chroot/usr/share/icons/MadzSwing
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_knight_icons import APPS, G, PLACES  # noqa: E402

RED = "#E8263A"
BLUE = "#2F6BFF"


def defs(uid):
    return f"""<defs>
<linearGradient id="p{uid}" x1="0" y1="0" x2="0.4" y2="1">
 <stop offset="0" stop-color="#1B2A60"/><stop offset="0.55" stop-color="#0E1638"/><stop offset="1" stop-color="#070B1C"/>
</linearGradient>
<linearGradient id="a{uid}" x1="0" y1="0" x2="1" y2="1">
 <stop offset="0" stop-color="#FF6B7A"/><stop offset="0.55" stop-color="{RED}"/><stop offset="1" stop-color="#B5112A"/>
</linearGradient>
<linearGradient id="e{uid}" x1="0" y1="0" x2="1" y2="1">
 <stop offset="0" stop-color="{RED}"/><stop offset="1" stop-color="{BLUE}"/>
</linearGradient>
<radialGradient id="r{uid}" cx="1" cy="0" r="0.9">
 <stop offset="0" stop-color="{RED}" stop-opacity="0.35"/><stop offset="1" stop-color="{RED}" stop-opacity="0"/>
</radialGradient>
<filter id="g{uid}" x="-30%" y="-30%" width="160%" height="160%">
 <feGaussianBlur stdDeviation="1.8" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
</filter>
<filter id="s{uid}" x="-20%" y="-20%" width="140%" height="150%">
 <feDropShadow dx="0" dy="3" stdDeviation="3" flood-color="#02040E" flood-opacity="0.6"/>
</filter>
<clipPath id="c{uid}"><rect x="10" y="10" width="108" height="108" rx="26"/></clipPath>
</defs>"""


def web_corner(cx, cy, reach, uid, spokes=6, rings=4):
    """Fine web strands fanning from (cx, cy) towards the bottom-left."""
    out = []
    angs = [math.radians(180 - 90 * i / (spokes - 1)) for i in range(spokes)]   # 180..90 deg (left .. down)
    ends = [(cx + math.cos(a) * reach, cy + math.sin(a) * reach) for a in angs]
    for ex, ey in ends:
        out.append(f"M{cx:.1f} {cy:.1f}L{ex:.1f} {ey:.1f}")
    for k in range(1, rings + 1):
        t = k / (rings + 0.5)
        pts = [(cx + (ex - cx) * t, cy + (ey - cy) * t) for ex, ey in ends]
        d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            qx, qy = mx + (cx - mx) * 0.14, my + (cy - my) * 0.14
            d += f"Q{qx:.1f} {qy:.1f} {x1:.1f} {y1:.1f}"
        out.append(d)
    # starts inside the rounded corner, so every strand stays on the tile without a clip
    # (Qt's SVG renderer, used by Plasma, ignores clip-path on groups)
    return (f'<g fill="none" stroke="#FFFFFF" stroke-opacity="0.16" stroke-width="1">'
            + "".join(f'<path d="{d}"/>' for d in out) + "</g>")


def glyph_svg(name, uid, tx=34, ty=36, sc=2.5):
    parts = []
    for d in G[name]:
        if d.startswith("F:"):
            parts.append(f'<path d="{d[2:]}" fill="url(#a{uid})" stroke="none"/>')
        else:
            parts.append(f'<path d="{d}"/>')
    return (f'<g transform="translate({tx} {ty}) scale({sc})" fill="none" stroke="url(#a{uid})" '
            f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" filter="url(#g{uid})">'
            + "".join(parts) + "</g>")


def app_icon(glyph, uid="w"):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs(uid)}
<rect x="10" y="10" width="108" height="108" rx="26" fill="url(#p{uid})" filter="url(#s{uid})"/>
<rect x="10" y="10" width="108" height="108" rx="26" fill="url(#r{uid})"/>
{web_corner(110.4, 17.6, 66, uid)}
<rect x="10.5" y="10.5" width="107" height="107" rx="25.5" fill="none" stroke="url(#e{uid})" stroke-opacity="0.75" stroke-width="2"/>
<path d="M30 11.5H62" stroke="#FFFFFF" stroke-opacity="0.35" stroke-width="1.2" stroke-linecap="round"/>
{glyph_svg(glyph, uid)}
</svg>
"""


FOLDER = "M10 34Q10 24 20 24H50L58 32H108Q118 32 118 42V104Q118 114 108 114H20Q10 114 10 104Z"


def folder_icon(glyph, uid="f"):
    g = glyph_svg(glyph, uid, 44, 54, 1.7) if glyph else ""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs(uid)}
<path d="M14 30Q14 22 22 22H48L56 30Z" fill="{RED}"/>
<path d="{FOLDER}" fill="url(#p{uid})" filter="url(#s{uid})"/>
<path d="{FOLDER}" fill="none" stroke="url(#e{uid})" stroke-opacity="0.7" stroke-width="2"/>
{web_corner(115, 35, 52, uid, 5, 3)}
{g}
</svg>
"""


# Madz Swing start emblem: the Madz "M" monogram in a crimson ring with web threads (original mark)
START = f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
{defs('s')}
<circle cx="64" cy="64" r="56" fill="url(#ps)" filter="url(#ss)"/>
<g fill="none" stroke="#FFFFFF" stroke-opacity="0.14" stroke-width="1">
""" + "".join(
    f'<path d="M64 64L{64 + 56 * math.cos(math.radians(a)):.1f} {64 + 56 * math.sin(math.radians(a)):.1f}"/>'
    for a in range(0, 360, 30)) + "".join(
    f'<circle cx="64" cy="64" r="{r}"/>' for r in (20, 34, 48)) + f"""
</g>
<circle cx="64" cy="64" r="55" fill="none" stroke="url(#es)" stroke-width="4"/>
<path d="M40 86V44L64 68L88 44V86" fill="none" stroke="url(#as)" stroke-width="9" stroke-linecap="round"
 stroke-linejoin="round" filter="url(#gs)"/>
</svg>
"""

INDEX = """[Icon Theme]
Name=Madz Swing
Comment=Madz OS crimson + midnight-blue icons with web-strand detail; falls back to WhiteSur-dark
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
            f.write(app_icon(glyph))
    for name in ("start-here", "start-here-kde", "start-here-kde-plasma", "madz-start"):
        with open(os.path.join(places if name.startswith("start") else apps, name + ".svg"), "w") as f:
            f.write(START)
    for name, glyph in PLACES.items():
        with open(os.path.join(places, name + ".svg"), "w") as f:
            f.write(folder_icon(glyph))
    with open(os.path.join(out, "index.theme"), "w") as f:
        f.write(INDEX)
    print(len(APPS) + 4 + len(PLACES), "icons ->", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "MadzSwing")
