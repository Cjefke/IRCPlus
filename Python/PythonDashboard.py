#!/usr/bin/env python3
"""
Simple multi-bot dashboard for Python IRC bots.
Scans for running .py bots and their status files.
Extracts server/channels/nick from script source when possible.
"""

import os
import re
import json
from pathlib import Path
from datetime import datetime
from http.server import HTTPServer, BaseHTTPRequestHandler

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# Directories to scan for bots / status files
SCAN_DIRS = [
    Path(__file__).parent,
    Path.home() / "bots",
    Path("/opt/bots"),
    Path.home(),
]

STATUS_FILENAME = "bot_status.json"
PORT = 8080

# Skip these scripts / paths
SKIP_NAMES = {
    "dashboard.py",
    "setup.py",
    "manage.py",
    "conftest.py",
    "__init__.py",
}


def resolve_script_path(path_str: str, cwd: str = None) -> str:
    """Try to get a canonical absolute path for a script."""
    p = Path(path_str)
    if p.is_absolute() and p.exists():
        return str(p.resolve())
    if cwd:
        candidate = Path(cwd) / path_str
        if candidate.exists():
            return str(candidate.resolve())
    candidate = Path.home() / path_str
    if candidate.exists():
        return str(candidate.resolve())
    return str(p)


def extract_from_script(script_path: str) -> dict:
    """
    Parse a .py file and try to extract IRC config:
    SERVER, PORT, NICK, CHANNELS, etc.
    """
    info = {}
    try:
        path = Path(script_path)
        if not path.exists() or not path.is_file():
            return info
        text = path.read_text(encoding="utf-8", errors="replace")[:80000]
    except Exception:
        return info

    # SERVER = "irc.example.com"
    m = re.search(
        r"""(?:^|\n)\s*(?:SERVER|HOST|IRC_SERVER|server|host)\s*=\s*['"]([^'"]+)['"]""",
        text,
        re.I | re.M,
    )
    if m:
        info["server"] = m.group(1)

    # PORT = 6697
    m = re.search(
        r"""(?:^|\n)\s*(?:PORT|IRC_PORT|port)\s*=\s*(\d+)""",
        text,
        re.I | re.M,
    )
    if m:
        info["port"] = m.group(1)

    if "server" in info and "port" in info:
        info["server"] = f"{info['server']}:{info['port']}"

    # NICK = "BotName"
    m = re.search(
        r"""(?:^|\n)\s*(?:NICK|NICKNAME|BOT_NICK|nick)\s*=\s*['"]([^'"]+)['"]""",
        text,
        re.I | re.M,
    )
    if m:
        info["nick"] = m.group(1)

    # CHANNELS = ["#a", "#b"]
    m = re.search(
        r"""(?:^|\n)\s*(?:CHANNELS|CHANNEL_LIST|channels)\s*=\s*\[([^\]]*)\]""",
        text,
        re.I | re.M,
    )
    if m:
        raw = m.group(1)
        chans = re.findall(r"""['"](#[^'"]+)['"]""", raw)
        if chans:
            info["channels"] = chans
    else:
        m = re.search(
            r"""(?:^|\n)\s*(?:CHANNEL|CHAN)\s*=\s*['"](#[^'"]+)['"]""",
            text,
            re.I | re.M,
        )
        if m:
            info["channels"] = [m.group(1)]

    # Fallback: .join("#channel")
    if "channels" not in info:
        joins = re.findall(r"""\.join\(\s*['"](#[^'"]+)['"]""", text, re.I)
        if joins:
            seen = set()
            chans = []
            for c in joins:
                if c.lower() not in seen:
                    seen.add(c.lower())
                    chans.append(c)
            info["channels"] = chans[:12]

    return info


def find_status_files():
    """Find all bot_status.json files"""
    found = []
    seen = set()
    for base in SCAN_DIRS:
        if not base.exists():
            continue
        try:
            for p in base.rglob(STATUS_FILENAME):
                if len(p.parts) - len(base.parts) > 5:
                    continue
                rp = str(p.resolve())
                if rp in seen:
                    continue
                seen.add(rp)
                found.append(p)
        except (PermissionError, OSError):
            continue
    return found


