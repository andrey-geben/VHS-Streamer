#!/usr/bin/env bash
# =====================================================================
#  VHS-Streamer — автоматическая установка на Ubuntu/Debian
# =====================================================================
#  Запускать из папки проекта:
#      ./install.sh
#
#  Скрипт сам:
#    * ставит системные пакеты (Python-база, FFmpeg, v4l-utils);
#    * ставит Python 3.12 через uv и создаёт .venv;
#    * ставит совместимые NumPy/OpenCV для старых CPU;
#    * включает драйверы карт захвата tw68/saa7134;
#    * добавляет пользователя в группу video;
#    * создаёт config.yaml и случайный пароль администратора;
#    * настраивает systemd-сервис с автозапуском.
# =====================================================================
set -e

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$APP_DIR"

# Если запустили через sudo — работаем от имени пользователя,
# чтобы .venv/config/logs не оказались root-овыми.
if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
    exec sudo -u "$SUDO_USER" bash "$APP_DIR/install.sh" "$@"
fi

if [ "$(id -u)" -eq 0 ]; then
    SUDO=""
    RUN_USER="${SUDO_USER:-root}"
else
    SUDO="sudo"
    RUN_USER="$(id -un)"
fi

# Служебный override для тестового запуска из root.
if [ -n "${VHS_RUN_USER:-}" ]; then
    RUN_USER="$VHS_RUN_USER"
fi

RUN_HOME="$(getent passwd "$RUN_USER" 2>/dev/null | cut -d: -f6 || true)"
[ -n "$RUN_HOME" ] || RUN_HOME="$HOME"

echo
echo "============================================"
echo "  VHS-Streamer — автоматическая установка"
echo "============================================"
echo "  Каталог:  $APP_DIR"
echo "  Пользователь: $RUN_USER"
echo

# ---------------------------------------------------------------------
# 1. Системные пакеты
# ---------------------------------------------------------------------
echo "[1/7] Системные пакеты..."
if ! command -v apt-get >/dev/null 2>&1; then
    echo "[!] Поддерживаются Ubuntu/Debian (нужен apt-get)."
    exit 1
fi

$SUDO apt-get update -qq
$SUDO env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
    python3 python3-venv python3-pip \
    ffmpeg v4l-utils \
    curl ca-certificates xz-utils

if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    echo "[!] Не удалось установить системный FFmpeg."
    exit 1
fi

# ---------------------------------------------------------------------
# 2. Группа video и драйверы карт захвата
# ---------------------------------------------------------------------
echo
echo "[2/7] Карты захвата..."
$SUDO groupadd -f video
$SUDO usermod -aG video "$RUN_USER"

MODULES=()
for mod in tw68 saa7134; do
    if modinfo "$mod" >/dev/null 2>&1; then
        $SUDO modprobe "$mod" 2>/dev/null || true
        MODULES+=("$mod")
    fi
done

if [ "${#MODULES[@]}" -gt 0 ]; then
    printf '%s\n' "${MODULES[@]}" > /tmp/vhs-capture-modules.conf
    $SUDO cp /tmp/vhs-capture-modules.conf /etc/modules-load.d/vhs-capture.conf
    echo "    Драйверы: ${MODULES[*]}"
else
    echo "    Драйверы tw68/saa7134 не найдены — пропускаю."
fi

# ---------------------------------------------------------------------
# 3. Python 3.12 + uv
# ---------------------------------------------------------------------
echo
echo "[3/7] Python и виртуальное окружение..."
export PATH="$RUN_HOME/.local/bin:$PATH"

if ! command -v uv >/dev/null 2>&1; then
    echo "    Устанавливаю uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="$RUN_HOME/.local/bin:$PATH"
fi

if ! command -v uv >/dev/null 2>&1; then
    echo "[!] Не удалось установить uv."
    exit 1
fi

uv python install 3.12

if [ -x ".venv/bin/python" ] && \
   .venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
    echo "    .venv уже подходит."
else
    echo "    Создаю .venv на Python 3.12..."
    uv venv --clear --python 3.12 .venv
fi

VENV_PY="$APP_DIR/.venv/bin/python"

# ---------------------------------------------------------------------
# 4. Python-зависимости
# ---------------------------------------------------------------------
echo
echo "[4/7] Python-зависимости..."

REQS="requirements-server.txt"
if [ ! -f "$REQS" ]; then
    REQS="requirements-linux.txt"
fi
if [ ! -f "$REQS" ]; then
    echo "[!] Не найден requirements-server.txt / requirements-linux.txt."
    exit 1
fi

uv pip install --python "$VENV_PY" -r "$REQS"

