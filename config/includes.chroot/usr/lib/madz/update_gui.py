"""Madz Update - the friendly face of madz-update.

  madz-update-center               open the window
  madz-update-center --install     open and start updating right away
  madz-update-center --notify      (user timer) notify if updates are waiting
  madz-update-center --notify-done (path unit) notify when an update finished

Installing runs `pkexec madz-update`, so it asks for the password once
(polkit action org.madz.update). Everything else works as a normal user.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/usr/lib/madz")
import updater  # noqa: E402

CACHE = Path.home() / ".cache/madz"
SEEN = CACHE / "update-notified.json"
ICON = "/usr/share/madz/icons/madz-update.svg"
ANSI = re.compile(r"\x1b\[[0-9;]*m")


# ------------------------------------------------------------ notifications
def _seen() -> dict:
    try:
        return json.loads(SEEN.read_text())
    except Exception:
        return {}


def _remember(**kw) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    d = _seen()
    d.update(kw)
    SEEN.write_text(json.dumps(d))


def _notify(title: str, body: str, actions: dict[str, str], urgency: str = "normal") -> str:
    """Show a desktop notification; returns the clicked action key ('' if none)."""
    cmd = ["notify-send", "-a", "Madz Update", "-i", ICON, "-u", urgency]
    if actions:
        cmd.append("--wait")
        for k, label in actions.items():
            cmd += ["-A", f"{k}={label}"]
    cmd += [title, body]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3600).stdout.strip()
    except Exception:
        return ""


def _open(*args: str) -> None:
    subprocess.Popen(["/usr/local/bin/madz-update-center", *args], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def summary(res: dict) -> tuple[str, str]:
    """Title + body for an 'updates available' notification."""
    parts = []
    m = res.get("madz")
    if m:
        what = f"Madz OS {m['version']}" if m["channel"] == "stable" else "New Madz OS improvements"
        parts.append(f"{what}: {m.get('title') or 'new features and fixes'}")
    if res.get("apt"):
        parts.append(f"{res['apt']} system package update{'s' if res['apt'] != 1 else ''}")
    if res.get("flatpak"):
        parts.append(f"{res['flatpak']} app update{'s' if res['flatpak'] != 1 else ''}")
    if m and m["channel"] == "stable":
        title = f"✨ Madz OS {m['version']} is here"
    else:
        title = "Updates are ready for your Madz OS"
    return title, "\n".join("• " + p for p in parts)


def notify_available() -> int:
    cfg = updater.settings()
    if not cfg["notify"] or Path("/run/live").exists():
        return 0
    res = updater.check()
    m = res.get("madz")
    # Auto-update on: the daily timer installs things by itself, so only announce
    # new Madz OS releases. Auto-update off: tell about everything that's waiting.
    if cfg["auto"] and not m:
        return 0
    if not res.get("total"):
        return 0
    key = f"{m['ref'] if m else ''}|{res['apt'] // 25}|{res['flatpak'] // 10}"
    seen = _seen()
    if seen.get("available") == key and time.time() - seen.get("available_at", 0) < 24 * 3600:
        return 0
    _remember(available=key, available_at=time.time())
    title, body = summary(res)
    if cfg["auto"]:
        body += "\nIt installs automatically, or update now."
    act = _notify(title, body, {"update": "Update now", "details": "Details"})
    if act == "update":
        _open("--install")
    elif act == "details":
        _open()
    return 0


def notify_done() -> int:
    cfg = updater.settings()
    last = updater._json(updater.STATE / "last-update.json")
    if not cfg["notify"] or not last or _seen().get("done") == last.get("when"):
        return 0
    _remember(done=last.get("when"))
    if last.get("status") != "ok":
        if _notify("Madz OS update had a problem",
                   "Some updates didn't install. Open Madz Update to retry or see the log.",
                   {"details": "Open Madz Update"}, "critical") == "details":
            _open()
        return 0
    bits = []
    if last.get("madz_to"):
        bits.append(f"Madz OS {last['madz_to']}" if last.get("madz_to") != last.get("madz_from")
                    else "Latest Madz OS improvements")
    if last.get("packages"):
        bits.append(f"{last['packages']} system packages")
    if last.get("new_models"):
        bits.append("new AI models: " + ", ".join(last["new_models"]))
    if not bits and not last.get("reboot"):
        return 0  # nothing new: stay quiet
    body = ("Installed " + ", ".join(bits) + ".") if bits else "Everything is up to date."
    if last.get("reboot"):
        body += "\nRestart to finish (kernel/driver update)."
        if _notify("✅ Madz OS updated", body, {"reboot": "Restart now", "later": "Later"}) == "reboot":
            subprocess.run(["systemctl", "reboot"])
    else:
        _notify("✅ Madz OS updated", body, {})
    return 0


# ------------------------------------------------------------ window
CSS = """
* { font-family:'Inter','Noto Sans',sans-serif; color:#eaf2ff; font-size:14px; }
QWidget#root { background:#0d131d; }
#card { background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.08); border-radius:18px; }
#title { font-size:26px; font-weight:800; }
#sub { color:#8fa3bf; }
#status { font-size:20px; font-weight:700; }
#h { color:#7f8ca3; font-size:12px; font-weight:700; letter-spacing:1px; }
#row { font-size:15px; }
#muted { color:#8fa3bf; }
QTextBrowser, QPlainTextEdit { background:rgba(0,0,0,0.25); border:1px solid rgba(255,255,255,0.08);
  border-radius:12px; padding:8px; color:#cfe3ff; }
QPlainTextEdit { font-family:'JetBrains Mono',monospace; font-size:12px; }
QProgressBar { background:rgba(255,255,255,0.08); border:none; border-radius:7px; height:14px; text-align:center; font-size:11px; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #00c8ff, stop:1 #ff2bd6); border-radius:7px; }
QPushButton { background:rgba(255,255,255,0.07); border:1px solid rgba(255,255,255,0.12); border-radius:12px; padding:10px 18px; font-weight:700; }
QPushButton:hover { background:rgba(255,255,255,0.13); }
QPushButton:disabled { color:#5b6a80; }
QPushButton#primary { background:#00b8f0; border:none; color:#04121c; }
QPushButton#primary:hover { background:#36d1ff; }
QPushButton#primary:disabled { background:#24404f; color:#6b8496; }
QComboBox { background:rgba(255,255,255,0.07); border:1px solid rgba(255,255,255,0.12); border-radius:10px; padding:6px 12px; }
QCheckBox::indicator { width:18px; height:18px; }
"""


def run_gui(argv: list[str]) -> int:
    from PyQt6 import QtCore, QtGui, QtWidgets

    class Checker(QtCore.QThread):
        done = QtCore.pyqtSignal(dict)

        def run(self):
            try:
                self.done.emit(updater.check())
            except Exception as e:  # never crash the window on a failed check
                self.done.emit({"error": str(e), "installed": updater.installed(), "madz": None,
                                "apt": 0, "flatpak": 0, "total": 0})

    class Win(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.setObjectName("root")
            self.setWindowTitle("Madz Update")
            self.setWindowIcon(QtGui.QIcon(ICON))
            self.resize(720, 680)
            self.setStyleSheet(CSS)
            self.res: dict = {}
            self.proc: QtCore.QProcess | None = None
            v = QtWidgets.QVBoxLayout(self)
            v.setContentsMargins(26, 22, 26, 22)
            v.setSpacing(14)

            head = QtWidgets.QHBoxLayout()
            logo = QtWidgets.QLabel()
            logo.setPixmap(QtGui.QIcon(ICON).pixmap(64, 64))
            head.addWidget(logo)
            tv = QtWidgets.QVBoxLayout()
            t = QtWidgets.QLabel("Madz Update")
            t.setObjectName("title")
            self.sub = QtWidgets.QLabel()
            self.sub.setObjectName("sub")
            tv.addWidget(t)
            tv.addWidget(self.sub)
            head.addLayout(tv, 1)
            v.addLayout(head)

            card = QtWidgets.QFrame()
            card.setObjectName("card")
            cv = QtWidgets.QVBoxLayout(card)
            cv.setContentsMargins(20, 18, 20, 18)
            self.status = QtWidgets.QLabel("Checking for updates…")
            self.status.setObjectName("status")
            cv.addWidget(self.status)
            self.rows = QtWidgets.QLabel()
            self.rows.setObjectName("row")
            self.rows.setTextFormat(QtCore.Qt.TextFormat.RichText)
            self.rows.setWordWrap(True)
            cv.addWidget(self.rows)
            self.notes = QtWidgets.QTextBrowser()
            self.notes.setOpenExternalLinks(True)
            self.notes.setMinimumHeight(120)
            self.notes.hide()
            cv.addWidget(self.notes)
            self.bar = QtWidgets.QProgressBar()
            self.bar.hide()
            cv.addWidget(self.bar)
            self.log = QtWidgets.QPlainTextEdit()
            self.log.setReadOnly(True)
            self.log.setMinimumHeight(140)
            self.log.hide()
            cv.addWidget(self.log)
            v.addWidget(card, 1)

            btns = QtWidgets.QHBoxLayout()
            self.b_check = QtWidgets.QPushButton("Check now")
            self.b_undo = QtWidgets.QPushButton("Undo last Madz update")
            self.b_log = QtWidgets.QPushButton("Show details")
            self.b_reboot = QtWidgets.QPushButton("Restart now")
            self.b_reboot.hide()
            self.b_go = QtWidgets.QPushButton("Update now")
            self.b_go.setObjectName("primary")
            for b in (self.b_check, self.b_undo, self.b_log):
                btns.addWidget(b)
            btns.addStretch(1)
            btns.addWidget(self.b_reboot)
            btns.addWidget(self.b_go)
            v.addLayout(btns)
            self.b_check.clicked.connect(self.check)
            self.b_go.clicked.connect(lambda: self.run_root([]))
            self.b_undo.clicked.connect(self.undo)
            self.b_log.clicked.connect(self.toggle_log)
            self.b_reboot.clicked.connect(lambda: subprocess.Popen(["systemctl", "reboot"]))

            sc = QtWidgets.QFrame()
            sc.setObjectName("card")
            sv = QtWidgets.QVBoxLayout(sc)
            sv.setContentsMargins(20, 14, 20, 14)
            h = QtWidgets.QLabel("SETTINGS")
            h.setObjectName("h")
            sv.addWidget(h)
            cfg = updater.settings()
            self.c_auto = QtWidgets.QCheckBox("Install updates automatically (daily, in the background)")
            self.c_auto.setChecked(cfg["auto"])
            self.c_notify = QtWidgets.QCheckBox("Notify me about updates")
            self.c_notify.setChecked(cfg["notify"])
            row = QtWidgets.QHBoxLayout()
            row.addWidget(QtWidgets.QLabel("Update channel"))
            self.c_chan = QtWidgets.QComboBox()
            self.c_chan.addItem("Stable — new Madz OS releases", "stable")
            self.c_chan.addItem("Rolling — newest changes first", "rolling")
            self.c_chan.setCurrentIndex(1 if cfg["channel"] == "rolling" else 0)
            row.addWidget(self.c_chan, 1)
            sv.addWidget(self.c_auto)
            sv.addWidget(self.c_notify)
            sv.addLayout(row)
            v.addWidget(sc)
            self.c_auto.toggled.connect(lambda on: self.set("auto", "yes" if on else "no"))
            self.c_notify.toggled.connect(lambda on: self.set("notify", "yes" if on else "no"))
            self.c_chan.activated.connect(lambda _i: self.set("channel", self.c_chan.currentData()))

            self.refresh_sub()
            self.check()
            if "--install" in argv:
                QtCore.QTimer.singleShot(400, lambda: self.run_root([]))

        # ---- state
        def refresh_sub(self):
            cur = updater.installed()
            cfg = updater.settings()
            last = updater._json(updater.STATE / "last-update.json")
            s = f"Madz OS {cur['version']} · {cfg['channel'].capitalize()} channel"
            if last.get("when"):
                s += f" · last update {last['when']} ({'ok' if last.get('status') == 'ok' else 'had problems'})"
            self.sub.setText(s)
            self.b_undo.setEnabled(any(updater.ROLLBACK.glob("*.tar.gz")) if updater.ROLLBACK.exists() else False)

        def busy(self, on: bool):
            for b in (self.b_check, self.b_go, self.b_undo, self.c_auto, self.c_chan, self.c_notify):
                b.setEnabled(not on)
            if not on:
                self.refresh_sub()

        def check(self):
            self.busy(True)
            self.status.setText("Checking for updates…")
            self.rows.setText("")
            self.notes.hide()
            self.checker = Checker()
            self.checker.done.connect(self.show_result)
            self.checker.start()

        def show_result(self, res: dict):
            self.res = res
            self.busy(False)
            m = res.get("madz")
            lines = []
            if m:
                label = f"Madz OS {m['version']}" if m["channel"] == "stable" else "Madz OS (rolling)"
                title = m.get("title") or ""
                if title.lower().startswith("madz os"):
                    label, title = title, ""
                lines.append(f"<b style='color:#36d1ff'>●</b> <b>{label}</b>" + (f" — {title}" if title else ""))
                if m.get("notes"):
                    self.notes.setMarkdown(m["notes"])
                    self.notes.show()
            if res.get("apt"):
                lines.append(f"<b style='color:#ff7ad6'>●</b> {res['apt']} system package updates "
                             "<span style='color:#8fa3bf'>(security fixes, drivers, apps)</span>")
            if res.get("flatpak"):
                lines.append(f"<b style='color:#7dffb3'>●</b> {res['flatpak']} app updates (Flatpak)")
            lines.append("<span style='color:#8fa3bf'>AI engine and models are refreshed during every update.</span>")
            if res.get("error"):
                lines.append(f"<span style='color:#ffb86b'>{res['error']}</span>")
            if res.get("total"):
                n = res["total"]
                self.status.setText(f"{n} update{'s' if n != 1 else ''} available")
                self.b_go.setText("Update now")
            else:
                self.status.setText("✓ You're up to date")
                self.b_go.setText("Update anyway")
            self.rows.setText("<br>".join(lines))
            self.b_reboot.setVisible(bool(res.get("reboot_required")))

        def toggle_log(self):
            self.log.setVisible(not self.log.isVisible())
            self.b_log.setText("Hide details" if self.log.isVisible() else "Show details")

        # ---- root actions via polkit
        def run_root(self, args: list[str], on_done=None):
            if self.proc:
                return
            self.busy(True)
            self.bar.setValue(0)
            self.bar.show()
            self.status.setText("Updating Madz OS…")
            self.proc = QtCore.QProcess(self)
            self.proc.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)
            self.proc.readyReadStandardOutput.connect(self.read_out)
            self.proc.finished.connect(lambda code, _s: self.finished(code, on_done))
            self.proc.start("pkexec", ["/usr/local/bin/madz-update", *args])

        def read_out(self):
            text = ANSI.sub("", bytes(self.proc.readAllStandardOutput()).decode(errors="replace"))
            for ln in text.splitlines():
                m = re.match(r"##PROGRESS (\d+) (.*)", ln)
                if m:
                    self.bar.setValue(int(m.group(1)))
                    self.bar.setFormat(f"{m.group(2)} · %p%")
                    self.status.setText(m.group(2) + "…")
                elif ln.strip():
                    self.log.appendPlainText(ln)

        def finished(self, code: int, on_done):
            self.proc = None
            self.bar.hide()
            if code in (126, 127):  # polkit: cancelled / not authorised
                self.status.setText("Update cancelled")
                self.busy(False)
                return
            if on_done:
                on_done(code)
            last = updater._json(updater.STATE / "last-update.json")
            if code == 0 and last.get("status", "ok") == "ok":
                self.status.setText("✓ Update finished")
            else:
                self.status.setText("Update finished with problems — see details")
                self.log.show()
            self.check()

        def undo(self):
            ok = QtWidgets.QMessageBox.question(
                self, "Undo last Madz update",
                "Put back the Madz OS apps, themes and settings from before the last Madz update?")
            if ok == QtWidgets.QMessageBox.StandardButton.Yes:
                self.run_root(["--rollback"])

        def set(self, key: str, value: str):
            r = subprocess.run(["pkexec", "/usr/local/bin/madz-update", "--set", f"{key}={value}"],
                               capture_output=True, text=True)
            if r.returncode != 0:
                cfg = updater.settings()  # put the switch back the way it really is
                for w in (self.c_auto, self.c_notify, self.c_chan):
                    w.blockSignals(True)
                self.c_auto.setChecked(cfg["auto"])
                self.c_notify.setChecked(cfg["notify"])
                self.c_chan.setCurrentIndex(1 if cfg["channel"] == "rolling" else 0)
                for w in (self.c_auto, self.c_notify, self.c_chan):
                    w.blockSignals(False)
                return
            self.refresh_sub()
            if key == "channel":
                self.check()

    app = QtWidgets.QApplication(argv)
    app.setApplicationName("Madz Update")
    app.setDesktopFileName("madz-update")
    w = Win()
    w.show()
    return app.exec()


def main(argv: list[str]) -> int:
    if "--notify" in argv:
        return notify_available()
    if "--notify-done" in argv:
        return notify_done()
    return run_gui(argv)
