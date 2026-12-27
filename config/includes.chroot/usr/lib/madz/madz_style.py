"""Madz Design System 2.0 ("Madz Silk") - one look for every Madz app.

Every Madz PyQt6 app builds its stylesheet from here, so colours, type, radii,
spacing and controls match the shell, and a change of accent (madz-theme) or
Light/Dark (madz-appearance) restyles all of them at once.

Two design languages ("themes") share these tokens:
  silk    - soft floating glass, azure accent, round corners (default)
  knight  - "Madz Knight": matte black + gunmetal armour plates, amber signal
            accent, sharp chamfered corners, night-city wallpapers
  swing   - "Madz Swing": midnight-blue glass, crimson accent, fine web-strand
            linework, dusk skyline and comic-halftone wallpapers
Pick with `madz-appearance knight|swing|silk` (saved in madz.conf [desktop] theme=)
or MADZ_THEME=knight|swing for previews.

    import madz_style as S
    CSS = S.qss() + "#myThing { ... }"          # base + app specific
    S.polish(app)                                # fonts, palette, tooltips
    S.shadow(card)                               # soft floating shadow

Tokens are plain dicts so other code (QML/web) can mirror them.
"""
from __future__ import annotations

import configparser
import os
from pathlib import Path

# ---------------------------------------------------------------- tokens
BRAND = {
    "azure": "#3D9BFF",   # primary accent (default)
    "violet": "#8B5CF6",
    "orchid": "#D946EF",
    "cyan": "#22D3EE",    # legacy Madz Neon heritage, used for AI glow
    "gradient": "qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3D9BFF, stop:0.55 #8B5CF6, stop:1 #D946EF)",
}

# Madz Knight: an original noir-city look (no third-party marks or characters)
KNIGHT = {
    "amber": "#FFB81C",     # signal amber accent (default for the Knight theme)
    "ember": "#FF7A1A",     # hot second colour (alerts, gradients)
    "steel": "#8A94A3",     # brushed gunmetal highlight
    "plate_top": "#1B1E24", # armour plate gradient (top -> bottom)
    "plate_bot": "#0B0C0F",
    "gradient": "qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #FFB81C, stop:1 #FF7A1A)",
}

# Madz Swing: an original high-energy city-hero look (no third-party marks or characters)
SWING = {
    "crimson": "#E8263A",   # accent (default for the Swing theme)
    "blue": "#2F6BFF",      # electric blue second colour
    "navy_top": "#13204A",  # glass gradient (top -> bottom)
    "navy_bot": "#070B1C",
    "strand": "rgba(255,255,255,0.10)",
    "gradient": "qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #E8263A, stop:1 #2F6BFF)",
}

# the colour emoji font is named so that symbol fonts do not draw emoji as code boxes
FAMILIES = ["Inter", "Noto Sans", "Lohit Tamil", "Noto Color Emoji"]
FONT = ",".join(f"'{f}'" for f in FAMILIES) + ",sans-serif"
MONO = "'JetBrains Mono','Noto Sans Mono',monospace"

# type scale (px)
TYPE = dict(display=44, title=24, headline=18, body=14, callout=13, caption=12, overline=11)
# radius scale (px). pill: Qt draws SQUARE corners when a radius is more than half the height,
# so this must stay below half of a chip (about 28 px tall), not the usual 999.
RADIUS = dict(xs=6, sm=10, md=14, lg=20, xl=28, pill=13)
# spacing scale (px)
SPACE = dict(xxs=4, xs=8, sm=12, md=16, lg=24, xl=32)

PALETTES = {
    "dark": dict(
        window="#101219",
        card="#14171F",                      # floating surfaces: solid, nothing bleeds through
        card_solid="#171A23",
        border="rgba(255,255,255,0.10)",
        hairline="rgba(255,255,255,0.06)",
        tile="rgba(255,255,255,0.045)",
        tile_hover="rgba(255,255,255,0.08)",
        tile_border="rgba(255,255,255,0.07)",
        field="rgba(255,255,255,0.06)",
        text="#F3F5FA",
        text2="#A6AEC0",
        text3="#6F778A",
        success="#34D399", warning="#FBBF24", danger="#F87171",
        shadow=(0, 0, 0, 150),
    ),
    "light": dict(
        window="#F4F6FB",
        card="#FFFFFF",
        card_solid="#FFFFFF",
        border="rgba(15,23,42,0.09)",
        hairline="rgba(15,23,42,0.06)",
        tile="rgba(15,23,42,0.035)",
        tile_hover="rgba(15,23,42,0.06)",
        tile_border="rgba(15,23,42,0.07)",
        field="rgba(15,23,42,0.045)",
        text="#0F172A",
        text2="#4B5568",
        text3="#8A93A6",
        success="#059669", warning="#D97706", danger="#DC2626",
        shadow=(15, 23, 42, 60),
    ),
}


