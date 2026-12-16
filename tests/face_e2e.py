"""End-to-end check of Madz Face unlock with the real OpenCV models.

  python3 tests/face_e2e.py MODELS_DIR SAME.jpg OTHER.jpg [screenshot.png]

* downloads + sha256-verifies the YuNet/SFace models (face.fetch_models)
* enrolls SAME.jpg (several augmented copies, like the 8-pose enrollment)
* SAME.jpg with other light/scale/angle must unlock, OTHER.jpg must not
* runs the PyQt6 window offscreen with a fake webcam, enrolls + tests through
  the real UI and saves a screenshot
"""
import os
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

SRC = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(SRC / "usr/lib/madz"))
import face  # noqa: E402

models, same_p, other_p = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
shot = sys.argv[4] if len(sys.argv) > 4 else None
TMP = Path(tempfile.mkdtemp())
face.CONF = TMP / "face.conf"
face.DATA = TMP / "data"
face.MODEL_DIRS = [models]
assert face.fetch_models(models), "model download/verify failed"
assert face.models_ready()
eng = face.Engine()
same, other = cv2.imread(same_p), cv2.imread(other_p)
assert same is not None and other is not None


def aug(img, scale=1.0, angle=0.0, light=1.0, flipnoise=0):
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
    out = cv2.warpAffine(img, m, (w, h), borderMode=cv2.BORDER_REFLECT)
    out = cv2.convertScaleAbs(out, alpha=light, beta=0)
    if flipnoise:
        rng = np.random.default_rng(flipnoise)
        out = cv2.add(out, rng.integers(0, 12, out.shape, dtype=np.uint8))
    return cv2.resize(out, (640, 480))


enroll = [aug(same, s, a, l) for s, a, l in
          [(1, 0, 1), (0.9, -6, 1), (1.1, 6, 1), (1, 0, 0.8), (0.95, 3, 1.15)]]
prints = [eng.faceprint(f) for f in enroll]
assert all(prints), "no face found in enrollment frames"
me = "madzuser"
face.DATA.mkdir(parents=True)
(face.DATA / f"{me}.json").write_text(__import__("json").dumps({"samples": prints}))

probe_same = [aug(same, 0.85, 4, 0.7, 1), aug(same, 1.05, -3, 1.25, 2), aug(same, 0.9, 0, 0.9, 3)]
probe_other = [aug(other, 1, 0, 1), aug(other, 0.9, 3, 0.8, 4), aug(other, 1.1, -3, 1.2, 5)]
ok, s1 = face.verify(me, threshold=0.42, engine=eng, frames=probe_same)
print(f"same person:  match={ok} score={s1:.3f}")
assert ok, "enrolled face was not recognised"
bad, s2 = face.verify(me, threshold=0.42, engine=eng, frames=probe_other * 3)
print(f"other person: match={bad} score={s2:.3f}")
assert not bad, "a different face unlocked!"
nob, s3 = face.verify(me, threshold=0.42, engine=eng, frames=[np.zeros((480, 640, 3), np.uint8)] * 5)
assert not nob and s3 == 0.0, "black frames must not unlock"
print("recognition ok")

if shot:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    import face_gui
    from PyQt6 import QtCore, QtWidgets

    class FakeCam:
        def __init__(self, frames):
            self.frames, self.i = frames, 0

        def read(self):
            self.i += 1
            return True, self.frames[self.i % len(self.frames)].copy()

        def release(self):
            pass

    face.open_camera = lambda spec="auto": FakeCam(enroll + probe_same)
    saved = {}

    def drive(app):
        w = [x for x in app.topLevelWidgets() if x.windowTitle() == "Madz Face Unlock"][0]

        def fake_admin(args, data, cb):
            if args[0] == "enroll":
                (face.DATA / f"{face_gui.getpass.getuser()}.json").write_text(
                    __import__("json").dumps(data))
                saved["n"] = len(data["samples"])
            cb(True, "ok")
        w.run_admin = fake_admin
        w.start_enroll()
        steps = {"t": 0}

        def poll():
            steps["t"] += 1
            if w.mode == "idle" and "n" in saved and "tested" not in saved:
                saved["tested"] = True
                w.start_test()
            elif saved.get("tested") and w.mode == "idle":
                saved["status"] = w.status.text()
                w.grab().save(shot)
                app.quit()
            elif steps["t"] > 400:
                saved["status"] = "TIMEOUT " + w.status.text()
                w.grab().save(shot)
                app.quit()
        t = QtCore.QTimer(w)
        t.timeout.connect(poll)
        t.start(50)

    real_exec = QtWidgets.QApplication.exec

    def exec_(self):
        QtCore.QTimer.singleShot(300, lambda: drive(self))
        return real_exec()
    QtWidgets.QApplication.exec = exec_
    face_gui.run_gui(["madz-faceunlock"])
    print("ui:", saved)
    assert saved.get("n") == face_gui.SAMPLES, "UI enrollment did not collect all samples"
    assert "Recognised you" in saved.get("status", ""), "UI test did not recognise the face"
    print("ui ok ->", shot)
print("FACE E2E OK")
