"""Madz Face Unlock - set up webcam face login, lock screen and sudo.

  madz-faceunlock            open the window
  madz-faceunlock status     show what is set up
  madz-faceunlock enroll     enroll from the terminal (no window)
  madz-faceunlock test       try to recognise you now
  madz-faceunlock remove     delete your faceprint
  madz-faceunlock finger     enroll a fingerprint (fprintd)

Saving or changing anything goes through `pkexec /usr/libexec/madz-face-admin`
(polkit action org.madz.face), so it asks for your password once.
"""
from __future__ import annotations

import getpass
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/usr/lib/madz")
import face  # noqa: E402
import madz_style as S  # noqa: E402  Madz Design System

ICON = "/usr/share/madz/icons/madz-faceunlock.svg"
ADMIN = "/usr/libexec/madz-face-admin"
SAMPLES = 8
PROMPTS = ["Look straight at the camera", "Now turn your head a little left",
           "A little right", "Tilt your chin up slightly", "And slightly down",
           "Straight again", "Smile :)", "Almost done, hold still"]
TOGGLES = [("login", "Login screen", "Log in from the Madz login screen"),
           ("lock", "Lock screen", "Unlock after sleep or Meta+L"),
           ("sudo", "sudo in Terminal", "Approve sudo in a local terminal")]