# High contrast (Madz Easy > Comfort): pure colours, strong borders, no translucency
PALETTES["hc"] = dict(
    window="#FFFFFF", card="#FFFFFF", card_solid="#FFFFFF",
    border="#000000", hairline="#000000",
    tile="#FFFFFF", tile_hover="#E6E6E6", tile_border="#000000",
    field="#FFFFFF",
    text="#000000", text2="#000000", text3="#1F1F1F",
    success="#006B2E", warning="#7A4A00", danger="#B00020",
    shadow=(0, 0, 0, 0),
)


# Madz Knight: matte black body, gunmetal plates, amber signal light
PALETTES["knight"] = dict(
    window="#08090B",
    card="rgba(13,14,17,0.96)",
    card_solid="#111317",
    border="rgba(176,186,201,0.16)",
    hairline="rgba(176,186,201,0.08)",
    tile="rgba(176,186,201,0.05)",
    tile_hover="rgba(176,186,201,0.10)",
    tile_border="rgba(176,186,201,0.10)",
    field="rgba(0,0,0,0.45)",
    text="#ECEDEF",
    text2="#A2A8B2",
    text3="#666D78",
    success="#4ADE80", warning="#FFB81C", danger="#FF5A4E",
    shadow=(0, 0, 0, 190),
)


# Madz Swing: midnight navy body, crimson accent, electric blue support
PALETTES["swing"] = dict(
    window="#070B1C",
    card="rgba(12,18,42,0.95)",
    card_solid="#0E1533",
    border="rgba(140,170,255,0.18)",
    hairline="rgba(140,170,255,0.09)",
    tile="rgba(140,170,255,0.06)",
    tile_hover="rgba(140,170,255,0.12)",
    tile_border="rgba(140,170,255,0.12)",
    field="rgba(3,6,18,0.55)",
    text="#F2F5FF",
    text2="#A9B4D6",
    text3="#6C779C",
    success="#34D399", warning="#FBBF24", danger="#FF4D5E",
    shadow=(2, 4, 16, 180),
)


def _access() -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        cp.read(Path.home() / ".config" / "madz" / "madz.conf", encoding="utf-8")
    except Exception:
        pass
    return cp


def high_contrast() -> bool:
    if os.environ.get("MADZ_LOOK") == "hc":
        return True
    return _access().get("access", "high_contrast", fallback="no").lower() in ("1", "yes", "true", "on")


def text_scale() -> float:
    """Madz Easy 'Bigger text' (1.25) / 'Biggest text' (1.5); MADZ_TEXT_SCALE env overrides."""
    try:
        v = float(os.environ.get("MADZ_TEXT_SCALE") or _access().get("access", "text_scale", fallback="1"))
    except ValueError:
        v = 1.0
    return max(1.0, min(2.0, v))


_S = text_scale()
if _S != 1.0:
    TYPE = {k: round(v * _S) for k, v in TYPE.items()}

THEMES = ("silk", "knight", "swing")


def theme() -> str:
    """Design language: MADZ_THEME env > madz.conf [desktop] theme > 'silk'."""
    env = (os.environ.get("MADZ_THEME") or "").lower()
    if env in THEMES:
        return env
    t = _access().get("desktop", "theme", fallback="silk").lower()
    return t if t in THEMES else "silk"


def knight() -> bool:
    return theme() == "knight" and not high_contrast()


def swing() -> bool:
    return theme() == "swing" and not high_contrast()


# Knight is angular: small radii everywhere + chamfered (cut) corners in painted UI
if knight():
    RADIUS = dict(xs=2, sm=3, md=4, lg=6, xl=8, pill=4)
elif swing():  # Swing: agile, tighter than Silk but still curved
    RADIUS = dict(xs=4, sm=7, md=10, lg=14, xl=18, pill=13)


