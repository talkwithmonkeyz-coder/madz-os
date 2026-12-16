#!/usr/bin/python3
"""Madz OS updater core: Madz's own apps, themes and configs, straight from GitHub.

Debian packages, Flatpaks and AI models are handled by /usr/local/bin/madz-update.
This module handles the part Debian can't: Madz OS itself (everything under
config/includes.chroot in the repo), plus any new packages added to the
package lists.

  updater.py check [--json]        what's new (no root needed)
  updater.py apply [--ref REF]     install the latest Madz components (root)
  updater.py rollback              undo the last Madz components update (root)
  updater.py set KEY=VALUE         change an [update] setting in madz.conf (root)

Channels (madz.conf [update] channel):
  stable   newest GitHub release (tag v1.2 ...)   default
  rolling  newest commit on the main branch

Config files under /etc are treated like dpkg conffiles: if you changed one, it
is left alone and the new version is saved next to it as <file>.madz-new.
Every apply saves a rollback archive first.
"""
from __future__ import annotations

import configparser
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("MADZ_ROOT", "/"))
CONF = ROOT / "etc/madz/madz.conf"
STATE = ROOT / "var/lib/madz"
COMPONENT = STATE / "component.json"      # what Madz version/commit is installed
MANIFEST = STATE / "managed-files.json"   # sha256 of every file we shipped last time
ROLLBACK = STATE / "rollback"
BUILD_INFO = ROOT / "usr/share/madz/build-info.json"  # written at ISO build time
RELEASE_FILE = ROOT / "etc/madz-release"
API = os.environ.get("MADZ_UPDATE_API", "https://api.github.com")
CODELOAD = os.environ.get("MADZ_UPDATE_CODELOAD", "https://codeload.github.com")
DEFAULT_REPO = "talkwithmonkeyz-coder/madz-os"
UA = {"User-Agent": "madz-update", "Accept": "application/vnd.github+json"}
INCLUDES = "config/includes.chroot/"
PKG_LISTS = "config/package-lists/"
# Paths we never touch, even if the repo ships them.
NEVER = ("etc/fstab", "etc/passwd", "etc/shadow", "etc/group", "etc/hostname",
         "etc/crypttab", "etc/sudoers", "etc/machine-id")
KEEP_ROLLBACKS = 3


# ---------------------------------------------------------------- settings
def settings() -> dict:
    cp = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=("#",))
    try:
        cp.read(CONF)
    except configparser.Error:
        pass
    u = dict(cp.items("update")) if cp.has_section("update") else {}
    return {
        "auto": u.get("auto", "yes").strip().lower() in ("yes", "true", "1", "on"),
        "channel": (u.get("channel") or "stable").strip().lower(),
        "repo": (u.get("repo") or DEFAULT_REPO).strip(),
        "notify": u.get("notify", "yes").strip().lower() in ("yes", "true", "1", "on"),
        "channel_url": (u.get("channel_url") or "").strip(),
    }


ALLOWED_SET = {
    "auto": ("yes", "no"),
    "channel": ("stable", "rolling"),
    "notify": ("yes", "no"),
}


def set_setting(key: str, value: str) -> None:
    """Change one key in [update] of madz.conf, keeping comments and layout."""
    if key not in ALLOWED_SET or value not in ALLOWED_SET[key]:
        raise ValueError(f"{key}={value} not allowed; choose from {ALLOWED_SET}")
    text = CONF.read_text() if CONF.exists() else ""
    lines = text.splitlines()
    out, in_sec, done, seen_sec = [], False, False, False
    for ln in lines:
        s = ln.strip()
        if s.startswith("[") and s.endswith("]"):
            if in_sec and not done:
                out.append(f"{key} = {value}")
                done = True
            in_sec = s == "[update]"
            seen_sec = seen_sec or in_sec
        elif in_sec and re.match(rf"^\s*{re.escape(key)}\s*=", ln):
            if not done:
                out.append(f"{key} = {value}")
                done = True
            continue
        out.append(ln)
    if not done:
        if not seen_sec:
            out += ["", "[update]"]
        out.append(f"{key} = {value}")
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text("\n".join(out) + "\n")


# ---------------------------------------------------------------- versions
def _vt(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:4]) or (0,)


def newer(a: str, b: str) -> bool:
    """True if version a is newer than version b."""
    return _vt(a) > _vt(b)


def _json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def installed() -> dict:
    """{"version": "1.0", "commit": "<sha or ''>"} of the Madz components on disk."""
    comp = _json(COMPONENT)
    if comp.get("version"):
        return comp
    info = _json(BUILD_INFO)
    ver = info.get("version")
    if not ver:
        m = re.search(r'^VERSION_ID="?([^"\n]+)', RELEASE_FILE.read_text() if RELEASE_FILE.exists() else "", re.M)
        ver = m.group(1) if m else "1.0"
    return {"version": ver, "commit": info.get("commit", "")}


