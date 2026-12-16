"""Madz Spotlight - a macOS-style "do anything" launcher (Meta+Space).

Type to launch an app, do math, search the web, or just ask Madz AI in plain
Tamil / Tanglish / English. If the AI answers with a command, you approve it
before it runs. Fully offline for apps/math; AI needs the local engine.

Spotlight 2.0: also finds your files by what is *inside* them - document text,
words in photos and screenshots (OCR), and by meaning through a local AI
embedding model ("electricity bill march" finds TNEB_0326.pdf). The index is
built by madz-index (a low-priority user timer), never leaves this PC.
↵ opens a file, Ctrl+↵ shows it in its folder.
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
try:
    import madz_index as mi
except Exception:  # pragma: no cover
    mi = None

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
#hint b { color:#00F0FF; }
#sep { background:rgba(255,255,255,0.08); max-height:1px; min-height:1px; }
import madz_style as S  # noqa: E402  Madz Design System

P = S.palette()
CSS = S.qss() + f"""
#card {{ border-radius:22px; }}
QLineEdit {{ background:transparent; border:none; font-size:24px; font-weight:400; padding:14px 6px; }}
QLineEdit:focus {{ background:transparent; border:none; }}
QListWidget::item {{ padding:10px 12px; border-radius:10px; font-size:14px; }}
#hint {{ padding:2px 10px 8px 12px; }}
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
            if mi is not None:
                ctx = mi.context_for_ai(self.prompt)
                if ctx:
                    sysmsg += ctx + "\nIf one of these files answers the question, name its path.\n"
            sysmsg += ("You are Madz AI inside a quick launcher. Answer briefly. "
                       "If the user wants an ACTION on this computer, reply with exactly one line "
                       "'cmd: <bash>'. Otherwise just answer. Understand Tamil/Tanglish/English, reply same.")
            msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": self.prompt}]
            out = ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip()
        except Exception as e:
            out = f"AI not ready: {e}"
        self.done.emit(out)


FILE_ICON = {"image": "🖼", "pdf": "📕", "office": "📄", "text": "📝"}


class SemanticWorker(QtCore.QThread):
    """Words + meaning search over the Madz index, off the UI thread."""
    done = QtCore.pyqtSignal(str, list)
    cache = None  # shared VectorCache: loaded once per Spotlight window

    def __init__(self, query):
        super().__init__()
        self.query = query

    def run(self):
        try:
            db = mi.connect()
            words = mi.keyword_search(self.query, 8, db)
            if SemanticWorker.cache is None:
                SemanticWorker.cache = mi.VectorCache(db)
            meaning = mi.semantic_search(self.query, 8, SemanticWorker.cache) \
                if mi.yes(mi.load_config()["semantic"]) else []
            self.done.emit(self.query, mi.fuse(words, meaning, limit=6))
        except Exception:
            self.done.emit(self.query, [])