# ---------------------------------------------------------------- user prefs
def _kdeglobals() -> configparser.ConfigParser:
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    for p in ("/etc/xdg/kdeglobals", str(Path.home() / ".config" / "kdeglobals")):
        try:
            cp.read(p, encoding="utf-8")
        except Exception:
            pass
    return cp


def _rgb_to_hex(val: str) -> str | None:
    try:
        r, g, b = (int(x) for x in val.split(",")[:3])
        return f"#{r:02X}{g:02X}{b:02X}"
    except Exception:
        return None


def accent() -> str:
    """User accent: MADZ_ACCENT env > kdeglobals AccentColor > Madz azure."""
    env = os.environ.get("MADZ_ACCENT")
    if env:
        return env
    cp = _kdeglobals()
    if cp.has_option("General", "AccentColor"):
        h = _rgb_to_hex(cp.get("General", "AccentColor"))
        if h:
            return h
    if knight():
        return KNIGHT["amber"]
    if swing():
        return SWING["crimson"]
    return BRAND["azure"]


def look() -> str:
    """'dark', 'light', 'hc' or 'knight': MADZ_LOOK env > theme > window colour of the KDE scheme."""
    env = os.environ.get("MADZ_LOOK")
    if env in PALETTES:
        return env
    if high_contrast():
        return "hc"
    if knight():
        return "knight"
    if swing():
        return "swing"
    cp = _kdeglobals()
    if cp.has_option("Colors:Window", "BackgroundNormal"):
        try:
            r, g, b = (int(x) for x in cp.get("Colors:Window", "BackgroundNormal").split(",")[:3])
            if (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 > 0.55:
                return "light"
        except Exception:
            pass
    return "dark"


def palette(which: str | None = None) -> dict:
    p = dict(PALETTES[which or look()])
    p["accent"] = "#0040C0" if (which or look()) == "hc" else accent()
    p["accent_soft"] = mix(p["accent"], 0.14)
    p["accent_hover"] = mix(p["accent"], 0.24)
    p["accent_line"] = mix(p["accent"], 0.45)
    p["on_accent"] = on_colour(p["accent"])
    return p


def on_colour(hex_colour: str) -> str:
    """Readable text colour on top of a solid accent (black on amber, white on azure)."""
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "#0A0B0D" if lum > 0.62 else "#FFFFFF"


ICON_DIRS = {"knight": "/usr/share/icons/MadzKnight/scalable/apps",
             "swing": "/usr/share/icons/MadzSwing/scalable/apps"}


def icon_path(name: str) -> str:
    """Path of a Madz app icon in the active theme (Knight plates or Silk squircles)."""
    d = ICON_DIRS.get(theme())
    if d:
        cand = os.path.join(d, name + ".svg")
        if os.path.exists(cand):
            return cand
    return f"/usr/share/madz/icons/{name}.svg"


def mix(hex_colour: str, alpha: float) -> str:
    """'#RRGGBB' + alpha -> 'rgba(r,g,b,a)' for translucent tints."""
    h = hex_colour.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha:.2f})"


