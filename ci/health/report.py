#!/usr/bin/env python3
"""Turn health result.json files into a short Markdown report.  usage: report.py LABEL=path/result.json ..."""
import json
import sys

for arg in sys.argv[1:]:
    label, path = arg.split("=", 1)
    try:
        R = json.load(open(path))
    except (OSError, ValueError) as e:
        print(f"## {label}\n\nno result ({e})\n")
        continue
    print(f"## {label}\n")
    if R.get("error"):
        print("**guest crashed**\n```\n" + R["error"][-1500:] + "\n```\n")
    apps = R.get("apps", [])
    bad = [a for a in apps if not a.get("ok")]
    print(f"- window detector: {R.get('window_detector', {}).get('ok')}")
    print(f"- apps that opened: {len(apps) - len(bad)}/{len(apps)}")
    tools = R.get("tools", [])
    print(f"- madz tools with errors: {sum(1 for t in tools if not t['ok'])}/{len(tools)}\n")
    if bad:
        print("### Apps that did not open\n\n| app | why | output |\n|---|---|---|")
        for a in bad:
            tail = (a.get("output_tail") or "").strip().replace("\n", " ⏎ ").replace("|", "/")[-300:]
            print(f"| {a['id']} | {a.get('why', '')} | {tail} |")
        print()
    slow = sorted([a for a in apps if a.get("window_s")], key=lambda a: -a["window_s"])[:15]
    if slow:
        print("### Slowest to open\n\n" + "\n".join(f"- {a['id']}: {a['window_s']} s" for a in slow) + "\n")
    tb = [t for t in tools if not t["ok"] or t["rc"] not in (0, None)]
    if tb:
        print("### Tools\n\n| tool | rc | output |\n|---|---|---|")
        for t in tb:
            print(f"| {t['tool']} | {t['rc']} | {(t.get('tail') or '').strip().replace(chr(10), ' ⏎ ').replace('|', '/')[-300:]} |")
        print()
    ai = R.get("ai", {})
    if ai:
        print("### Madz AI\n")
        for k, v in ai.items():
            print(f"**{k}**\n```\n{str(v)[-1200:]}\n```")
        print()
    for key in ("system_before", "system_after"):
        s = R.get(key)
        if not s:
            continue
        print(f"### {key}\n")
        for k in ("failed_system", "failed_user", "failed_logs", "idle_cpu_top", "mem", "screens", "kdeglobals_dpi", "coredumps",
                  "user_errors", "errors"):
            v = s.get(k)
            if isinstance(v, list):
                v = "\n".join(json.dumps(x) if isinstance(x, dict) else str(x) for x in v[-60:])
            print(f"**{k}**\n```\n{v}\n```")
        print()
