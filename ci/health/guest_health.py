#!/usr/bin/env python3
"""Madz OS health check - runs INSIDE the booted live session.

Served by ci/perf/bench.py (--guest ci/health/guest_health.py). Answers the
questions a person asks after using the OS for ten minutes:

  apps     does every app in the Start menu actually open a window? (and how
           fast, and what it printed if it crashed)
  tools    does every Madz command start without a Python traceback?
  ai       is Madz AI usable right now (engine up, model present, a reply)?
  system   failed services, error log, idle CPU hogs, screen/scale setup

Results are POSTed back as JSON; every app window gets a screenshot (/mark).
Only the Python standard library and tools present in every build are used.
"""
import glob
import json
import os
import shlex
import signal
import subprocess
import time
import urllib.request

HOST = os.environ.get("BENCH_HOST", "http://10.0.2.2:8080")
TICK = os.sysconf("SC_CLK_TCK")
R: dict = {"version": 1}
KWIN_OK = True
SKIP_EXEC = ("shutdown", "reboot", "poweroff", "logout", "ksmserver", "loginctl", "systemctl suspend",
             "systemctl hibernate", "lock", "calamares", "install-debian", "sudo ", "pkexec", "madz-persist",
             "madz-update ", "xdg-open http")
SKIP_IDS = ("org.kde.plasma-systemmonitor-kill", "madz-install", "install-madz", "org.kde.kinfocenter.desktop.bak")


def post(path: str, data: bytes = b"") -> None:
    try:
        urllib.request.urlopen(urllib.request.Request(HOST + path, data=data, method="POST"), timeout=10)
    except Exception as e:  # noqa: BLE001
        print("post failed", path, e, flush=True)


def log(msg: str) -> None:
    print(time.strftime("[%H:%M:%S] ") + msg, flush=True)
    post("/log", msg.encode())


def sh(cmd: str, timeout: float = 60) -> str:
    try:
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return (p.stdout + p.stderr)
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


# ------------------------------------------------------------------ KWin windows
SCRIPT = "/tmp/madz-health-wl.js"
CLOSE = "/tmp/madz-health-close.js"


def _kwin_script(path: str, body: str) -> None:
    open(path, "w").write(body)
    name = "madzhealth%d" % int(time.time() * 1000)
    out = sh(f"busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting loadScript ss {path} {name}", 10)
    try:
        sid = out.split()[1]
    except IndexError:
        return
    sh(f"busctl --user call org.kde.KWin /Scripting/Script{sid} org.kde.kwin.Script run", 10)
    time.sleep(0.4)
    sh(f"busctl --user call org.kde.KWin /Scripting org.kde.kwin.Scripting unloadScript s {name}", 10)


def _runner_windows() -> dict:
    """KWin's own KRunner plugin lists every window for the keyword "window"."""
    out = sh("busctl --user --json=short call org.kde.KWin /WindowsRunner org.kde.krunner1 Match s window", 10)
    try:
        data = json.loads(out)["data"][0]
    except (ValueError, KeyError, IndexError, TypeError):
        return {}
    res = {}
    for e in data:
        try:
            wid = str(e[0]).split("_", 1)[-1]
            res[wid] = {"class": str(e[2]), "caption": str(e[1]), "pid": "", "size": ""}
        except (IndexError, TypeError):
            continue
    return res


def windows() -> dict:
    """window id -> info for every normal window (KRunner window list, else a KWin script)."""
    w = _runner_windows()
    if w:
        return w
    return _script_windows()


def _script_windows() -> dict:
    """internalId -> 'resourceClass | caption' for every normal window, via a KWin script."""
    tag = "MADZWIN%d" % int(time.time() * 1000)
    _kwin_script(SCRIPT, """
const ws = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (let i = 0; i < ws.length; i++) { const w = ws[i];
  if (w.normalWindow || w.dialog) print("%s|" + w.internalId + "|" + w.resourceClass + "|" + w.caption + "|" + w.pid
    + "|" + Math.round(w.frameGeometry.width) + "x" + Math.round(w.frameGeometry.height)); }
""" % tag)
    out = sh(f"journalctl --user -b --no-pager -o cat --since=-30s | grep '{tag}|'", 15)
    res = {}
    for line in out.splitlines():
        parts = line.split(tag + "|", 1)[-1].split("|")
        if len(parts) >= 5:
            res[parts[0]] = {"class": parts[1], "caption": parts[2], "pid": parts[3], "size": parts[4]}
    return res


