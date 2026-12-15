"""Madz Spotlight - a macOS-style "do anything" launcher (Meta+Space).

Type to launch an app, do math, search the web, or just ask Madz AI in plain
Tamil / Tanglish / English. If the AI answers with a command, you approve it
before it runs. Fully offline for apps/math; AI needs the local engine.
"""
from __future__ import annotations

import ast
import glob
import operator
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/madz")
try:
    import madz_ai as ai
except Exception:  # pragma: no cover
    ai = None

from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

DANGER = re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)|\bmkfs\b|\bdd\s+if=|:\(\)\{|>\s*/dev/sd|\bchmod\s+-R\s+777\s+/")

CSS = """
* { font-family: 'Inter','Noto Sans',sans-serif; color:#eaf2ff; }
#card { background: rgba(18,22,32,0.92); border:1px solid rgba(255,255,255,0.12); border-radius:20px; }
QLineEdit { background:transparent; border:none; font-size:26px; padding:14px 8px; color:#ffffff; }
QListWidget { background:transparent; border:none; outline:0; }
QListWidget::item { padding:10px 12px; border-radius:12px; color:#cfe0f5; }
QListWidget::item:selected { background:rgba(0,200,255,0.16); color:#eaf7ff; }
#hint { color:#7f8ca3; font-size:12px; padding:2px 10px 8px 12px; }
#sep { background:rgba(255,255,255,0.08); max-height:1px; min-height:1px; }
"""

# ---- safe calculator ----
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
    ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def safe_calc(expr: str):
    def ev(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("bad")
    tree = ast.parse(expr, mode="eval")
    return ev(tree.body)


def load_apps():
    apps = {}
    for d in ("/usr/share/applications", str(Path.home() / ".local/share/applications"),
              "/var/lib/flatpak/exports/share/applications"):
        for f in glob.glob(os.path.join(d, "*.desktop")):
            name = exe = None
            nodisplay = False
            try:
                for ln in open(f, encoding="utf-8", errors="ignore"):
                    if ln.startswith("Name=") and not name:
                        name = ln[5:].strip()
                    elif ln.startswith("Exec=") and not exe:
                        exe = re.sub(r"%[a-zA-Z]", "", ln[5:]).strip()
                    elif ln.startswith("NoDisplay=true"):
                        nodisplay = True
            except Exception:
                continue
            if name and exe and not nodisplay:
                apps.setdefault(name, (os.path.basename(f), exe))
    return apps


class AiWorker(QtCore.QThread):
    done = QtCore.pyqtSignal(str)

    def __init__(self, prompt):
        super().__init__()
        self.prompt = prompt

    def run(self):
        if ai is None:
            self.done.emit("AI module not available.")
            return
        try:
            sysmsg = (ai.control_brief() + "\n" if hasattr(ai, "control_brief") else "")
            sysmsg += ("You are Madz AI inside a quick launcher. Answer briefly. "
                       "If the user wants an ACTION on this computer, reply with exactly one line "
                       "'cmd: <bash>'. Otherwise just answer. Understand Tamil/Tanglish/English, reply same.")
            msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": self.prompt}]
            out = ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip()
        except Exception as e:
            out = f"AI not ready: {e}"
        self.done.emit(out)


class Spotlight(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.apps = load_apps()
        self.worker = None
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.WindowStaysOnTopHint
                            | QtCore.Qt.WindowType.Dialog)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        self.resize(720, 92)

        card = QtWidgets.QFrame(); card.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(card)
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(14, 8, 14, 10); v.setSpacing(4)

        self.box = QtWidgets.QLineEdit()
        self.box.setPlaceholderText("Search apps, do math, or ask Madz AI…  (Tamil / Tanglish / English)")
        self.box.textChanged.connect(self.on_type)
        self.box.returnPressed.connect(self.activate)
        v.addWidget(self.box)
        self.sep = QtWidgets.QFrame(); self.sep.setObjectName("sep"); self.sep.hide()
        v.addWidget(self.sep)
        self.results = QtWidgets.QListWidget(); self.results.hide()
        self.results.itemActivated.connect(lambda _it: self.activate())
        v.addWidget(self.results)
        self.hint = QtWidgets.QLabel("↵ run   ·   Esc close"); self.hint.setObjectName("hint"); self.hint.hide()
        v.addWidget(self.hint)

        self.debounce = QtCore.QTimer(self); self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.refresh)
        self.center()

    # ---- layout helpers
    def center(self):
        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move(scr.center().x() - self.width() // 2, scr.top() + int(scr.height() * 0.22))

    def add_row(self, text, kind, payload):
        it = QtWidgets.QListWidgetItem(text)
        it.setData(QtCore.Qt.ItemDataRole.UserRole, (kind, payload))
        self.results.addItem(it)

    # ---- query handling
    def on_type(self, _):
        self.debounce.start(90)

    def refresh(self):
        q = self.box.text().strip()
        self.results.clear()
        if not q:
            self._fit(); return
        # math
        if re.fullmatch(r"[0-9\.\s\+\-\*\/%\(\)]+", q) and re.search(r"[0-9]", q) and re.search(r"[\+\-\*\/%]", q):
            try:
                r = safe_calc(q)
                disp = f"{int(r):,}" if float(r).is_integer() else f"{r:,.6g}"
                self.add_row(f"=  {disp}", "copy", disp.replace(",", ""))
            except Exception:
                pass
        # apps (prefix/substring, best first)
        ql = q.lower()
        matches = sorted((n for n in self.apps if ql in n.lower()),
                         key=lambda n: (not n.lower().startswith(ql), len(n)))[:6]
        for n in matches:
            self.add_row(f"🚀  {n}", "app", self.apps[n][1])
        # always: ask AI + web
        self.add_row(f"✨  Ask Madz AI:  “{q}”", "ai", q)
        self.add_row(f"🌐  Search the web:  {q}", "web", q)
        self.results.setCurrentRow(0)
        self._fit()

    def _fit(self):
        has = self.results.count() > 0
        self.results.setVisible(has); self.sep.setVisible(has); self.hint.setVisible(has)
        rows = min(self.results.count(), 8)
        self.results.setFixedHeight(rows * 46 + 6 if has else 0)
        self.adjustSize(); self.setFixedWidth(720); self.center()

    # ---- actions
    def activate(self):
        it = self.results.currentItem()
        if not it:
            if self.box.text().strip():
                self.run_ai(self.box.text().strip())
            return
        kind, payload = it.data(QtCore.Qt.ItemDataRole.UserRole)
        if kind == "app":
            self.launch(payload); self.close()
        elif kind == "web":
            self.launch(f"xdg-open https://duckduckgo.com/?q={payload}"); self.close()
        elif kind == "copy":
            QtWidgets.QApplication.clipboard().setText(payload)
            self.hint.setText(f"copied: {payload}")
        elif kind == "ai":
            self.run_ai(payload)
        elif kind == "run":
            self.run_cmd(payload); self.close()

    def launch(self, exec_line):
        try:
            subprocess.Popen(shlex.split(exec_line), start_new_session=True)
        except Exception:
            subprocess.Popen(exec_line, shell=True, start_new_session=True)

    def run_ai(self, prompt):
        self.results.clear()
        self.add_row("✨  Madz AI thinking…", "none", "")
        self._fit()
        self.worker = AiWorker(prompt)
        self.worker.done.connect(self.on_ai)
        self.worker.start()

    def on_ai(self, out):
        self.results.clear()
        if out.startswith("cmd:"):
            cmd = out[4:].strip()
            self.add_row(f"▶  Run:  {cmd}", "run", cmd)
            self.add_row("↵ to approve & run (opens a terminal)", "none", "")
        else:
            for line in (out.splitlines() or [""]):
                self.add_row(line or " ", "none", "")
        self.results.setCurrentRow(0)
        self._fit()

    def run_cmd(self, cmd):
        if DANGER.search(cmd):
            QtWidgets.QMessageBox.warning(self, "Blocked", "This command looks destructive and was blocked.")
            return
        safe = cmd.replace("'", "'\\''")
        subprocess.Popen(["konsole", "--separate", "-e", "sh", "-c",
                          f"echo '$ {safe}'; {cmd}; echo; read -n1 -r -p 'Press any key to close…'"],
                         start_new_session=True)

    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    def focusOutEvent(self, _):  # close when it loses focus (clicked away)
        self.close()

    def showEvent(self, e):
        super().showEvent(e)
        self.box.setFocus()


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Spotlight")
    app.setDesktopFileName("madz-spotlight")
    app.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-spotlight.svg"))
    w = Spotlight()
    w.show()
    w.activateWindow()
    w.raise_()
    return app.exec()