# ---------------------------------------------------------------- stylesheet
def qss(which: str | None = None) -> str:
    """Base Qt stylesheet shared by all Madz apps.

    Object names an app can use:
      #card      floating glass surface (window body)
      #tile      inset rounded group (bento tile)
      #title #subtitle #h (overline section header) #muted #hint #mono
      QPushButton#primary / #danger / #ghost / #chip
      #sep       1px hairline divider
    """
    p = palette(which)
    a = p["accent"]
    return f"""
* {{ font-family:{FONT}; font-size:{TYPE['body']}px; color:{p['text']}; outline:0; }}
QWidget#window, QDialog {{ background:{p['window']}; }}
#card {{ background:{p['card']}; border:1px solid {p['border']}; border-radius:{RADIUS['lg']}px; }}
#tile {{ background:{p['tile']}; border:1px solid {p['tile_border']}; border-radius:{RADIUS['md']}px; }}
#tile:hover {{ border-color:{p['border']}; }}
#title {{ font-size:{TYPE['title']}px; font-weight:700; letter-spacing:-0.3px; }}
#subtitle {{ color:{p['text2']}; font-size:{TYPE['body']}px; }}
#h {{ color:{p['text3']}; font-size:{TYPE['overline']}px; font-weight:700; letter-spacing:1.2px; }}
#muted {{ color:{p['text2']}; }}
#hint {{ color:{p['text3']}; font-size:{TYPE['caption']}px; }}
#mono {{ font-family:{MONO}; font-size:{TYPE['callout']}px; }}
#sep {{ background:{p['hairline']}; min-height:1px; max-height:1px; border:none; }}
#ok {{ color:{p['success']}; }} #warn {{ color:{p['warning']}; }} #bad {{ color:{p['danger']}; }}

QLabel {{ background:transparent; }}
QToolTip {{ background:{p['card_solid']}; color:{p['text']}; border:1px solid {p['border']};
           border-radius:{RADIUS['xs']}px; padding:6px 9px; }}

QPushButton {{ background:{p['tile']}; border:1px solid {p['tile_border']}; border-radius:{RADIUS['sm']}px;
              padding:9px 16px; font-weight:600; }}
QPushButton:hover {{ background:{p['tile_hover']}; border-color:{p['border']}; }}
QPushButton:pressed {{ background:{p['accent_soft']}; }}
QPushButton:focus {{ border-color:{p['accent_line']}; }}
QPushButton:disabled {{ color:{p['text3']}; background:{p['tile']}; }}
QPushButton#primary {{ background:{a}; color:{p['on_accent']}; border:1px solid {a}; padding:9px 20px; }}
QPushButton#primary:hover {{ background:{p['accent_line']}; border-color:{a}; }}
QPushButton#primary:disabled {{ background:{p['tile']}; color:{p['text3']}; border-color:{p['tile_border']}; }}
QPushButton#danger {{ background:{mix_hex(p['danger'], 0.14)}; color:{p['danger']}; border:1px solid {mix_hex(p['danger'], 0.35)}; }}
QPushButton#danger:disabled {{ background:{p['tile']}; color:{p['text3']}; border-color:{p['tile_border']}; }}
QPushButton#ghost {{ background:transparent; border:1px solid transparent; color:{p['text2']}; }}
QPushButton#ghost:hover {{ background:{p['tile']}; color:{p['text']}; }}
QPushButton#chip {{ border-radius:{RADIUS['pill']}px; padding:6px 14px; font-size:{TYPE['callout']}px; font-weight:500; }}
QPushButton#chip:checked {{ background:{p['accent_soft']}; border-color:{p['accent_line']}; color:{p['text']}; }}

QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox, QComboBox {{
    background:{p['field']}; border:1px solid {p['tile_border']}; border-radius:{RADIUS['sm']}px;
    padding:9px 12px; selection-background-color:{p['accent_hover']}; selection-color:{p['text']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border:1px solid {a}; background:{p['tile_hover']}; }}
QLineEdit::placeholder {{ color:{p['text3']}; }}
QComboBox::drop-down {{ border:none; width:26px; }}
QComboBox QAbstractItemView {{ background:{p['card_solid']}; border:1px solid {p['border']}; border-radius:{RADIUS['sm']}px;
    padding:4px; selection-background-color:{p['accent_soft']}; }}

QListWidget, QListView, QTreeWidget, QTreeView, QTableWidget {{ background:transparent; border:none; }}
QListWidget::item, QListView::item, QTreeWidget::item {{ padding:9px 12px; border-radius:{RADIUS['sm']}px; color:{p['text']}; }}
QListWidget::item:hover, QListView::item:hover, QTreeWidget::item:hover {{ background:{p['tile']}; }}
QListWidget::item:selected, QListView::item:selected, QTreeWidget::item:selected {{
    background:{p['accent_soft']}; color:{p['text']}; }}
QHeaderView::section {{ background:transparent; border:none; color:{p['text3']}; padding:6px 8px; font-weight:600; }}

QProgressBar {{ background:{p['tile_hover']}; border:none; border-radius:4px; max-height:8px; min-height:8px; text-align:center; }}
QProgressBar::chunk {{ background:{a}; border-radius:4px; }}

QCheckBox, QRadioButton {{ spacing:9px; background:transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width:18px; height:18px; border:1px solid {p['border']};
    background:{p['field']}; border-radius:5px; }}
QRadioButton::indicator {{ border-radius:9px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background:{a}; border-color:{a}; }}
QCheckBox::indicator:checked {{ image:url(/usr/share/madz/ui/check-{'light' if p['on_accent'] == '#FFFFFF' else 'dark'}.svg); }}

QTabWidget::pane {{ border:none; }}
QTabBar::tab {{ background:transparent; color:{p['text2']}; padding:8px 14px; margin-right:4px;
    border-radius:{RADIUS['sm']}px; font-weight:600; }}
QTabBar::tab:selected {{ background:{p['tile_hover']}; color:{p['text']}; }}

QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; border:none; }}
QAbstractScrollArea::corner {{ background:transparent; border:none; }}
QScrollBar:vertical {{ width:10px; background:transparent; margin:4px 2px; }}
QScrollBar:horizontal {{ height:10px; background:transparent; margin:2px 4px; }}
QScrollBar::handle {{ background:{p['tile_hover']}; border-radius:3px; min-height:32px; min-width:32px; }}
QScrollBar::handle:hover {{ background:{p['border']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height:0; width:0; background:none; }}

QMenu {{ background:{p['card_solid']}; border:1px solid {p['border']}; border-radius:{RADIUS['sm']}px; padding:6px; }}
QMenu::item {{ padding:7px 22px 7px 12px; border-radius:{RADIUS['xs']}px; }}
QMenu::item:selected {{ background:{p['accent_soft']}; }}
QMenu::separator {{ height:1px; background:{p['hairline']}; margin:5px 8px; }}
QSplitter::handle {{ background:{p['hairline']}; }}
""" + {"knight": _knight_qss, "swing": _swing_qss}.get(which or look(), lambda _p: "")(p)


