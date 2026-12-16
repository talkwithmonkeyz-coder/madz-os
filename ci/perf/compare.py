#!/usr/bin/env python3
"""Turn benchmark result.json files into a markdown table.

usage: compare.py LABEL=result.json [LABEL=result.json ...]
"""
import json
import sys


def g(d, *path):
    for p in path:
        if d is None:
            return None
        d = d.get(p) if isinstance(d, dict) else None
    return d


def app(d, name):
    for a in d.get("apps") or []:
        if a.get("cmd", "").split()[0].endswith(name):
            return a.get("ready_s")
    return None


ROWS = [
    ("Desktop (plasmashell) up after boot, s", lambda d: g(d, "boot", "plasmashell_start_s")),
    ("Idle RAM used, MB", lambda d: g(d, "idle", "mem", "used")),
    ("Idle background CPU, %", lambda d: g(d, "idle", "cpu_busy_pct")),
    ("Idle processes", lambda d: g(d, "idle", "nprocs")),
    ("Dolphin ready, s", lambda d: app(d, "dolphin")),
    ("System Settings ready, s", lambda d: app(d, "systemsettings")),
    ("KCalc ready, s", lambda d: app(d, "kcalc")),
    ("Okular ready, s", lambda d: app(d, "okular")),
    ("Firefox ready, s", lambda d: app(d, "firefox-esr")),
    ("LibreOffice Writer ready, s", lambda d: app(d, "libreoffice")),
    ("Madz Hub ready, s", lambda d: app(d, "madz-hub")),
    ("RAM used with 7 apps open, MB", lambda d: g(d, "apps_open", "mem", "used")),
    ("Desktop reply while apps open, median ms (KWin)", lambda d: g(d, "apps_open", "responsiveness", "kwin", "median")),
    ("Desktop reply while apps open, worst ms (KWin)", lambda d: g(d, "apps_open", "responsiveness", "kwin", "max")),
    ("Panel reply while apps open, worst ms (plasmashell)",
     lambda d: g(d, "apps_open", "responsiveness", "plasmashell", "max")),
    ("Memory hog: extra RAM an app could take before the guard stepped in, MB",
     lambda d: g(d, "pressure", "hog_peak_mb")),
    ("Memory hog: peak compressed swap used, MB", lambda d: g(d, "pressure", "peak_swap_mb")),
    ("Memory hog: time stalled on RAM (full), s", lambda d: g(d, "pressure", "mem_stall_full_s")),
    ("Memory hog: time stalled on RAM (some), s", lambda d: g(d, "pressure", "mem_stall_some_s")),
    ("Memory hog: worst KWin reply, ms", lambda d: g(d, "pressure", "responsiveness", "kwin", "max")),
    ("Memory hog: worst panel reply, ms", lambda d: g(d, "pressure", "responsiveness", "plasmashell", "max")),
    ("Memory hog: KWin replies slower than 250 ms",
     lambda d: g(d, "pressure", "responsiveness", "kwin", "over_250ms")),
    ("Memory hog: worst scheduling delay, ms", lambda d: g(d, "pressure", "responsiveness", "sched_delay", "max")),
    ("Memory hog: desktop survived", lambda d: all((g(d, "pressure", "desktop_alive") or {"x": False}).values())),
    ("Memory hog: processes killed", lambda d: ", ".join(g(d, "pressure", "processes_gone") or []) or "none"),
    ("After hog: RAM used, MB", lambda d: g(d, "recovery", "mem", "used")),
]


def main():
    cols = []
    for arg in sys.argv[1:]:
        label, path = arg.split("=", 1)
        try:
            cols.append((label, json.load(open(path))))
        except (OSError, ValueError):
            cols.append((label, {}))
    print("| Metric | " + " | ".join(c[0] for c in cols) + " |")
    print("|---|" + "---|" * len(cols))
    for name, fn in ROWS:
        vals = []
        for _l, d in cols:
            try:
                v = fn(d)
            except Exception:  # noqa: BLE001
                v = None
            vals.append("n/a" if v is None else str(v))
        print(f"| {name} | " + " | ".join(vals) + " |")
    for label, d in cols:
        if d.get("sweep"):
            print(f"\n### {label}: tuning sweep (same VM, caches dropped before each)\n")
            print("| Config | Dolphin | KCalc | Okular | Writer | Hub | Firefox | RAM w/ apps | hog MB | stall full s | worst KWin ms | KWin >250ms | worst panel ms | killed |")
            print("|---|" + "---|" * 13)
            for sw in d["sweep"]:
                dd = {"apps": sw["apps"]}
                pr = sw["pressure"]
                rs = pr.get("responsiveness") or {}
                print(f"| {sw['config']['name']} | {app(dd, 'dolphin')} | {app(dd, 'kcalc')} | {app(dd, 'okular')} | "
                      f"{app(dd, 'libreoffice')} | {app(dd, 'madz-hub')} | {app(dd, 'firefox-esr')} | "
                      f"{g(sw, 'apps_open', 'mem', 'used')} | {pr.get('hog_peak_mb')} | {pr.get('mem_stall_full_s')} | "
                      f"{g(rs, 'kwin', 'max')} | {g(rs, 'kwin', 'over_250ms')} | {g(rs, 'plasmashell', 'max')} | "
                      f"{', '.join(pr.get('processes_gone') or []) or 'none'} |")
            print(f"\nsudo in guest: {d.get('sweep_sudo')}")
        print(f"\n<details><summary>{label}: top memory users at idle</summary>\n")
        for r in (g(d, "idle", "top_pss") or [])[:15]:
            print(f"- {r['name']} x{r['count']}: {r['pss_mb']} MB, {r['cpu_s']} s CPU")
        print("\n</details>")


if __name__ == "__main__":
    main()
