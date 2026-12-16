"""Tests for Madz Face unlock (face.py): config, enrollment storage, PAM gate,
match logic. A fake engine stands in for OpenCV; the real models are exercised
by the `face` CI job (tests/face_e2e.py)."""
import os
import pwd
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "config/includes.chroot"
sys.path.insert(0, str(SRC / "usr/lib/madz"))
import face  # noqa: E402

TMP = Path(tempfile.mkdtemp())
face.CONF = TMP / "face.conf"
face.DATA = TMP / "data"
ME = pwd.getpwuid(os.getuid())


def vec(seed: float) -> list:
    return [seed + i * 0.01 for i in range(128)]


class FakeEngine:
    def __init__(self, table):
        self.table = table

    def faceprint(self, frame, face=None):
        return self.table.get(frame)


class FaceTests(unittest.TestCase):
    def setUp(self):
        face.CONF.unlink(missing_ok=True)
        face.remove_faceprints(ME.pw_name)

    def env(self, **kw):
        e = {"PAM_USER": ME.pw_name, "PAM_SERVICE": "sudo", "PAM_TYPE": "auth"}
        e.update(kw)
        return e

    def enroll(self):
        if os.geteuid() == 0:
            return face.save_faceprints(ME.pw_name, [vec(1), vec(2)], ME.pw_uid, ME.pw_gid)
        orig = os.chown
        os.chown = lambda *a: None   # non-root test run
        try:
            return face.save_faceprints(ME.pw_name, [vec(1), vec(2)], ME.pw_uid, ME.pw_gid)
        finally:
            os.chown = orig

    def test_defaults_and_shipped_conf_match(self):
        shipped = face.CONF
        face.CONF = SRC / "etc/madz/face.conf"
        try:
            self.assertEqual(face.config(), face.DEFAULTS)
        finally:
            face.CONF = shipped

    def test_write_config_validates(self):
        face.write_config({"sudo": "no", "threshold": "0.5"})
        self.assertEqual(face.config()["sudo"], "no")
        self.assertEqual(face.config()["threshold"], "0.5")
        for bad in ({"sudo": "maybe"}, {"threshold": "0.1"}, {"timeout": "99"},
                    {"camera": "/etc/passwd"}, {"evil": "1"}):
            with self.assertRaises(ValueError):
                face.write_config(bad)

    def test_off_until_enrolled(self):
        if ME.pw_name == "root":
            self.skipTest("root is never allowed")
        ok, why = face.pam_allowed(self.env())
        self.assertFalse(ok)
        self.assertEqual(why, "not enrolled")
        self.assertEqual(self.enroll(), 2)
        self.assertTrue(face.pam_allowed(self.env())[0])
        self.assertEqual(oct(face.face_file(ME.pw_name).stat().st_mode & 0o777), "0o640")

    def test_pam_gate_blocks_remote_other_services_and_disabled(self):
        if ME.pw_name == "root":
            self.skipTest("root is never allowed")
        self.enroll()
        self.assertFalse(face.pam_allowed(self.env(PAM_RHOST="10.0.0.5"))[0])
        self.assertFalse(face.pam_allowed(self.env(SSH_CONNECTION="1 2 3 4"))[0])
        self.assertFalse(face.pam_allowed(self.env(PAM_SERVICE="sshd"))[0])
        self.assertFalse(face.pam_allowed(self.env(PAM_SERVICE="passwd"))[0])
        self.assertFalse(face.pam_allowed(self.env(PAM_TYPE="password"))[0])
        self.assertFalse(face.pam_allowed(self.env(PAM_USER="../../etc/x"))[0])
        self.assertTrue(face.pam_allowed(self.env(PAM_SERVICE="sddm"))[0])
        self.assertTrue(face.pam_allowed(self.env(PAM_SERVICE="kde"))[0])
        face.write_config({"lock": "no"})
        self.assertFalse(face.pam_allowed(self.env(PAM_SERVICE="kde"))[0])

    def test_bad_faceprints_rejected(self):
        with self.assertRaises(ValueError):
            face.save_faceprints(ME.pw_name, [[1.0] * 10], ME.pw_uid, ME.pw_gid)
        with self.assertRaises(ValueError):
            face.save_faceprints(ME.pw_name, [], ME.pw_uid, ME.pw_gid)
        with self.assertRaises(ValueError):
            face.face_file("../root")

    def test_verify_needs_two_matching_frames(self):
        self.enroll()
        stranger = [(-1) ** i for i in range(128)]
        eng = FakeEngine({"me": vec(1), "other": stranger, "none": None})
        ok, score = face.verify(ME.pw_name, threshold=0.9, engine=eng,
                                frames=["other", "me", "other", "none", "me"])
        self.assertFalse(ok)                       # never two in a row
        self.assertGreater(score, 0.99)
        ok, _ = face.verify(ME.pw_name, threshold=0.9, engine=eng, frames=["none", "me", "me"])
        self.assertTrue(ok)
        ok, _ = face.verify(ME.pw_name, threshold=0.9, engine=eng, frames=["other"] * 10)
        self.assertFalse(ok)

    def test_ensure_pam(self):
        d = TMP / "pam.d"
        d.mkdir(exist_ok=True)
        sudo = "#%PAM-1.0\nsession required pam_env.so\n@include common-auth\n@include common-account\n"
        sddm = "auth required pam_succeed_if.so user != root quiet_success\n@include common-auth\n-auth optional pam_kwallet5.so\n"
        (d / "sudo").write_text(sudo)
        (d / "sddm").write_text(sddm)
        self.assertEqual(sorted(face.ensure_pam(d)), ["kde", "sddm", "sudo"])
        self.assertEqual(sorted(face.ensure_pam(d)), ["kde", "sddm", "sudo"])  # idempotent
        for svc in ("sudo", "sddm", "kde"):
            lines = (d / svc).read_text().splitlines()
            self.assertEqual(sum("madz-face-pam" in ln for ln in lines), 1, svc)
            i = lines.index(face.PAM_LINE)
            self.assertEqual(lines[i + 1], "@include common-auth", svc)
        self.assertTrue((d / "sddm").read_text().startswith("auth required pam_succeed_if"))
        (d / "other").write_text("no include here\n")
        face.SERVICES["other"] = "sudo"
        try:
            self.assertNotIn("other", face.ensure_pam(d))
        finally:
            del face.SERVICES["other"]

    def test_cosine(self):
        self.assertAlmostEqual(face.cosine([1, 0], [1, 0]), 1.0)
        self.assertAlmostEqual(face.cosine([1, 0], [0, 1]), 0.0)
        self.assertEqual(face.cosine([0, 0], [1, 0]), 0.0)

    def test_pam_files_and_hook(self):
        hook = (SRC.parent / "hooks/live/0180-madz-face.hook.chroot").read_text()
        self.assertIn("face.ensure_pam()", hook)
        self.assertIn("ensure_pam()", (SRC / "usr/libexec/madz-face-admin").read_text())
        self.assertEqual(set(face.SERVICES), {"sddm", "kde", "sudo"})
        for f in ("usr/libexec/madz-face-pam", "usr/libexec/madz-face-admin"):
            self.assertTrue((SRC / f).read_text().startswith("#!/usr/bin/python3 -I\n"), f)
        self.assertIn("PKEXEC_UID", (SRC / "usr/libexec/madz-face-admin").read_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
