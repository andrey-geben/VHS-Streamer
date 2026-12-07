#!/bin/bash
echo "== process =="
ps -eo pid,etime,cmd | grep -E 'app\.py|mediamtx|ffmpeg' | grep -v grep
echo "== service =="
systemctl is-enabled vhs-streamer 2>/dev/null
systemctl is-active vhs-streamer 2>/dev/null
echo "== python =="
/opt/vhs-streamer/.venv/bin/python --version 2>&1
ls -d /opt/vhs-streamer/runtime* 2>/dev/null || echo "no runtime/py36"
echo "== port 8100 =="
ss -ltnp 2>/dev/null | grep 8100
echo "== code =="
cd /opt/vhs-streamer || exit 1
ls tv_api.py ptz_api.py ptz_autohome.py webauthn_api.py 2>&1
grep -E 'version|author' __version__.py 2>/dev/null
echo "== config keys =="
grep -E '^(server|integration|hierarchy):' -A2 config.yaml | head -20
echo "== free space =="
df -h /opt | tail -1
