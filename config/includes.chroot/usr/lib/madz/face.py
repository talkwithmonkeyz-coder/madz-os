"""Madz Face: webcam face unlock for login (SDDM), lock screen and sudo.

Pure OpenCV, no Howdy/dlib: YuNet finds the face, SFace turns it into a
128-number "faceprint", and a login matches when the cosine similarity to an
enrolled faceprint is above the threshold for two frames in a row.

Safety rules:
  * Off until a user enrolls (no faceprint file -> PAM check exits at once).
  * Password always works: the PAM line is `sufficient`, so a failed or
    missing face just falls through to the normal password prompt.
  * Never over SSH/remote (PAM_RHOST / SSH_CONNECTION) and never for other
    services than login, lock screen and sudo.
  * Faceprints live in /var/lib/madz-face/<user>.json, owned by root
    (mode 0640, group = the user's group), written only by the pkexec helper.
"""
from __future__ import annotations

import configparser
import hashlib
import json
import os
import pwd
import re
import time
import urllib.request
from pathlib import Path

CONF = Path("/etc/madz/face.conf")
DATA = Path("/var/lib/madz-face")
MODEL_DIRS = [Path("/usr/share/madz/face/models"), DATA / "models"]
SERVICES = {"sddm": "login", "kde": "lock", "sudo": "sudo"}
ZOO = "https://github.com/opencv/opencv_zoo/raw/main/models"
MODELS = {
    "detector": ("face_detection_yunet_2023mar.onnx",
                 f"{ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
                 "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    "recognizer": ("face_recognition_sface_2021dec.onnx",
                   f"{ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
                   "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
}
DEFAULTS = {
    "login": "yes",       # SDDM login screen
    "lock": "yes",        # KDE lock screen
    "sudo": "yes",        # sudo in a local terminal
    "camera": "auto",     # auto = first /dev/video* that gives frames, or a number/path
    "threshold": "0.42",  # SFace cosine; OpenCV suggests 0.363, we are stricter
    "timeout": "4",       # seconds to look before falling back to the password
}
MAX_SAMPLES = 12
USER_RE = re.compile(r"^[a-z_][a-z0-9_.-]{0,31}$")


# ------------------------------------------------------------------ config
def config() -> dict:
    c = configparser.ConfigParser()
    try:
        c.read(CONF)
    except Exception:
        pass
    sec = c["face"] if c.has_section("face") else {}
    return {k: str(sec.get(k, v)).strip() for k, v in DEFAULTS.items()}


def write_config(values: dict) -> None:
    cur = config()
    for k, v in values.items():
        if k not in DEFAULTS:
            raise ValueError(f"unknown setting {k}")
        if k in ("login", "lock", "sudo") and v not in ("yes", "no"):
            raise ValueError(f"{k} must be yes or no")
        if k in ("threshold", "timeout"):
            f = float(v)
            if k == "threshold" and not 0.30 <= f <= 0.80:
                raise ValueError("threshold must be 0.30-0.80")
            if k == "timeout" and not 1 <= f <= 15:
                raise ValueError("timeout must be 1-15 s")
        if k == "camera" and not re.fullmatch(r"auto|\d{1,2}|/dev/video\d{1,2}", v):
            raise ValueError("camera must be auto, a number or /dev/videoN")
        cur[k] = v
    CONF.parent.mkdir(parents=True, exist_ok=True)
    body = "# Madz Face unlock settings (edit with the Madz Face Unlock app)\n[face]\n"
    body += "".join(f"{k} = {cur[k]}\n" for k in DEFAULTS)
    tmp = CONF.with_suffix(".tmp")
    tmp.write_text(body)
    os.chmod(tmp, 0o644)
    os.replace(tmp, CONF)


def is_yes(v: str) -> bool:
    return str(v).lower() in ("yes", "true", "on", "1")


# ------------------------------------------------------------- enrollment
def valid_user(user: str) -> bool:
    if not user or not USER_RE.match(user):
        return False
    try:
        pwd.getpwnam(user)
        return True
    except KeyError:
        return False


def face_file(user: str) -> Path:
    if not USER_RE.match(user or ""):
        raise ValueError("bad user name")
    return DATA / f"{user}.json"


def load_faceprints(user: str) -> list[list[float]]:
    try:
        d = json.loads(face_file(user).read_text())
        out = [[float(x) for x in s] for s in d.get("samples", [])]
        return [s for s in out if len(s) == 128]
    except Exception:
        return []


def enrolled(user: str) -> bool:
    return bool(load_faceprints(user))


def save_faceprints(user: str, samples: list, uid: int, gid: int) -> int:
    """Root only (called by madz-face-admin). Returns number stored."""
    clean = []
    for s in samples[:MAX_SAMPLES]:
        v = [float(x) for x in s]
        if len(v) != 128 or not all(-100.0 < x < 100.0 for x in v):
            raise ValueError("bad faceprint")
        clean.append(v)
    if not clean:
        raise ValueError("no faceprints")
    DATA.mkdir(mode=0o755, parents=True, exist_ok=True)
    f = face_file(user)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps({"user": user, "uid": uid, "created": int(time.time()),
                               "samples": clean}))
    os.chown(tmp, 0, gid)
    os.chmod(tmp, 0o640)
    os.replace(tmp, f)
    return len(clean)


