#!/usr/bin/env python3
"""Madz OS performance benchmark - runs INSIDE the booted live session.

The CI host (ci/perf/bench.py) serves this file and collects the JSON it posts
back. It measures the things a person feels on a low-end PC:

  boot      how long until the desktop is up (systemd + plasmashell start)
  idle      RAM used, background CPU and the biggest processes after login
  apps      cold start time of everyday apps while the desktop stays responsive
  pressure  a memory hog pushes the 4 GB machine into swap: does the desktop
            freeze (KWin / plasmashell D-Bus reply time), what gets killed

Only the Python standard library and tools in every Madz OS build are used, so
the same script measures the old ISO and the new one.
"""
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
import urllib.request

HOST = os.environ.get("BENCH_HOST", "http://10.0.2.2:8080")
TICK = os.sysconf("SC_CLK_TCK")
R: dict = {"version": 2}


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
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout
    except Exception as e:  # noqa: BLE001
        return f"ERR {e}"


def uptime() -> float:
    return float(open("/proc/uptime").read().split()[0])


def meminfo() -> dict:
    out = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":", 1)
        out[k] = int(v.split()[0]) // 1024  # MiB
    return out


def mem_summary() -> dict:
    m = meminfo()
    return {"total": m["MemTotal"], "used": m["MemTotal"] - m["MemAvailable"], "available": m["MemAvailable"],
            "cache": m.get("Cached", 0), "swap_used": m["SwapTotal"] - m["SwapFree"], "swap_total": m["SwapTotal"]}


def psi(kind: str) -> dict:
    out = {}
    try:
        for line in open(f"/proc/pressure/{kind}"):
            parts = line.split()
            out[parts[0]] = {k: float(v) for k, v in (p.split("=") for p in parts[1:])}
    except OSError:
        pass
    return out


def cpu_times() -> tuple[int, int]:
    f = [int(x) for x in open("/proc/stat").readline().split()[1:]]
    idle = f[3] + f[4]
    return sum(f), idle


def procs() -> dict:
    """pid -> (name, cpu_ticks, start_s, pss_mib)"""
    out = {}
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            raw = open(f"/proc/{pid}/stat").read()
            name = raw[raw.index("(") + 1: raw.rindex(")")]
            f = raw[raw.rindex(")") + 2:].split()
            ticks = int(f[11]) + int(f[12])
            start = int(f[19]) / TICK
            pss = 0
            try:
                for line in open(f"/proc/{pid}/smaps_rollup"):
                    if line.startswith("Pss:"):
                        pss = int(line.split()[1]) // 1024
                        break
            except OSError:
                pass
            out[int(pid)] = (name, ticks, start, pss)
        except (OSError, ValueError, IndexError):
            continue
    return out


def top_by(ps: dict, idx: int, n: int = 15) -> list:
    agg: dict = {}
    for name, ticks, _s, pss in ps.values():
        a = agg.setdefault(name, [0, 0, 0])
        a[0] += ticks
        a[1] += pss
        a[2] += 1
    key = 0 if idx == 1 else 1
    rows = sorted(agg.items(), key=lambda kv: kv[1][key], reverse=True)[:n]
    return [{"name": k, "cpu_s": round(v[0] / TICK, 1), "pss_mb": v[1], "count": v[2]} for k, v in rows]


def first_start(ps: dict, name: str):
    starts = [s for (n, _t, s, _p) in ps.values() if n == name]
    return round(min(starts), 1) if starts else None


