"""Madz Pet link: lets any Madz AI part make Madzu (the 3D desktop robot) act.

Madzu is the face of Madz AI. NEXUS, the voice assistant, Spotlight and the
Madz AI HUD call `react()` while they work, and the pet plays the matching
animation and shows a speech bubble:

    react("think")                       # working on it...
    react("point", "Opening Firefox")    # doing something on the PC
    react("happy", "Done boss!")         # finished
    react("surprised", "That failed")    # error

Messages go over a local Unix socket as one JSON line. If the pet is not
running, nothing happens and nothing blocks (a 0.2 s timeout at most).
"""
from __future__ import annotations

import json
import os
import socket

# Animations Madzu has (madzu.json "clips"). Anything else is ignored by the pet.
ACTS = ("hi", "think", "point", "happy", "excited", "surprised", "wink", "dance",
        "talk", "sleep", "jump", "fly", "idle")


def socket_path() -> str:
    run = os.environ.get("XDG_RUNTIME_DIR") or f"/tmp/madz-{os.getuid()}"
    return os.path.join(run, "madz-pet.sock")


def react(act: str | None = None, say: str = "", secs: float = 3.0) -> bool:
    """Ask Madzu to play `act` (and say `say`). Returns True if the pet got it."""
    msg = {"act": act if act in ACTS else None, "say": (say or "")[:160], "secs": float(secs)}
    if not msg["act"] and not msg["say"]:
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(0.2)
            s.connect(socket_path())
            s.sendall((json.dumps(msg, ensure_ascii=False) + "\n").encode())
        return True
    except OSError:
        return False


# NEXUS tool -> what Madzu does while that step runs
STEP_ACTS = {
    "app.open": "point", "app.close": "point", "folder.open": "point", "file.open": "point",
    "file.find": "think", "file.trash": "point", "folder.create": "point",
    "web.open": "point", "web.search": "think", "screen.ask": "think", "system.status": "think",
    "media": "dance", "volume": "point", "brightness": "point", "bluetooth": "point", "wifi": "point",
    "theme": "wink", "timer": "point", "notify": "wink", "power": "surprised", "shell": "point",
}


def act_for_step(tool: str) -> str:
    return STEP_ACTS.get(tool, "point")


def step(tool: str, say: str = "") -> bool:
    """A NEXUS step is running: act it out (point at the app, dance for music...)."""
    return react(act_for_step(tool), say, 2.5)


def outcome(ok: bool, reply: str = "") -> bool:
    """Finish a task: happy face (or surprised on failure) with the answer in a bubble."""
    secs = max(3.0, min(9.0, len(reply or "") / 14))
    return react("happy" if ok else "surprised", reply, secs)