def _knight_qss(p: dict) -> str:
    """Madz Knight layer: armour-plate cards, amber signal edge, sharp tracking."""
    a = p["accent"]
    k = KNIGHT
    return f"""
QWidget#window, QDialog {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #0E1013, stop:1 #060708); }}
#card {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {k['plate_top']}, stop:0.35 #121418, stop:1 {k['plate_bot']});
        border:1px solid {p['border']}; border-top:2px solid {mix(a, 0.70)}; }}
#tile {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 rgba(176,186,201,0.07), stop:1 rgba(176,186,201,0.025));
        border:1px solid {p['tile_border']}; border-left:2px solid {mix(a, 0.35)}; }}
#tile:hover {{ border-color:{p['border']}; border-left:2px solid {a}; }}
#title {{ letter-spacing:0.8px; font-weight:800; }}
#h {{ color:{a}; letter-spacing:2.4px; }}
QPushButton {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #22262D, stop:1 #15171B);
    border:1px solid rgba(176,186,201,0.18); letter-spacing:0.6px; }}
QPushButton:hover {{ border-color:{mix(a, 0.60)}; color:#FFFFFF; }}
QPushButton:pressed {{ background:#0B0C0F; border-color:{a}; }}
QPushButton#primary {{ background:qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {lighten(a, 0.25)}, stop:1 {a});
    color:{p['on_accent']}; border:1px solid {lighten(a, 0.4)}; font-weight:800; }}
QPushButton#primary:hover {{ background:{a}; border-color:{lighten(a, 0.6)}; }}
QPushButton#ghost {{ background:transparent; border:1px solid transparent; }}
QPushButton#chip:checked {{ background:{mix(a, 0.16)}; border-color:{a}; color:{a}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border:1px solid {a}; background:rgba(0,0,0,0.6); }}
QProgressBar {{ background:#1A1D22; border-radius:1px; }}
QProgressBar::chunk {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {k['ember']}, stop:1 {a}); border-radius:1px; }}
QListWidget::item:selected, QListView::item:selected, QTreeWidget::item:selected {{
    background:{mix(a, 0.14)}; border-left:2px solid {a}; }}
QTabBar::tab:selected {{ background:transparent; color:{a}; border-bottom:2px solid {a}; }}
QScrollBar::handle {{ background:rgba(176,186,201,0.16); border-radius:1px; }}
QScrollBar::handle:hover {{ background:{mix(a, 0.6)}; }}
QMenu {{ background:#0F1114; border:1px solid {p['border']}; border-top:2px solid {a}; }}
QToolTip {{ background:#0F1114; border:1px solid {mix(a, 0.5)}; }}
"""


