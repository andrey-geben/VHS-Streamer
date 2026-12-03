#!/usr/bin/env python3
"""First-boot web setup wizard for a standalone VHS-Streamer node.

Runs on a fresh Ubuntu/JetPack node as root, before Streamer is installed.
The wizard registers with a parent Streamer, waits for admin approval, then
configures the OS and installs the Streamer bundle.
"""
import hashlib
import html
import json
import os
import re
import secrets
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from socketserver import ThreadingMixIn

STATE_DIR = Path(os.environ.get("VHS_SETUP_STATE", "/etc/vhs-setup"))
STATE_FILE = STATE_DIR / "state.json"
CODE_FILE = STATE_DIR / "code"
LOG_FILE = STATE_DIR / "install.log"
HOST = os.environ.get("VHS_SETUP_HOST", "0.0.0.0")
PORT = int(os.environ.get("VHS_SETUP_PORT", "8088"))
STATE_LOCK = threading.Lock()
INSTALL_LOCK = threading.Lock()

PAGE_STYLE = """
<style>
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:#07121a;color:#dcecf1;font-family:system-ui,Segoe UI,Arial,sans-serif}
.wrap{max-width:900px;margin:0 auto;padding:34px 22px 50px}
h1{font-size:28px;margin:0 0 4px;color:#8fe0aa}
h2{font-size:17px;margin:24px 0 8px;color:#e8f5f8}
p{font-size:13px;line-height:1.65;color:#b7ccd6}
.card{border:1px solid #2a4152;background:#0d1b25;border-radius:8px;padding:16px;margin:12px 0}
label{display:grid;gap:4px;font-size:11px;color:#8fa8b5;margin:8px 0}
input,select{background:#0a1620;border:1px solid #2a4152;color:#dcecf1;border-radius:4px;padding:9px 10px;font-size:13px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.grid .full{grid-column:1/-1}
button{background:#173442;border:1px solid #3d6073;color:#dcecf1;border-radius:5px;padding:10px 14px;font-size:13px;cursor:pointer}
button.primary{background:#1f5a43;border-color:#4fa579;color:#eafff3;font-weight:600}
button.danger{background:#4a2228;border-color:#7c3943;color:#ffd7da}
code,pre{font-family:ui-monospace,Consolas,monospace;font-size:11px;background:#09151e;border:1px solid #263e4c;border-radius:4px;padding:2px 5px;color:#d9edf4}
pre{white-space:pre-wrap;padding:10px;max-height:360px;overflow:auto}
.note{border-left:3px solid #49c6d4;background:#0c1a24;padding:9px 12px;border-radius:0 5px 5px 0;font-size:12px}
.warn{border-left-color:#d3a85a}
.error{border-left-color:#ff7f7f;color:#ffb4b4}
.badge{display:inline-block;padding:3px 8px;border-radius:4px;background:#173442;color:#8fe0aa;font-size:11px}
.muted{color:#708895;font-size:11px}
</style>
"""


def _ensure_state():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if not STATE_FILE.exists():
        STATE_FILE.write_text("{}", encoding="utf-8")
    if not CODE_FILE.exists():
        CODE_FILE.write_text(f"{secrets.randbelow(900000) + 100000}\n", encoding="utf-8")
        os.chmod(str(CODE_FILE), 0o600)


def load_state():
    _ensure_state()
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(state):
    _ensure_state()
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(str(temp), 0o600)
    temp.replace(STATE_FILE)


def setup_code():
    forced = os.environ.get("VHS_SETUP_CODE", "").strip()
    if forced:
        return forced
    _ensure_state()
    try:
        return CODE_FILE.read_text(encoding="utf-8").strip()
    except Exception:
        return ""


def machine_serial():
    for path in ("/proc/device-tree/serial-number", "/sys/firmware/devicetree/base/serial-number"):
        try:
            value = Path(path).read_bytes().replace(b"\x00", b"").decode("utf-8", "ignore").strip()
            if value:
                return value
        except Exception:
            pass
    try:
        return Path("/etc/machine-id").read_text(encoding="utf-8").strip()
    except Exception:
        return "unknown"


def machine_model():
    for path in ("/proc/device-tree/model", "/sys/firmware/devicetree/base/model"):
        try:
            return Path(path).read_bytes().replace(b"\x00", b"").decode("utf-8", "ignore").strip()
        except Exception:
            pass
    return "Linux node"


