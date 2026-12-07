#!/bin/bash
cd /opt/vhs-streamer || exit 1
tar xzf /tmp/stage_py36.tar.gz -C /opt/vhs-streamer
echo "extracted"
grep -c 'sso?token=debug' app.py || true
pkill -9 -f 'venv/bin/python' 2>/dev/null || true
sleep 3
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 45
ps -eo pid,etime,cmd | grep 'app.py' | grep -v grep
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import requests
s = requests.Session()
s.post("http://127.0.0.1:8100/login", data={"username": "admin", "password": "VhsServer!2026"}, timeout=10)
page = s.get("http://127.0.0.1:8100/cameras", timeout=10).text
i = page.find("/sso?token=")
print("link:", page[i:i+70] if i >= 0 else "none")
PY
