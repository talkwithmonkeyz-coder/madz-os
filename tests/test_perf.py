#!/usr/bin/env python3
"""Unit tests for Madz Smart Performance (madz-perf, generator, lazy start, warm-up)."""
import importlib.machinery
import json
import os
import subprocess
import sys
import tempfile
import types

R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "includes.chroot")
loader = importlib.machinery.SourceFileLoader("madz_perf", os.path.join(R, "usr/local/bin/madz-perf"))
mp = types.ModuleType("madz_perf")
loader.exec_module(mp)

# tiers
assert mp.tier_for(3900, 4) == "light"
assert mp.tier_for(16000, 2) == "light"
assert mp.tier_for(7800, 4) == "balanced"
assert mp.tier_for(16000, 8) == "full"
assert mp.ai_limits("light")["max_loaded_models"] == 1 and mp.ai_limits("light")["warm"] == "fast"
assert mp.zram_percent("light") == 100 and mp.zram_percent("full") == 50

# GPU classes from real KWin renderer strings
cases = {
    "llvmpipe (LLVM 19.1.7, 256 bits)": "software",
    "Mesa DRI Intel(R) HD Graphics 4000 (IVB GT2)": "weak",
    "Mesa Intel(R) HD Graphics (BYT)": "weak",
    "Mesa Intel(R) UHD Graphics 600 (GLK 2)": "weak",
    "AMD KABINI (DRM 2.50.0 / 6.12.0, LLVM 19.1.7)": "weak",
    "NV106": "weak",
    "Mesa Intel(R) HD Graphics 620 (KBL GT2)": "ok",
    "Mesa Intel(R) HD Graphics 520 (SKL GT2)": "ok",
    "Mesa Intel(R) Iris(R) Xe Graphics (TGL GT2)": "ok",
    "AMD Radeon RX 580 Series (radeonsi, polaris10, ACO)": "ok",
    "NVIDIA GeForce GTX 1050/PCIe/SSE2": "ok",
}
for r, want in cases.items():
    got = mp.gpu_class("Compositing Type: OpenGL\nOpenGL renderer string: " + r + "\n")[0]
    assert got == want, (r, got, want)
assert mp.gpu_class("Compositing Type: QPainter\n")[0] == "software"
assert mp.gpu_class("")[0] == "unknown"
# a capable GPU never loses anything
assert mp.EFFECTS["full"] == {}
assert ("Plugins", "blurEnabled") in mp.EFFECTS["minimal"]

# systemd generator writes Ollama limits for this machine
with tempfile.TemporaryDirectory() as d:
    subprocess.run(["sh", os.path.join(R, "usr/lib/systemd/system-generators/madz-perf-generator"), d], check=True)
    txt = open(os.path.join(d, "ollama.service.d", "60-madz-perf.conf")).read()
    assert "OLLAMA_MAX_LOADED_MODELS=" in txt and "OLLAMA_NUM_PARALLEL=" in txt and "CPUWeight=" in txt
# the static ollama drop-in must not override the per-PC limits (it sorts after 60-...)
static = open(os.path.join(R, "etc/systemd/system/ollama.service.d/madz.conf")).read()
for k in ("OLLAMA_MAX_LOADED_MODELS", "OLLAMA_NUM_PARALLEL", "OLLAMA_KEEP_ALIVE"):
    assert k not in static, k

# zramswap defaults stay managed by madz-perf
assert "madz-perf" in open(os.path.join(R, "etc/default/zramswap")).read()

# madz-lazy really runs the command
out = subprocess.run(["sh", os.path.join(R, "usr/local/bin/madz-lazy"), "0", "echo", "hi"],
                     capture_output=True, text=True, timeout=10).stdout
assert out.strip() == "hi", out

# madz_ai: this PC's profile sits between /etc and the user's own config
sys.path.insert(0, os.path.join(R, "usr/lib/madz"))
import madz_ai  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    pj = os.path.join(d, "perf.json")
    json.dump({"ai": {"keep_alive": "10m"}}, open(pj, "w"))
    madz_ai.PERF_JSON = madz_ai.Path(pj)
    madz_ai.SYSTEM_CONF = madz_ai.Path(os.path.join(R, "etc/madz/madz.conf"))
    madz_ai.USER_CONF = madz_ai.Path(os.path.join(d, "user.conf"))
    assert madz_ai.load_config()["keep_alive"] == "10m"
    open(madz_ai.USER_CONF, "w").write("[ai]\nkeep_alive = 2h\n")
    assert madz_ai.load_config()["keep_alive"] == "2h"
print("madz-perf ok")

# "Hey Madz" voice-activity gate: silence never reaches Vosk, speech does (with pre-roll)
import numpy as np  # noqa: E402
wl = importlib.machinery.SourceFileLoader("madz_wake", os.path.join(R, "usr/local/bin/madz-wake"))
mw = types.ModuleType("madz_wake")
wl.exec_module(mw)
g = mw.WakeGate()
rng = np.random.default_rng(1)
quiet = [(rng.normal(0, 40, 2000)).astype(np.int16).tobytes() for _ in range(80)]
speech = [(np.sin(np.arange(2000) * 0.3) * 3000 + rng.normal(0, 40, 2000)).astype(np.int16).tobytes() for _ in range(8)]
fed = [c for q in quiet for c in g.push(q)]
assert fed == [], "silence must not wake the recogniser"
fed = [c for s in speech for c in g.push(s)]
assert fed[:4] == quiet[-4:] and fed[4:] == speech, "speech + 0.5 s pre-roll must be fed"
tail = [c for q in quiet[:20] for c in g.push(q)]
assert len(tail) == 13 and tail[-1] == b"\0" * 12000, "1.5 s hang-over then closing silence"
assert [c for q in quiet[:10] for c in g.push(q)] == []
print("wake gate ok")
