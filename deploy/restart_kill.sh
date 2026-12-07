#!/bin/bash
pkill -9 -f 'venv/bin/python' 2>/dev/null || true
sleep 3
ps -eo pid,cmd | grep 'app.py' | grep -v grep || echo "no app process"
cd /opt/vhs-streamer || exit 1
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 45
ps -eo pid,etime,cmd | grep 'app.py' | grep -v grep
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request, urllib.error, yaml
config = yaml.safe_load(open("/opt/vhs-streamer/config.yaml", encoding="utf-8"))
key = (config.get("integration") or {}).get("api_key") or ""
request = urllib.request.Request("http://127.0.0.1:8100/api/integration/streams", headers={"X-VHS-Key": key})
try:
    body = urllib.request.urlopen(request, timeout=10).read().decode("utf-8", "ignore")
    print("streams 200", body[:160])
except urllib.error.HTTPError as error:
    print("streams HTTP", error.code, error.read(160))
PY