def local_ip():
    try:
        return subprocess.check_output(["hostname", "-I"], text=True).split()[0]
    except Exception:
        return ""


def default_iface():
    try:
        out = subprocess.check_output(["ip", "route", "show", "default"], text=True)
        match = re.search(r"\bdev\s+(\S+)", out)
        return match.group(1) if match else "eth0"
    except Exception:
        return "eth0"


def http_json(url, payload=None, timeout=15):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def parent_status(state):
    if not state.get("request_id") or not state.get("poll_token"):
        return {}
    base = state["parent_url"].rstrip("/")
    query = urllib.parse.urlencode({
        "request_id": state["request_id"],
        "poll_token": state["poll_token"],
    })
    try:
        result = http_json(f"{base}/api/provision/status?{query}")
        state["parent_result"] = result
        save_state(state)
        return result
    except Exception as exc:
        return {"error": str(exc)}


def run_command(args, log, cwd=None):
    log.append("$ " + " ".join(str(a) for a in args))
    with open(LOG_FILE, "a", encoding="utf-8") as fh:
        fh.write("$ " + " ".join(str(a) for a in args) + "\n")
    proc = subprocess.Popen(
        args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        universal_newlines=True, bufsize=1,
    )
    for line in proc.stdout:
        fh.write(line)
        fh.flush()
        log.append(line.rstrip())
    code = proc.wait()
    if code != 0:
        raise RuntimeError(f"команда завершилась с кодом {code}: {' '.join(str(a) for a in args)}")