def find_running_python_scripts():
    """Scan running processes for python .py scripts"""
    if not HAS_PSUTIL:
        return []
    scripts = []
    seen_pids = set()
    for proc in psutil.process_iter(
        ["pid", "name", "cmdline", "create_time", "username"]
    ):
        try:
            info = proc.info
            pid = info["pid"]
            if pid in seen_pids:
                continue
            cmdline = info.get("cmdline") or []
            if not cmdline:
                continue
            is_python = any("python" in (c or "").lower() for c in cmdline[:2])
            if not is_python:
                continue
            for arg in cmdline:
                if not arg.endswith(".py"):
                    continue
                base = Path(arg).name
                if base in SKIP_NAMES:
                    continue
                if "dashboard" in base.lower():
                    continue
                cwd = None
                try:
                    cwd = proc.cwd()
                except Exception:
                    pass
                resolved = resolve_script_path(arg, cwd)
                entry = {
                    "pid": pid,
                    "script": resolved,
                    "script_raw": arg,
                    "cmdline": " ".join(cmdline),
                    "user": info.get("username"),
                    "started": datetime.fromtimestamp(info["create_time"]).isoformat(),
                    "cwd": cwd,
                }
                scripts.append(entry)
                seen_pids.add(pid)
                break
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return scripts


