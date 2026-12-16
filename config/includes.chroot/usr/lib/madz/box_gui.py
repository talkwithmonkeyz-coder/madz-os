"""Madz Box - run any distro's apps on Madz, in one click.

A friendly front-end for Distrobox (+ Podman): make an Ubuntu / Arch / Fedora /
Kali container, open a shell in it, and export its apps into the Madz menu.
Everything is offline-safe; creating a box pulls its image the first time.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

sys.path.insert(0, "/usr/lib/madz")
from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

import madz_style as S  # noqa: E402  Madz Design System

P = S.palette()
CSS = S.qss() + f"""
#name {{ font-size:15px; font-weight:700; }}
#img {{ color:{P['text2']}; font-size:12px; }}
#dot_up {{ color:{P['success']}; font-size:18px; }}
#dot_down {{ color:{P['text3']}; font-size:18px; }}
"""

# Curated, popular images people actually want (name -> distrobox image).
PRESETS = [
    ("Ubuntu (latest)", "ubuntu:latest"),
    ("Ubuntu 22.04", "ubuntu:22.04"),
    ("Arch Linux", "docker.io/library/archlinux:latest"),
    ("Fedora (latest)", "fedora:latest"),
    ("Debian 12", "debian:12"),
    ("Kali Rolling", "docker.io/kalilinux/kali-rolling:latest"),
    ("openSUSE Tumbleweed", "opensuse/tumbleweed:latest"),
]


def have_distrobox() -> bool:
    return bool(shutil.which("distrobox"))


def list_boxes() -> list[dict]:
    """Parse `distrobox list` into [{name, image, up}]."""
    try:
        out = subprocess.run(["distrobox", "list", "--no-color"],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    boxes = []
    for line in out.splitlines():
        if "|" not in line or line.strip().startswith("ID"):
            continue
        cols = [c.strip() for c in line.split("|")]
        if len(cols) < 4:
            continue
        # columns: ID | NAME | STATUS | IMAGE
        name, status, image = cols[1], cols[2].lower(), cols[3]
        if not name:
            continue
        boxes.append({"name": name, "image": image, "up": ("up" in status or "running" in status)})
    return boxes


def konsole(*cmd: str, title: str = "Madz Box") -> None:
    subprocess.Popen(["konsole", "--separate", "-p", f"tabtitle={title}", "-e", *cmd],
                     start_new_session=True)


class Box(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle("Madz Box")
        self.setStyleSheet(CSS)
        self.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-box.svg"))

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 24)
        root.setSpacing(S.GAP["loose"])

        root.addWidget(S.label("Madz Box", "title"))
        root.addWidget(S.label("Run any distro's apps on Madz - Ubuntu, Arch, Fedora, Kali and more.",
                               "subtitle"))

        # ---- new box row
        newcard = QtWidgets.QFrame(); newcard.setObjectName("tile")
        nl = QtWidgets.QHBoxLayout(newcard); nl.setContentsMargins(14, 12, 14, 12); nl.setSpacing(S.GAP["base"])
        self.distro = QtWidgets.QComboBox()
        for label, image in PRESETS:
            self.distro.addItem(label, image)
        self.distro.setMinimumWidth(190)
        self.boxname = QtWidgets.QLineEdit()
        self.boxname.setPlaceholderText("name (optional)")
        self.boxname.setMaximumWidth(170)
        create = S.button("＋ Create box", "primary", self.create_box)
        nl.addWidget(S.label("New:", "muted"))
        nl.addWidget(self.distro)
        nl.addWidget(self.boxname)
        nl.addWidget(create)
        nl.addStretch(1)
        root.addWidget(newcard)

        root.addWidget(S.label("YOUR BOXES", "h"))
        self.listbox = QtWidgets.QVBoxLayout()
        self.listbox.setSpacing(S.GAP["tight"])
        holder = QtWidgets.QWidget(); holder.setLayout(self.listbox)
        root.addWidget(S.scrollable(holder), 1)

        foot = QtWidgets.QHBoxLayout()
        foot.addWidget(S.button("↻ Refresh", "ghost", self.refresh))
        foot.addStretch(1)
        foot.addWidget(S.label("Powered by Distrobox + Podman", "hint"))
        root.addLayout(foot)

        self.refresh()
        S.fit(self, 640, 540)

    # -------------------------------------------------- actions
    def create_box(self):
        image = self.distro.currentData()
        name = self.boxname.text().strip() or image.split("/")[-1].split(":")[0]
        name = "".join(c for c in name if c.isalnum() or c in "-_") or "madzbox"
        konsole("sh", "-c",
                f"echo 'Creating {name} from {image} (first run downloads the image)...'; "
                f"distrobox create -i {image} -n {name} -Y; "
                f"echo; echo 'Done. Entering {name}...'; distrobox enter {name}",
                title=f"Create {name}")
        self.boxname.clear()
        QtCore.QTimer.singleShot(4000, self.refresh)

    def enter_box(self, name: str):
        konsole("distrobox", "enter", name, title=name)

    def install_app(self, name: str):
        pkg, ok = QtWidgets.QInputDialog.getText(
            self, "Install in " + name, "Package to install (uses the box's own package manager):")
        if not ok or not pkg.strip():
            return
        pkg = pkg.strip()
        konsole("distrobox", "enter", name, "--",
                "sh", "-c",
                "sudo apt-get install -y %s || sudo dnf install -y %s || "
                "sudo pacman -S --noconfirm %s || sudo zypper install -y %s; "
                "echo; read -n1 -r -p 'Done - press any key...'" % (pkg, pkg, pkg, pkg),
                title=f"{name}: install {pkg}")

    def export_app(self, name: str):
        app, ok = QtWidgets.QInputDialog.getText(
            self, "Export from " + name,
            "App to add to the Madz menu (its command, e.g. gimp):")
        if not ok or not app.strip():
            return
        app = app.strip()
        konsole("distrobox", "enter", name, "--",
                "sh", "-c",
                f"distrobox-export --app {app} || distrobox-export --bin \"$(command -v {app})\" "
                f"--export-path \"$HOME/.local/bin\"; echo; read -n1 -r -p 'Exported - press any key...'",
                title=f"{name}: export {app}")

    def remove_box(self, name: str):
        if QtWidgets.QMessageBox.question(
                self, "Remove box", f"Remove the box \"{name}\"? Apps inside it are deleted.") \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            subprocess.run(["distrobox", "rm", "-f", name], timeout=60)
        except (OSError, subprocess.SubprocessError):
            pass
        self.refresh()

    def refresh(self):
        while self.listbox.count():
            it = self.listbox.takeAt(0)
            if it.widget():
                it.widget().deleteLater()
        if not have_distrobox():
            self.listbox.addWidget(S.label("Distrobox is not installed.", "muted"))
            return
        boxes = list_boxes()
        if not boxes:
            self.listbox.addWidget(S.label("No boxes yet. Pick a distro above and press Create.", "muted"))
            self.listbox.addStretch(1)
            return
        for b in boxes:
            self.listbox.addWidget(self._row(b))
        self.listbox.addStretch(1)

    def _row(self, b: dict) -> QtWidgets.QWidget:
        row = QtWidgets.QFrame(); row.setObjectName("tile")
        h = QtWidgets.QHBoxLayout(row); h.setContentsMargins(14, 10, 12, 10); h.setSpacing(S.GAP["base"])
        dot = QtWidgets.QLabel("●"); dot.setObjectName("dot_up" if b["up"] else "dot_down")
        h.addWidget(dot)
        col = QtWidgets.QVBoxLayout(); col.setSpacing(0)
        nm = QtWidgets.QLabel(b["name"]); nm.setObjectName("name")
        im = QtWidgets.QLabel(b["image"]); im.setObjectName("img")
        col.addWidget(nm); col.addWidget(im)
        h.addLayout(col, 1)
        for text, cb in (("Terminal", self.enter_box), ("Install app", self.install_app),
                         ("Export app", self.export_app)):
            h.addWidget(S.button(text, "chip", lambda _=False, n=b["name"], f=cb: f(n)))
        h.addWidget(S.button("Remove", "danger", lambda _=False, n=b["name"]: self.remove_box(n)))
        return row


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Box")
    app.setDesktopFileName("madz-box")
    app.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-box.svg"))
    S.polish(app)
    w = Box(); w.show(); w.activateWindow(); w.raise_()
    return app.exec()
