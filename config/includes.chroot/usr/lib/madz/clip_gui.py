"""Madz Clipboard - a clipboard history with Madz AI actions.

A background watcher records what you copy; the panel (Meta+V) lets you pick
any past clip to paste again, and run local-AI actions on it: Summarise,
Translate (Tamil <-> English), Explain, or Fix grammar. All offline.

  madz-clip            open the history panel
  madz-clip --watch    background recorder (a user service runs this)
  madz-clip --add      append stdin to the history (used by the watcher)
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

STORE = Path.home() / ".local/share/madz/clips.json"
MAX_ITEMS = 120
MAX_LEN = 20000

ACTIONS = {
    "Summarise": "Summarise the text below in 2-3 short lines. Reply in the SAME language as the text. Output only the summary.",
    "Translate": "If the text below is Tamil or Tanglish, translate it to natural English. If it is English, translate it to Tamil. Output only the translation, nothing else.",
    "Explain": "Explain the text below simply and briefly, in the same language as the text.",
    "Fix grammar": "Fix spelling and grammar in the text below. Keep the meaning and the same language. Output only the corrected text.",
}


# ---------------------------------------------------------------- store
def load() -> list[dict]:
    try:
        return json.loads(STORE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save(items: list[dict]) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items[:MAX_ITEMS], ensure_ascii=False), encoding="utf-8")
    tmp.replace(STORE)


def add_clip(text: str) -> None:
    text = (text or "").rstrip("\n")
    if not text.strip() or len(text) > MAX_LEN:
        return
    items = load()
    if items and items[0].get("text") == text:
        return
    items = [it for it in items if it.get("text") != text]
    items.insert(0, {"text": text, "ts": int(time.time())})
    save(items)


# ---------------------------------------------------------------- clipboard io
def clip_read() -> str:
    for tool in (["wl-paste", "-n"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "-ob"]):
        try:
            out = subprocess.run(tool, capture_output=True, text=True)
            if out.returncode == 0:
                return out.stdout
        except OSError:
            continue
    return ""


def clip_write(text: str) -> bool:
    for tool in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "-ib"]):
        try:
            if subprocess.run(tool, input=text, text=True).returncode == 0:
                return True
        except OSError:
            continue
    return False


# ---------------------------------------------------------------- watcher (no GUI)
def watch() -> int:
    """Record clipboard changes. Prefer wl-paste --watch (reliable on Wayland)."""
    if shutil.which("wl-paste"):
        os.execvp("wl-paste", ["wl-paste", "--type", "text", "--watch",
                               "/usr/local/bin/madz-clip", "--add"])
    # X11 / fallback: poll with Qt
    from PyQt6 import QtCore, QtWidgets  # noqa: E402
    os.environ.setdefault("QT_QPA_PLATFORM", "xcb")
    app = QtWidgets.QApplication(sys.argv)
    cb = app.clipboard()
    last = {"v": clip_read()}

    def check():
        cur = cb.text()
        if cur and cur != last["v"]:
            last["v"] = cur
            add_clip(cur)

    cb.dataChanged.connect(check)
    t = QtCore.QTimer(); t.timeout.connect(check); t.start(1200)
    return app.exec()


# ---------------------------------------------------------------- panel
def run_panel() -> int:
    from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402
    import madz_style as S  # noqa: E402

    try:
        import madz_ai as ai
    except Exception:
        ai = None

    P = S.palette()
    CSS = S.qss() + f"""