class Spotlight(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.apps = load_apps()
        self.worker = None
        self.sem = None
        self.file_hits: list = []
        self.db = None
        if mi is not None:
            try:
                self.db = mi.connect()
            except Exception:
                self.db = None
        self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.WindowStaysOnTopHint
                            | QtCore.Qt.WindowType.Dialog)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(CSS)
        self.m = S.frameless_margin()
        self.resize(720 + 2 * self.m, 92 + 2 * self.m)

        card = QtWidgets.QFrame(); card.setObjectName("card"); S.shadow(card, 44, 12)
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(self.m, self.m, self.m, self.m); lay.addWidget(card)
        v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(14, 8, 14, 10); v.setSpacing(4)

        self.box = QtWidgets.QLineEdit()
        self.box.setPlaceholderText("Apps, files, photos, math… or ask Madz AI  (Tamil / Tanglish / English)")
        self.box.setPlaceholderText("Spotlight Search")
        self.box.setToolTip("Apps, maths, files or ask Madz AI (Tamil / Tanglish / English)")
        self.box.textChanged.connect(self.on_type)
        self.box.returnPressed.connect(lambda: self.activate(
            reveal=bool(QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.KeyboardModifier.ControlModifier)))
        v.addWidget(self.box)
        self.sep = QtWidgets.QFrame(); self.sep.setObjectName("sep"); self.sep.hide()
        v.addWidget(self.sep)
        self.results = QtWidgets.QListWidget(); self.results.hide()
        self.results.setIconSize(QtCore.QSize(40, 40))
        self.results.setWordWrap(True)
        self.results.itemActivated.connect(lambda _it: self.activate())
        v.addWidget(self.results)
        self.hint = QtWidgets.QLabel("↵  open        esc  close"); self.hint.setObjectName("hint"); self.hint.hide()
        v.addWidget(self.hint)

        self.debounce = QtCore.QTimer(self); self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.refresh)
        self.sem_debounce = QtCore.QTimer(self); self.sem_debounce.setSingleShot(True)
        self.sem_debounce.timeout.connect(self.start_semantic)
        self.center()

    # ---- layout helpers
    def center(self):
        scr = QtWidgets.QApplication.primaryScreen().availableGeometry()
        self.move(scr.center().x() - self.width() // 2, scr.top() + int(scr.height() * 0.22))

    def add_row(self, text, kind, payload, icon=None, tip=None):
        it = QtWidgets.QListWidgetItem(text)
        it.setData(QtCore.Qt.ItemDataRole.UserRole, (kind, payload))
        if icon is not None:
            it.setIcon(icon)
        if tip:
            it.setToolTip(tip)
        self.results.addItem(it)

    def add_file_row(self, hit):
        path = hit["path"]
        name = os.path.basename(path)
        folder = os.path.dirname(path).replace(str(Path.home()), "~")
        badge = {"meaning": "  ✦ AI match", "words+meaning": "  ✦ AI match"}.get(hit.get("via"), "")
        snip = (hit.get("snippet") or "").strip()
        label = f"{FILE_ICON.get(hit['kind'], '📝')}  {name}   ·  {folder}{badge}"
        if snip:
            label += f"\n      “{snip[:110]}”"
        icon = None
        if hit["kind"] == "image":
            pm = QtGui.QPixmap(path)
            if not pm.isNull():
                icon = QtGui.QIcon(pm.scaled(80, 80, QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                             QtCore.Qt.TransformationMode.SmoothTransformation))
        self.add_row(label, "file", path, icon, path)

    # ---- query handling
    def on_type(self, _):
        self.debounce.start(90)
        self.sem_debounce.start(320)

    def start_semantic(self):
        q = self.box.text().strip()
        if mi is None or len(q) < 3 or re.fullmatch(r"[0-9\.\s\+\-\*\/%\(\)]+", q):
            return
        self.sem = SemanticWorker(q)
        self.sem.done.connect(self.on_semantic)
        self.sem.start()

    def on_semantic(self, q, hits):
        if q != self.box.text().strip() or not hits:
            return
        self.file_hits = hits  # words + meaning, fused (upgrades the instant words-only rows)
        self.refresh(keep_files=True)

    def refresh(self, keep_files=False):
        q = self.box.text().strip()
        cur = self.results.currentRow()
        self.results.clear()
        if not q:
            self.file_hits = []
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
        # files + photos (instant words search; the AI meaning search upgrades it a moment later)
        if not keep_files:
            self.file_hits = []
            if self.db is not None and len(q) >= 2:
                try:
                    self.file_hits = mi.keyword_search(q, 5, self.db)
                except Exception:
                    self.file_hits = []
        for h in self.file_hits[:6]:
            self.add_file_row(h)
        # always: ask AI + web
        self.add_row(f"✨  Ask Madz AI:  “{q}”", "ai", q)
        self.add_row(f"🌐  Search the web:  {q}", "web", q)
        self.results.setCurrentRow(cur if keep_files and 0 <= cur < self.results.count() else 0)
        self.hint.setText("↵ open   ·   Ctrl+↵ show in folder   ·   Esc close" if self.file_hits
                          else "↵ run   ·   Esc close")
        self._fit()

    def _fit(self):
        has = self.results.count() > 0
        self.results.setVisible(has); self.sep.setVisible(has); self.hint.setVisible(has)
        h = sum(max(self.results.sizeHintForRow(i), 40) + 2 for i in range(min(self.results.count(), 9)))
        self.results.setFixedHeight(min(h, 560) + 6 if has else 0)
        self.adjustSize(); self.setFixedWidth(720); self.center()
        rows = min(self.results.count(), 8)
        self.results.setFixedHeight(rows * 46 + 6 if has else 0)
        self.adjustSize(); self.setFixedWidth(720 + 2 * self.m); self.center()

    # ---- actions
    def activate(self, reveal=False):
        it = self.results.currentItem()
        if not it:
            if self.box.text().strip():
                self.run_ai(self.box.text().strip())
            return
        kind, payload = it.data(QtCore.Qt.ItemDataRole.UserRole)
        if kind == "app":
            self.launch(payload); self.close()
        elif kind == "file":
            if reveal:
                subprocess.Popen(["dolphin", "--select", payload], start_new_session=True)
            else:
                subprocess.Popen(["xdg-open", payload], start_new_session=True)
            self.close()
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
