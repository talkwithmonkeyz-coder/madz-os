"""Madz Hackpad - a point-and-click hacking command dictionary.

Pick a task (or type your goal in Tamil/Tanglish/English), fill the target, and run
it in one click. After each command, the next logical steps are suggested - like a
keyboard dictionary that always knows the next command. Authorised testing only.
"""
from __future__ import annotations

import json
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

DICT_PATH = Path("/usr/share/madz/hack-commands.json")
DANGER = re.compile(r"\brm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)|\bmkfs\b|\bdd\s+if=|:\(\)\{|>\s*/dev/sd|\bchmod\s+-R\s+777\s+/")

CSS = """
* { font-family: 'Inter','Noto Sans',sans-serif; }
QWidget { background:#070b16; color:#d8f7ff; }
QLineEdit, QListWidget, QTextEdit { background:#0d1426; border:1px solid #16304a; border-radius:10px; padding:8px; }
QLineEdit:focus { border:1px solid #00f0ff; }
QListWidget::item { padding:7px 6px; border-radius:8px; }
QListWidget::item:selected { background:#10243a; color:#00f0ff; }
QLabel#title { font-size:19px; font-weight:800; color:#00f0ff; }
QLabel#cat { color:#ff2bd6; font-weight:700; letter-spacing:1px; }
QTextEdit#cmd { background:#050b16; font-family:'JetBrains Mono',monospace; color:#8affe0; }
QPushButton { background:#10243a; border:1px solid #16304a; border-radius:10px; padding:9px 14px; font-weight:700; }
QPushButton:hover { border:1px solid #00f0ff; }
QPushButton#run { background:#06261f; border:1px solid #00f0ff; color:#8affe0; }
QPushButton#next { background:#120a1f; border:1px solid #3a1840; color:#ff8af0; }
"""


def load_tasks() -> list[dict]:
    try:
        return json.loads(DICT_PATH.read_text())["tasks"]
    except Exception:
        return []


def have(tool: str) -> bool:
    from shutil import which
    return bool(which(tool) or which(tool.split("-")[0]))


