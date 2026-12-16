"""Madz Swing theme: tokens, icon theme, wallpapers, login/boot skins, switcher wiring."""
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
    S = _style("swing")
    try:
        assert S.theme() == "swing" and S.look() == "swing" and S.swing()
        assert S.accent() == S.SWING["crimson"]
        assert S.palette()["on_accent"] == "#FFFFFF"      # white text on crimson
        assert 10 <= S.RADIUS["lg"] <= 16                 # rounded, but tighter than Silk
        assert "swing" in S.THEMES and S.qss()
        assert S.ICON_DIRS["swing"] == "/usr/share/icons/MadzSwing/scalable/apps"
    finally:
        S = _style("silk")
    assert S.accent() == S.BRAND["azure"] and S.RADIUS["lg"] == 20
    os.environ.pop("MADZ_THEME", None)


def test_icon_theme_complete_and_valid():
    base = R / "usr/share/icons/MadzSwing"
    assert "Inherits=WhiteSur-dark" in (base / "index.theme").read_text()
    svgs = glob.glob(str(base / "scalable/*/*.svg"))
    assert len(svgs) >= 80
    for s in svgs:
        X.parse(s)
    for silk in glob.glob(str(R / "usr/share/madz/icons/madz-*.svg")):
        name = os.path.basename(silk)
        assert (base / "scalable/apps" / name).exists(), name
    for dock in ("firefox-esr", "org.kde.dolphin", "thunderbird", "systemsettings", "org.kde.discover",
                 "libreoffice-writer", "org.kde.elisa"):
        assert (base / "scalable/apps" / f"{dock}.svg").exists(), dock
    hook = (R.parent / "hooks/live/0160-madz-icons.hook.chroot").read_text()
    assert "/usr/share/icons/MadzSwing" in hook


def test_wallpapers_login_boot():
    for pkg in ("MadzSwing", "MadzSwingWeb", "MadzSwingHalftone"):
        assert (R / f"usr/share/wallpapers/{pkg}/contents/images/3840x2160.jpg").exists()
        assert pkg in (R / f"usr/share/wallpapers/{pkg}/metadata.json").read_text()
    sd = R / "usr/share/sddm/themes/madz-swing"
    assert (sd / "Main.qml").exists() and "accent=#E8263A" in (sd / "theme.conf").read_text()
    assert "Theme-Id=madz-swing" in (sd / "metadata.desktop").read_text()
    pl = R / "usr/share/plymouth/themes/madz-swing"
    for f in ("madz-swing.plymouth", "madz-swing.script", "logo.png", "bar-fill.png", "bar-track.png"):
        assert (pl / f).is_file() and not (pl / f).is_symlink(), f   # initramfs needs real files
    assert "madz-swing" in (pl / "madz-swing.plymouth").read_text()
    assert (R / "usr/share/color-schemes/MadzSwing.colors").exists()
    assert (R / "usr/share/konsole/MadzSwing.colorscheme").exists()
    assert "swing" in (R / "usr/local/sbin/madz-system-theme").read_text()


def test_appearance_cli_knows_swing():
    ld = importlib.machinery.SourceFileLoader("ma", str(R / "usr/local/bin/madz-appearance"))
    spec = importlib.util.spec_from_loader("ma", ld)
    ma = importlib.util.module_from_spec(spec)
    ld.exec_module(ma)
    assert ma.LOOKS["swing"]["colors"] == "MadzSwing"
    assert ma.THEMES["swing"]["icons"] == "MadzSwing" and ma.THEMES["swing"]["wallpaper"] == "MadzSwing"
    assert ma.resolve("dark", theme="swing") == "swing" and ma.resolve("dark") == "dark"


def test_nexus_switches_theme():
    import nexus_core as nc
    src = Path(nc.__file__).read_text()
    assert "swing (mode|theme|look)" in src


def test_no_third_party_marks():
    """The Swing look is original: no comic-franchise or studio names in shipped theme files."""
    banned = ("spider-" + "man", "spider" + "man", "mar" + "vel", "peter " + "parker", "so" + "ny pictures")
    files = [R / "usr/share/icons/MadzSwing/index.theme", R / "usr/share/sddm/themes/madz-swing/metadata.desktop",
             R / "usr/share/plymouth/themes/madz-swing/madz-swing.plymouth",
             R / "usr/share/color-schemes/MadzSwing.colors", R / "usr/lib/madz/madz_style.py",
             R / "usr/lib/madz/madz_ui.py", R / "usr/lib/madz/welcome_gui.py"]
    files += [Path(p) for p in glob.glob(str(R / "usr/share/wallpapers/MadzSwing*/metadata.json"))]
    for f in files:
        t = f.read_text().lower()
        for b in banned:
            assert b not in t, (f, b)


if __name__ == "__main__":
    for _name, _fn in list(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn()
            print("ok", _name)
    print("madz swing theme ok")
