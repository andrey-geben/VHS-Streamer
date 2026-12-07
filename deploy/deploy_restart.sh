#!/bin/bash
cd /opt/vhs-streamer || exit 1
tar xzf /tmp/stage_py36.tar.gz -C /opt/vhs-streamer
echo "extracted"
md5sum integrations.py
pkill -9 -f 'vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
sleep 2
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 40
ss -ltn 2>/dev/null | grep -E '8100|8888'
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
import yaml
config = yaml.safe_load(open("/opt/vhs-streamer/config.yaml", encoding="utf-8"))
key = (config.get("integration") or {}).get("api_key") or ""
request = urllib.request.Request("http://127.0.0.1:8100/api/integration/streams", headers={"X-VHS-Key": key})
try:
    body = urllib.request.urlopen(request, timeout=10).read().decode("utf-8", "ignore")
    print("streams 200", body[:200])
except Exception as error:
    print("streams ERR", error)
PY