def _get(url: str, timeout: int = 20) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def latest(cfg: dict | None = None) -> dict:
    """Ask GitHub what the newest Madz OS is on this machine's channel."""
    cfg = cfg or settings()
    repo = cfg["repo"]
    if cfg["channel"] == "rolling":
        c = json.loads(_get(f"{API}/repos/{repo}/commits/main"))
        msg = (c.get("commit", {}).get("message") or "").strip()
        return {"channel": "rolling", "ref": c["sha"], "commit": c["sha"],
                "version": installed()["version"], "title": msg.splitlines()[0] if msg else "",
                "notes": msg, "url": c.get("html_url", "")}
    r = json.loads(_get(f"{API}/repos/{repo}/releases/latest"))
    tag = r["tag_name"]
    return {"channel": "stable", "ref": tag, "commit": "", "version": tag.lstrip("vV"),
            "title": r.get("name") or tag, "notes": (r.get("body") or "").strip(),
            "url": r.get("html_url", "")}


def madz_available(cur: dict, new: dict) -> bool:
    if new["channel"] == "rolling":
        return bool(new["commit"]) and not new["commit"].startswith(cur.get("commit") or "\0")
    return newer(new["version"], cur["version"])


# ---------------------------------------------------------------- check
def _count(cmd: list[str], pattern: str = r"\S") -> int:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return 0
    return sum(1 for ln in out.splitlines() if re.search(pattern, ln))


def check() -> dict:
    cfg = settings()
    cur = installed()
    res = {"installed": cur, "channel": cfg["channel"], "auto": cfg["auto"], "madz": None,
           "apt": 0, "flatpak": 0, "error": "", "checked": time.strftime("%d %b %H:%M"),
           "reboot_required": (ROOT / "run/reboot-required").exists() or (STATE / "nvidia-reboot").exists(),
           "last_update": _json(STATE / "last-update.json")}
    try:
        new = latest(cfg)
        if madz_available(cur, new):
            res["madz"] = new
    except Exception as e:  # offline, rate-limited, no releases yet...
        res["error"] = f"Madz check failed: {e}"
    if shutil.which("apt"):
        res["apt"] = _count(["apt", "list", "--upgradable"], r"\[upgradable from")
    if shutil.which("flatpak"):
        res["flatpak"] = _count(["flatpak", "remote-ls", "--updates", "--columns=application"])
    res["total"] = (1 if res["madz"] else 0) + res["apt"] + res["flatpak"]
    return res


# ---------------------------------------------------------------- apply
def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _baseline() -> dict:
    """sha256 of every file as we last shipped it (rel path -> sha)."""
    m = _json(MANIFEST)
    if m:
        return m
    return _json(BUILD_INFO).get("files", {})


def _safe(rel: str) -> bool:
    return (rel and not rel.startswith("/") and ".." not in Path(rel).parts
            and not any(rel == n or rel.startswith(n + "/") for n in NEVER))


def fetch(ref: str, repo: str) -> tuple[dict, list[str]]:
    """Download the repo at ref. Returns ({rel_path: (bytes, mode, linktarget)}, packages)."""
    data = _get(f"{CODELOAD}/{repo}/tar.gz/{ref}", timeout=180)
    files: dict = {}
    pkgs: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tf:
        for m in tf.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2:
                continue
            path = parts[1]
            if path.startswith(PKG_LISTS) and path.endswith(".list.chroot") and m.isfile():
                for ln in tf.extractfile(m).read().decode().splitlines():
                    ln = ln.split("#", 1)[0].strip()
                    pkgs += ln.split()
                continue
            if not path.startswith(INCLUDES):
                continue
            rel = path[len(INCLUDES):]
            if not _safe(rel):
                continue
            if m.issym():
                files[rel] = (b"", 0o777, m.linkname)
            elif m.isfile():
                files[rel] = (tf.extractfile(m).read(), m.mode & 0o7777, None)
    if not files:
        raise RuntimeError(f"{ref}: no Madz files found in download")
    return files, pkgs