def close_windows(ids: list) -> None:
    if not ids:
        return
    js = ",".join(json.dumps(i) for i in ids)
    _kwin_script(CLOSE, """
const want = [%s];
const ws = workspace.windowList ? workspace.windowList() : workspace.clientList();
for (let i = 0; i < ws.length; i++) { if (want.indexOf(String(ws[i].internalId)) >= 0) ws[i].closeWindow(); }
""" % js)


# ------------------------------------------------------------------ apps
def desktop_entries() -> list:
    dirs = ["/usr/share/applications", "/usr/local/share/applications",
            "/var/lib/flatpak/exports/share/applications", os.path.expanduser("~/.local/share/applications")]
    seen, out = set(), []
    for d in dirs:
        for f in sorted(glob.glob(d + "/*.desktop")):
            base = os.path.basename(f)
            if base in seen:
                continue
            seen.add(base)
            kv, in_main = {}, False
            for line in open(f, errors="replace"):
                line = line.strip()
                if line.startswith("["):
                    in_main = line == "[Desktop Entry]"
                    continue
                if in_main and "=" in line:
                    k, v = line.split("=", 1)
                    kv.setdefault(k.strip(), v.strip())
            if kv.get("Type", "Application") != "Application" or kv.get("NoDisplay") == "true" or kv.get("Hidden") == "true":
                continue
            only = kv.get("OnlyShowIn", "")
            if only and "KDE" not in only:
                continue
            if "KDE" in kv.get("NotShowIn", ""):
                continue
            ex = kv.get("Exec", "")
            if not ex or any(s in ex for s in SKIP_EXEC) or any(s in base for s in SKIP_IDS):
                continue
            out.append({"id": base, "name": kv.get("Name", base), "exec": ex, "terminal": kv.get("Terminal") == "true",
                        "madz": base.startswith("madz") or "/madz" in ex or "madz" in kv.get("Icon", "")})
    return out


def parse_exec(ex: str) -> list:
    try:
        parts = shlex.split(ex)
    except ValueError:
        parts = ex.split()
    return [p for p in parts if not (len(p) == 2 and p.startswith("%"))]


def proc_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return not open(f"/proc/{pid}/stat").read().split(") ")[1].startswith("Z")
    except (OSError, IndexError):
        return False


PROTECT = {"kwin_wayland", "plasmashell", "kded6", "Xwayland", "dbus-daemon", "dbus-broker", "systemd", "pipewire",
           "pipewire-pulse", "wireplumber", "xdg-desktop-portal", "xdg-desktop-por", "xdg-document-portal",
           "xdg-permission-store", "ksmserver", "kactivitymanagerd", "kglobalacceld", "krunner", "python3",
           "busctl", "sh", "bash", "journalctl", "baloo_file", "kaccess", "polkit-kde-authentication-agent-1",
           "org_kde_powerde", "kdeconnectd", "xembedsniproxy", "gmenudbusmenuproxy", "kwalletd6", "at-spi-bus-laun",
           "at-spi2-registr", "gvfsd", "obexd", "kscreen_backend", "xwaylandvideobr", "dconf-service", "madz-wake",
           "madz-widgets", "madz-control", "madz-clip", "sleep", "kioworker", "kiod6", "Isolated Web Co"}


def my_pids() -> set:
    uid = os.getuid()
    out = set()
    for pid in os.listdir("/proc"):
        if pid.isdigit():
            try:
                if os.stat(f"/proc/{pid}").st_uid == uid:
                    out.add(int(pid))
            except OSError:
                pass
    return out


def kill_new(before: set) -> list:
    """Close everything that appeared since `before` (except the desktop session itself)."""
    killed = []
    me = os.getpid()
    for pid in sorted(my_pids() - before):
        if pid == me:
            continue
        try:
            name = open(f"/proc/{pid}/comm").read().strip()
        except OSError:
            continue
        if name in PROTECT:
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            killed.append(name)
        except OSError:
            pass
    time.sleep(1.5)
    for pid in sorted(my_pids() - before):
        try:
            if open(f"/proc/{pid}/comm").read().strip() not in PROTECT and pid != me:
                os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return sorted(set(killed))


