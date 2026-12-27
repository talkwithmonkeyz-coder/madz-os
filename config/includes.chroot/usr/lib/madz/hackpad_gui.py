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

import madz_style as S  # noqa: E402  Madz Design System

P = S.palette()
CSS = S.qss() + f"""
QWidget#window {{ background:{P['window']}; }}
QLabel#title {{ font-size:22px; font-weight:700; }}
QLabel#cat {{ color:{S.BRAND['violet']}; font-size:11px; font-weight:700; letter-spacing:1.2px; }}
QLabel#badge {{ color:{P['warning']}; background:{S.mix(P['warning'], 0.12)}; border-radius:9px; padding:3px 10px;
               font-size:11px; font-weight:600; }}
QListWidget {{ background:{P['tile']}; border:1px solid {P['tile_border']}; border-radius:14px; padding:6px; }}
QListWidget::item {{ padding:8px 10px; }}
QTextEdit#cmd {{ background:{P['card_solid']}; font-family:{S.MONO}; font-size:13px; color:{P['text']}; }}
QPushButton#run {{ background:{P['accent']}; border:1px solid {P['accent']}; color:#FFFFFF; }}
QPushButton#next {{ border-radius:{S.RADIUS['pill']}px; padding:6px 14px; font-weight:500; }}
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
        S.fit(self, 1040, 680, center=False)  # responsive: never bigger than the screen
        self.setObjectName("window")
        self.setStyleSheet(CSS)
        self._build()
        if self.tasks:
            self.list.setCurrentRow(0)

    def _build(self) -> None:
        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        head = QtWidgets.QHBoxLayout()
        h = QtWidgets.QLabel("Hackpad")
        h.setObjectName("title")
        head.addWidget(h)
        head.addStretch(1)
        badge = QtWidgets.QLabel("Authorised testing only")
        badge.setObjectName("badge")
        head.addWidget(badge)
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
        self.list = S.tidy_list(QtWidgets.QListWidget())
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
        self.desc.setObjectName("muted")
        right.addWidget(self.cat)
        right.addWidget(self.title)
        right.addWidget(self.desc)

        self.form = QtWidgets.QFormLayout()
        self.form_box = QtWidgets.QWidget()
        self.form_box.setLayout(self.form)
        right.addWidget(self.form_box)

        ch = QtWidgets.QLabel("COMMAND")
        ch.setObjectName("h")
        right.addWidget(ch)
        self.cmd = QtWidgets.QTextEdit()
        self.cmd.setObjectName("cmd")
        self.cmd.setFixedHeight(72)
        self.cmd.textChanged.connect(self._mark_edited)
        right.addWidget(self.cmd)

        btns = QtWidgets.QHBoxLayout()
        copy_b = QtWidgets.QPushButton("Copy")
        copy_b.clicked.connect(self.copy_cmd)
        run_b = QtWidgets.QPushButton("▶ Run")
        run_b.setObjectName("primary")
        run_b.clicked.connect(self.run_cmd)
        btns.addWidget(copy_b)
        btns.addWidget(run_b)
        btns.addStretch(1)
        right.addLayout(btns)

        nh = QtWidgets.QLabel("NEXT STEPS")
        nh.setObjectName("h")
        right.addWidget(nh)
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
                sep.setForeground(QtGui.QColor(P["text3"]))
                f = sep.font(); f.setBold(True); f.setPixelSize(11); f.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, 1.0)
                sep.setFont(f)
                sep.setText(sep.text().upper())
                self.list.addItem(sep)
                self._rows.append({})
                last_cat = t["cat"]
            mark = "" if have(t["tool"]) else "   ·  install"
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
    S.own_look()
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Hackpad")
    app.setDesktopFileName("madz-hackpad")
    app.setWindowIcon(QtGui.QIcon(S.icon_path("madz-hackpad")))
    w = Hackpad()
    w.show()
    return app.exec()