def plan(files: dict) -> dict:
    """Decide what to do with each file. Pure function of disk state + files."""
    base = _baseline()
    act = {"write": [], "same": [], "keep": [], "remove": []}
    for rel, (data, _mode, link) in sorted(files.items()):
        dst = ROOT / rel
        if link is not None:
            if dst.is_symlink() and os.readlink(dst) == link:
                act["same"].append(rel)
            else:
                act["write"].append(rel)
            continue
        new_sha = hashlib.sha256(data).hexdigest()
        if not dst.exists() and not dst.is_symlink():
            act["write"].append(rel)
            continue
        if dst.is_symlink() or dst.is_dir():
            act["keep"].append(rel)
            continue
        disk = _sha(dst)
        if disk == new_sha:
            act["same"].append(rel)
        elif rel.startswith("etc/") and disk != base.get(rel):
            act["keep"].append(rel)  # user (or firstboot) changed it: don't clobber
        else:
            act["write"].append(rel)
    for rel, old_sha in base.items():
        dst = ROOT / rel
        if rel in files or not _safe(rel) or not rel.startswith("usr/"):
            continue
        if dst.is_file() and not dst.is_symlink() and _sha(dst) == old_sha:
            act["remove"].append(rel)  # we shipped it, nobody touched it, upstream dropped it
    return act


def _backup(paths: list[str], created: list[str], label: str) -> Path:
    ROLLBACK.mkdir(parents=True, exist_ok=True)
    arc = ROLLBACK / f"{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
    with tarfile.open(arc, "w:gz") as tf:
        for rel in paths:
            p = ROOT / rel
            if p.exists() or p.is_symlink():
                tf.add(p, arcname=rel, recursive=False)
        meta = json.dumps({"label": label, "created": created,
                           "component": _json(COMPONENT), "manifest": _json(MANIFEST)}).encode()
        ti = tarfile.TarInfo(".madz-rollback.json")
        ti.size = len(meta)
        tf.addfile(ti, io.BytesIO(meta))
    for old in sorted(ROLLBACK.glob("*.tar.gz"))[:-KEEP_ROLLBACKS]:
        old.unlink(missing_ok=True)
    return arc


def _write(rel: str, data: bytes, mode: int, link: str | None) -> None:
    dst = ROOT / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.madz-tmp")
    if tmp.exists() or tmp.is_symlink():
        tmp.unlink()
    if link is not None:
        os.symlink(link, tmp)
    else:
        tmp.write_bytes(data)
        if rel.startswith("usr/local/bin/") or mode & 0o111:
            mode |= 0o755
        os.chmod(tmp, mode or 0o644)
    os.replace(tmp, dst)


def _set_os_version(old: str, new: str) -> None:
    if not newer(new, old):
        return
    for f in (RELEASE_FILE, ROOT / "usr/lib/os-release", ROOT / "etc/issue"):
        try:
            if f.is_file() and not f.is_symlink():
                f.write_text(f.read_text().replace(f"Madz OS {old}", f"Madz OS {new}")
                             .replace(f'VERSION_ID="{old}"', f'VERSION_ID="{new}"')
                             .replace(f'VERSION="{old}', f'VERSION="{new}'))
        except OSError:
            pass


def _post_install(touched: list[str], pkgs: list[str], log) -> list[str]:
    """Refresh caches and install packages newly added to Madz OS."""
    def run(*cmd):
        if ROOT != Path("/"):
            return
        subprocess.run(list(cmd), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if any(t.startswith(("etc/systemd/", "usr/lib/systemd/")) for t in touched):
        run("systemctl", "daemon-reload")
    if any(t.startswith("usr/lib/madz/") for t in touched):
        run("python3", "-m", "compileall", "-q", "/usr/lib/madz")
    if any(t.startswith("usr/share/applications/") for t in touched):
        run("update-desktop-database", "-q", "/usr/share/applications")
    if any(t.startswith("usr/share/glib-2.0/schemas/") for t in touched):
        run("glib-compile-schemas", "/usr/share/glib-2.0/schemas")
    added: list[str] = []
    if ROOT == Path("/") and pkgs and shutil.which("dpkg-query"):
        missing = []
        for p in dict.fromkeys(pkgs):
            r = subprocess.run(["dpkg-query", "-W", "-f=${Status}", p], capture_output=True, text=True)
            if "install ok installed" not in r.stdout:
                missing.append(p)
        for p in missing:  # one by one: a package missing from Debian must not block the rest
            log(f"  + new package: {p}")
            r = subprocess.run(["apt-get", "-y", "-q", "install", "--no-remove", p],
                               env=dict(os.environ, DEBIAN_FRONTEND="noninteractive"),
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0:
                added.append(p)
    return added


def apply(ref: str | None = None, log=print) -> dict:
    cfg = settings()
    cur = installed()
    target = latest(cfg) if ref is None else {"ref": ref, "commit": ref if re.fullmatch(r"[0-9a-f]{40}", ref) else "",
                                               "version": ref.lstrip("vV") if ref[:1] in "vV" else cur["version"],
                                               "channel": cfg["channel"], "title": ref}
    if ref is None and not madz_available(cur, target):
        log(f"Madz OS {cur['version']} is up to date.")
        return {"changed": False, "from": cur["version"], "to": cur["version"]}
    log(f"Downloading Madz OS {target['title'] or target['ref']} ...")
    files, pkgs = fetch(target["ref"], cfg["repo"])
    act = plan(files)
    log(f"  {len(act['write'])} files to update, {len(act['same'])} unchanged, "
        f"{len(act['keep'])} kept (your edits), {len(act['remove'])} retired")
    created = [r for r in act["write"] if not (ROOT / r).exists() and not (ROOT / r).is_symlink()]
    arc = _backup(act["write"] + act["remove"], created, f"before {target['ref']}")
    for rel in act["write"]:
        _write(rel, *files[rel])
    for rel in act["keep"]:
        data, mode, link = files[rel]
        if link is None and rel.startswith("etc/"):
            _write(rel + ".madz-new", data, mode, None)
            log(f"  kept your {('/' + rel)}; new version saved as {('/' + rel)}.madz-new")
    for rel in act["remove"]:
        (ROOT / rel).unlink(missing_ok=True)
    manifest = {rel: hashlib.sha256(d).hexdigest() for rel, (d, _m, link) in files.items() if link is None}
    STATE.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest))
    _set_os_version(cur["version"], target["version"])
    added = _post_install(act["write"] + act["remove"], pkgs, log)
    comp = {"version": target["version"], "commit": target.get("commit", ""), "ref": target["ref"],
            "channel": target["channel"], "updated": time.strftime("%Y-%m-%d %H:%M")}
    COMPONENT.write_text(json.dumps(comp))
    log(f"Madz OS components: {cur['version']} -> {target['version']} ({target['ref'][:12]}). Undo: sudo madz-update --rollback")
    return {"changed": True, "from": cur["version"], "to": target["version"], "ref": target["ref"],
            "files": len(act["write"]), "kept": act["keep"], "packages": added, "rollback": str(arc)}