# ------------------------------------------------------------- responsiveness probe
class Probe(threading.Thread):
    """Every 0.5 s: ask KWin and plasmashell a question over D-Bus (answered on
    their main thread) and measure our own scheduling delay. A slow or missing
    answer is exactly what a person sees as lag / a hung desktop."""

    CALLS = {
        "kwin": "busctl --user --timeout=10 get-property org.kde.KWin /VirtualDesktopManager "
                "org.kde.KWin.VirtualDesktopManager count",
        "plasmashell": "busctl --user --timeout=10 get-property org.kde.plasmashell /PlasmaShell "
                       "org.kde.PlasmaShell editMode",
    }

    def __init__(self):
        super().__init__(daemon=True)
        self.samples: dict = {k: [] for k in self.CALLS}
        self.sched: list = []
        self.fail: dict = {k: 0 for k in self.CALLS}
        self.stop_ev = threading.Event()

    def run(self):
        while not self.stop_ev.is_set():
            for k, c in self.CALLS.items():
                t = time.monotonic()
                ok = subprocess.run(c, shell=True, capture_output=True, timeout=15).returncode == 0
                dt = (time.monotonic() - t) * 1000
                if ok:
                    self.samples[k].append(dt)
                else:
                    self.fail[k] += 1
            t = time.monotonic()
            time.sleep(0.5)
            self.sched.append((time.monotonic() - t - 0.5) * 1000)

    def reset(self):
        self.samples = {k: [] for k in self.CALLS}
        self.sched = []
        self.fail = {k: 0 for k in self.CALLS}

    def report(self) -> dict:
        def st(xs):
            if not xs:
                return None
            xs = sorted(xs)
            return {"n": len(xs), "median": round(statistics.median(xs), 1),
                    "p95": round(xs[int(len(xs) * 0.95) - 1 if len(xs) > 1 else 0], 1), "max": round(xs[-1], 1),
                    "over_250ms": sum(1 for x in xs if x > 250)}
        out = {k: st(v) for k, v in self.samples.items()}
        out["sched_delay"] = st(self.sched)
        out["failed"] = dict(self.fail)
        return out


def cpu_busy(seconds: float) -> float:
    a_tot, a_idle = cpu_times()
    time.sleep(seconds)
    b_tot, b_idle = cpu_times()
    return round(100 * (1 - (b_idle - a_idle) / max(1, b_tot - a_tot)), 1)


def tree_ticks(root: int) -> int:
    kids: dict = {}
    tot = 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            raw = open(f"/proc/{pid}/stat").read()
            f = raw[raw.rindex(")") + 2:].split()
            kids.setdefault(int(f[1]), []).append((int(pid), int(f[11]) + int(f[12])))
        except (OSError, ValueError):
            continue
    stack = [root]
    try:
        raw = open(f"/proc/{root}/stat").read()
        f = raw[raw.rindex(")") + 2:].split()
        tot += int(f[11]) + int(f[12])
    except (OSError, ValueError):
        pass
    while stack:
        for pid, t in kids.get(stack.pop(), []):
            tot += t
            stack.append(pid)
    return tot


def launch(cmd: list) -> dict:
    """Cold-start an app; 'ready' = its process tree stops using CPU for 1.5 s."""
    t0 = time.monotonic()
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    last, quiet_since, ready = -1, None, None
    while time.monotonic() - t0 < 90:
        time.sleep(0.25)
        t = tree_ticks(p.pid)
        now = time.monotonic()
        if t == last and now - t0 > 0.5:
            quiet_since = quiet_since or now
            if now - quiet_since >= 1.5:
                ready = quiet_since - t0
                break
        else:
            quiet_since = None
        last = t
    return {"pid": p.pid, "cmd": " ".join(cmd), "ready_s": round(ready, 2) if ready is not None else None,
            "cpu_s": round(tree_ticks(p.pid) / TICK, 2), "alive": p.poll() is None}


HOG = r"""
import os, sys, time
step = 64 << 20
pool = os.urandom(4 << 20)
blocks = []
target = int(sys.argv[1]) << 20
t0 = time.time()
while sum(len(b) for b in blocks) < target and time.time() - t0 < 70:
    b = bytearray(step)
    mv = memoryview(b)
    off = 0
    for i in range(0, step, 4096):      # ~1/4 of each page random -> compresses ~3-4x like real app memory
        mv[i:i + 1024] = pool[off:off + 1024]
        off = (off + 1024) % (len(pool) - 1024)
    blocks.append(b)
    time.sleep(0.15)
print("hog-allocated", sum(len(b) for b in blocks) >> 20, flush=True)
time.sleep(20)
"""


APPS = [["dolphin"], ["systemsettings"], ["kcalc"], ["okular"], ["firefox-esr", "about:blank"],
        ["libreoffice", "--writer"], ["/usr/local/bin/madz-hub"]]


def apps_phase(probe):
    probe.reset()
    out, started = [], []
    for cmd in APPS:
        if not any(os.access(os.path.join(d, cmd[0].split("/")[-1]), os.X_OK)
                   for d in os.environ.get("PATH", "/usr/bin").split(":") + ["/usr/local/bin"]):
            out.append({"cmd": " ".join(cmd), "missing": True})
            continue
        r = launch(cmd)
        started.append(r.pop("pid"))
        out.append(r)
        log(f"app {r['cmd']}: ready {r['ready_s']}s")
        time.sleep(2)
    opened = {"mem": mem_summary(), "psi_mem": psi("memory"), "psi_cpu": psi("cpu"), "psi_io": psi("io"),
              "responsiveness": probe.report(), "top_pss": top_by(procs(), 3, 20)}
    log(f"apps open: used={opened['mem']['used']}MB swap={opened['mem']['swap_used']}MB")
    return out, opened, started