class Hackpad(QtWidgets.QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.tasks = load_tasks()
        self.by_id = {t["id"]: t for t in self.tasks}
        self.field_widgets: dict[str, QtWidgets.QLineEdit] = {}
        self.current: dict | None = None
        self.setWindowTitle("Madz Hackpad")
        self.resize(1040, 680)
        self.setStyleSheet(CSS)
        self._build()
        if self.tasks:
            self.list.setCurrentRow(0)

    def _build(self) -> None:
        root = QtWidgets.QVBoxLayout(self)

        head = QtWidgets.QHBoxLayout()
        h = QtWidgets.QLabel("MADZ HACKPAD")
        h.setObjectName("title")
        head.addWidget(h)
        head.addStretch(1)
        head.addWidget(QtWidgets.QLabel("authorised testing only"))
        root.addLayout(head)

        # AI goal box
        ai_row = QtWidgets.QHBoxLayout()
        self.goal = QtWidgets.QLineEdit()
        self.goal.setPlaceholderText("Prompt type pannu (Tamil/Tanglish/English). Oru task select pannina andha tool-ku command auto varum.")
        self.goal.returnPressed.connect(self.ask_ai)
        ai_btn = QtWidgets.QPushButton("Ask Madz AI →")
        ai_btn.clicked.connect(self.ask_ai)
        ai_row.addWidget(self.goal, 1)
        ai_row.addWidget(ai_btn)
        root.addLayout(ai_row)

        body = QtWidgets.QHBoxLayout()
        root.addLayout(body, 1)

        # left: search + list
        left = QtWidgets.QVBoxLayout()
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search tasks or tools…")
        self.search.textChanged.connect(self.refilter)
        left.addWidget(self.search)
        self.list = QtWidgets.QListWidget()
        self.list.currentRowChanged.connect(self.on_select)
        left.addWidget(self.list, 1)
        lw = QtWidgets.QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(360)
        body.addWidget(lw)

        # right: detail
        right = QtWidgets.QVBoxLayout()
        self.cat = QtWidgets.QLabel("")
        self.cat.setObjectName("cat")
        self.title = QtWidgets.QLabel("")
        self.title.setObjectName("title")
        self.title.setWordWrap(True)
        self.desc = QtWidgets.QLabel("")
        self.desc.setWordWrap(True)
        self.desc.setStyleSheet("color:#9fc6d8;")
        right.addWidget(self.cat)
        right.addWidget(self.title)
        right.addWidget(self.desc)

        self.form = QtWidgets.QFormLayout()
        self.form_box = QtWidgets.QWidget()
        self.form_box.setLayout(self.form)
        right.addWidget(self.form_box)

        right.addWidget(QtWidgets.QLabel("Command:"))
        self.cmd = QtWidgets.QTextEdit()
        self.cmd.setObjectName("cmd")
        self.cmd.setFixedHeight(72)
        self.cmd.textChanged.connect(self._mark_edited)
        right.addWidget(self.cmd)

        btns = QtWidgets.QHBoxLayout()
        copy_b = QtWidgets.QPushButton("Copy")
        copy_b.clicked.connect(self.copy_cmd)
        run_b = QtWidgets.QPushButton("▶ Run")
        run_b.setObjectName("run")
        run_b.clicked.connect(self.run_cmd)
        btns.addWidget(copy_b)
        btns.addWidget(run_b)
        btns.addStretch(1)
        right.addLayout(btns)

        right.addWidget(QtWidgets.QLabel("Next steps:"))
        self.next_box = QtWidgets.QHBoxLayout()
        nb = QtWidgets.QWidget()
        nb.setLayout(self.next_box)
        right.addWidget(nb)
        right.addStretch(1)

        rw = QtWidgets.QWidget()
        rw.setLayout(right)
        body.addWidget(rw, 1)

        self.refilter()

    # ---- list / filter
    def refilter(self) -> None:
        q = self.search.text().lower().strip()
        self.list.blockSignals(True)
        self.list.clear()
        self._rows: list[dict] = []
        last_cat = None
        for t in sorted(self.tasks, key=lambda x: (x["cat"], x["title"])):
            hay = f"{t['title']} {t['tool']} {t['cat']} {t.get('desc','')}".lower()
            if q and q not in hay:
                continue
            if t["cat"] != last_cat:
                sep = QtWidgets.QListWidgetItem(t["cat"])
                sep.setFlags(QtCore.Qt.ItemFlag.NoItemFlags)
                sep.setForeground(QtGui.QColor("#ff2bd6"))
                self.list.addItem(sep)
                self._rows.append({})
                last_cat = t["cat"]
            mark = "" if have(t["tool"]) else "  (install needed)"
            it = QtWidgets.QListWidgetItem("   " + t["title"] + mark)
            self.list.addItem(it)
            self._rows.append(t)
        self.list.blockSignals(False)
        # select first real row
        for i, r in enumerate(self._rows):
            if r:
                self.list.setCurrentRow(i)
                break

    def on_select(self, row: int) -> None:
        if row < 0 or row >= len(self._rows) or not self._rows[row]:
            return
        self.show_task(self._rows[row])

    # ---- detail
    def show_task(self, t: dict) -> None:
        self.current = t
        self.cat.setText(t["cat"])
        self.title.setText(t["title"])
        self.desc.setText(t.get("desc", ""))
        while self.form.count():
            w = self.form.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.field_widgets = {}
        for f in t.get("fields", []):
            le = QtWidgets.QLineEdit(f.get("def", ""))
            le.setPlaceholderText(f["label"])
            le.textChanged.connect(self.rebuild_cmd)
            self.field_widgets[f["k"]] = le
            self.form.addRow(f["label"] + ":", le)
        self._edited = False
        self.rebuild_cmd()
        # next steps
        while self.next_box.count():
            w = self.next_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        for nid in t.get("next", []):
            nt = self.by_id.get(nid)
            if not nt:
                continue
            b = QtWidgets.QPushButton("→ " + nt["title"])
            b.setObjectName("next")
            b.clicked.connect(lambda _, x=nt: self.jump_to(x))
            self.next_box.addWidget(b)
        self.next_box.addStretch(1)

    def jump_to(self, t: dict) -> None:
        # carry over shared field values (e.g. target) for a smooth workflow
        carry = {k: w.text() for k, w in self.field_widgets.items()}
        self.show_task(t)
        for k, w in self.field_widgets.items():
            if carry.get(k):
                w.setText(carry[k])

    def rebuild_cmd(self) -> None:
        if self._edited or not self.current:
            return
        cmd = self.current["cmd"]
        for k, w in self.field_widgets.items():
            cmd = cmd.replace("{" + k + "}", w.text() or "{" + k + "}")
        self.cmd.blockSignals(True)
        self.cmd.setPlainText(cmd)
        self.cmd.blockSignals(False)

    def _mark_edited(self) -> None:
        self._edited = True

    def copy_cmd(self) -> None:
        QtWidgets.QApplication.clipboard().setText(self.cmd.toPlainText().strip())

    def run_cmd(self) -> None:
        cmd = self.cmd.toPlainText().strip()
        if not cmd:
            return
        if "{" in cmd and "}" in cmd:
            QtWidgets.QMessageBox.warning(self, "Fill the blanks", "Fill in the target/fields first.")
            return
        if DANGER.search(cmd):
            QtWidgets.QMessageBox.critical(self, "Blocked", "That command looks destructive and was blocked.")
            return
        ok = QtWidgets.QMessageBox.question(
            self, "Run?", f"Run this in a terminal?\n\n{cmd}\n\nAuthorised testing only.")
        if ok != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        inner = ("printf '\\033[38;5;51m$ %s\\033[0m\\n\\n' " + shlex.quote(cmd)
                 + "; " + cmd + "; echo; echo '[done - press enter]'; read _")
        subprocess.Popen(["konsole", "--separate", "-e", "bash", "-lc", inner])

    # ---- AI
    def ask_ai(self) -> None:
        goal = self.goal.text().strip()
        if not goal or ai is None:
            return
        self.goal.setEnabled(False)
        QtWidgets.QApplication.processEvents()
        try:
            if self.current:
                # Tool-aware: a task is open -> turn the prompt into a command for THIS tool.
                tool = self.current["tool"]
                tmpl = self.current["cmd"]
                sysmsg = (f"You are an expert with the '{tool}' security tool. The user describes, in "
                          "Tamil/Tanglish/English, what they want to do with it. Reply with ONE line: "
                          f"'cmd: <one complete {tool} bash command>' using their details. Base template: {tmpl}. "
                          "Fill real values from the request; keep it to that tool. Authorised testing only.")
            else:
                catalog = "; ".join(f"{t['id']}={t['title']}" for t in self.tasks)
                sysmsg = ("You map a user's goal (Tamil/Tanglish/English) to Madz Hackpad. Reply with ONE line: "
                          "either 'id: <task_id>' from this list to open that task, or 'cmd: <one bash command>' if "
                          "none fits. List: " + catalog)
            msgs = [{"role": "system", "content": sysmsg}, {"role": "user", "content": goal}]
            out = ai.strip_thinking(ai.chat(msgs, purpose="fast")).strip()
        except Exception as e:
            out = ""
            QtWidgets.QMessageBox.information(self, "AI", f"AI not ready: {e}")
        finally:
            self.goal.setEnabled(True)
        if out.startswith("id:"):
            t = self.by_id.get(out[3:].strip())
            if t:
                self.show_task(t)
                return
        if out.startswith("cmd:"):
            self._edited = True
            self.cmd.setPlainText(out[4:].strip())
            if not self.current:
                self.title.setText("AI suggestion")
                self.desc.setText(goal)


def run() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Hackpad")
    app.setDesktopFileName("madz-hackpad")
    app.setWindowIcon(QtGui.QIcon("/usr/share/madz/icons/madz-hackpad.svg"))
    w = Hackpad()
    w.show()
    return app.exec()