def rollback(log=print) -> dict:
    arcs = sorted(ROLLBACK.glob("*.tar.gz"))
    if not arcs:
        raise RuntimeError("No Madz update to undo.")
    arc = arcs[-1]
    with tarfile.open(arc) as tf:
        meta = json.loads(tf.extractfile(".madz-rollback.json").read())
        for m in tf.getmembers():
            if m.name == ".madz-rollback.json" or not _safe(m.name):
                continue
            dst = ROOT / m.name
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            dst.parent.mkdir(parents=True, exist_ok=True)
            if m.issym():
                os.symlink(m.linkname, dst)
            elif m.isfile():
                dst.write_bytes(tf.extractfile(m).read())
                os.chmod(dst, m.mode & 0o7777)
    for rel in meta.get("created", []):
        if _safe(rel):
            (ROOT / rel).unlink(missing_ok=True)
    old_ver = installed()["version"]
    for path, key in ((COMPONENT, "component"), (MANIFEST, "manifest")):
        if meta.get(key):
            path.write_text(json.dumps(meta[key]))
        else:
            path.unlink(missing_ok=True)
    new_ver = installed()["version"]
    if newer(old_ver, new_ver):
        for f in (RELEASE_FILE, ROOT / "usr/lib/os-release", ROOT / "etc/issue"):
            if f.is_file() and not f.is_symlink():
                f.write_text(f.read_text().replace(f"Madz OS {old_ver}", f"Madz OS {new_ver}")
                             .replace(f'VERSION_ID="{old_ver}"', f'VERSION_ID="{new_ver}"')
                             .replace(f'VERSION="{old_ver}', f'VERSION="{new_ver}'))
    arc.unlink()
    log(f"Rolled back Madz OS components ({meta.get('label', '')}).")
    return {"restored": meta.get("label", ""), "version": new_ver}


# ---------------------------------------------------------------- cli
def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "check"
    try:
        if cmd == "check":
            r = check()
            if "--json" in argv:
                print(json.dumps(r))
            else:
                m = r["madz"]
                print(f"Madz OS {r['installed']['version']} ({r['channel']} channel)")
                print(f"  Madz update : {m['version'] + ' - ' + m['title'] if m else 'up to date'}")
                print(f"  Packages    : {r['apt']}\n  Flatpak apps: {r['flatpak']}")
                if r["error"]:
                    print("  " + r["error"])
            return 0
        if cmd == "apply":
            ref = argv[argv.index("--ref") + 1] if "--ref" in argv else None
            r = apply(ref)
            STATE.mkdir(parents=True, exist_ok=True)
            (STATE / "madz-component-result.json").write_text(json.dumps(r))
            return 0
        if cmd == "rollback":
            rollback()
            return 0
        if cmd == "set":
            for kv in argv[2:]:
                k, _, v = kv.partition("=")
                set_setting(k.strip(), v.strip().lower())
                print(f"{k} = {v}")
            return 0
    except Exception as e:
        print(f"!! {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
