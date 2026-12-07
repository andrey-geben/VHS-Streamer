#!/bin/bash
echo "== hls variant =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import re
import urllib.request

base = "http://127.0.0.1:8888/1_s1/index.m3u8"
master = urllib.request.urlopen(base, timeout=8).read().decode("utf-8", "ignore")
print(master.strip()[:200])
match = re.search(r"^(?!#)(\S+)$", master, re.M)
if match:
    url = "http://127.0.0.1:8888/1_s1/" + match.group(1)
    try:
        body = urllib.request.urlopen(url, timeout=8).read().decode("utf-8", "ignore")
        print("variant OK", len(body), "segments:", body.count(".ts"))
        print(body[:200])
    except Exception as error:
        print("variant ERR", error)
PY
echo "== camera rtsp test =="
timeout 20 /opt/vhs-streamer/bin/ffmpeg -nostdin -loglevel error -rtsp_transport tcp -i 'rtsp://admin:Michel1973@192.168.1.64/Streaming/Channels/101' -frames:v 1 -f null - 2>&1 | head -5
echo "exit=$?"