def make_user(state, log):
    user = state.get("admin_user") or "vhs"
    password = state.get("admin_password") or ""
    if not re.fullmatch(r"[a-zA-Z0-9_\-]{2,32}", user):
        raise RuntimeError("некорректное имя пользователя")
    if not password or len(password) < 8:
        raise RuntimeError("пароль должен быть не короче 8 символов")
    subprocess.run(["id", user], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if subprocess.run(["id", user], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0:
        run_command(["useradd", "-m", "-s", "/bin/bash", user], log)
    run_command(["usermod", "-aG", "sudo", user], log)
    proc = subprocess.run(["chpasswd"], input=f"{user}:{password}\n", text=True)
    if proc.returncode != 0:
        raise RuntimeError("не удалось установить пароль пользователя")
    log.append(f"Пользователь {user} создан/обновлён")

    key = (state.get("ssh_public_key") or "").strip()
    if key:
        ssh_dir = Path("/home") / user / ".ssh"
        ssh_dir.mkdir(parents=True, exist_ok=True)
        auth = ssh_dir / "authorized_keys"
        auth.write_text(key + "\n", encoding="utf-8")
        os.chmod(str(ssh_dir), 0o700)
        os.chmod(str(auth), 0o600)
        subprocess.run(["chown", "-R", f"{user}:{user}", str(ssh_dir)])
        log.append("SSH-ключ родителя установлен")


def configure_network(state, log):
    mode = state.get("network_mode") or "dhcp"
    iface = state.get("network_iface") or default_iface()
    target = Path("/etc/netplan/99-vhs-setup.yaml")
    if mode == "static":
        address = (state.get("static_ip") or "").strip()
        prefix = (state.get("static_prefix") or "24").strip()
        gateway = (state.get("static_gateway") or "").strip()
        dns = (state.get("static_dns") or "1.1.1.1").strip()
        if not address or not gateway:
            raise RuntimeError("для статического IP нужны адрес и шлюз")
        yaml = f"""network:
  version: 2
  ethernets:
    {iface}:
      dhcp4: false
      addresses: [{address}/{prefix}]
      gateway4: {gateway}
      nameservers:
        addresses: [{dns}]
"""
    else:
        yaml = f"""network:
  version: 2
  ethernets:
    {iface}:
      dhcp4: true
"""
    target.write_text(yaml, encoding="utf-8")
    os.chmod(str(target), 0o600)
    log.append(f"Сеть: {mode}, интерфейс {iface}")
    run_command(["netplan", "apply"], log)


def install_worker(state):
    if not INSTALL_LOCK.acquire(False):
        return
    log = []
    try:
        log.append("Начало установки")
        state["install_status"] = "running"
        state["install_started"] = time.time()
        save_state(state)

        user = state.get("admin_user") or "vhs"
        hostname = state.get("hostname") or "vhs-node"
        if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9\-]{0,62}", hostname):
            run_command(["hostnamectl", "set-hostname", hostname], log)
        make_user(state, log)

        run_command(["apt-get", "update"], log)
        if subprocess.run(["which", "docker"], stdout=subprocess.DEVNULL).returncode != 0:
            run_command(["apt-get", "install", "-y", "docker.io"], log)
        run_command(["systemctl", "enable", "--now", "docker"], log)
        run_command(["usermod", "-aG", "docker", user], log)

        bundle_url = (state.get("parent_result") or {}).get("bundle_url") or ""
        expected_sha = (state.get("parent_result") or {}).get("bundle_sha256") or ""
        if not bundle_url:
            raise RuntimeError("родитель не выдал bundle_url — проверьте, что bundle опубликован")
        bundle = Path("/tmp/vhs-streamer-jetson-bundle.tar.gz")
        log.append("Скачивание установочного bundle")
        urllib.request.urlretrieve(bundle_url, str(bundle))
        if expected_sha:
            actual = hashlib.sha256(bundle.read_bytes()).hexdigest()
            if actual != expected_sha:
                raise RuntimeError("checksum установочного bundle не совпадает")
        target = Path("/opt/vhs-streamer-jetson")
        target.mkdir(parents=True, exist_ok=True)
        run_command(["tar", "-xzf", str(bundle), "-C", str(target)], log)
        installer = target / "install-node.sh"
        if not installer.exists():
            raise RuntimeError("в bundle нет install-node.sh")
        os.chmod(str(installer), 0o755)
        run_command(["bash", str(installer)], log, cwd=str(target))

        # Сеть применяем последней: при смене IP текущая web-сессия может прерваться.
        try:
            configure_network(state, log)
        except Exception as exc:
            log.append(f"Сеть не применена: {exc}")

        state["install_status"] = "done"
        state["install_finished"] = time.time()
        state["install_log"] = log[-120:]
        save_state(state)
        try:
            base = state["parent_url"].rstrip("/")
            http_json(f"{base}/api/provision/installed", {
                "request_id": state["request_id"],
                "poll_token": state["poll_token"],
            })
        except Exception:
            pass
        try:
            subprocess.run(
                ["systemctl", "disable", "--now", "vhs-setup.service"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
    except Exception as exc:
        state["install_status"] = "error"
        state["install_error"] = str(exc)
        state["install_log"] = (log + [f"ОШИБКА: {exc}"])[-120:]
        save_state(state)
    finally:
        try:
            os.chmod(str(LOG_FILE), 0o600)
        except Exception:
            pass
        INSTALL_LOCK.release()


def state_page(state):
    status = state.get("install_status") or ("waiting" if state.get("request_id") else "new")
    if status == "new":
        return render_form()
    log = "\n".join(state.get("install_log") or [])[-6000:]
    parent = state.get("parent_result") or {}
    approved = parent.get("status") == "approved"
    shown_status = "approved" if (approved and status == "waiting") else status
    badge = {
        "waiting": "ожидает одобрения",
        "approved": "одобрено",
        "running": "установка…",
        "done": "установка завершена",
        "error": "ошибка",
    }.get(shown_status, shown_status)
    install_button = ""
    if approved and status in ("waiting", "approved"):
        install_button = '<form method="post" action="/install"><button class="primary" type="submit">Установить Streamer</button></form>'
    refresh = '<meta http-equiv="refresh" content="5">' if status == "waiting" else ""
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">{refresh}
<title>VHS-Setup</title>{PAGE_STYLE}</head><body><div class="wrap">
<h1>VHS-Setup</h1><p>Первый запуск нового узла VHS-Streamer.</p>
<div class="card"><span class="badge">{html.escape(badge)}</span>
<p>Узел: <b>{html.escape(state.get('hostname',''))}</b><br>
Родитель: <code>{html.escape(state.get('parent_url',''))}</code></p>
{install_button}
</div>
<div class="card"><h2>Журнал установки</h2><pre>{html.escape(log or 'Пока пусто')}</pre></div>
</div></body></html>"""


def render_form(error=""):
    code_hint = "Введите код с наклейки/экрана узла." if setup_code() else "Код мастера не задан."
    return f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>VHS-Setup</title>{PAGE_STYLE}</head><body><div class="wrap">
<h1>VHS-Setup</h1><p>Настройка нового узла VHS-Streamer до установки.</p>
{('<div class="note error">' + html.escape(error) + '</div>') if error else ''}
<form method="post" action="/register"><div class="card">
<h2>Подключение к родителю</h2>
<div class="grid">
<label class="full">Адрес родительского Streamer<input name="parent_url" placeholder="http://192.168.1.102:8100" required></label>
<label>Код установки<input name="enrollment_code" placeholder="A7K-2M9" required></label>
<label>Код мастера<input name="setup_code" placeholder="6 цифр" required></label>
</div><p class="muted">{html.escape(code_hint)}</p>
</div>
<div class="card"><h2>Узел</h2><div class="grid">
<label>Hostname<input name="hostname" value="vhs-node" required></label>
<label>Пользователь<input name="admin_user" value="vhs" required></label>
<label>Пароль пользователя<input name="admin_password" type="password" minlength="8" required></label>
<label>Интерфейс<input name="network_iface" value="{html.escape(default_iface())}"></label>
</div></div>
<div class="card"><h2>Сеть</h2><div class="grid">
<label>Режим<select name="network_mode"><option value="dhcp">DHCP</option><option value="static">Статический IP</option></select></label>
<label>IP<input name="static_ip" placeholder="192.168.1.150"></label>
<label>Префикс<input name="static_prefix" value="24"></label>
<label>Шлюз<input name="static_gateway" placeholder="192.168.1.1"></label>
<label>DNS<input name="static_dns" value="1.1.1.1"></label>
</div><p class="muted">Статический IP применяется последним; текущая сессия мастера может прерваться.</p>
</div>
<button class="primary" type="submit">Зарегистрировать узел</button>
</form></div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("%s - %s" % (self.address_string(), fmt % args))

    def send_html(self, body, status=200):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, payload, status=200):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        state = load_state()
        if self.path.startswith("/status"):
            parent = parent_status(state)
            return self.send_json({"local": state, "parent": parent})
        if state.get("request_id") and state.get("install_status") == "waiting":
            parent_status(state)
            state = load_state()
        return self.send_html(state_page(state))

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        fields = {k: v[0] for k, v in urllib.parse.parse_qs(body).items()}
        state = load_state()
        if self.path == "/register":
            if fields.get("setup_code", "").strip() != setup_code():
                return self.send_html(render_form("Неверный код мастера."), 403)
            parent_url = fields.get("parent_url", "").strip().rstrip("/")
            if not parent_url.startswith(("http://", "https://")):
                return self.send_html(render_form("Адрес родителя должен начинаться с http:// или https://"), 400)
            code = fields.get("enrollment_code", "").strip().upper()
            if not code:
                return self.send_html(render_form("Введите код установки."), 400)
            payload = {
                "code": code,
                "serial": machine_serial(),
                "model": machine_model(),
                "hostname": fields.get("hostname", "vhs-node"),
                "ip": local_ip(),
            }
            try:
                result = http_json(parent_url + "/api/provision/register", payload)
            except Exception as exc:
                return self.send_html(render_form("Родитель недоступен: %s" % exc), 502)
            state.update({
                "parent_url": parent_url,
                "hostname": fields.get("hostname", "vhs-node"),
                "admin_user": fields.get("admin_user", "vhs"),
                "admin_password": fields.get("admin_password", ""),
                "network_iface": fields.get("network_iface", default_iface()),
                "network_mode": fields.get("network_mode", "dhcp"),
                "static_ip": fields.get("static_ip", ""),
                "static_prefix": fields.get("static_prefix", "24"),
                "static_gateway": fields.get("static_gateway", ""),
                "static_dns": fields.get("static_dns", "1.1.1.1"),
                "request_id": result.get("request_id"),
                "poll_token": result.get("poll_token"),
                "install_status": "waiting",
                "parent_result": {"status": "pending"},
            })
            save_state(state)
            return self.send_html(state_page(state))
        if self.path == "/install":
            parent = parent_status(state)
            if parent.get("status") != "approved":
                return self.send_html(render_form("Родитель ещё не одобрил установку."), 409)
            state = load_state()
            state["install_status"] = "running"
            save_state(state)
            threading.Thread(target=install_worker, args=(dict(state),), daemon=True).start()
            return self.send_html(state_page(state))
        return self.send_html(render_form("Неизвестное действие"), 404)


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True


def main():
    _ensure_state()
    code = setup_code()
    print("VHS-Setup на http://%s:%s" % (HOST, PORT))
    print("Код мастера: %s" % code)
    server = ThreadedHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
