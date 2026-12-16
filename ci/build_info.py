#!/usr/bin/env python3
"""Write usr/share/madz/build-info.json into the ISO: version, commit, file hashes.

madz-update uses it to know which Madz OS it is running and which /etc files
are still exactly as shipped (safe to update) vs. changed by the user (kept).
Runs from auto/build, so it covers both CI and local builds.
"""
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

repo = Path(__file__).resolve().parent.parent
inc = repo / "config/includes.chroot"
out = inc / "usr/share/madz/build-info.json"

m = re.search(r'VERSION_ID="([^"]+)"', (repo / "config/hooks/live/0100-madz-branding.hook.chroot").read_text())
commit = os.environ.get("GITHUB_SHA", "")
if not commit:
    try:
        commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                                capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
files = {}
for p in sorted(inc.rglob("*")):
    if p.is_file() and not p.is_symlink() and p != out and "__pycache__" not in p.parts:
        files[str(p.relative_to(inc))] = hashlib.sha256(p.read_bytes()).hexdigest()
info = {"version": m.group(1) if m else "1.0", "commit": commit,
        "built": time.strftime("%Y-%m-%d"), "files": files}
out.write_text(json.dumps(info))
print(f"build-info: Madz OS {info['version']} {commit[:12]} ({len(files)} files)")
