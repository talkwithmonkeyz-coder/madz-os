"""Madz VPN - a one-click VPN panel built on NetworkManager.

Import a WireGuard (.conf) or OpenVPN (.ovpn) file from your provider, then flip it
on/off. Shows your current public IP so you can see the VPN working, and a Tor
toggle for extra anonymity.
"""
from __future__ import annotations

import subprocess
import sys

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

sys.path.insert(0, "/usr/lib/madz")
import madz_style as S  # noqa: E402  Madz Design System

P = S.palette()
CSS = S.qss() + f"""
QWidget#window {{ background:{P['window']}; }}
QLabel#title {{ font-size:22px; font-weight:700; }}
QLabel#ip {{ font-size:13px; font-weight:600; color:{P['text2']}; background:{P['tile']};
            border:1px solid {P['tile_border']}; border-radius:10px; padding:8px 12px; }}
QListWidget {{ background:{P['tile']}; border:1px solid {P['tile_border']}; border-radius:14px; padding:6px; }}
QPushButton#on {{ background:{P['accent']}; border:1px solid {P['accent']}; color:#FFFFFF; }}
QPushButton#off {{ background:{S.mix(P['danger'], 0.12)}; border:1px solid {S.mix(P['danger'], 0.35)}; color:{P['danger']}; }}
"""


def nm(*args: str) -> str:
    try:
        return subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception as e:
        return f"error: {e}"


def vpn_connections() -> list[tuple[str, str, bool]]:
    out = nm("-t", "-f", "NAME,TYPE,STATE", "connection", "show")
    rows = []
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) < 2:
            continue
        name, ctype = parts[0], parts[1]
        if any(k in ctype for k in ("vpn", "wireguard")):
            active = len(parts) > 2 and parts[2] == "activated"
            rows.append((name, ctype, active))
    return rows


class VpnPanel(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Madz VPN")
        S.fit(self, 560, 520, center=False)  # responsive: never bigger than the screen
        self.setObjectName("window")
        self.setStyleSheet(CSS)
        self._build()
        self.refresh()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_ip)
        self.timer.start(15000)

    def _build(self) -> None:
        v = QtWidgets.QVBoxLayout(self)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)
        t = QtWidgets.QLabel("Madz VPN")
        t.setObjectName("title")
        v.addWidget(t)
        self.ip = QtWidgets.QLabel("Public IP: checking…")
        self.ip.setObjectName("ip")
        v.addWidget(self.ip)

        yv = QtWidgets.QLabel("YOUR VPNS")
        yv.setObjectName("h")
        v.addWidget(yv)
        self.list = S.tidy_list(QtWidgets.QListWidget())
        v.addWidget(self.list, 1)

        row = QtWidgets.QHBoxLayout()
        self.on_b = QtWidgets.QPushButton("Connect")
        self.on_b.setObjectName("on")
        self.on_b.clicked.connect(self.connect_sel)
        self.off_b = QtWidgets.QPushButton("Disconnect")
        self.off_b.setObjectName("off")
        self.off_b.clicked.connect(self.disconnect_sel)
        row.addWidget(self.on_b)
        row.addWidget(self.off_b)
        v.addLayout(row)

        row2 = QtWidgets.QHBoxLayout()
        imp_wg = QtWidgets.QPushButton("Import WireGuard (.conf)")
        imp_wg.clicked.connect(lambda: self.import_cfg("wireguard"))
        imp_ov = QtWidgets.QPushButton("Import OpenVPN (.ovpn)")
        imp_ov.clicked.connect(lambda: self.import_cfg("openvpn"))
        row2.addWidget(imp_wg)
        row2.addWidget(imp_ov)
        v.addLayout(row2)

        row3 = QtWidgets.QHBoxLayout()
        self.tor_b = QtWidgets.QPushButton("Start Tor")
        self.tor_b.clicked.connect(self.toggle_tor)
        mesh_b = QtWidgets.QPushButton("Mesh (Tailscale)")
        mesh_b.clicked.connect(self.open_mesh)
        ref = QtWidgets.QPushButton("Refresh")
        ref.clicked.connect(self.refresh)
        row3.addWidget(self.tor_b)
        row3.addWidget(mesh_b)
        row3.addWidget(ref)
        v.addLayout(row3)

        note = QtWidgets.QLabel("Tip: get a .conf/.ovpn from your VPN provider (Mullvad, Proton, your own WireGuard server). "
                                "Tor routes traffic through the Tor network for apps that use proxychains / SOCKS 127.0.0.1:9050.")
        note.setWordWrap(True)
        note.setObjectName("hint")
        v.addWidget(note)

    def refresh(self) -> None:
        self.list.clear()
        for name, ctype, active in vpn_connections():
            kind = "WireGuard" if "wireguard" in ctype else "OpenVPN"
            it = QtWidgets.QListWidgetItem(("🟢 " if active else "⚪ ") + f"{name}  ·  {kind}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, name)
            self.list.addItem(it)
        self.update_tor_btn()
        self.update_ip()

    def _sel(self) -> str | None:
        it = self.list.currentItem()
        return it.data(QtCore.Qt.ItemDataRole.UserRole) if it else None

    def connect_sel(self) -> None:
        name = self._sel()
        if name:
            nm("connection", "up", name)
            QtCore.QTimer.singleShot(1500, self.refresh)

    def disconnect_sel(self) -> None:
        name = self._sel()
        if name:
            nm("connection", "down", name)
            QtCore.QTimer.singleShot(1000, self.refresh)

    def import_cfg(self, vtype: str) -> None:
        patt = "WireGuard (*.conf)" if vtype == "wireguard" else "OpenVPN (*.ovpn *.conf)"
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, f"Import {vtype} config", "", patt)
        if not path:
            return
        out = nm("connection", "import", "type", vtype, "file", path)
        QtWidgets.QMessageBox.information(self, "Import", out or "Imported.")
        self.refresh()

    def open_mesh(self) -> None:
        # Tailscale mesh: connect all your devices on one private network.
        for term in (["konsole", "-e", "madz-mesh"], ["x-terminal-emulator", "-e", "madz-mesh"]):
            try:
                subprocess.Popen(term)
                return
            except FileNotFoundError:
                continue
        subprocess.Popen(["madz-mesh"])

    def toggle_tor(self) -> None:
        active = subprocess.run(["systemctl", "is-active", "tor"], capture_output=True, text=True).stdout.strip() == "active"
        subprocess.run(["pkexec", "systemctl", "stop" if active else "start", "tor"])
        QtCore.QTimer.singleShot(1000, self.update_tor_btn)

    def update_tor_btn(self) -> None:
        active = subprocess.run(["systemctl", "is-active", "tor"], capture_output=True, text=True).stdout.strip() == "active"
        self.tor_b.setText("Stop Tor" if active else "Start Tor")

    def update_ip(self) -> None:
        try:
            import urllib.request
            with urllib.request.urlopen("https://api.ipify.org", timeout=6) as r:
                ipaddr = r.read().decode().strip()
            self.ip.setText(f"Public IP: {ipaddr}")
        except Exception:
            self.ip.setText("Public IP: (offline / cannot reach)")


def run() -> int:
    S.own_look()
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz VPN")
    app.setDesktopFileName("madz-vpn")
    app.setWindowIcon(QtGui.QIcon(S.icon_path("madz-vpn")))
    w = VpnPanel()
    w.show()
    return app.exec()
