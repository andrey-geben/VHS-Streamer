#!/bin/bash
echo "== master =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
for url in ("http://127.0.0.1:8888/1_s1/index.m3u8",
            "http://127.0.0.1:8888/1_s1/main_stream.m3u8"):
    try:
        body = urllib.request.urlopen(url, timeout=8).read().decode("utf-8", "ignore")
        print("URL", url, "OK")
        print(body[:400])
    except Exception as error:
        print("URL", url, "ERR", error)
PY
echo "== auth/hls config =="
grep -nE '^(authInternalUsers|authMethod|hls|hlsAddress|hlsAlwaysRemux)' /opt/vhs-streamer/mediamtx.yml | head
sed -n '/authInternalUsers:/,/^[a-z]/p' /opt/vhs-streamer/mediamtx.yml | head -20