def remove_faceprints(user: str) -> bool:
    f = face_file(user)
    if f.exists():
        f.unlink()
        return True
    return False


# ------------------------------------------------------------------ models
def model_path(kind: str) -> Path | None:
    name = MODELS[kind][0]
    for d in MODEL_DIRS:
        p = d / name
        if p.is_file() and p.stat().st_size > 1000:
            return p
    return None


def models_ready() -> bool:
    return all(model_path(k) for k in MODELS)


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch_models(dest: Path, log=print) -> bool:
    """Download + verify both ONNX models into dest (root helper / build hook)."""
    dest.mkdir(parents=True, exist_ok=True)
    ok = True
    for kind, (name, url, digest) in MODELS.items():
        out = dest / name
        if out.is_file() and sha256(out) == digest:
            continue
        tmp = dest / (name + ".part")
        try:
            log(f"Downloading {name} ...")
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:
                while chunk := r.read(1 << 16):
                    f.write(chunk)
            if sha256(tmp) != digest:
                raise ValueError("checksum mismatch")
            os.chmod(tmp, 0o644)
            os.replace(tmp, out)
        except Exception as e:
            log(f"{name}: {e}")
            tmp.unlink(missing_ok=True)
            ok = False
    return ok


# ------------------------------------------------------------------ vision
class Engine:
    """YuNet detector + SFace recognizer."""

    def __init__(self):
        import cv2
        self.cv2 = cv2
        det, rec = model_path("detector"), model_path("recognizer")
        if not det or not rec:
            raise RuntimeError("face models missing - open Madz Face Unlock to download them")
        self.det = cv2.FaceDetectorYN.create(str(det), "", (320, 320), 0.85, 0.3, 5000)
        self.rec = cv2.FaceRecognizerSF.create(str(rec), "")

    def faces(self, frame):
        h, w = frame.shape[:2]
        self.det.setInputSize((w, h))
        _, found = self.det.detect(frame)
        if found is None:
            return []
        return sorted(found, key=lambda f: f[2] * f[3], reverse=True)

    def faceprint(self, frame, face=None):
        """128-float list for the biggest face, or None."""
        if face is None:
            fs = self.faces(frame)
            if not fs:
                return None
            face = fs[0]
        aligned = self.rec.alignCrop(frame, face)
        feat = self.rec.feature(aligned)
        return [float(x) for x in feat.flatten()]


def cosine(a, b) -> float:
    na = sum(x * x for x in a) ** 0.5
    nb = sum(x * x for x in b) ** 0.5
    if not na or not nb:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def best_score(fp, enrolled_fps) -> float:
    return max((cosine(fp, e) for e in enrolled_fps), default=0.0)