#preview {{ font-family:{S.MONO}; font-size:13px; color:{P['text']}; }}
#result {{ color:{P['text']}; font-size:13px; }}
#ts {{ color:{P['text3']}; font-size:11px; }}
"""

    class AiWorker(QtCore.QThread):
        done = QtCore.pyqtSignal(str)

        def __init__(self, prompt: str, text: str):
            super().__init__()
            self.prompt, self.text = prompt, text

        def run(self):
            if ai is None:
                self.done.emit("(Madz AI not available)")
                return
            try:
                out = ai.strip_thinking(ai.chat(
                    [{"role": "system", "content": self.prompt},
                     {"role": "user", "content": self.text}], purpose="fast"))
            except Exception as e:  # noqa: BLE001  - AI/network best-effort
                out = f"(AI not ready: {e})"
            self.done.emit(out.strip())

    class Panel(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.setWindowFlags(QtCore.Qt.WindowType.FramelessWindowHint | QtCore.Qt.WindowType.Dialog)
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
            self.setStyleSheet(CSS)
            self.worker = None
            m = S.frameless_margin()

            card = QtWidgets.QFrame(); card.setObjectName("card"); S.shadow(card)
            outer = QtWidgets.QVBoxLayout(self); outer.setContentsMargins(m, m, m, m); outer.addWidget(card)
            v = QtWidgets.QVBoxLayout(card); v.setContentsMargins(20, 18, 20, 18); v.setSpacing(S.GAP["base"])

            head = QtWidgets.QHBoxLayout()
            head.addWidget(S.label("Clipboard", "title"))
            head.addStretch(1)
            head.addWidget(S.label("Madz AI on your copies", "hint"))
            v.addLayout(head)

            self.search = QtWidgets.QLineEdit(); self.search.setPlaceholderText("Search history...")
            self.search.textChanged.connect(self.fill)
            v.addWidget(self.search)

            split = QtWidgets.QHBoxLayout(); split.setSpacing(S.GAP["base"])
            self.list = S.tidy_list(QtWidgets.QListWidget())
            self.list.currentRowChanged.connect(self.select)
            self.list.itemActivated.connect(lambda _: self.paste_selected())
            self.list.setMinimumWidth(260)
            split.addWidget(self.list, 1)

            right = QtWidgets.QVBoxLayout(); right.setSpacing(S.GAP["tight"])
            self.preview = QtWidgets.QPlainTextEdit(); self.preview.setObjectName("preview")
            self.preview.setReadOnly(True); self.preview.setMinimumWidth(300)
            right.addWidget(self.preview, 1)

            chips = S.flow_layout(8)
            for name in ACTIONS:
                b = S.button(name, "chip", lambda _=False, n=name: self.ai_action(n))
                chips.addWidget(b)
            cw = QtWidgets.QWidget(); cw.setLayout(chips)
            right.addWidget(cw)

            self.result = QtWidgets.QPlainTextEdit(); self.result.setObjectName("result")
            self.result.setReadOnly(True); self.result.setMaximumHeight(150)
            self.result.setPlaceholderText("AI result appears here")
            right.addWidget(self.result)

            act = QtWidgets.QHBoxLayout()
            act.addWidget(S.button("Paste this", "primary", self.paste_selected))
            act.addWidget(S.button("Copy result", "ghost", self.copy_result))
            act.addStretch(1)
            act.addWidget(S.button("Delete", "ghost", self.delete_selected))
            right.addLayout(act)

            rw = QtWidgets.QWidget(); rw.setLayout(right)
            split.addWidget(rw, 1)
            v.addLayout(split, 1)

            # make sure whatever is on the clipboard right now is in the list
            cur = clip_read()
            if cur.strip():
                add_clip(cur)
            self.items = load()
            self.fill()
            if self.list.count():
                self.list.setCurrentRow(0)
            S.fit(self, 760, 520, anchor="top")

        # ---- data
        def fill(self):
            q = self.search.text().lower().strip()
            self.items = [it for it in load() if q in it.get("text", "").lower()] if q else load()
            self.list.clear()
            for it in self.items:
                one = " ".join(it["text"].split())
                self.list.addItem(one[:80] + ("…" if len(one) > 80 else ""))

        def current(self) -> dict | None:
            r = self.list.currentRow()
            return self.items[r] if 0 <= r < len(self.items) else None

        def select(self, _):
            it = self.current()
            self.preview.setPlainText(it["text"] if it else "")
            self.result.clear()

        # ---- actions
        def paste_selected(self):
            it = self.current()
            if it and clip_write(it["text"]):
                self.close()

        def copy_result(self):
            txt = self.result.toPlainText().strip()
            if txt:
                clip_write(txt)
                self.close()

        def delete_selected(self):
            it = self.current()
            if not it:
                return
            save([x for x in load() if x.get("text") != it["text"]])
            self.fill()

        def ai_action(self, name: str):
            it = self.current()
            if not it:
                return
            self.result.setPlainText("Thinking…")
            self.worker = AiWorker(ACTIONS[name], it["text"][:8000])
            self.worker.done.connect(self.result.setPlainText)
            self.worker.start()

        def keyPressEvent(self, e):
            if e.key() == QtCore.Qt.Key.Key_Escape:
                self.close()
            else:
                super().keyPressEvent(e)

    S.own_look()
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Madz Clipboard")
    app.setDesktopFileName("madz-clip")
    app.setWindowIcon(QtGui.QIcon(S.icon_path("madz-clip")))
    S.polish(app)
    w = Panel(); w.show(); w.activateWindow(); w.raise_()
    return app.exec()


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--watch":
        return watch()
    if argv and argv[0] == "--add":
        add_clip(sys.stdin.read())
        return 0
    return run_panel()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