def try_app(e: dict, base_ids: set) -> dict:
    before = my_pids()
    try:
        return _try_app(e, base_ids)
    finally:
        kill_new(before)
        time.sleep(1)


def _try_app(e: dict, base_ids: set) -> dict:
    cmd = parse_exec(e["exec"])
    if e["terminal"]:
        cmd = ["konsole", "-e"] + cmd
    errf = f"/tmp/health-{e['id']}.err"
    t0 = time.monotonic()
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=open(errf, "w"), stderr=subprocess.STDOUT,
                             start_new_session=True)
    except OSError as ex:
        return {"id": e["id"], "name": e["name"], "exec": e["exec"], "ok": False, "why": f"cannot start: {ex}"}
    first, new = None, {}
    exit_code = None
    if not KWIN_OK:  # no window list: judge by the process + a screenshot
        time.sleep(10)
        post("/mark?phase=app-" + e["id"].replace(".desktop", "")[:60])
        time.sleep(3.5)
        out = open(errf, errors="replace").read()[-1500:]
        rc = p.poll()
        ok = rc is None or (rc == 0 and "Traceback" not in out)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        return {"id": e["id"], "name": e["name"], "exec": e["exec"], "madz": e["madz"], "ok": ok, "exit": rc,
                "why": "" if ok else f"crashed (exit {rc})", "output_tail": out if not ok or "Traceback" in out else "",
                "detector": "process"}
    while time.monotonic() - t0 < 25:
        time.sleep(1.0)
        w = windows()
        new = {k: v for k, v in w.items() if k not in base_ids}
        if new:
            first = round(time.monotonic() - t0, 1)
            break
        if p.poll() is not None and exit_code is None:
            exit_code = p.returncode
            # launchers that hand off (flatpak run, D-Bus activation, wrappers) exit 0: keep waiting a bit
            if exit_code != 0:
                time.sleep(2)
                w = windows()
                new = {k: v for k, v in w.items() if k not in base_ids}
                if new:
                    first = round(time.monotonic() - t0, 1)
                break
    if new:
        time.sleep(2.5)  # let it paint
        post("/mark?phase=app-" + e["id"].replace(".desktop", "")[:60])
        time.sleep(3.5)
    out = open(errf, errors="replace").read()[-1500:]
    res = {"id": e["id"], "name": e["name"], "exec": e["exec"], "madz": e["madz"], "ok": bool(new),
           "window_s": first, "windows": list(new.values())[:3], "exit": p.poll() if exit_code is None else exit_code,
           "output_tail": out if (not new or "Traceback" in out or "rror" in out) else ""}
    if not new:
        res["why"] = ("crashed (exit %s)" % res["exit"]) if res["exit"] not in (None, 0) else \
            ("no window in 25 s (still running)" if res["exit"] is None else "exited 0 without a window")
    # close everything it opened
    close_windows(list(new.keys()))
    time.sleep(1.0)
    try:
        os.killpg(p.pid, signal.SIGTERM)
    except OSError:
        pass
    time.sleep(0.8)
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    w = windows()
    leftover = [k for k in w if k not in base_ids]
    if leftover:
        close_windows(leftover)
        time.sleep(1.5)
    return res


# ------------------------------------------------------------------ tools / AI / system
def tools_phase() -> list:
    out = []
    skip = {"madz-update", "madz-firstboot", "madz-persist", "madz-update-center", "madz-lazy", "madz-warm",
            "madz-perf", "madz-wake", "madz-clip", "madz-remote", "madz-index"}
    for f in sorted(glob.glob("/usr/local/bin/madz*") + ["/usr/local/bin/jarvis"]):
        b = os.path.basename(f)
        if b in skip or not os.access(f, os.X_OK):
            continue
        t0 = time.monotonic()
        try:
            p = subprocess.run([f, "--help"], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                               start_new_session=True)
            txt, rc = (p.stdout + p.stderr), p.returncode
        except subprocess.TimeoutExpired:
            txt, rc = "TIMEOUT (--help opened something or hung)", None
            sh(f"pkill -f {b}")
        bad = any(s in txt for s in ("Traceback", "ModuleNotFoundError", "command not found", "No such file",
                                     "ImportError", "SyntaxError"))
        out.append({"tool": b, "rc": rc, "ok": not bad, "s": round(time.monotonic() - t0, 1),
                    "tail": txt[-600:] if bad or rc not in (0, None) else ""})
    return out