def close_apps(pids):
    import signal
    for pid in pids:
        try:
            os.killpg(pid, signal.SIGTERM)
        except OSError:
            pass
    sh("pkill -x firefox-esr; pkill -x soffice.bin; pkill -x dolphin; pkill -x systemsettings; pkill -x kcalc; "
       "pkill -x okular; pkill -f madz-hub")
    time.sleep(6)


def apply_config(cfg):
    cmds = []
    for k, v in cfg.get("sysctl", {}).items():
        cmds.append(f"sysctl -q -w {k}={v}")
    for path, v in cfg.get("sysfs", {}).items():
        cmds.append(f"echo {v} > {path}")
    if "zram_pct" in cfg:
        cmds.append(f"sed -i 's/^PERCENT=.*/PERCENT={cfg['zram_pct']}/' /etc/default/zramswap")
        cmds.append("systemctl restart zramswap")
    res = []
    for c in cmds:
        rc = subprocess.run(["sudo", "-n", "sh", "-c", c], capture_output=True, text=True, timeout=120)
        res.append({"cmd": c, "rc": rc.returncode, "err": rc.stderr.strip()[:200]})
    if "earlyoom" in cfg:
        body = 'EARLYOOM_ARGS="' + cfg["earlyoom"] + '"\n'
        rc = subprocess.run(["sudo", "-n", "tee", "/etc/default/earlyoom"], input=body, capture_output=True, text=True)
        rc2 = subprocess.run(["sudo", "-n", "systemctl", "restart", "earlyoom"], capture_output=True, text=True)
        res.append({"cmd": "earlyoom", "rc": rc.returncode or rc2.returncode, "err": (rc.stderr + rc2.stderr)[:200]})
    res.append({"swaps": sh("cat /proc/swaps").strip().splitlines()[1:], "swappiness": sh("cat /proc/sys/vm/swappiness").strip(),
                "earlyoom": sh("cat /etc/default/earlyoom").strip()})
    return res