def open_camera(spec: str = "auto"):
    import cv2
    if spec != "auto":
        srcs = [int(spec) if spec.isdigit() else spec]
    else:
        srcs = sorted((str(p) for p in Path("/dev").glob("video*")),
                      key=lambda s: int(re.sub(r"\D", "", s) or 0)) or [0]
    for src in srcs:
        cap = cv2.VideoCapture(src, cv2.CAP_V4L2) if isinstance(src, str) else cv2.VideoCapture(src)
        if cap.isOpened():
            ok, frame = cap.read()
            if ok and frame is not None and frame.size:
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                return cap
        cap.release()
    return None


def verify(user: str, timeout: float | None = None, threshold: float | None = None,
           frames=None, engine: Engine | None = None) -> tuple[bool, float]:
    """Look for `user` until timeout. `frames` (iterable of images) is for tests.

    Needs two consecutive matching frames, so one lucky frame is not enough.
    """
    cfg = config()
    timeout = float(cfg["timeout"]) if timeout is None else timeout
    threshold = float(cfg["threshold"]) if threshold is None else threshold
    known = load_faceprints(user)
    if not known:
        return False, 0.0
    eng = engine or Engine()
    cap = None
    if frames is None:
        cap = open_camera(cfg["camera"])
        if cap is None:
            return False, 0.0

        def gen():
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                ok, fr = cap.read()
                if ok:
                    yield fr
        frames = gen()
    best, streak = 0.0, 0
    try:
        for fr in frames:
            fp = eng.faceprint(fr)
            s = best_score(fp, known) if fp else 0.0
            best = max(best, s)
            streak = streak + 1 if s >= threshold else 0
            if streak >= 2:
                return True, best
    finally:
        if cap is not None:
            cap.release()
    return False, best


# --------------------------------------------------------------------- PAM
PAM_LINE = "auth\tsufficient\tpam_exec.so quiet /usr/libexec/madz-face-pam"
PAM_FALLBACK = "@include common-auth\n@include common-account\n@include common-password\n@include common-session\n"


def ensure_pam(pamd: Path = Path("/etc/pam.d")) -> list[str]:
    """Root only, idempotent: put the face line right before `@include common-auth`
    for sddm, kde (lock screen) and sudo. Used by the ISO hook and on first
    enrollment (so PCs that got this through Madz Update are wired too)."""
    wired = []
    kde = pamd / "kde"
    if not kde.exists() and pamd.is_dir():
        kde.write_text(PAM_FALLBACK)   # same rules as Debian's "other"
    for svc in SERVICES:
        f = pamd / svc
        try:
            lines = f.read_text().splitlines(keepends=True)
        except OSError:
            continue
        if any("madz-face-pam" in ln for ln in lines):
            wired.append(svc)
            continue
        for i, ln in enumerate(lines):
            if ln.strip() == "@include common-auth":
                lines.insert(i, PAM_LINE + "\n")
                tmp = f.with_name(f.name + ".madz-tmp")
                tmp.write_text("".join(lines))
                os.chmod(tmp, f.stat().st_mode & 0o777)
                os.replace(tmp, f)
                wired.append(svc)
                break
    return wired


def pam_allowed(env: dict) -> tuple[bool, str]:
    """Cheap checks done before any camera/model work."""
    user, service = env.get("PAM_USER", ""), env.get("PAM_SERVICE", "")
    if env.get("PAM_TYPE", "auth") != "auth":
        return False, "not auth"
    key = SERVICES.get(service)
    if not key:
        return False, f"service {service} not handled"
    if env.get("PAM_RHOST") or env.get("SSH_CONNECTION") or env.get("SSH_CLIENT"):
        return False, "remote session"
    if not is_yes(config()[key]):
        return False, f"{key} disabled"
    if not valid_user(user) or user == "root":
        return False, "bad user"
    if not enrolled(user):
        return False, "not enrolled"
    return True, key
