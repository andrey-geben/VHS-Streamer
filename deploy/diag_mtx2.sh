#!/bin/bash
tail -n 60 /tmp/vhs-streamer.log | tr -d '\000' | sed 's/\x1b\[[0-9;]*m//g' | tail -40
echo "== requests =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
for path in ("/1_s1/index.m3u8", "/1_s1/main_stream.m3u8"):
    try:
        data = urllib.request.urlopen("http://127.0.0.1:8888" + path, timeout=8).read()
        print(path, "200", len(data))
    except Exception as error:
        print(path, "ERR", error)
PY