def collect_bots():
    bots = []
    by_script = {}  # resolved_script.lower() -> bot dict
    by_pid = {}

    # 1) Status files first
    for sf in find_status_files():
        try:
            with open(sf, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            continue

        data["_status_file"] = str(sf)
        data["_source"] = "status_file"

        script = data.get("script")
        if script:
            resolved = resolve_script_path(script)
            data["script"] = resolved
            extra = extract_from_script(resolved)
            for k, v in extra.items():
                if k not in data or not data[k] or data[k] in ("-", ""):
                    data[k] = v
            by_script[resolved.lower()] = data
        else:
            by_script[f"status:{sf}"] = data

        if data.get("pid"):
            try:
                by_pid[int(data["pid"])] = data
            except (TypeError, ValueError):
                pass

    # 2) Running processes — merge or add
    for r in find_running_python_scripts():
        script = r["script"]
        key = script.lower()
        pid = r["pid"]

        if key in by_script:
            bot = by_script[key]
            bot["pid"] = pid
            bot.setdefault("started", r["started"])
            if bot.get("status") in (None, "", "offline"):
                bot["status"] = "online"
            by_pid[pid] = bot
            continue

        if pid in by_pid:
            continue

        extra = extract_from_script(script)
        bot = {
            "name": Path(script).stem,
            "script": script,
            "status": "running",
            "pid": pid,
            "started": r["started"],
            "user": r.get("user"),
            "cmdline": r.get("cmdline"),
            "_source": "process_scan",
        }
        bot.update(extra)
        by_script[key] = bot
        by_pid[pid] = bot

    # Deduplicate by (name, server) as safety net
    final = []
    seen_identity = set()
    for bot in by_script.values():
        name = str(bot.get("name", "")).lower()
        server = str(bot.get("server", "")).lower()
        script = str(bot.get("script", "")).lower()
        identity = (name, server) if name and server else (script or name,)
        if identity in seen_identity:
            continue
        seen_identity.add(identity)
        final.append(bot)

    def sort_key(b):
        st = str(b.get("status", "")).lower()
        online = 0 if ("online" in st or st == "running") else 1
        return (online, str(b.get("name", "")).lower())

    final.sort(key=sort_key)
    return final


def render_card(bot: dict) -> str:
    status = str(bot.get("status", "unknown")).lower()
    if "online" in status or status == "running":
        badge_class = "online"
    elif "offline" in status:
        badge_class = "offline"
    elif "error" in status:
        badge_class = "error"
    elif "connect" in status:
        badge_class = "connecting"
    else:
        badge_class = "running"

    name = bot.get("name", "Unknown")
    script = bot.get("script", "-")
    home = str(Path.home())
    if isinstance(script, str) and script.startswith(home):
        script = "~" + script[len(home):]

    server = bot.get("server", "-")
    nick = bot.get("nick", "-")
    pid = bot.get("pid", "-")
    tracked = bot.get("tracked_users", "-")
    last = bot.get("last_update", bot.get("started", "-"))
    if last and "T" in str(last):
        try:
            last = str(last).replace("T", " ")[:19]
        except Exception:
            pass

    channels = bot.get("channels", [])
    if isinstance(channels, list):
        channels = ", ".join(channels) if channels else "-"
    elif not channels:
        channels = "-"

    tracked_disp = tracked if tracked != "-" else "—"

    return f"""
    <div class="card">
      <div class="card-header">
        <span class="name">{name}</span>
        <span class="badge {badge_class}">{status}</span>
      </div>
      <div class="meta">
        <div><strong>Script:</strong> {script}</div>
        <div><strong>Server:</strong> {server}</div>
        <div><strong>Nick:</strong> {nick}</div>
        <div><strong>Channels:</strong> {channels}</div>
        <div><strong>PID:</strong> {pid}</div>
        <div><strong>Last update:</strong> {last}</div>
      </div>
      <div class="stats">
        <div>
          <div class="stat-value">{tracked_disp}</div>
          <div class="stat-label">Tracked users</div>
        </div>
      </div>
    </div>
    """


CSS = """
  :root {
    --bg: #0f1117;
    --card: #1a1d27;
    --border: #2a2e3a;
    --text: #e1e4ed;
    --muted: #8b90a0;
    --green: #3dd68c;
    --red: #f07178;
    --yellow: #ffcc66;
    --blue: #5c9dff;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: 'Segoe UI', system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    min-height: 100vh;
    padding: 2rem;
  }
  h1 { font-size: 1.8rem; margin-bottom: 0.3rem; }
  .subtitle { color: var(--muted); margin-bottom: 2rem; }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
    gap: 1.2rem;
  }
  .card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 1.4rem;
    transition: border-color 0.2s;
  }
  .card:hover { border-color: #3a3f50; }
  .card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1rem;
  }
  .name { font-size: 1.2rem; font-weight: 600; }
  .badge {
    font-size: 0.75rem;
    padding: 0.25rem 0.6rem;
    border-radius: 999px;
    font-weight: 600;
    text-transform: uppercase;
  }
  .badge.online { background: rgba(61,214,140,0.15); color: var(--green); }
  .badge.offline { background: rgba(240,113,120,0.15); color: var(--red); }
  .badge.error { background: rgba(255,204,102,0.15); color: var(--yellow); }
  .badge.connecting { background: rgba(92,157,255,0.15); color: var(--blue); }
  .badge.running { background: rgba(92,157,255,0.15); color: var(--blue); }
  .meta { font-size: 0.85rem; color: var(--muted); line-height: 1.6; }
  .meta strong { color: var(--text); }
  .stats {
    display: flex;
    gap: 1.5rem;
    margin-top: 1.5rem;
    padding-top: 1.2rem;
    border-top: 1px solid var(--border);
  }
  .stat-value { font-size: 1.4rem; font-weight: 700; }
  .stat-label { font-size: 0.75rem; color: var(--muted); }
  .refresh {
    position: fixed;
    bottom: 1.5rem;
    right: 1.5rem;
    background: var(--blue);
    color: #fff;
    border: none;
    padding: 0.7rem 1.2rem;
    border-radius: 8px;
    cursor: pointer;
    font-weight: 600;
  }
  .empty { color: var(--muted); text-align: center; padding: 4rem; }
"""


def build_html(bots: list) -> str:
    if not bots:
        content = (
            '<div class="empty">Geen bots gevonden. '
            "Start GateKeeper of plaats een bot_status.json.</div>"
        )
    else:
        content = (
            '<div class="grid">'
            + "".join(render_card(b) for b in bots)
            + "</div>"
        )

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    count = len(bots)

    return f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Python Bots Dashboard</title>
<style>
{CSS}
</style>
</head>
<body>
  <h1>🤖 Python Bots Dashboard</h1>
  <p class="subtitle">Laatste scan: {timestamp} · {count} bot(s) gevonden</p>
  {content}
  <button class="refresh" onclick="location.reload()">Vernieuwen</button>
  <script>
    setTimeout(function() {{ location.reload(); }}, 15000);
  </script>
</body>
</html>
"""


class DashboardHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        bots = collect_bots()
        html = build_html(bots)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode("utf-8"))

    def log_message(self, format, *args):
        pass


def main():
    host = "0.0.0.0"
    print(f"[*] Dashboard starten op http://{host}:{PORT}")
    print(f"[*] Scant: {[str(d) for d in SCAN_DIRS]}")
    if not HAS_PSUTIL:
        print("[!] psutil niet geïnstalleerd — alleen status-files worden gebruikt")
        print("    pip install psutil  voor process-scanning")
    server = HTTPServer((host, PORT), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Dashboard gestopt")


if __name__ == "__main__":
    main()
