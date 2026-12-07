#!/bin/bash
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
import yaml

config = yaml.safe_load(open("/opt/vhs-streamer/config.yaml", encoding="utf-8"))
key = (config.get("integration") or {}).get("api_key") or ""
print("key length:", len(key))
request = urllib.request.Request(
    "http://127.0.0.1:8100/api/integration/streams",
    headers={"X-VHS-Key": key},
)
try:
    body = urllib.request.urlopen(request, timeout=10).read().decode("utf-8", "ignore")
    print("streams 200", body[:300])
except Exception as error:
    print("streams ERR", error)
    if hasattr(error, "read"):
        print(error.read(200))
PY
echo "== route code =="
grep -n -A5 'api/integration/streams' /opt/vhs-streamer/integrations.py | head -12
