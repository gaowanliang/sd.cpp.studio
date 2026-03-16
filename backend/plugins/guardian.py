"""Guardian watchdog plugin for sd.cpp.studio.

Service monitoring, auto-restart, Telegram status bot, and log viewing.
Adapted from EasyDiffusion guardian_plugin.
"""

import json
import logging
import os
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Optional

import requests
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from plugin_base import BasePlugin, ConfigField, PluginAction

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# ANSI escape stripper
# ---------------------------------------------------------------------------
_ANSI_ESCAPE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])|\]8;[^\x07]*\x07")

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_BACKEND_DIR = Path(__file__).resolve().parents[1]  # backend/
_ROOT_DIR = _BACKEND_DIR.parent  # project root
_LOG_DIR = _ROOT_DIR / "logs"
_LOG_DIR.mkdir(parents=True, exist_ok=True)
_FULL_LOG_FILE = str(_LOG_DIR / "guardian.full.log")

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------
_state_lock = threading.Lock()
_state: dict = {
    "started_at": int(time.time()),
    "last_check": 0,
    "last_restart": {},
    "alive": {},
}

_tg_state_lock = threading.Lock()
_tg_state: dict = {
    "message_id": None,
    "last_update": 0,
    "error_count": 0,
}

_watchdog_thread: Optional[threading.Thread] = None
_watchdog_thread_lock = threading.Lock()
_tg_thread: Optional[threading.Thread] = None

# Active config (set by plugin on startup / config change)
_active_config: dict = {}
_active_config_lock = threading.Lock()


# ---------------------------------------------------------------------------
# Log helpers
# ---------------------------------------------------------------------------

def _append_guardian_log(line: str):
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    text = f"[{ts}] [guardian] {line}\n"
    try:
        with open(_FULL_LOG_FILE, "a", encoding="utf-8", errors="replace") as f:
            f.write(text)
    except Exception:
        pass


def _read_tail(path: str, max_lines: int = 300) -> list[str]:
    if not os.path.exists(path):
        return []
    q: deque[str] = deque(maxlen=max_lines)
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                q.append(line.rstrip("\n"))
    except Exception as e:
        return [f"[read-error] {e}"]
    return list(q)


# ---------------------------------------------------------------------------
# Service definitions – parsed from config
# ---------------------------------------------------------------------------

def _parse_services(config: dict) -> dict[str, dict[str, str]]:
    """Parse service definitions from plugin config JSON string."""
    raw = config.get("services", "")
    if not raw:
        return {}
    if isinstance(raw, str):
        try:
            services = json.loads(raw)
        except Exception:
            return {}
    else:
        services = raw
    if not isinstance(services, dict):
        return {}
    result = {}
    for name, svc in services.items():
        if isinstance(svc, dict) and "pattern" in svc and "command" in svc:
            result[name] = {"pattern": svc["pattern"], "command": svc["command"]}
            if "log_file" in svc:
                result[name]["log_file"] = svc["log_file"]
    return result


def _get_service_log_files(services: dict[str, dict]) -> dict[str, str]:
    logs = {"guardian": _FULL_LOG_FILE}
    for name, svc in services.items():
        lf = svc.get("log_file")
        if lf:
            logs[name] = lf
    return logs


# ---------------------------------------------------------------------------
# Process detection (cross-platform)
# ---------------------------------------------------------------------------