def ai_phase() -> dict:
    r: dict = {}
    r["ollama_bin"] = sh("command -v ollama; ollama --version 2>&1 | head -2").strip()
    r["ollama_service"] = sh("systemctl is-active ollama; systemctl status ollama --no-pager 2>&1 | tail -8").strip()
    r["tags"] = sh("curl -s --max-time 5 http://127.0.0.1:11434/api/tags").strip()[:800]
    r["madz_status"] = sh("timeout 60 madz status 2>&1 | tail -25", 70).strip()
    t0 = time.monotonic()
    r["jarvis_reply"] = sh("timeout 240 jarvis 'hi, reply in five words' 2>&1 | tail -15", 250).strip()
    r["jarvis_s"] = round(time.monotonic() - t0, 1)
    t0 = time.monotonic()
    r["nexus_plan"] = sh("timeout 120 madz-nexus --plan 'open firefox and set volume 40' 2>&1 | tail -25", 130).strip()
    r["nexus_s"] = round(time.monotonic() - t0, 1)
    t0 = time.monotonic()
    r["nexus_ai_plan"] = sh("timeout 240 madz-nexus --plan 'tell me how much disk space is free and show the biggest "
                            "folder in my home' 2>&1 | tail -25", 250).strip()
    r["nexus_ai_s"] = round(time.monotonic() - t0, 1)
    return r


def cpu_by_proc(seconds: float) -> list:
    def snap():
        d = {}
        for pid in os.listdir("/proc"):
            if pid.isdigit():
                try:
                    raw = open(f"/proc/{pid}/stat").read()
                    name = raw[raw.index("(") + 1: raw.rindex(")")]
                    f = raw[raw.rindex(")") + 2:].split()
                    d[int(pid)] = (name, int(f[11]) + int(f[12]))
                except (OSError, ValueError):
                    pass
        return d
    a = snap()
    time.sleep(seconds)
    b = snap()
    agg: dict = {}
    for pid, (n, t) in b.items():
        agg[n] = agg.get(n, 0) + t - a.get(pid, (n, t))[1]
    rows = sorted(agg.items(), key=lambda kv: kv[1], reverse=True)[:15]
    return [{"name": n, "cpu_pct": round(100 * t / TICK / seconds, 1)} for n, t in rows]


def system_phase() -> dict:
    return {
        "kernel": sh("uname -r").strip(),
        "kernels_installed": sh("ls /boot/vmlinuz-* 2>/dev/null | sed 's@.*/vmlinuz-@@'").strip().splitlines(),
        "initrds_installed": sh("ls /boot/initrd.img-* 2>/dev/null | sed 's@.*/initrd.img-@@'").strip().splitlines(),
        "live_kernels": sh("ls /run/live/medium/live/vmlinuz* /lib/live/mount/medium/live/vmlinuz* 2>/dev/null").strip().splitlines(),
        "live_initrds": sh("ls /run/live/medium/live/initrd* /lib/live/mount/medium/live/initrd* 2>/dev/null").strip().splitlines(),
        "boot_menu_grub": sh("grep -hE 'menuentry|linux .*vmlinuz' /run/live/medium/boot/grub/*.cfg "
                             "/lib/live/mount/medium/boot/grub/*.cfg 2>/dev/null | sed 's/^[[:space:]]*//'").strip().splitlines(),
        "boot_menu_isolinux": sh("grep -hiE 'label|menu label|linux|append.*vmlinuz' /run/live/medium/isolinux/*.cfg "
                                 "/run/live/medium/syslinux/*.cfg 2>/dev/null | sed 's/^[[:space:]]*//' | head -60").strip().splitlines(),
        "failed_system": sh("systemctl --failed --no-legend --plain 2>&1").strip().splitlines(),
        "failed_user": sh("systemctl --user --failed --no-legend --plain 2>&1").strip().splitlines(),
        "errors": sh("journalctl -b -p err --no-pager -o short-monotonic 2>/dev/null | tail -120").strip().splitlines(),
        "user_errors": sh("journalctl --user -b -p warning --no-pager -o cat 2>/dev/null | grep -iE 'error|fail|traceback|qml' "
                          "| sort | uniq -c | sort -rn | head -60").strip().splitlines(),
        "coredumps": sh("coredumpctl list --no-pager 2>/dev/null | tail -30; ls /var/crash 2>/dev/null").strip().splitlines(),
        "screens": sh("kscreen-doctor -o 2>&1 | sed 's/\\x1b\\[[0-9;]*m//g' | head -40").strip().splitlines(),
        "kdeglobals_dpi": sh("grep -rhiE 'forceFontDPI|ScaleFactor|Scale=' ~/.config/kdeglobals ~/.config/kcmfonts "
                             "~/.config/kwinrc /etc/xdg/kdeglobals /etc/xdg/kcmfonts /etc/xdg/kwinrc 2>/dev/null").strip(),
        "mem": sh("free -m").strip().splitlines(),
        "idle_cpu_top": cpu_by_proc(20),
        "user_units": sh("systemctl --user list-units --type=service --state=running --no-legend --plain | head -40")
        .strip().splitlines(),
        "failed_logs": sh("for u in $(systemctl --user --failed --no-legend --plain | awk '{print $1}'); do "
                          "echo \"== $u\"; journalctl --user -u \"$u\" -b -n 15 --no-pager -o cat; done; "
                          "for u in $(systemctl --failed --no-legend --plain | awk '{print $1}'); do "
                          "echo \"== $u\"; journalctl -u \"$u\" -b -n 15 --no-pager -o cat; done", 30)
        .strip().splitlines()[-120:],
        "autostart": sh("ls /etc/xdg/autostart ~/.config/autostart 2>/dev/null").strip().splitlines(),
    }