# ---------------------------------------------------------------------
# 5. MediaMTX и системный FFmpeg
# ---------------------------------------------------------------------
echo
echo "[5/7] MediaMTX / FFmpeg..."
mkdir -p bin
ln -sfn /usr/bin/ffmpeg  bin/ffmpeg
ln -sfn /usr/bin/ffprobe bin/ffprobe

"$VENV_PY" - <<'PY'
import bootstrap
try:
    bootstrap.install_mediamtx()
except Exception as exc:
    print(f"[!] MediaMTX не установлен: {exc}")
PY

if [ ! -x "bin/mediamtx" ]; then
    echo "[!] Не удалось установить MediaMTX. Проверьте интернет/доступ к GitHub."
    exit 1
fi

# ---------------------------------------------------------------------
# 6. Конфигурация
# ---------------------------------------------------------------------
echo
echo "[6/7] Конфигурация..."

if [ ! -s config.yaml ]; then
    cp config.example.yaml config.yaml
    "$VENV_PY" - <<'PY'
import os
import secrets
from pathlib import Path

import yaml

p = Path("config.yaml")
cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
server = cfg.setdefault("server", {})
server["host"] = "0.0.0.0"
server["port"] = 8100
server["secret_key"] = secrets.token_hex(32)

security = cfg.setdefault("security", {})
security["auth_enabled"] = True
password = secrets.token_urlsafe(12)
security["users"] = [{"username": "admin", "password": password, "role": "admin"}]
security["api_token"] = secrets.token_urlsafe(32)
security["session_lifetime_hours"] = 24

mtx = cfg.setdefault("mediamtx", {})
mtx["binary"] = "./bin/mediamtx"
mtx["config"] = "./mediamtx.yml"

archive = cfg.setdefault("archive", {})
archive["enabled"] = False
archive["path"] = ""
cfg["cameras"] = []
cfg["streams"] = []

p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
cred = Path("install-credentials.txt")
cred.write_text(
    "VHS-Streamer\n"
    f"URL: http://127.0.0.1:8100\n"
    "Login: admin\n"
    f"Password: {password}\n"
    f"API token: {security['api_token']}\n",
    encoding="utf-8",
)
os.chmod(cred, 0o600)
print(f"    Создан config.yaml. Пароль: {password}")
PY
else
    "$VENV_PY" - <<'PY'
from pathlib import Path

import yaml

p = Path("config.yaml")
cfg = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
mtx = cfg.setdefault("mediamtx", {})
if not mtx.get("binary") or str(mtx.get("binary")).endswith(".exe"):
    mtx["binary"] = "./bin/mediamtx"
p.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
print("    Существующий config.yaml сохранён.")
PY
fi

# ---------------------------------------------------------------------
# 7. systemd
# ---------------------------------------------------------------------
echo
echo "[7/7] systemd-сервис..."

if ! command -v systemctl >/dev/null 2>&1 || [ ! -d /run/systemd/system ]; then
    echo "[!] systemd не найден. Запустите вручную: ./start.sh"
    exit 0
fi

$SUDO tee /etc/systemd/system/vhs-streamer.service >/dev/null <<EOF
[Unit]
Description=VHS-Streamer video surveillance server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=$RUN_USER
Group=video
SupplementaryGroups=video
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/.venv/bin/python $APP_DIR/app.py
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

if [ "$(id -u)" -eq 0 ] && [ "$RUN_USER" != "root" ]; then
    chown -R "$RUN_USER:$RUN_USER" "$APP_DIR" 2>/dev/null || true
fi

$SUDO systemctl daemon-reload
$SUDO systemctl enable vhs-streamer >/dev/null
$SUDO systemctl restart vhs-streamer

sleep 4
if $SUDO systemctl is-active --quiet vhs-streamer; then
    echo "    Сервис запущен."
else
    echo "    [!] Сервис не активен. Логи:"
    $SUDO journalctl -u vhs-streamer -n 20 --no-pager || true
    exit 1
fi

# ---------------------------------------------------------------------
# Готово
# ---------------------------------------------------------------------
IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
echo "============================================"
echo "  VHS-Streamer установлен"
echo "============================================"
echo "  Web UI:  http://${IP:-127.0.0.1}:8100"
echo "  Логин:   admin"
if [ -f install-credentials.txt ]; then
    echo "  Пароль:  см. $APP_DIR/install-credentials.txt"
fi
echo "  Сервис:  systemctl status vhs-streamer"
echo
echo "  Камеры добавляются в веб-интерфейсе."
echo "  Для аналоговых входов используйте /dev/video0…,"
echo "  предварительно убедившись, что на входе есть сигнал."
echo

exit 0
