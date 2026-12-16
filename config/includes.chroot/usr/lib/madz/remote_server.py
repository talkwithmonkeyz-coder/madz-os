#!/usr/bin/python3
"""Madz Remote - control Madz OS from any phone (Android or iOS) through its web browser.

A tiny, dependency-free HTTP server. It serves a neon mobile dashboard on the LAN, protected
by a token. From the phone you can see live system stats and lock / sleep / power the machine,
change volume and brightness, launch apps, take a screenshot, and send the Madz AI a plain
(Tanglish) request. Works on Android and iOS because it is just a web page - nothing to install.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, "/usr/lib/madz")
try:
    import madz_ai as ai
except Exception:
    ai = None

PORT = 7420
STATE = Path.home() / ".local" / "share" / "madz"
TOKEN_FILE = STATE / "remote.token"


def token() -> str:
    STATE.mkdir(parents=True, exist_ok=True)
    if not TOKEN_FILE.exists():
        TOKEN_FILE.write_text(secrets.token_urlsafe(9))
        TOKEN_FILE.chmod(0o600)
    return TOKEN_FILE.read_text().strip()


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]; s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def run(cmd: list[str], timeout: int = 10) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (p.stdout + p.stderr).strip()
    except Exception as e:
        return f"error: {e}"


def has(c: str) -> bool:
    return shutil.which(c) is not None


def stats() -> dict:
    d: dict = {}
    if ai:
        try:
            d = ai.system_snapshot()
        except Exception:
            pass
    return d


def volume(action: str) -> str:
    if has("wpctl"):
        m = {"up": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%+"],
             "down": ["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "5%-"],
             "mute": ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]}
    elif has("pactl"):
        m = {"up": ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "+5%"],
             "down": ["pactl", "set-sink-volume", "@DEFAULT_SINK@", "-5%"],
             "mute": ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"]}
    else:
        return "no audio control"
    return run(m.get(action, [])) or "ok"


def brightness(action: str) -> str:
    if not has("brightnessctl"):
        return "no brightness control"
    return run(["brightnessctl", "set", "10%+" if action == "up" else "10%-"]) or "ok"


def power(action: str) -> str:
    m = {"lock": ["loginctl", "lock-session"],
         "sleep": ["systemctl", "suspend"],
         "reboot": ["systemctl", "reboot"],
         "shutdown": ["systemctl", "poweroff"],
         "logout": ["loginctl", "terminate-user", os.environ.get("USER", "")]}
    if action not in m:
        return "unknown"
    return run(m[action]) or "ok"


APPS = {
    "Files": "dolphin", "Browser": "firefox-esr", "Terminal": "konsole",
    "Security": "/usr/local/bin/madzhack", "Settings": "systemsettings", "Store": "plasma-discover",
}


def launch(name: str) -> str:
    exe = APPS.get(name)
    if not exe:
        return "unknown app"
    subprocess.Popen(exe.split(), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"launched {name}"


def ai_command(prompt: str, do_run: bool) -> dict:
    if not ai:
        return {"reply": "AI core unavailable"}
    try:
        msgs = [{"role": "system", "content": "Convert the request into ONE safe bash command for Debian/KDE. "
                 "The request may be in Tamil, Tanglish (Tamil in English letters), English or a mix -- understand "
                 "any of them. Output only the command, no explanation, no fences."},
                {"role": "user", "content": prompt}]
        cmd = ai.strip_thinking(ai.chat(msgs, purpose="code")).strip().strip("`")
        cmd = next((l for l in cmd.splitlines() if l.strip()), "")
        out = run(["bash", "-lc", cmd], timeout=30) if (do_run and cmd) else ""
        return {"command": cmd, "output": out}
    except Exception as e:
        return {"reply": f"error: {e}"}


PAGE = r"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name=theme-color content="#0e1017"><title>Madz Remote</title>
<style>
/* Madz Design System 2.0 (Silk) tokens, mirrored from madz_style.py */
:root{--cy:#3d9bff;--mg:#8b5cf6;--bg:#0e1017;--card:rgba(255,255,255,.045);--line:rgba(255,255,255,.08);
--tx:#f3f5fa;--tx2:#a6aec0;--tx3:#6f778a;--ok:#34d399;--bad:#f87171}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:radial-gradient(120% 70% at 0 0,rgba(61,155,255,.14) 0,transparent 55%),
radial-gradient(100% 60% at 100% 0,rgba(139,92,246,.12) 0,transparent 50%),var(--bg);
color:var(--tx);font-family:Inter,-apple-system,Roboto,system-ui,sans-serif;padding:22px 18px 40px;
-webkit-font-smoothing:antialiased}
h1{font-size:28px;letter-spacing:-.5px;margin:4px 0 4px;color:var(--tx);font-weight:700}
.sub{color:var(--tx2);font-size:13px;margin-bottom:18px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:16px;backdrop-filter:blur(20px)}
.stat{font-size:12px;color:var(--tx3);font-weight:600;letter-spacing:.3px}
.stat b{display:block;font-size:22px;color:var(--tx);margin-top:4px;font-weight:600;letter-spacing:-.3px}
.bar{height:6px;border-radius:4px;background:rgba(255,255,255,.08);margin-top:10px;overflow:hidden}
.bar>i{display:block;height:100%;border-radius:4px;background:linear-gradient(90deg,var(--cy),var(--mg))}
button{font:inherit;color:var(--tx);background:var(--card);border:1px solid var(--line);border-radius:16px;
padding:15px 8px;font-weight:600;font-size:14px;transition:transform .12s,background .12s;cursor:pointer}
button:active{transform:scale(.96);background:rgba(61,155,255,.16);border-color:rgba(61,155,255,.45)}
.row{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:10px}
.row.three{grid-template-columns:repeat(3,1fr)}
.sec{margin:26px 0 8px;font-size:11px;color:var(--tx3);letter-spacing:1.4px;font-weight:700}
.danger{color:var(--bad);border-color:rgba(248,113,113,.3);background:rgba(248,113,113,.08)}
.danger:active{border-color:var(--bad)}
input{width:100%;background:rgba(255,255,255,.06);border:1px solid var(--line);border-radius:16px;padding:14px 16px;
color:var(--tx);font:inherit;margin-top:6px;outline:none}
input:focus{border-color:var(--cy)}
#out{white-space:pre-wrap;font-family:'JetBrains Mono',ui-monospace,monospace;font-size:12px;color:var(--tx2);margin-top:10px;
max-height:180px;overflow:auto}
.dot{width:8px;height:8px;border-radius:50%;background:var(--ok);display:inline-block;margin-right:6px}
</style></head><body>
<h1>Madz Remote</h1><div class=sub><span class=dot></span><span id=host>connecting…</span></div>
<div class=grid>
<div class=card><div class=stat>CPU<b id=cpu>–</b><div class=bar><i id=cpub style=width:0></i></div></div></div>
<div class=card><div class=stat>Memory<b id=ram>–</b><div class=bar><i id=ramb style=width:0></i></div></div></div>
<div class=card><div class=stat>Disk<b id=disk>–</b><div class=bar><i id=diskb style=width:0></i></div></div></div>
<div class=card><div class=stat>Battery / Up<b id=bat>–</b></div></div>
</div>
<div class=sec>VOLUME · BRIGHTNESS</div>
<div class="row three">
<button onclick="act('volume','down')">🔉 Vol −</button>
<button onclick="act('volume','mute')">🔇 Mute</button>
<button onclick="act('volume','up')">🔊 Vol +</button>
<button onclick="act('brightness','down')">🔅 −</button>
<button onclick="act('screenshot','')">📷 Shot</button>
<button onclick="act('brightness','up')">🔆 +</button>
</div>
<div class=sec>LAUNCH</div>
<div class=row id=apps></div>
<div class=sec>ASK MADZ AI (Tanglish OK)</div>
<input id=q placeholder="eg. disk space evlo free iruku?" enterkeyhint=go
 onkeydown="if(event.key==='Enter')ai(true)">
<div class=row style="grid-template-columns:1fr 1fr">
<button onclick="ai(false)">Suggest command</button>
<button onclick="ai(true)">Run it</button></div>
<div id=out></div>
<div class=sec>POWER</div>
<div class=row>
<button onclick="act('power','lock')">🔒 Lock</button>
<button onclick="act('power','sleep')">🌙 Sleep</button>
<button class=danger onclick="if(confirm('Reboot?'))act('power','reboot')">↻ Reboot</button>
<button class=danger onclick="if(confirm('Shut down?'))act('power','shutdown')">⏻ Off</button>
</div>
<script>
const T=new URLSearchParams(location.search).get('t')||'';
const api=(p,b)=>fetch(p+(p.includes('?')?'&':'?')+'t='+encodeURIComponent(T),
 b?{method:'POST',body:JSON.stringify(b)}:{}).then(r=>r.json());
const pct=s=>{let m=(s||'').match(/\((\d+)%\)/);return m?+m[1]:0};
async function tick(){try{let d=await api('/api/stats');
 document.getElementById('host').textContent=(d.os||'Madz OS')+' · '+(d.host||'');
 document.getElementById('cpu').textContent=(d.cpu_percent??'–')+'%';
 document.getElementById('cpub').style.width=(d.cpu_percent||0)+'%';
 document.getElementById('ram').textContent=d.ram||'–';
 document.getElementById('ramb').style.width=pct(d.ram)+'%';
 document.getElementById('disk').textContent=d.disk_root||'–';
 document.getElementById('diskb').style.width=pct(d.disk_root)+'%';
 document.getElementById('bat').textContent=(d.battery||('up '+(d.uptime_h||0)+'h'));
}catch(e){document.getElementById('host').textContent='disconnected'}}
function act(k,v){api('/api/'+k+'?v='+v).then(r=>{if(r.output)show(r.output)})}
function show(t){document.getElementById('out').textContent=t}
async function ai(run){let q=document.getElementById('q').value;if(!q)return;
 show('…thinking');let r=await api('/api/ai?run='+(run?1:0),{prompt:q});
 show((r.command?('$ '+r.command+'\\n'):'')+(r.output||r.reply||''))}
const apps=%APPS%;const ap=document.getElementById('apps');
apps.forEach(a=>{let b=document.createElement('button');b.textContent=a;
 b.onclick=()=>api('/api/launch?v='+encodeURIComponent(a));ap.appendChild(b)});
tick();setInterval(tick,3000);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _auth(self, q) -> bool:
        return secrets.compare_digest(q.get("t", [""])[0], token())

    def _send(self, code: int, body: bytes, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode())

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            if not self._auth(q):
                return self._send(403, b"Add ?t=<token> to the URL (see 'madz-remote' on the PC).", "text/plain")
            page = PAGE.replace("%APPS%", json.dumps(list(APPS.keys())))
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        if not self._auth(q):
            return self._json({"error": "forbidden"}, 403)
        if u.path == "/api/stats":
            return self._json(stats())
        v = q.get("v", [""])[0]
        if u.path == "/api/volume":
            return self._json({"output": volume(v)})
        if u.path == "/api/brightness":
            return self._json({"output": brightness(v)})
        if u.path == "/api/power":
            return self._json({"output": power(v)})
        if u.path == "/api/launch":
            return self._json({"output": launch(v)})
        if u.path == "/api/screenshot":
            out = Path.home() / "Pictures"
            out.mkdir(parents=True, exist_ok=True)
            f = out / "madz-remote-shot.png"
            if has("spectacle"):
                run(["spectacle", "-b", "-n", "-o", str(f)], timeout=15)
            return self._json({"output": f"saved {f}"})
        return self._json({"error": "unknown"}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if not self._auth(q):
            return self._json({"error": "forbidden"}, 403)
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = {}
        if u.path == "/api/ai":
            return self._json(ai_command(body.get("prompt", ""), q.get("run", ["0"])[0] == "1"))
        return self._json({"error": "unknown"}, 404)


def main(argv: list[str]) -> int:
    tok = token()
    url = f"http://{lan_ip()}:{PORT}/?t={tok}"
    if argv and argv[0] in ("url", "pair", "qr"):
        print(url)
        if argv[0] in ("pair", "qr") and has("qrencode"):
            subprocess.run(["qrencode", "-t", "ANSIUTF8", url])
        print("\nOpen this on your phone's browser (same Wi-Fi). Android & iOS both work.")
        return 0
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), H)
    print(f"Madz Remote on {url}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
