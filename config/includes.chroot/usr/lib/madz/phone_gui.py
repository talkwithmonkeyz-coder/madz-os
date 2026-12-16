"""Madz Phone Link - your phone and this PC, together (Android & iPhone).

Built on KDE Connect (encrypted, LAN-only, no cloud account):
  * guided pairing: scan a QR to get the free app, phone appears, one click to pair
  * phone notifications on the desktop, reply to SMS, send new SMS
  * drag & drop files both ways, browse the phone's storage in Files
  * clipboard sync (copy on one, paste on the other) + "send clipboard now"
  * find my phone (rings it even on silent), battery level
  * "Browser remote" tab: the no-app Madz Remote QR, for any phone browser
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading

from PyQt6 import QtCore, QtGui, QtWidgets

sys.path.insert(0, "/usr/lib/madz")
import phone_link as pl  # noqa: E402

ICON = "/usr/share/madz/icons/madz-phone.svg"
DRY = os.environ.get("MADZ_PHONE_DEMO") == "1"   # screenshots/tests: fake devices, no KDE Connect

CSS = """
* { font-family:'Inter','SF Pro Display','Noto Sans',sans-serif; }
QWidget#root { background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #0b1222, stop:1 #120b22); }
QLabel { color:#e6f2ff; background:transparent; }
QLabel#title { font-size:22px; font-weight:800; }
QLabel#sub { color:#8fa3bd; font-size:13px; }
QLabel#h { font-size:15px; font-weight:700; }
QLabel#muted { color:#8fa3bd; font-size:12px; }
QLabel#pill { background:rgba(95,245,200,0.12); color:#5ff5c8; border:1px solid rgba(95,245,200,0.35);
              border-radius:11px; padding:3px 10px; font-size:12px; font-weight:700; }
QLabel#pilloff { background:rgba(255,180,90,0.12); color:#ffc27a; border:1px solid rgba(255,180,90,0.35);
              border-radius:11px; padding:3px 10px; font-size:12px; font-weight:700; }
QLabel#big { font-size:30px; font-weight:800; color:#ffffff; }
QLabel#code { font-family:'JetBrains Mono','DejaVu Sans Mono',monospace; font-size:20px; font-weight:800;
              color:#7fe0ff; letter-spacing:4px; }
QFrame#card { background:rgba(255,255,255,0.055); border:1px solid rgba(255,255,255,0.09); border-radius:16px; }
QFrame#drop { background:rgba(47,123,255,0.08); border:2px dashed rgba(127,224,255,0.45); border-radius:16px; }
QFrame#drop[hot="true"] { background:rgba(47,123,255,0.22); border:2px dashed #7fe0ff; }
QPushButton { background:rgba(255,255,255,0.08); color:#e6f2ff; border:1px solid rgba(255,255,255,0.12);
              border-radius:10px; padding:8px 14px; font-weight:600; }
QPushButton:hover { background:rgba(255,255,255,0.14); border-color:rgba(127,224,255,0.6); }
QPushButton:disabled { color:#5b6b80; }
QPushButton#primary { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #2f7bff, stop:1 #8a4dff);
              border:none; color:white; font-weight:700; }