def _get_linux_process_lines() -> list[str]:
    res = subprocess.run(
        ["ps", "-ef"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    return res.stdout.splitlines() if res.returncode == 0 else []


def _is_alive_linux(pattern: str, process_lines: list[str]) -> bool:
    regex = re.compile(pattern, re.IGNORECASE)
    for line in process_lines:
        if not line or line.startswith("UID"):
            continue
        if "<defunct>" in line:
            continue
        if regex.search(line):
            return True
    return False


def _is_alive_windows(pattern: str) -> bool:
    cmd = f'tasklist | findstr /I "{pattern}"'
    res = subprocess.run(cmd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    return res.returncode == 0


def _is_process_alive(pattern: str, process_lines: list[str] | None = None) -> bool:
    try:
        if os.name == "nt":
            return _is_alive_windows(pattern)
        if process_lines is None:
            process_lines = _get_linux_process_lines()
        return _is_alive_linux(pattern, process_lines)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Service restart
# ---------------------------------------------------------------------------

def _restart_service(name: str, services: dict[str, dict]):
    service = services.get(name)
    if not service:
        return
    cmd = service["command"]
    try:
        subprocess.Popen(cmd, shell=True)
    except Exception as e:
        _append_guardian_log(f"restart failed for {name}: {e}")
        return
    with _state_lock:
        _state["last_restart"][name] = int(time.time())
    _append_guardian_log(f"restart triggered: {name}")


# ---------------------------------------------------------------------------
# Watchdog loop
# ---------------------------------------------------------------------------

COOLDOWN_SECONDS = 8


def _check_once(services: dict[str, dict]):
    now = int(time.time())
    with _state_lock:
        _state["last_check"] = now

    linux_process_lines: list[str] = []
    if os.name != "nt":
        linux_process_lines = _get_linux_process_lines()
        if not linux_process_lines:
            _append_guardian_log("warning: ps -ef returned empty, skipping check")
            return

    for name, cfg in services.items():
        alive = _is_process_alive(cfg["pattern"], linux_process_lines if os.name != "nt" else None)

        with _state_lock:
            old_status = _state["alive"].get(name)
            _state["alive"][name] = alive
            _state.setdefault("last_restart", {})[name] = _state.get("last_restart", {}).get(name, 0)
            last_restart = _state["last_restart"][name]

        if old_status is not None and old_status != alive:
            _append_guardian_log(f"{name} status changed: {'online' if alive else 'offline'}")

        if not alive:
            if now - int(last_restart) >= COOLDOWN_SECONDS:
                _append_guardian_log(f"{name} is down, restarting...")
                _restart_service(name, services)
            else:
                cooldown = COOLDOWN_SECONDS - (now - int(last_restart))
                if cooldown > 0:
                    _append_guardian_log(f"{name} down but in cooldown ({cooldown}s remaining)")


def _watchdog_loop(interval: int):
    _append_guardian_log(f"watchdog started (interval={interval}s)")
    while True:
        with _active_config_lock:
            cfg = dict(_active_config)
        if not cfg.get("enabled"):
            time.sleep(interval)
            continue
        services = _parse_services(cfg)
        if not services:
            time.sleep(interval)
            continue
        try:
            _check_once(services)
        except Exception as e:
            _append_guardian_log(f"watchdog error: {e}")
        time.sleep(interval)


def _ensure_watchdog_started(interval: int = 30):
    global _watchdog_thread
    if _watchdog_thread is not None and _watchdog_thread.is_alive():
        return
    with _watchdog_thread_lock:
        if _watchdog_thread is not None and _watchdog_thread.is_alive():
            return
        _watchdog_thread = threading.Thread(target=_watchdog_loop, args=(interval,), name="guardian-watchdog", daemon=True)
        _watchdog_thread.start()
        _append_guardian_log("watchdog thread started")


# ---------------------------------------------------------------------------
# Telegram status bot
# ---------------------------------------------------------------------------

TG_API_BASE = "https://api.telegram.org"


def _get_status_emoji(alive: Optional[bool]) -> str:
    if alive is None:
        return "⚪"
    return "✅" if alive else "❌"


def _format_uptime(seconds: int) -> str:
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"


def _build_status_message(services: dict[str, dict]) -> str:
    with _state_lock:
        alive = dict(_state["alive"])
        last_check = _state["last_check"]
        started_at = _state["started_at"]
        last_restart = dict(_state.get("last_restart", {}))

    now = int(time.time())
    uptime = now - started_at
    check_ago = now - last_check if last_check > 0 else 0

    msg = "🛡️ *Guardian Status*\n\n"
    msg += f"⏱️ Uptime: {_format_uptime(uptime)}\n"
    msg += f"🔍 Last check: {check_ago}s ago\n\n"
    msg += "*Services:*\n"

    for name in services:
        emoji = _get_status_emoji(alive.get(name))
        msg += f"{emoji} {name}\n"
        if not alive.get(name) and last_restart.get(name, 0) > 0:
            restart_ago = now - last_restart[name]
            msg += f"   └ Last restart: {restart_ago}s ago\n"

    msg += f"\n_Updated: {time.strftime('%H:%M:%S')}_"
    return msg


def _build_keyboard(services: dict[str, dict]) -> dict:
    rows: list[list[dict]] = []
    row: list[dict] = []
    for name in services:
        row.append({"text": f"🔄 Restart {name}", "callback_data": f"restart_{name}"})
        if len(row) >= 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    rows.append([{"text": "📊 Refresh", "callback_data": "view_status"}])
    return {"inline_keyboard": rows}


def _tg_send_message(bot_token: str, chat_id: str, text: str, reply_markup: dict | None = None, proxy_url: str = "") -> int | None:
    base = proxy_url.rstrip("/") if proxy_url else TG_API_BASE
    try:
        url = f"{base}/bot{bot_token}/sendMessage"
        data: dict = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
        if reply_markup:
            data["reply_markup"] = reply_markup
        resp = requests.post(url, json=data, timeout=10)
        if resp.ok:
            result = resp.json()
            if result.get("ok"):
                return result["result"]["message_id"]
    except Exception as e:
        _append_guardian_log(f"tg send error: {e}")
    return None


def _tg_edit_message(bot_token: str, chat_id: str, message_id: int, text: str, reply_markup: dict | None = None, proxy_url: str = "") -> bool:
    base = proxy_url.rstrip("/") if proxy_url else TG_API_BASE
    try:
        url = f"{base}/bot{bot_token}/editMessageText"
        data: dict = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "Markdown"}
        if reply_markup:
            data["reply_markup"] = reply_markup
        resp = requests.post(url, json=data, timeout=10)
        return resp.ok
    except Exception as e:
        _append_guardian_log(f"tg edit error: {e}")
    return False


def _tg_answer_callback(bot_token: str, callback_query_id: str, text: str, proxy_url: str = ""):
    base = proxy_url.rstrip("/") if proxy_url else TG_API_BASE
    try:
        url = f"{base}/bot{bot_token}/answerCallbackQuery"
        requests.post(url, json={"callback_query_id": callback_query_id, "text": text}, timeout=5)
    except Exception:
        pass


def _telegram_status_loop(bot_token: str, chat_id: str, update_interval: int, proxy_url: str = ""):
    _append_guardian_log(f"telegram status loop starting (interval={update_interval}s)")

    with _active_config_lock:
        services = _parse_services(_active_config)

    text = _build_status_message(services)
    keyboard = _build_keyboard(services)
    message_id = _tg_send_message(bot_token, chat_id, text, keyboard, proxy_url)

    if message_id:
        with _tg_state_lock:
            _tg_state["message_id"] = message_id
        _append_guardian_log(f"telegram status message sent: {message_id}")

    # Start polling thread for button clicks
    polling = threading.Thread(
        target=_telegram_polling_loop,
        args=(bot_token, chat_id, proxy_url),
        name="guardian-tg-polling",
        daemon=True,
    )
    polling.start()

    # Periodic status updates
    while True:
        time.sleep(update_interval)
        with _tg_state_lock:
            msg_id = _tg_state["message_id"]
        if not msg_id:
            continue

        with _active_config_lock:
            services = _parse_services(_active_config)

        text = _build_status_message(services)
        keyboard = _build_keyboard(services)
        success = _tg_edit_message(bot_token, chat_id, msg_id, text, keyboard, proxy_url)

        if success:
            with _tg_state_lock:
                _tg_state["last_update"] = int(time.time())
                _tg_state["error_count"] = 0
        else:
            with _tg_state_lock:
                _tg_state["error_count"] += 1
                if _tg_state["error_count"] >= 3:
                    new_id = _tg_send_message(bot_token, chat_id, text, keyboard, proxy_url)
                    if new_id:
                        _tg_state["message_id"] = new_id
                        _tg_state["error_count"] = 0


def _telegram_polling_loop(bot_token: str, chat_id: str, proxy_url: str = ""):
    _append_guardian_log("telegram polling started")
    base = proxy_url.rstrip("/") if proxy_url else TG_API_BASE
    offset = 0

    while True:
        try:
            url = f"{base}/bot{bot_token}/getUpdates"
            params = {"offset": offset, "timeout": 30, "allowed_updates": ["callback_query"]}
            resp = requests.get(url, params=params, timeout=35)
            if not resp.ok:
                time.sleep(5)
                continue
            result = resp.json()
            if not result.get("ok"):
                time.sleep(5)
                continue

            for update in result.get("result", []):
                update_id = update.get("update_id", 0)
                offset = max(offset, update_id + 1)

                cb = update.get("callback_query")
                if not cb:
                    continue
                cb_id = cb.get("id")
                cb_data = cb.get("data", "")

                with _active_config_lock:
                    services = _parse_services(_active_config)

                if cb_data.startswith("restart_"):
                    svc_name = cb_data[len("restart_"):]
                    if svc_name in services:
                        _restart_service(svc_name, services)
                        _tg_answer_callback(bot_token, cb_id, f"✅ Restarting {svc_name}", proxy_url)
                        time.sleep(1)
                        # Refresh status
                        with _tg_state_lock:
                            msg_id = _tg_state["message_id"]
                        if msg_id:
                            text = _build_status_message(services)
                            keyboard = _build_keyboard(services)
                            _tg_edit_message(bot_token, chat_id, msg_id, text, keyboard, proxy_url)
                    else:
                        _tg_answer_callback(bot_token, cb_id, "❌ Unknown service", proxy_url)

                elif cb_data == "view_status":
                    _tg_answer_callback(bot_token, cb_id, "✅ Status refreshed", proxy_url)
                    with _tg_state_lock:
                        msg_id = _tg_state["message_id"]
                    if msg_id:
                        text = _build_status_message(services)
                        keyboard = _build_keyboard(services)
                        _tg_edit_message(bot_token, chat_id, msg_id, text, keyboard, proxy_url)

        except Exception as e:
            _append_guardian_log(f"telegram polling error: {e}")
            time.sleep(5)


def _ensure_tg_status_started(bot_token: str, chat_id: str, update_interval: int, proxy_url: str = ""):
    global _tg_thread
    if _tg_thread is not None and _tg_thread.is_alive():
        return
    _tg_thread = threading.Thread(
        target=_telegram_status_loop,
        args=(bot_token, chat_id, update_interval, proxy_url),
        name="guardian-telegram",
        daemon=True,
    )
    _tg_thread.start()


# ---------------------------------------------------------------------------
# FastAPI router for guardian-specific endpoints
# ---------------------------------------------------------------------------

def _build_router() -> APIRouter:
    r = APIRouter()

    @r.get("/status")
    def guardian_status():
        with _active_config_lock:
            services = _parse_services(_active_config)
        with _state_lock:
            return {
                "started_at": _state["started_at"],
                "last_check": _state["last_check"],
                "alive": dict(_state["alive"]),
                "last_restart": dict(_state.get("last_restart", {})),
                "services": list(services.keys()),
            }

    @r.post("/restart/{service}")
    def guardian_restart(service: str):
        with _active_config_lock:
            services = _parse_services(_active_config)
        if service not in services:
            return JSONResponse({"error": f"unknown service: {service}"}, status_code=404)
        _restart_service(service, services)
        return {"status": "ok", "service": service}

    @r.get("/log")
    def log_page(lines: int = 200):
        lines = max(50, min(lines, 2000))
        with _active_config_lock:
            services = _parse_services(_active_config)
        log_files = _get_service_log_files(services)

        body = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Guardian Logs</title>
  <style>
    * {{ margin: 0; padding: 0; box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      background: linear-gradient(135deg, #0a0e1a 0%, #1a1f35 100%);
      color: #e0e6ed; min-height: 100vh; padding: 20px; line-height: 1.6;
    }}
    .container {{ max-width: 1400px; margin: 0 auto; }}
    header {{
      background: linear-gradient(135deg, #1e2a4a 0%, #2d3a5f 100%);
      border-radius: 16px; padding: 24px 32px; margin-bottom: 24px;
      box-shadow: 0 8px 32px rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.1);
    }}
    h1 {{
      font-size: 28px; font-weight: 600;
      background: linear-gradient(135deg, #60a5fa 0%, #a78bfa 100%);
      -webkit-background-clip: text; -webkit-text-fill-color: transparent;
      background-clip: text; display: inline-block; margin-bottom: 8px;
    }}
    .controls {{ display: flex; gap: 12px; flex-wrap: wrap; margin-top: 12px; }}
    .btn {{
      padding: 8px 16px; background: rgba(96,165,250,0.15);
      border: 1px solid rgba(96,165,250,0.3); border-radius: 8px;
      color: #60a5fa; text-decoration: none; font-size: 14px; cursor: pointer;
    }}
    .btn:hover {{ background: rgba(96,165,250,0.25); }}
    .log-section {{
      background: rgba(30,41,59,0.5); border-radius: 12px; margin-bottom: 20px;
      overflow: hidden; border: 1px solid rgba(255,255,255,0.08);
    }}
    .log-header {{
      padding: 16px 20px; background: rgba(96,165,250,0.05);
      border-bottom: 1px solid rgba(255,255,255,0.1);
      display: flex; justify-content: space-between; align-items: center;
    }}
    .log-title {{ font-size: 16px; font-weight: 600; color: #93c5fd; }}
    .log-path {{ font-size: 12px; color: #64748b; font-family: monospace; }}
    .log-content {{
      padding: 16px 20px; font-family: monospace; font-size: 13px;
      white-space: pre-wrap; word-break: break-word;
      background: rgba(10,14,26,0.5); color: #cbd5e1;
      max-height: 500px; overflow-y: auto;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>Guardian Logs</h1>
      <div class="controls">
        <a href="status" class="btn">Status API</a>
        <a href="log/raw?lines={lines}" class="btn">Raw Logs</a>
      </div>
    </header>
    <div id="logs">Loading...</div>
  </div>
  <script>
    async function updateLogs() {{
      try {{
        const resp = await fetch('log/data?lines={lines}');
        const data = await resp.json();
        const container = document.getElementById('logs');
        container.innerHTML = '';
        for (const section of data.sections) {{
          const card = document.createElement('div');
          card.className = 'log-section';
          const escapeHtml = t => {{ const d = document.createElement('div'); d.textContent = t; return d.innerHTML; }};
          card.innerHTML = `
            <div class="log-header">
              <div class="log-title">${{section.name}}</div>
              <div class="log-path">${{section.path}}</div>
            </div>
            <pre class="log-content">${{escapeHtml(section.content || '[empty]')}}</pre>
          `;
          container.appendChild(card);
          const pre = card.querySelector('.log-content');
          if (pre) pre.scrollTop = pre.scrollHeight;
        }}
      }} catch (e) {{
        document.getElementById('logs').innerHTML = '<p style="color:#f87171">Failed to load: ' + e.message + '</p>';
      }}
    }}
    updateLogs();
    setInterval(updateLogs, 5000);
  </script>
</body>
</html>"""
        return HTMLResponse(body)

    @r.get("/log/data")
    def log_data(lines: int = 200):
        lines = max(50, min(lines, 2000))
        with _active_config_lock:
            services = _parse_services(_active_config)
        log_files = _get_service_log_files(services)
        sections = []
        for name, path in log_files.items():
            tail = _read_tail(path, max_lines=lines)
            content = "\n".join(tail) if tail else f"[no log file] {path}"
            sections.append({"name": name, "path": path, "content": content})
        return JSONResponse({"sections": sections, "timestamp": int(time.time())})

    @r.get("/log/raw")
    def log_raw(lines: int = 400):
        lines = max(50, min(lines, 5000))
        data = _read_tail(_FULL_LOG_FILE, max_lines=lines)
        return PlainTextResponse("\n".join(data))

    return r


# ---------------------------------------------------------------------------
# Plugin class
# ---------------------------------------------------------------------------

_DEFAULT_SERVICES_JSON = json.dumps({
    "example_service": {
        "pattern": "example_process",
        "command": "echo 'restart example_service'",
        "log_file": "",
    }
}, indent=2)


class GuardianPlugin(BasePlugin):
    def __init__(self):
        self._router = _build_router()

    @property
    def name(self) -> str:
        return "guardian"

    @property
    def display_name(self) -> str:
        return "Guardian Watchdog"

    @property
    def description(self) -> str:
        return "Monitor services, auto-restart on failure, and send Telegram status updates"

    def config_schema(self) -> list[ConfigField]:
        return [
            ConfigField("enabled", "Enabled", "boolean", default=False, description="Enable service watchdog monitoring"),
            ConfigField("check_interval", "Check Interval (s)", "number", default=30, description="Seconds between health checks"),
            ConfigField("bot_token", "Telegram Bot Token", "password", default="", description="Bot token for status updates (optional)"),
            ConfigField("chat_id", "Telegram Chat ID", "string", default="", description="Chat ID for status messages (optional)"),
            ConfigField("proxy_url", "Telegram Proxy URL", "string", default="", description="Optional proxy for Telegram API"),
            ConfigField("tg_update_interval", "Status Update Interval (s)", "number", default=60, description="Seconds between Telegram status updates"),
            ConfigField(
                "services", "Services (JSON)", "string",
                default=_DEFAULT_SERVICES_JSON,
                description='JSON object: {"name": {"pattern": "regex", "command": "restart cmd", "log_file": "/path"}}',
            ),
        ]

    def actions(self) -> list[PluginAction]:
        return []

    def get_router(self) -> APIRouter:
        return self._router

    def on_generation_complete(self, images: list[dict], params: dict, config: dict) -> None:
        pass  # Guardian doesn't hook into generation

    async def handle_action(self, action_id: str, payload: dict, config: dict) -> dict:
        return {"ok": False, "error": f"Unknown action: {action_id}"}

    def on_config_loaded(self, config: dict) -> None:
        self._apply_config(config)

    def _apply_config(self, config: dict):
        """Update active config and start/restart background threads as needed."""
        with _active_config_lock:
            _active_config.clear()
            _active_config.update(config)

        services = _parse_services(config)

        # Initialize state for new services
        with _state_lock:
            for name in services:
                if name not in _state.get("last_restart", {}):
                    _state.setdefault("last_restart", {})[name] = 0
                if name not in _state.get("alive", {}):
                    _state.setdefault("alive", {})[name] = None

        if config.get("enabled") and services:
            interval = int(config.get("check_interval", 30))
            _ensure_watchdog_started(interval)
            _append_guardian_log(f"guardian enabled with {len(services)} services")

            # Start Telegram status bot if configured
            bot_token = config.get("bot_token", "")
            chat_id = config.get("chat_id", "")
            if bot_token and chat_id:
                tg_interval = int(config.get("tg_update_interval", 60))
                proxy_url = config.get("proxy_url", "")
                _ensure_tg_status_started(bot_token, chat_id, tg_interval, proxy_url)


_append_guardian_log("Guardian plugin module loaded")