def _swing_qss(p: dict) -> str:
    """Madz Swing layer: deep navy glass, crimson signal, electric-blue support lines."""
    a = p["accent"]
    w = SWING
    return f"""
QWidget#window, QDialog {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0C1430, stop:1 #05081A); }}
#card {{ background:qlineargradient(x1:0,y1:0,x2:0.4,y2:1, stop:0 {w['navy_top']}, stop:0.5 #0C1534, stop:1 {w['navy_bot']});
        border:1px solid {p['border']}; border-top:2px solid {mix(a, 0.85)}; }}
#tile {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 rgba(140,170,255,0.09), stop:1 rgba(140,170,255,0.03));
        border:1px solid {p['tile_border']}; }}
#tile:hover {{ border-color:{mix(w['blue'], 0.55)}; }}
#title {{ font-weight:800; letter-spacing:0.2px; }}
#h {{ color:{a}; letter-spacing:2px; }}
QPushButton {{ background:rgba(140,170,255,0.08); border:1px solid rgba(140,170,255,0.18); }}
QPushButton:hover {{ border-color:{mix(w['blue'], 0.8)}; background:rgba(47,107,255,0.16); }}
QPushButton:pressed {{ background:{mix(a, 0.25)}; border-color:{a}; }}
QPushButton#primary {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {a}, stop:1 {lighten(a, 0.12)});
    color:{p['on_accent']}; border:1px solid {lighten(a, 0.3)}; font-weight:800; }}
QPushButton#primary:hover {{ background:{lighten(a, 0.08)}; }}
QPushButton#ghost {{ background:transparent; border:1px solid transparent; }}
QPushButton#chip:checked {{ background:{mix(a, 0.20)}; border-color:{a}; color:#FFFFFF; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border:1px solid {w['blue']}; background:rgba(3,6,18,0.7); }}
QProgressBar {{ background:#0A1230; }}
QProgressBar::chunk {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {w['blue']}, stop:1 {a}); }}
QListWidget::item:selected, QListView::item:selected, QTreeWidget::item:selected {{
    background:{mix(a, 0.18)}; }}
QTabBar::tab:selected {{ background:{mix(a, 0.16)}; color:#FFFFFF; border-bottom:2px solid {a}; }}
QScrollBar::handle:hover {{ background:{mix(w['blue'], 0.6)}; }}
QMenu {{ background:#0B1230; border:1px solid {p['border']}; border-top:2px solid {a}; }}
QToolTip {{ background:#0B1230; border:1px solid {mix(w['blue'], 0.6)}; }}
"""


def lighten(hex_colour: str, t: float) -> str:
    """Blend a '#RRGGBB' colour towards white by t (0..1)."""
    h = hex_colour.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(c + (255 - c) * t):02X}" for c in rgb)


def mix_hex(hex_colour: str, alpha: float) -> str:
    return mix(hex_colour, alpha)


# ---------------------------------------------------------------- helpers
def menu_qss() -> str:
    """Just menus and tooltips, for apps that paint everything else themselves."""
    p = palette()
    return f"""
QMenu {{ background:{p['card_solid']}; color:{p['text']}; border:1px solid {p['border']}; padding:6px;
         font-family:{FONT}; font-size:{TYPE['callout']}px; }}
QMenu::item {{ padding:7px 26px 7px 12px; border-radius:{RADIUS['xs']}px; }}
QMenu::item:selected {{ background:{p['accent_soft']}; }}
QMenu::separator {{ height:1px; background:{p['hairline']}; margin:5px 8px; }}
QToolTip {{ background:{p['card_solid']}; color:{p['text']}; border:1px solid {p['border']}; padding:6px 9px; }}
"""


def own_look() -> None:
    """Call right before QApplication(): Madz apps style themselves, so keep the system style out.

    Kvantum (the desktop's Qt style) blurs the whole rectangle of every translucent window: a
    see-through square layer around each rounded Madz card. It also made solid windows murky.
    Set per process (not with QT_STYLE_OVERRIDE) so apps started from a Madz app keep the system style.
    """
    from PyQt6 import QtWidgets
    QtWidgets.QApplication.setStyle("Fusion")


def polish(app) -> None:
    """App-wide font + palette so native dialogs/menus match too."""
    from PyQt6 import QtGui
    f = QtGui.QFont(FAMILIES)
    f.setPixelSize(TYPE["body"])
    f.setHintingPreference(QtGui.QFont.HintingPreference.PreferNoHinting)
    app.setFont(f)
    p = palette()
    pal = app.palette()
    R = QtGui.QPalette.ColorRole
    pal.setColor(R.Window, QtGui.QColor(p["window"]))
    pal.setColor(R.Base, QtGui.QColor(p["card_solid"]))
    pal.setColor(R.Text, QtGui.QColor(p["text"]))
    pal.setColor(R.WindowText, QtGui.QColor(p["text"]))
    pal.setColor(R.ButtonText, QtGui.QColor(p["text"]))
    pal.setColor(R.PlaceholderText, QtGui.QColor(p["text3"]))
    pal.setColor(R.Highlight, QtGui.QColor(p["accent"]))
    pal.setColor(R.HighlightedText, QtGui.QColor(p["on_accent"]))
    pal.setColor(R.Link, QtGui.QColor(p["accent"]))
    app.setPalette(pal)