def pressure_phase(probe):
    probe.reset()
    before = {n for (n, *_r) in procs().values()}
    m0 = meminfo()
    psi0 = psi("memory")
    target = int(m0["MemTotal"] * 0.9)   # push the box hard: ~3.6 GB on top of everything open
    t0 = time.monotonic()
    hog = subprocess.Popen([sys.executable, "-c", HOG, str(target)], stdout=subprocess.PIPE, text=True)
    peak_swap, min_avail, hog_peak = 0, 10 ** 9, 0
    while hog.poll() is None and time.monotonic() - t0 < 120:
        try:
            st = dict(ln.split(":", 1) for ln in open(f"/proc/{hog.pid}/status"))
            hog_peak = max(hog_peak, (int(st["VmRSS"].split()[0]) + int(st.get("VmSwap", "0 kB").split()[0])) // 1024)
        except (OSError, KeyError, ValueError):
            pass
        mm = meminfo()
        peak_swap = max(peak_swap, mm["SwapTotal"] - mm["SwapFree"])
        min_avail = min(min_avail, mm["MemAvailable"])
        time.sleep(0.5)
    if hog.poll() is None:
        hog.kill()
    out = hog.stdout.read() if hog.stdout else ""
    dur = time.monotonic() - t0
    psi1 = psi("memory")
    after = {n for (n, *_r) in procs().values()}
    killed = sorted(n for n in before - after if not n.startswith(("kworker", "python", "busctl", "sh")))

    def stall(a, b, kind):
        try:
            return round((b[kind]["total"] - a[kind]["total"]) / 1e6, 2)
        except KeyError:
            return None
    res = {
        "hog_target_mb": target, "hog_output": out.strip(), "hog_exit": hog.returncode,
        "duration_s": round(dur, 1), "hog_peak_mb": hog_peak, "peak_swap_mb": peak_swap, "min_available_mb": min_avail,
        "mem_stall_some_s": stall(psi0, psi1, "some"), "mem_stall_full_s": stall(psi0, psi1, "full"),
        "processes_gone": killed, "responsiveness": probe.report(),
        "desktop_alive": {"kwin_wayland": "kwin_wayland" in after, "plasmashell": "plasmashell" in after},
    }
    log(f"pressure: {dur:.0f}s hog={hog_peak}MB stall_full={res['mem_stall_full_s']}s killed={killed}")
    return res


def main():
    log("bench start")
    t_start = uptime()
    ps = procs()
    R["boot"] = {
        "bench_started_at_uptime": round(t_start, 1),
        "systemd_analyze": sh("systemd-analyze time 2>&1").strip(),
        "blame": sh("systemd-analyze blame 2>/dev/null | head -20").strip().splitlines(),
        "kwin_start_s": first_start(ps, "kwin_wayland"),
        "plasmashell_start_s": first_start(ps, "plasmashell"),
        "kernel": os.uname().release,
        "cmdline": open("/proc/cmdline").read().strip(),
    }
    m = re.search(r"graphical\.target reached after ([\d.]+)(min|s)?", R["boot"]["systemd_analyze"])
    R["env"] = {
        "cpus": os.cpu_count(),
        "renderer": sh("grep -h . /sys/class/drm/card*/device/driver/module/drivers 2>/dev/null; "
                       "ls /sys/class/drm").split(),
        "zram": sh("cat /proc/swaps").strip().splitlines(),
        "swappiness": sh("cat /proc/sys/vm/swappiness").strip(),
        "lru_gen": sh("cat /sys/kernel/mm/lru_gen/enabled /sys/kernel/mm/lru_gen/min_ttl_ms 2>/dev/null").split(),
        "thp": sh("cat /sys/kernel/mm/transparent_hugepage/enabled").strip(),
        "schedulers": sh("grep -H . /sys/block/*/queue/scheduler 2>/dev/null").strip().splitlines(),
        "madz_perf": sh("madz-perf status 2>&1 | head -30").strip().splitlines(),
    }
    log("boot info collected")

    probe = Probe()
    probe.start()
    # ---------------------------------------------------------------- idle desktop
    time.sleep(40)
    probe.reset()
    busy = cpu_busy(30)
    ps = procs()
    R["idle"] = {"cpu_busy_pct": busy, "mem": mem_summary(), "psi_mem": psi("memory"), "psi_cpu": psi("cpu"),
                 "psi_io": psi("io"), "nprocs": len(ps), "top_pss": top_by(ps, 3, 20), "top_cpu": top_by(ps, 1, 15),
                 "responsiveness": probe.report(), "loadavg": open("/proc/loadavg").read().split()[:3]}
    log(f"idle: used={R['idle']['mem']['used']}MB cpu={busy}%")
    post("/mark?phase=idle")

    # ---------------------------------------------------------------- app cold starts
    R["apps"], R["apps_open"], procs_started = apps_phase(probe)
    post("/mark?phase=apps-open")
    time.sleep(6)
    # ---------------------------------------------------------------- memory pressure
    R["pressure"] = pressure_phase(probe)
    time.sleep(8)
    probe.reset()
    busy = cpu_busy(10)
    R["recovery"] = {"cpu_busy_pct": busy, "mem": mem_summary(), "responsiveness": probe.report()}
    # ---------------------------------------------------------------- tuning sweep (optional)
    try:
        sweep = json.load(urllib.request.urlopen(HOST + "/sweep", timeout=10))
    except Exception:  # noqa: BLE001
        sweep = []
    if sweep:
        R["sweep_sudo"] = subprocess.run("sudo -n true", shell=True).returncode == 0
        R["sweep"] = []
        for cfg in sweep:
            close_apps(procs_started)
            log(f"sweep config {cfg['name']}")
            applied = apply_config(cfg)
            time.sleep(10)
            sh("sync; sudo -n sh -c 'echo 3 > /proc/sys/vm/drop_caches'")
            time.sleep(5)
            apps, apps_open, procs_started = apps_phase(probe)
            time.sleep(6)
            pr = pressure_phase(probe)
            R["sweep"].append({"config": cfg, "applied": applied, "apps": apps, "apps_open": apps_open,
                               "pressure": pr})
            post("/partial", json.dumps(R, indent=1).encode())
            time.sleep(8)
    probe.stop_ev.set()
    post("/result", json.dumps(R, indent=1).encode())
    log("bench done")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        import traceback
        R["error"] = traceback.format_exc()
        post("/result", json.dumps(R, indent=1).encode())
        log(f"bench crashed: {e}")