def main():
    log("health start")
    time.sleep(30)
    R["system_before"] = system_phase()
    log("system info collected")
    post("/partial", json.dumps(R, indent=1).encode())
    # Quick mode: just confirm this boot reached a desktop and report the kernel.
    # Used for the 6.12 fallback-entry boot, where the full app tour is redundant.
    if os.environ.get("MADZ_HEALTH_QUICK") == "1":
        R["desktop_reached"] = bool(windows())
        R["summary"] = {"quick": True, "kernel": R["system_before"].get("kernel"),
                        "desktop_reached": R["desktop_reached"]}
        log("quick boot check: kernel=%s desktop=%s" % (R["system_before"].get("kernel"), R["desktop_reached"]))
        post("/result", json.dumps(R, indent=1).encode())
        return
    entries = desktop_entries()
    log(f"{len(entries)} menu apps to try")
    # self-test the window detector with Konsole
    global KWIN_OK
    b0 = set(windows().keys())
    kp = subprocess.Popen(["konsole"], start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(6)
    seen = {k: v for k, v in windows().items() if k not in b0}
    KWIN_OK = bool(seen)
    R["window_detector"] = {"ok": KWIN_OK, "seen": list(seen.values())}
    log(f"window detector ok={KWIN_OK} {list(seen.values())[:1]}")
    close_windows(list(seen.keys()))
    try:
        os.killpg(kp.pid, signal.SIGKILL)
    except OSError:
        pass
    time.sleep(2)
    base = set(windows().keys())
    R["baseline_windows"] = list(windows().values())
    R["apps"] = []
    for i, e in enumerate(entries):
        r = try_app(e, base)
        R["apps"].append(r)
        log(f"[{i + 1}/{len(entries)}] {'OK ' if r['ok'] else 'BAD'} {e['id']} {r.get('window_s') or r.get('why')}")
        if i % 10 == 9:
            post("/partial", json.dumps(R, indent=1).encode())
        base = set(windows().keys()) | base
    R["tools"] = tools_phase()
    log("tools done: %d bad" % sum(1 for t in R["tools"] if not t["ok"]))
    post("/partial", json.dumps(R, indent=1).encode())
    R["ai"] = ai_phase()
    log("ai done")
    R["system_after"] = system_phase()
    bad = [a for a in R["apps"] if not a["ok"]]
    R["summary"] = {"apps_total": len(R["apps"]), "apps_bad": len(bad),
                    "bad_ids": [a["id"] + ": " + a.get("why", "") for a in bad],
                    "tools_bad": [t["tool"] for t in R["tools"] if not t["ok"]]}
    post("/result", json.dumps(R, indent=1).encode())
    log("health done")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        R["error"] = traceback.format_exc()
        post("/result", json.dumps(R, indent=1).encode())
        log("health crashed: " + R["error"][-300:])
