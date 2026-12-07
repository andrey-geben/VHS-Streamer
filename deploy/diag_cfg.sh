#!/bin/bash
echo "== camera config =="
grep -nE 'id:|floor:|scope:|level3:|source:|shared:' /opt/vhs-streamer/config.yaml | head -20
echo "== paths =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import json, urllib.request
data = json.loads(urllib.request.urlopen("http://127.0.0.1:9997/v3/paths/list", timeout=5).read())
for item in data.get("items", []):
    print(item.get("name"), "ready=", item.get("ready"), "tracks=", item.get("tracks"))
PY