def shadow(widget, blur: int = 40, dy: int = 10) -> None:
    """Soft, large, low-opacity shadow: the 'floating glass' depth cue."""
    from PyQt6 import QtCore, QtGui, QtWidgets

    blur = min(blur, frameless_margin())        # the window ends there

    # Drawn once behind the card and kept as a picture. A QGraphicsDropShadowEffect re-blurs the
    # whole card on every small update (slow on old PCs) and leaves pale strips beside it.
    class Shadow(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.pix = None
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        def eventFilter(self, w, e):
            T = QtCore.QEvent.Type
            if e.type() in (T.ParentChange, T.Resize, T.Move, T.Show) and w.parentWidget() is not None:
                if self.parentWidget() is not w.parentWidget():
                    self.setParent(w.parentWidget())
                self.setGeometry(w.geometry().adjusted(-blur, -blur, blur, blur))
                self.stackUnder(w)
                self.setVisible(not w.isHidden())
            elif e.type() == T.Hide:
                self.hide()
            return False

        def paintEvent(self, _):
            dpr = self.devicePixelRatioF()
            size = self.size() * dpr
            if self.pix is None or self.pix.size() != size:
                self.pix = QtGui.QPixmap(size)
                self.pix.setDevicePixelRatio(dpr)
                self.pix.fill(QtCore.Qt.GlobalColor.transparent)
                q = QtGui.QPainter(self.pix)
                q.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
                q.setPen(QtCore.Qt.PenStyle.NoPen)
                r, g, b, a = palette()["shadow"]
                card = QtCore.QRectF(self.rect()).adjusted(blur, blur, -blur, -blur)
                spread, steps = blur - dy, 24       # reaches the margin at the bottom, never past it
                rest = 1.0                          # stacked layers: opacity rises smoothly to the card
                for i in range(steps):
                    want = 1 - a / 255 * 0.55 * ((i + 1) / steps) ** 2
                    q.setBrush(QtGui.QColor(r, g, b, max(0, round(255 * (1 - want / rest)))))
                    grow = spread * (1 - i / steps)
                    q.drawRoundedRect(card.adjusted(-grow, dy - grow, grow, dy + grow),
                                      RADIUS["lg"] + grow, RADIUS["lg"] + grow)
                    rest *= 1 - round(255 * (1 - want / rest)) / 255
                q.end()
            QtGui.QPainter(self).drawPixmap(0, 0, self.pix)

    widget.madz_shadow = Shadow()
    widget.installEventFilter(widget.madz_shadow)


def frameless_margin() -> int:
    """Room around a frameless #card so its shadow is not clipped."""
    return 36


# ---------------------------------------------------------------- layout system (2.1)
# 8-point spacing grid: every margin/gap in Madz apps is one of these.
GRID = 8
GAP = dict(tight=8, base=12, loose=16, section=24, page=32)
# Content padding for a window/card, by available width (responsive breakpoints).
BREAKPOINTS = ((720, 16), (1100, 24), (10 ** 6, 32))


def pad_for(width: int) -> int:
    """Outer padding that scales with the window: 16px phone-ish, 24 laptop, 32 big screens."""
    for limit, pad in BREAKPOINTS:
        if width <= limit:
            return pad
    return 32


def screen_rect(widget=None):
    """Available geometry of the screen the widget (or the cursor) is on."""
    from PyQt6 import QtGui
    scr = None
    try:
        if widget is not None and widget.screen() is not None:
            scr = widget.screen()
    except Exception:
        scr = None
    if scr is None:
        scr = QtGui.QGuiApplication.screenAt(QtGui.QCursor.pos()) or QtGui.QGuiApplication.primaryScreen()
    return scr.availableGeometry()


def fit(widget, w: int, h: int, *, margin: float = 0.06, center: bool = True, anchor: str = "center") -> None:
    """Responsive window sizing: ask for (w, h) but never exceed the screen.

    Clamps to the available screen minus a margin (so it never covers the panel
    or spills off a 1366x768 / 1024x600 laptop, or a 150% scaled 4K), keeps the
    layout's minimum, then places it. anchor: center | top | top-right.
    """
    r = screen_rect(widget)
    mw, mh = int(r.width() * (1 - margin)), int(r.height() * (1 - margin))
    w, h = min(w, mw), min(h, mh)
    hint = widget.minimumSizeHint()
    if hint.isValid():
        w, h = max(w, min(hint.width(), mw)), max(h, min(hint.height(), mh))
    widget.resize(w, h)
    if not center:
        return
    if anchor == "top":
        widget.move(r.center().x() - w // 2, r.top() + int(r.height() * 0.18))
    elif anchor == "top-right":
        widget.move(r.right() - w - GAP["loose"], r.top() + GAP["loose"])
    else:
        widget.move(r.center().x() - w // 2, r.center().y() - h // 2)


def scrollable(inner, *, horizontal: bool = False):
    """Wrap a page in a frameless, transparent scroll area so tall content
    (big text scale, small screens) scrolls instead of being squashed or clipped."""
    from PyQt6 import QtCore, QtWidgets
    sa = QtWidgets.QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
    sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded if horizontal
                                    else QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    sa.setWidget(inner)
    sa.viewport().setAutoFillBackground(False)
    inner.setAutoFillBackground(False)
    return sa


def tidy_list(lw, wrap: bool = False):
    """Lists scroll up and down only: long names wrap or end in '…' instead of being cut by a sideways scrollbar."""
    from PyQt6 import QtCore
    lw.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    lw.setTextElideMode(QtCore.Qt.TextElideMode.ElideRight)
    lw.setWordWrap(wrap)
    return lw


def label(text: str = "", role: str | None = None, wrap: bool = True):
    """QLabel with a design-system role (title, subtitle, h, muted, hint, mono) that wraps by default,
    so long Tamil/English strings reflow instead of pushing the window wider."""
    from PyQt6 import QtWidgets
    lab = QtWidgets.QLabel(text)
    if role:
        lab.setObjectName(role)
    lab.setWordWrap(wrap)
    return lab


def button(text: str, role: str | None = None, cb=None):
    from PyQt6 import QtCore, QtWidgets
    b = QtWidgets.QPushButton(text)
    if role:
        b.setObjectName(role)
    b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
    if cb is not None:
        b.clicked.connect(cb)
    return b


def flow_layout(spacing: int = 8):
    """A wrapping row (chips, quick actions) that moves items to the next line
    on narrow windows instead of overflowing. Returns a QLayout."""
    from PyQt6 import QtCore, QtWidgets

    class _Flow(QtWidgets.QLayout):
        def __init__(self):
            super().__init__()
            self._items = []
            self.setSpacing(spacing)
            self.setContentsMargins(0, 0, 0, 0)

        def addItem(self, item):
            self._items.append(item)

        def count(self):
            return len(self._items)

        def itemAt(self, i):
            return self._items[i] if 0 <= i < len(self._items) else None

        def takeAt(self, i):
            return self._items.pop(i) if 0 <= i < len(self._items) else None

        def expandingDirections(self):
            return QtCore.Qt.Orientation(0)

        def hasHeightForWidth(self):
            return True

        def heightForWidth(self, w):
            return self._do(QtCore.QRect(0, 0, w, 0), True)

        def setGeometry(self, rect):
            super().setGeometry(rect)
            self._do(rect, False)

        def sizeHint(self):
            return self.minimumSize()

        def minimumSize(self):
            s = QtCore.QSize()
            for it in self._items:
                s = s.expandedTo(it.minimumSize())
            m = self.contentsMargins()
            return s + QtCore.QSize(m.left() + m.right(), m.top() + m.bottom())

        def _do(self, rect, test):
            x, y, line = rect.x(), rect.y(), 0
            sp = self.spacing()
            for it in self._items:
                hint = it.sizeHint()
                nx = x + hint.width() + sp
                if nx - sp > rect.right() + 1 and line > 0:
                    x, y = rect.x(), y + line + sp
                    nx, line = x + hint.width() + sp, 0
                if not test:
                    it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
                x, line = nx, max(line, hint.height())
            return y + line - rect.y()

    return _Flow()
