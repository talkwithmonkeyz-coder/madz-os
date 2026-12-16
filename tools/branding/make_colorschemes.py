#!/usr/bin/env python3
"""Write the Madz KDE colour schemes (Silk dark + light, Knight, Swing) from design tokens.

Keeps the KDE palette in lock-step with usr/lib/madz/madz_style.py.
  python3 tools/branding/make_colorschemes.py config/includes.chroot/usr/share/color-schemes
"""
import os
import sys

ACCENT = (61, 155, 255)       # Madz azure
VIOLET = (139, 92, 246)

DARK = dict(
    window=(21, 23, 31), view=(16, 18, 25), view_alt=(22, 24, 32), button=(36, 39, 50),
    header=(26, 28, 37), tooltip=(30, 33, 44), comp=(14, 16, 23),
    fg=(243, 245, 250), fg_inactive=(166, 174, 192), neg=(248, 113, 113), neu=(251, 191, 36),
    pos=(52, 211, 153), sel_fg=(255, 255, 255), name="Madz Silk Dark")
LIGHT = dict(
    window=(244, 246, 251), view=(255, 255, 255), view_alt=(247, 248, 252), button=(255, 255, 255),
    header=(236, 239, 246), tooltip=(255, 255, 255), comp=(30, 33, 44),
    fg=(15, 23, 42), fg_inactive=(75, 85, 104), neg=(220, 38, 38), neu=(217, 119, 6),
    pos=(5, 150, 105), sel_fg=(255, 255, 255), name="Madz Silk Light")
# Madz Knight: matte black + gunmetal, amber signal accent (black text on amber)
KNIGHT = dict(
    window=(14, 15, 18), view=(9, 10, 12), view_alt=(17, 19, 23), button=(30, 33, 39),
    header=(20, 22, 26), tooltip=(17, 19, 23), comp=(8, 9, 11),
    fg=(236, 237, 239), fg_inactive=(162, 168, 178), neg=(255, 90, 78), neu=(255, 184, 28),
    pos=(74, 222, 128), sel_fg=(10, 11, 13), name="Madz Knight",
    accent=(255, 184, 28), visited=(255, 122, 26))
# Madz Swing: midnight navy + crimson accent, electric blue links (white text on crimson)
SWING = dict(
    window=(10, 15, 36), view=(7, 11, 28), view_alt=(13, 20, 46), button=(22, 32, 68),
    header=(14, 21, 48), tooltip=(13, 20, 46), comp=(5, 8, 22),
    fg=(242, 245, 255), fg_inactive=(169, 180, 214), neg=(255, 77, 94), neu=(251, 191, 36),
    pos=(52, 211, 153), sel_fg=(255, 255, 255), name="Madz Swing",
    accent=(232, 38, 58), visited=(47, 107, 255))


def c(t):
    return ",".join(str(x) for x in t)


def group(bg, bg_alt, p, fg=None):
    fg = fg or p["fg"]
    acc = p.get("accent", ACCENT)
    return f"""BackgroundAlternate={c(bg_alt)}
BackgroundNormal={c(bg)}
DecorationFocus={c(acc)}
DecorationHover={c(acc)}
ForegroundActive={c(acc)}
ForegroundInactive={c(p['fg_inactive'])}
ForegroundLink={c(acc)}
ForegroundNegative={c(p['neg'])}
ForegroundNeutral={c(p['neu'])}
ForegroundNormal={c(fg)}
ForegroundPositive={c(p['pos'])}
ForegroundVisited={c(p.get('visited', VIOLET))}
"""


def scheme(p):
    comp_fg = (243, 245, 250)
    out = f"""[ColorEffects:Disabled]
Color=56,56,56
ColorAmount=0
ColorEffect=0
ContrastAmount=0.55
ContrastEffect=1
IntensityAmount=0.1
IntensityEffect=2

[ColorEffects:Inactive]
ChangeSelectionColor=true
Color=112,111,110
ColorAmount=0.025
ColorEffect=2
ContrastAmount=0.1
ContrastEffect=2
Enable=false
IntensityAmount=0
IntensityEffect=0

[Colors:Button]
{group(p['button'], p['header'], p)}
[Colors:Complementary]
{group(p['comp'], p['comp'], p, comp_fg)}
[Colors:Header]
{group(p['header'], p['window'], p)}
[Colors:Header][Inactive]
{group(p['header'], p['window'], p)}
[Colors:Selection]
{group(p.get('accent', ACCENT), p.get('accent', ACCENT), p, p['sel_fg'])}
[Colors:Tooltip]
{group(p['tooltip'], p['header'], p)}
[Colors:View]
{group(p['view'], p['view_alt'], p)}
[Colors:Window]
{group(p['window'], p['header'], p)}
[General]
ColorScheme={p['name'].replace(' ', '')}
Name={p['name']}
shadeSortColumn=true
accentActiveTitlebar=false
accentInactiveTitlebar=false

[KDE]
contrast=4

[WM]
activeBackground={c(p['header'])}
activeBlend={c(p['fg'])}
activeForeground={c(p['fg'])}
inactiveBackground={c(p['window'])}
inactiveBlend={c(p['fg_inactive'])}
inactiveForeground={c(p['fg_inactive'])}
"""
    return out


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for p in (DARK, LIGHT, KNIGHT, SWING):
        fn = os.path.join(out, p["name"].replace(" ", "") + ".colors")
        open(fn, "w").write(scheme(p))
        print(fn)


if __name__ == "__main__":
    main()