QPushButton#primary:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #4a8dff, stop:1 #a06bff); }
QPushButton#danger { color:#ff9aa8; }
QLineEdit, QPlainTextEdit, QComboBox { background:rgba(0,0,0,0.28); color:#e6f2ff; border:1px solid rgba(255,255,255,0.12);
              border-radius:10px; padding:7px 10px; selection-background-color:#2f7bff; }
QComboBox QAbstractItemView { background:#141c30; color:#e6f2ff; selection-background-color:#2f7bff; }
QListWidget { background:transparent; border:none; color:#e6f2ff; }
QListWidget::item { padding:8px 6px; border-bottom:1px solid rgba(255,255,255,0.06); }
QTabWidget::pane { border:none; }
QTabBar::tab { background:transparent; color:#8fa3bd; padding:8px 18px; font-weight:700; border-radius:9px; margin-right:4px; }
QTabBar::tab:selected { background:rgba(255,255,255,0.10); color:#ffffff; }
QScrollArea, QWidget#dash, QScrollArea > QWidget > QWidget { background:transparent; border:none; }
QScrollBar:vertical { background:transparent; width:8px; margin:2px; }
QScrollBar::handle:vertical { background:rgba(255,255,255,0.18); border-radius:4px; min-height:30px; }
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { background:none; height:0; }
QProgressBar { background:rgba(255,255,255,0.08); border:none; border-radius:5px; height:10px; text-align:center; color:transparent; }
QProgressBar::chunk { border-radius:5px; background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5ff5c8, stop:1 #2f7bff); }
"""

DEMO = [pl.Device("a1b2c3d4e5f60718", "Dev's Pixel 8", True, True),
        pl.Device("ffeeddccbbaa9988", "iPhone 15", False, True)]


def card(obj: str = "card") -> tuple[QtWidgets.QFrame, QtWidgets.QVBoxLayout]:
    f = QtWidgets.QFrame()
    f.setObjectName(obj)
    v = QtWidgets.QVBoxLayout(f)
    v.setContentsMargins(18, 16, 18, 16)
    v.setSpacing(8)
    return f, v


def label(text: str, obj: str = "", wrap: bool = False) -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel(text)
    if obj:
        lab.setObjectName(obj)
    lab.setWordWrap(wrap)
    return lab


def repolish(w: QtWidgets.QWidget) -> None:
    w.style().unpolish(w)
    w.style().polish(w)


def qr_label(text: str, px: int = 180) -> QtWidgets.QLabel:
    lab = QtWidgets.QLabel()
    data = pl.qr_png(text)
    pm = QtGui.QPixmap()
    if data and pm.loadFromData(data):
        lab.setPixmap(pm.scaled(px, px, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                                QtCore.Qt.TransformationMode.FastTransformation))
    else:
        lab.setText("QR unavailable\n" + text)
        lab.setWordWrap(True)
    lab.setFixedSize(px + 16, px + 16)
    lab.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
    lab.setStyleSheet("background:white; border-radius:14px; color:#111;")
    return lab


class Bus(QtCore.QObject):
    devices = QtCore.pyqtSignal(list)
    info = QtCore.pyqtSignal(str, object)     # device id, (battery, charging, notifications)
    toast = QtCore.pyqtSignal(str)


class DropZone(QtWidgets.QFrame):
    dropped = QtCore.pyqtSignal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(110)
        v = QtWidgets.QVBoxLayout(self)
        t = label("⇪  Drop files here to send to your phone", "h")
        t.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        s = label("or click to choose · photos, videos, PDFs, anything", "muted")
        s.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        v.addStretch(1)
        v.addWidget(t)
        v.addWidget(s)
        v.addStretch(1)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def _hot(self, on: bool) -> None:
        self.setProperty("hot", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e: QtGui.QDragEnterEvent) -> None:
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hot(True)

    def dragLeaveEvent(self, e) -> None:
        self._hot(False)

    def dropEvent(self, e: QtGui.QDropEvent) -> None:
        self._hot(False)
        self.dropped.emit([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def mousePressEvent(self, e) -> None:
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Send to phone", os.path.expanduser("~"))
        if files:
            self.dropped.emit(files)


class PhoneLink(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("Madz Phone Link")
        self.setWindowIcon(QtGui.QIcon(ICON))
        self.resize(960, 760)
        self.setStyleSheet(CSS)
        self.bus = Bus()
        self.bus.devices.connect(self.on_devices)
        self.bus.info.connect(self.on_info)
        self.bus.toast.connect(self.show_toast)
        self.devs: list[pl.Device] = []
        self.current: pl.Device | None = None
        self.pending: str | None = None
        self._build()
        self.refresh(force=True)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(4000)

    # ---------- layout ----------
    def _build(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 18)
        root.setSpacing(14)

        head = QtWidgets.QHBoxLayout()
        ic = QtWidgets.QLabel()
        ic.setPixmap(QtGui.QIcon(ICON).pixmap(48, 48))
        head.addWidget(ic)
        tv = QtWidgets.QVBoxLayout()
        tv.setSpacing(0)
        tv.addWidget(label("Madz Phone Link", "title"))
        tv.addWidget(label("Android & iPhone · encrypted, stays on your Wi-Fi", "sub"))
        head.addLayout(tv)
        head.addStretch(1)
        self.pick = QtWidgets.QComboBox()
        self.pick.setMinimumWidth(200)
        self.pick.currentIndexChanged.connect(self.on_pick)
        head.addWidget(self.pick)
        self.pill = label("Searching…", "pilloff")
        head.addWidget(self.pill)
        root.addLayout(head)

        self.tabs = QtWidgets.QTabWidget()
        root.addWidget(self.tabs, 1)

        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self._setup_page())
        self.stack.addWidget(self._dash_page())
        self.tabs.addTab(self.stack, "📱  Phone Link")
        self.tabs.addTab(self._remote_page(), "🌐  Browser Remote")

        self.toast = label("", "muted")
        root.addWidget(self.toast)

    def _setup_page(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 6, 0, 0)
        h.setSpacing(16)

        c1, v1 = card()
        v1.addWidget(label("1  Get the free app", "h"))
        v1.addWidget(label("Scan with your phone camera. Install “KDE Connect” from "
                           "Play Store, F-Droid or the App Store.", "muted", True))
        q = qr_label(pl.APP_URL, 170)
        v1.addWidget(q, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        v1.addStretch(1)
        h.addWidget(c1, 1)

        c2, v2 = card()
        v2.addWidget(label("2  Same Wi-Fi", "h"))
        v2.addWidget(label("Keep the phone on the same Wi-Fi (or hotspot) as this PC, then open the app.", "muted", True))
        self.me = label(f"This PC:  {os.uname().nodename}\nIP:  {pl.lan_ip()}", "")
        self.me.setStyleSheet("color:#7fe0ff; font-weight:700;")
        v2.addWidget(self.me)
        v2.addWidget(label("Madz OS already opened the firewall for your home network "
                           f"(ports {pl.PORTS}) — nothing to configure.", "muted", True))
        v2.addStretch(1)
        h.addWidget(c2, 1)

        c3, v3 = card()
        v3.addWidget(label("3  Pair", "h"))
        self.found = QtWidgets.QListWidget()
        v3.addWidget(self.found, 1)
        self.verify = label("", "muted", True)
        v3.addWidget(self.verify)
        self.code = label("", "code")
        v3.addWidget(self.code)
        row = QtWidgets.QHBoxLayout()
        self.pair_b = QtWidgets.QPushButton("Pair with phone")
        self.pair_b.setObjectName("primary")
        self.pair_b.clicked.connect(self.do_pair)
        rb = QtWidgets.QPushButton("↻")
        rb.setToolTip("Search again")
        rb.clicked.connect(lambda: self.refresh(force=True, rescan=True))
        row.addWidget(self.pair_b, 1)
        row.addWidget(rb)
        v3.addLayout(row)
        h.addWidget(c3, 1)
        return w

    def _dash_page(self) -> QtWidgets.QWidget:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        w = QtWidgets.QWidget()
        w.setObjectName("dash")
        g = QtWidgets.QGridLayout(w)
        g.setContentsMargins(0, 6, 4, 0)
        g.setSpacing(14)

        # battery + quick actions
        c, v = card()
        v.addWidget(label("Phone", "h"))
        self.batt = label("—", "big")
        v.addWidget(self.batt)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(10)
        v.addWidget(self.bar)
        self.batt_sub = label("", "muted")
        v.addWidget(self.batt_sub)
        grid = QtWidgets.QGridLayout()
        for i, (txt, fn) in enumerate([("🔔  Find my phone", self.do_ring), ("👋  Ping", self.do_ping),
                                       ("📂  Browse phone", self.do_browse), ("💬  Messages", self.do_messages)]):
            b = QtWidgets.QPushButton(txt)
            b.clicked.connect(fn)
            grid.addWidget(b, i // 2, i % 2)
        v.addLayout(grid)
        g.addWidget(c, 0, 0)

        # files
        c, v = card()
        v.addWidget(label("Share files", "h"))
        self.drop = DropZone()
        self.drop.dropped.connect(self.do_send_files)
        v.addWidget(self.drop, 1)
        v.addWidget(label("Files sent from the phone land in ~/Downloads.", "muted"))
        g.addWidget(c, 0, 1)

        # sms
        c, v = card()
        v.addWidget(label("Send SMS", "h"))
        self.num = QtWidgets.QLineEdit()
        self.num.setPlaceholderText("Phone number, e.g. +91 98765 43210")
        v.addWidget(self.num)
        self.msg = QtWidgets.QPlainTextEdit()
        self.msg.setPlaceholderText("Message…")
        self.msg.setFixedHeight(70)
        v.addWidget(self.msg)
        sb = QtWidgets.QPushButton("Send via phone")
        sb.setObjectName("primary")
        sb.clicked.connect(self.do_sms)
        v.addWidget(sb)
        v.addWidget(label("Android only (iOS doesn't allow apps to send SMS).", "muted"))
        g.addWidget(c, 1, 0)

        # clipboard
        c, v = card()
        v.addWidget(label("Clipboard sync", "h"))
        v.addWidget(label("Copy on the PC → paste on the phone, and the other way. "
                          "It's automatic; use the button if your phone limits background apps.", "muted", True))
        cb = QtWidgets.QPushButton("📋  Send clipboard now")
        cb.clicked.connect(self.do_clip)
        v.addWidget(cb)
        self.txt = QtWidgets.QLineEdit()
        self.txt.setPlaceholderText("…or type a link / text to open on the phone")
        self.txt.returnPressed.connect(self.do_text)
        v.addWidget(self.txt)
        v.addStretch(1)
        g.addWidget(c, 1, 1)

        # notifications
        c, v = card()
        hr = QtWidgets.QHBoxLayout()
        hr.addWidget(label("Phone notifications", "h"))
        hr.addStretch(1)
        un = QtWidgets.QPushButton("Unpair")
        un.setObjectName("danger")
        un.clicked.connect(self.do_unpair)
        hr.addWidget(un)
        v.addLayout(hr)
        v.addWidget(label("New ones also pop up on the desktop — reply right from the notification.", "muted"))
        self.notifs = QtWidgets.QListWidget()
        self.notifs.setMinimumHeight(140)
        v.addWidget(self.notifs, 1)
        g.addWidget(c, 2, 0, 1, 2)

        g.setColumnStretch(0, 1)
        g.setColumnStretch(1, 1)
        scroll.setWidget(w)
        return scroll

    def _remote_page(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 6, 0, 0)
        h.setSpacing(16)
        url = self.remote_url()
        c, v = card()
        v.addWidget(label("No app? Use the browser", "h"))
        v.addWidget(label("Madz Remote turns any phone browser into a remote for this PC: "
                          "volume, brightness, screenshots, launch apps, power and Madz AI.", "muted", True))
        v.addWidget(label("Scan → open in Safari/Chrome → Add to Home Screen.", "muted", True))
        u = label(url, "")
        u.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        u.setStyleSheet("color:#7fe0ff; font-weight:700;")
        u.setWordWrap(True)
        v.addWidget(u)
        row = QtWidgets.QHBoxLayout()
        self.rem_b = QtWidgets.QPushButton()
        self.rem_b.clicked.connect(self.toggle_remote)
        row.addWidget(self.rem_b)
        cp = QtWidgets.QPushButton("Copy link")
        cp.clicked.connect(lambda: (QtWidgets.QApplication.clipboard().setText(url), self.show_toast("Link copied")))
        row.addWidget(cp)
        row.addStretch(1)
        v.addLayout(row)
        v.addStretch(1)
        h.addWidget(c, 3)
        qc, qv = card()
        qv.addWidget(qr_label(url, 220), 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        h.addWidget(qc, 2)
        self._remote_state()
        return w

    # ---------- data ----------
    def remote_url(self) -> str:
        try:
            out = subprocess.run(["/usr/local/bin/madz-remote", "url"], capture_output=True, text=True, timeout=5).stdout
            return out.splitlines()[0].strip()
        except (OSError, IndexError, subprocess.TimeoutExpired):
            return f"http://{pl.lan_ip()}:7420/"

    def _remote_state(self) -> None:
        on = DRY or subprocess.run(["systemctl", "--user", "is-active", "--quiet", "madz-remote.service"]).returncode == 0
        self.rem_b.setText("● Remote is ON — turn off" if on else "○ Remote is OFF — turn on")
        self.rem_b.setObjectName("" if on else "primary")
        repolish(self.rem_b)
        self._remote_on = on

    def toggle_remote(self) -> None:
        verb = "disable" if self._remote_on else "enable"
        subprocess.run(["systemctl", "--user", verb, "--now", "madz-remote.service"])
        self._remote_state()

    def refresh(self, force: bool = False, rescan: bool = False) -> None:
        if not force and not self.isVisible():
            return
        if DRY:
            self.bus.devices.emit(DEMO)
            return

        def work() -> None:
            self.bus.devices.emit(pl.devices(refresh=rescan) if pl.available() else [])
        threading.Thread(target=work, daemon=True).start()

    def on_devices(self, devs: list) -> None:
        self.devs = devs
        paired = [d for d in devs if d.paired]
        # device picker (paired phones)
        ids = [d.id for d in paired]
        if ids != [self.pick.itemData(i) for i in range(self.pick.count())]:
            self.pick.blockSignals(True)
            self.pick.clear()
            for d in paired:
                self.pick.addItem(d.name, d.id)
            self.pick.addItem("＋ Add a phone…", "")
            self.pick.blockSignals(False)
        self.pick.setVisible(bool(paired))
        if self.pending and any(d.id == self.pending for d in paired):
            self.show_toast("Paired ✓  Your phone is linked to Madz OS")
            self.current = next(d for d in paired if d.id == self.pending)
            self.pending = None
            self.verify.setText("")
            self.code.setText("")
        cur_id = self.current.id if self.current else (paired[0].id if paired else "")
        self.current = next((d for d in paired if d.id == cur_id), None)
        idx = self.pick.findData(self.current.id) if self.current else -1
        if idx >= 0 and not self._adding:
            self.pick.blockSignals(True)
            self.pick.setCurrentIndex(idx)
            self.pick.blockSignals(False)
        show_dash = bool(self.current) and not self._adding
        self.stack.setCurrentIndex(1 if show_dash else 0)
        self._fill_found([d for d in devs if not d.paired])
        if not pl.available() and not DRY:
            self._set_pill("KDE Connect missing", False)
        elif self.current:
            self._set_pill("● Connected" if self.current.reachable else "Offline", self.current.reachable)
            if self.current.reachable:
                self._load_info(self.current.id)
        else:
            self._set_pill("No phone yet", False)

    _adding = False

    def on_pick(self, i: int) -> None:
        dev_id = self.pick.itemData(i)
        self._adding = not dev_id
        self.current = next((d for d in self.devs if d.id == dev_id), None)
        self.on_devices(self.devs)

    def _fill_found(self, new: list) -> None:
        sel = self.found.currentItem().data(QtCore.Qt.ItemDataRole.UserRole) if self.found.currentItem() else None
        self.found.clear()
        for d in new:
            it = QtWidgets.QListWidgetItem(f"📱  {d.name}\n      {d.status}")
            it.setData(QtCore.Qt.ItemDataRole.UserRole, d.id)
            self.found.addItem(it)
            if d.id == sel or (sel is None and self.found.count() == 1):
                self.found.setCurrentItem(it)
        if not new:
            it = QtWidgets.QListWidgetItem("Looking for phones…\nOpen KDE Connect on your phone")
            it.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
            self.found.addItem(it)
        self.pair_b.setEnabled(bool(new))

    def _set_pill(self, text: str, ok: bool) -> None:
        self.pill.setText(text)
        self.pill.setObjectName("pill" if ok else "pilloff")
        repolish(self.pill)

    def _load_info(self, dev: str) -> None:
        if DRY:
            self.bus.info.emit(dev, (82, True, ["WhatsApp: Amma: Saaptiya? 🍛", "Gmail: Your Madz OS build is ready",
                                                "Messages: OTP 482913 for login", "Spotify: Now playing — Anirudh"]))
            return

        def work() -> None:
            b, ch = pl.battery(dev)
            self.bus.info.emit(dev, (b, ch, pl.notifications(dev)))
        threading.Thread(target=work, daemon=True).start()

    def on_info(self, dev: str, data: object) -> None:
        if not self.current or dev != self.current.id:
            return
        b, ch, notes = data  # type: ignore[misc]
        self.batt.setText(f"{b}%" if b is not None else "—")
        self.bar.setValue(b or 0)
        self.batt_sub.setText(f"{self.current.name} · {'charging ⚡' if ch else 'on battery'}")
        self.notifs.clear()
        for n in notes or ["No notifications"]:
            self.notifs.addItem(n)

    # ---------- actions ----------
    def _bg(self, fn, *args) -> None:
        if DRY:
            self.show_toast("(demo) " + fn.__name__)
            return

        def work() -> None:
            self.bus.toast.emit(fn(*args))
        threading.Thread(target=work, daemon=True).start()

    def show_toast(self, text: str) -> None:
        self.toast.setText(text)
        QtCore.QTimer.singleShot(6000, lambda: self.toast.setText("") if self.toast.text() == text else None)

    def do_pair(self) -> None:
        it = self.found.currentItem()
        dev = it.data(QtCore.Qt.ItemDataRole.UserRole) if it else None
        if not dev:
            return
        self.pending = dev
        self._adding = False
        key = "" if DRY else pl.verification_key(dev)
        self.verify.setText("Tap Accept on your phone. Both screens should show the same code:")
        self.code.setText(key[:8].upper() if key else "")
        self._bg(pl.pair, dev)

    def _need(self) -> str | None:
        if not self.current:
            self.show_toast("Pair a phone first")
            return None
        return self.current.id

    def do_ring(self) -> None:
        if (d := self._need()):
            self._bg(pl.ring, d)

    def do_ping(self) -> None:
        if (d := self._need()):
            self._bg(pl.ping, d)

    def do_browse(self) -> None:
        if (d := self._need()):
            subprocess.Popen(["dolphin", pl.browse_url(d)])

    def do_messages(self) -> None:
        subprocess.Popen(["kdeconnect-sms"])

    def do_send_files(self, files: list) -> None:
        if (d := self._need()):
            self._bg(pl.send_files, d, files)

    def do_sms(self) -> None:
        if (d := self._need()):
            self._bg(pl.send_sms, d, self.num.text(), self.msg.toPlainText())
            self.msg.clear()

    def do_clip(self) -> None:
        if (d := self._need()):
            self._bg(pl.send_clipboard, d)

    def do_text(self) -> None:
        if (d := self._need()) and self.txt.text().strip():
            self._bg(pl.send_text, d, self.txt.text().strip())
            self.txt.clear()

    def do_unpair(self) -> None:
        if not (d := self._need()):
            return
        if QtWidgets.QMessageBox.question(self, "Unpair", f"Unlink {self.current.name} from this PC?") \
                == QtWidgets.QMessageBox.StandardButton.Yes:
            pl.unpair(d)
            self.current = None
            self.refresh(force=True)


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Phone Link")
    app.setDesktopFileName("madz-phone")
    app.setWindowIcon(QtGui.QIcon(ICON))
    w = PhoneLink()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run())