def admin(*args: str, data: dict | None = None) -> tuple[bool, str]:
    r = subprocess.run(["pkexec", ADMIN, *args], input=json.dumps(data) if data else None,
                       capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def status_text(user: str) -> str:
    cfg = face.config()
    n = len(face.load_faceprints(user))
    on = [label for key, label, _ in TOGGLES if face.is_yes(cfg[key])]
    lines = [f"user:      {user}",
             f"enrolled:  {'yes, ' + str(n) + ' samples' if n else 'no (face unlock is off)'}",
             f"models:    {'ready' if face.models_ready() else 'missing (run: madz-faceunlock models)'}",
             f"used for:  {', '.join(on) or 'nothing'}",
             f"threshold: {cfg['threshold']}   timeout: {cfg['timeout']} s   camera: {cfg['camera']}"]
    return "\n".join(lines)


# --------------------------------------------------------------------- CLI
def cli(cmd: str) -> int:
    user = getpass.getuser()
    if cmd == "status":
        print(status_text(user))
        return 0
    if cmd == "finger":
        print("Enrolling fingerprint... touch the sensor when asked.")
        return subprocess.call(["fprintd-enroll"])
    if cmd == "models":
        ok, out = admin("fetch-models")
        print(out or ("models ready" if ok else "download failed"))
        return 0 if ok else 1
    if cmd == "remove":
        ok, out = admin("remove")
        print(out)
        return 0 if ok else 1
    if not face.models_ready():
        print("Face models missing. Run: madz-faceunlock models")
        return 1
    eng = face.Engine()
    if cmd == "test":
        if not face.enrolled(user):
            print("Not enrolled yet. Run: madz-faceunlock enroll")
            return 1
        print("Look at the camera...")
        ok, score = face.verify(user, engine=eng)
        print(f"{'Recognised you' if ok else 'Not recognised'} (score {score:.2f}, "
              f"needs {face.config()['threshold']})")
        return 0 if ok else 1
    if cmd == "enroll":
        cap = face.open_camera(face.config()["camera"])
        if cap is None:
            print("No webcam found.")
            return 1
        samples: list = []
        try:
            for prompt in PROMPTS[:SAMPLES]:
                print(prompt + "...")
                end = time.monotonic() + 6
                time.sleep(0.8)
                while time.monotonic() < end:
                    ok, fr = cap.read()
                    fp = eng.faceprint(fr) if ok else None
                    if fp:
                        samples.append(fp)
                        break
        finally:
            cap.release()
        if len(samples) < 3:
            print("Could not see your face clearly. Try more light.")
            return 1
        ok, out = admin("enroll", data={"samples": samples})
        print(out)
        return 0 if ok else 1
    print(__doc__)
    return 2


# --------------------------------------------------------------------- GUI
CSS = """
* { font-family:'Inter','Noto Sans',sans-serif; color:#eaf2ff; font-size:14px; }
QWidget#root { background:#0d131d; }
#card { background:rgba(255,255,255,0.045); border:1px solid rgba(255,255,255,0.08); border-radius:18px; }
#title { font-size:26px; font-weight:800; }
#sub, #muted { color:#8fa3bf; }
#status { font-size:18px; font-weight:700; }
#h { color:#7f8ca3; font-size:12px; font-weight:700; letter-spacing:1px; }
#cam { background:#05080d; border:1px solid rgba(0,240,255,0.25); border-radius:18px; }
#banner { background:rgba(255,43,214,0.12); border:1px solid rgba(255,43,214,0.35); border-radius:12px; padding:10px; }
QPushButton { background:rgba(255,255,255,0.07); border:1px solid rgba(255,255,255,0.12); border-radius:12px; padding:10px 18px; font-weight:700; }
QPushButton:hover { background:rgba(255,255,255,0.13); }
QPushButton:disabled { color:#5b6a80; }
QPushButton#primary { background:#00b8f0; border:none; color:#04121c; }
QPushButton#primary:hover { background:#36d1ff; }
QPushButton#primary:disabled { background:#24404f; color:#6b8496; }
QPushButton#danger { color:#ff7aa8; }
QPushButton#danger:disabled { color:#5b6a80; }
QCheckBox { spacing:10px; font-weight:600; }
QCheckBox::indicator { width:18px; height:18px; }
QProgressBar { background:rgba(255,255,255,0.08); border:none; border-radius:7px; height:14px; text-align:center; font-size:11px; }
QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #00c8ff, stop:1 #ff2bd6); border-radius:7px; }
"""


LAST_WINDOW: list = []   # set when MADZ_UI_BUILD=1 (tests/previews)


def run_gui(argv: list[str]) -> int:
    from PyQt6 import QtCore, QtGui, QtWidgets

    user = getpass.getuser()

    class Win(QtWidgets.QWidget):
        def __init__(self):
            super().__init__()
            self.setObjectName("root")
            self.setWindowTitle("Madz Face Unlock")
            self.setWindowIcon(QtGui.QIcon(ICON))
            S.fit(self, 1000, 700, center=False)  # responsive: never bigger than the screen
            self.setStyleSheet(CSS)
            self.eng = None
            self.cap = None
            self.mode = "idle"        # idle | enroll | test
            self.samples: list = []
            self.last_sample = 0.0
            self.test_end = 0.0
            self.streak = 0
            self.best = 0.0
            self.proc: QtCore.QProcess | None = None

            v = QtWidgets.QVBoxLayout(self)
            v.setContentsMargins(S.GAP["section"], S.GAP["section"], S.GAP["section"], S.GAP["section"])
            v.setSpacing(S.GAP["loose"])
            head = QtWidgets.QHBoxLayout()
            logo = QtWidgets.QLabel()
            logo.setPixmap(QtGui.QIcon(ICON).pixmap(60, 60))
            head.addWidget(logo)
            tv = QtWidgets.QVBoxLayout()
            t = QtWidgets.QLabel("Madz Face Unlock")
            t.setObjectName("title")
            s = QtWidgets.QLabel("Log in, unlock and approve sudo with a glance. "
                                 "Your password always keeps working.")
            s.setObjectName("sub")
            tv.addWidget(t)
            tv.addWidget(s)
            head.addLayout(tv, 1)
            v.addLayout(head)

            self.banner = QtWidgets.QFrame()
            self.banner.setObjectName("banner")
            bl = QtWidgets.QHBoxLayout(self.banner)
            self.banner_text = QtWidgets.QLabel("Face models are not installed yet (about 39 MB, one time).")
            bl.addWidget(self.banner_text, 1)
            self.dl = QtWidgets.QPushButton("Download models")
            self.dl.clicked.connect(self.download)
            bl.addWidget(self.dl)
            v.addWidget(self.banner)

            body = QtWidgets.QHBoxLayout()
            body.setSpacing(16)
            self.cam = QtWidgets.QLabel("Starting camera...")
            self.cam.setObjectName("cam")
            self.cam.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            self.cam.setMinimumSize(320, 240)  # scales up with the window
            body.addWidget(self.cam, 3)

            card = QtWidgets.QFrame()
            card.setObjectName("card")
            c = QtWidgets.QVBoxLayout(card)
            c.setContentsMargins(20, 18, 20, 18)
            c.setSpacing(10)
            self.status = QtWidgets.QLabel()
            self.status.setObjectName("status")
            self.status.setWordWrap(True)
            c.addWidget(self.status)
            self.hint = QtWidgets.QLabel()
            self.hint.setObjectName("muted")
            self.hint.setWordWrap(True)
            c.addWidget(self.hint)
            self.bar = QtWidgets.QProgressBar()
            self.bar.setRange(0, SAMPLES)
            self.bar.hide()
            c.addWidget(self.bar)
            self.b_enroll = QtWidgets.QPushButton("Set up my face")
            self.b_enroll.setObjectName("primary")
            self.b_enroll.clicked.connect(self.start_enroll)
            self.b_test = QtWidgets.QPushButton("Test it")
            self.b_test.clicked.connect(self.start_test)
            self.b_remove = QtWidgets.QPushButton("Remove my face")
            self.b_remove.setObjectName("danger")
            self.b_remove.clicked.connect(self.remove)
            for b in (self.b_enroll, self.b_test, self.b_remove):
                c.addWidget(b)
            h = QtWidgets.QLabel("USE MY FACE FOR")
            h.setObjectName("h")
            c.addSpacing(8)
            c.addWidget(h)
            self.checks = {}
            cfg = face.config()
            for key, label, tip in TOGGLES:
                cb = QtWidgets.QCheckBox(label)
                cb.setToolTip(tip)
                cb.setChecked(face.is_yes(cfg[key]))
                cb.toggled.connect(lambda on, k=key, box=cb: self.toggle(k, on, box))
                self.checks[key] = cb
                c.addWidget(cb)
            tip = QtWidgets.QLabel("At the login or lock screen, just press Enter with an empty "
                                   "password and look at the camera.")
            tip.setObjectName("muted")
            tip.setWordWrap(True)
            c.addWidget(tip)
            c.addStretch(1)
            fp = QtWidgets.QPushButton("Add a fingerprint too")
            fp.clicked.connect(lambda: subprocess.Popen(
                ["konsole", "-e", "/usr/local/bin/madz-faceunlock", "finger"], start_new_session=True))
            c.addWidget(fp)
            card.setMinimumWidth(280)
            body.addWidget(S.scrollable(card), 2)  # tall settings scroll on small screens
            v.addLayout(body, 1)

            self.timer = QtCore.QTimer(self)
            self.timer.timeout.connect(self.tick)
            self.refresh()
            QtCore.QTimer.singleShot(50, self.start_camera)

        # ---------------------------------------------------------- state
        def refresh(self, msg: str = ""):
            ready = face.models_ready()
            self.banner.setVisible(not ready)
            n = len(face.load_faceprints(user))
            if self.mode == "idle":
                self.status.setText(msg or (f"Face unlock is ON ({n} samples)" if n
                                            else "Face unlock is off"))
                self.hint.setText("" if n else "Set up your face to turn it on. "
                                  "Use good light and look at the camera.")
            busy = self.mode != "idle" or (self.proc is not None)
            have_cam = self.cap is not None
            self.b_enroll.setEnabled(ready and have_cam and not busy)
            self.b_enroll.setText("Set up again" if n else "Set up my face")
            self.b_test.setEnabled(ready and have_cam and n > 0 and not busy)
            self.b_remove.setEnabled(n > 0 and not busy)

        def start_camera(self):
            if face.models_ready() and self.eng is None:
                try:
                    self.eng = face.Engine()
                except Exception as e:
                    self.cam.setText(f"Face engine error:\n{e}")
            self.cap = face.open_camera(face.config()["camera"])
            if self.cap is None:
                self.cam.setText("No webcam found.\nPlug one in and reopen this app.")
            else:
                self.timer.start(40)
            self.refresh()

        # ---------------------------------------------------------- camera
        def tick(self):
            ok, frame = self.cap.read()
            if not ok:
                return
            # recognise on the raw frame (same as the PAM check); mirror only for display
            color = (255, 240, 0)          # BGR cyan
            faces = self.eng.faces(frame) if self.eng else []
            now = time.monotonic()
            if faces and self.mode == "enroll" and now - self.last_sample > 0.7:
                fp = self.eng.faceprint(frame, faces[0])
                if fp:
                    self.samples.append(fp)
                    self.last_sample = now
                    self.bar.setValue(len(self.samples))
                    if len(self.samples) >= SAMPLES:
                        self.finish_enroll()
                    else:
                        self.status.setText(PROMPTS[len(self.samples)])
            elif self.mode == "test":
                fp = self.eng.faceprint(frame, faces[0]) if faces else None
                score = face.best_score(fp, self.known) if fp else 0.0
                self.best = max(self.best, score)
                self.streak = self.streak + 1 if score >= self.thr else 0
                if self.streak >= 2:
                    self.end_test(True)
                elif now > self.test_end:
                    self.end_test(False)
                if score >= self.thr:
                    color = (214, 43, 255)  # magenta = match
            self.draw(frame, faces, color)

        def draw(self, frame, faces, color):
            import cv2
            frame = cv2.flip(frame, 1)  # mirror view, feels natural
            for f in faces[:1]:
                x, y, w, h = (int(a) for a in f[:4])
                x = frame.shape[1] - x - w
                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2, cv2.LINE_AA)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hgt, wid = rgb.shape[:2]
            img = QtGui.QImage(rgb.data, wid, hgt, wid * 3, QtGui.QImage.Format.Format_RGB888)
            pix = QtGui.QPixmap.fromImage(img).scaled(
                self.cam.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation)
            self.cam.setPixmap(pix)

        # ---------------------------------------------------------- actions
        def start_enroll(self):
            self.mode, self.samples, self.last_sample = "enroll", [], time.monotonic() + 0.8
            self.bar.setValue(0)
            self.bar.show()
            self.status.setText(PROMPTS[0])
            self.hint.setText("Keep your face inside the frame. Glasses are fine.")
            self.refresh()

        def finish_enroll(self):
            self.mode = "idle"
            self.bar.hide()
            self.status.setText("Saving... (enter your password)")
            self.run_admin(["enroll"], {"samples": self.samples}, self.after_enroll)

        def after_enroll(self, ok: bool, out: str):
            if ok:
                self.refresh("Face saved! Try “Test it”.")
            else:
                self.refresh("Not saved: " + (out or "cancelled"))

        def start_test(self):
            self.known = face.load_faceprints(user)
            self.thr = float(face.config()["threshold"])
            self.mode, self.streak, self.best = "test", 0, 0.0
            self.test_end = time.monotonic() + max(4.0, float(face.config()["timeout"]))
            self.status.setText("Looking for you...")
            self.hint.setText("")
            self.refresh()

        def end_test(self, ok: bool):
            self.mode = "idle"
            self.refresh(f"Recognised you ✓ (score {self.best:.2f})" if ok
                         else f"Not recognised (best {self.best:.2f}, needs {self.thr:.2f}). "
                              "Try more light or set up again.")

        def remove(self):
            if QtWidgets.QMessageBox.question(self, "Remove face",
                                              "Delete your faceprint and turn face unlock off?") \
                    != QtWidgets.QMessageBox.StandardButton.Yes:
                return
            self.run_admin(["remove"], None, lambda ok, out: self.refresh(
                "Face removed. Face unlock is off." if ok else "Not removed: " + (out or "cancelled")))

        def toggle(self, key: str, on: bool, box):
            def done(ok, out):
                if not ok:
                    box.blockSignals(True)
                    box.setChecked(not on)
                    box.blockSignals(False)
                self.refresh()
            self.run_admin(["set", key, "yes" if on else "no"], None, done)

        def download(self):
            self.banner_text.setText("Downloading face models...")
            self.dl.setEnabled(False)

            def done(ok, out):
                self.dl.setEnabled(True)
                self.banner_text.setText("Face models are not installed yet (about 39 MB, one time)."
                                         if not ok else "Models ready.")
                if ok:
                    self.eng = None
                    self.timer.stop()
                    if self.cap is not None:
                        self.cap.release()
                    self.start_camera()
                self.refresh()
            self.run_admin(["fetch-models"], None, done)

        def run_admin(self, args, data, cb):
            p = QtCore.QProcess(self)
            self.proc = p
            p.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.MergedChannels)

            def fin(code, _status):
                out = bytes(p.readAll()).decode(errors="replace").strip()
                self.proc = None
                cb(code == 0, out)
            p.finished.connect(fin)
            p.start("pkexec", [ADMIN, *args])
            if data is not None:
                p.write(json.dumps(data).encode())
            p.closeWriteChannel()
            self.refresh()

        def closeEvent(self, e):
            self.timer.stop()
            if self.cap is not None:
                self.cap.release()
            super().closeEvent(e)

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(argv)
    app.setApplicationName("Madz Face Unlock")
    app.setDesktopFileName("madz-faceunlock")
    w = Win()
    w.show()
    if os.environ.get("MADZ_UI_BUILD") == "1":   # layout tests / previews: build, don't run
        LAST_WINDOW[:] = [w]
        return 0
    return app.exec()


def main(argv: list[str]) -> int:
    if len(argv) > 1 and argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if len(argv) > 1:
        return cli(argv[1])
    return run_gui(argv)
