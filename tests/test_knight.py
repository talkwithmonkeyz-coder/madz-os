"""Madz Knight theme: tokens, icon theme, wallpapers, login/boot skins, switcher wiring."""
import glob
import importlib.machinery
import importlib.util
import os
import sys
import xml.dom.minidom as X
from pathlib import Path

R = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(R / "usr/lib/madz"))


def _style(theme):
    os.environ["MADZ_THEME"] = theme
    sys.modules.pop("madz_style", None)
    import madz_style
    return madz_style


def test_tokens_switch_with_theme():
    S = _style("knight")
    try:
        assert S.theme() == "knight" and S.look() == "knight"
        assert S.accent() == S.KNIGHT["amber"]
        assert S.palette()["on_accent"] == "#0A0B0D"      # black text on amber
        assert S.RADIUS["lg"] <= 8                        # sharp armour corners
        q = S.qss()
        assert "border-top:2px solid" in q and "#card" in q
    finally:
        S = _style("silk")
    assert S.look() in ("dark", "light") and S.accent() == S.BRAND["azure"]
    assert S.palette()["on_accent"] == "#FFFFFF" and S.RADIUS["lg"] == 20
    os.environ.pop("MADZ_THEME", None)


def test_icon_theme_complete_and_valid():
    base = R / "usr/share/icons/MadzKnight"
    idx = (base / "index.theme").read_text()
    assert "Inherits=WhiteSur-dark" in idx
    svgs = glob.glob(str(base / "scalable/*/*.svg"))
    assert len(svgs) >= 80
    for s in svgs:
        X.parse(s)
    # every Madz app icon has a Knight plate twin and a hicolor (Silk) entry
    for silk in glob.glob(str(R / "usr/share/madz/icons/madz-*.svg")):
        name = os.path.basename(silk)
        assert (base / "scalable/apps" / name).exists(), name
        assert (R / "usr/share/icons/hicolor/scalable/apps" / name).exists(), name
    for dock in ("firefox-esr", "org.kde.dolphin", "thunderbird", "systemsettings", "org.kde.discover",
                 "libreoffice-writer", "org.kde.elisa"):
        assert (base / "scalable/apps" / f"{dock}.svg").exists(), dock


def test_wallpapers_login_boot():
    for pkg in ("MadzKnight", "MadzKnightPlate", "MadzKnightRadar"):
        assert (R / f"usr/share/wallpapers/{pkg}/contents/images/3840x2160.jpg").exists()
        assert pkg in (R / f"usr/share/wallpapers/{pkg}/metadata.json").read_text()
    sd = R / "usr/share/sddm/themes/madz-knight"
    assert (sd / "Main.qml").exists() and "corner=sharp" in (sd / "theme.conf").read_text()
    assert "Theme-Id=madz-knight" in (sd / "metadata.desktop").read_text()
    pl = R / "usr/share/plymouth/themes/madz-knight"
    for f in ("madz-knight.plymouth", "madz-knight.script", "logo.png", "bar-fill.png", "bar-track.png"):
        assert (pl / f).is_file() and not (pl / f).is_symlink(), f   # initramfs needs real files
    assert (R / "usr/share/color-schemes/MadzKnight.colors").exists()
    assert (R / "usr/share/konsole/MadzKnight.colorscheme").exists()
    X.parse(str(R / "usr/share/polkit-1/actions/org.madz.theme.policy"))
    assert os.access(R / "usr/local/sbin/madz-system-theme", os.X_OK)


def test_appearance_cli_knows_knight():
    ld = importlib.machinery.SourceFileLoader("ma", str(R / "usr/local/bin/madz-appearance"))
    spec = importlib.util.spec_from_loader("ma", ld)
    ma = importlib.util.module_from_spec(spec)
    ld.exec_module(ma)
    assert ma.LOOKS["knight"]["colors"] == "MadzKnight"
    assert ma.THEMES["knight"]["icons"] == "MadzKnight" and ma.THEMES["knight"]["wallpaper"] == "MadzKnight"
    assert ma.resolve("light", theme="knight") == "knight" and ma.resolve("light") == "light"


def test_no_third_party_marks():
    """The Knight look is original: no comic-franchise names in shipped theme files."""
    banned = ("bat" + "man", "go" + "tham", "wayne", "dc comics")
    files = [R / "usr/share/icons/MadzKnight/index.theme", R / "usr/share/sddm/themes/madz-knight/metadata.desktop",
             R / "usr/share/plymouth/themes/madz-knight/madz-knight.plymouth",
             R / "usr/share/color-schemes/MadzKnight.colors", R / "usr/lib/madz/madz_style.py"]
    for f in files:
        t = f.read_text().lower()
        for b in banned:
            assert b not in t, (f, b)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("ok", _name)
    print("madz knight theme ok")
