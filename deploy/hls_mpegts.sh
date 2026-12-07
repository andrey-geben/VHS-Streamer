#!/bin/bash
cd /opt/vhs-streamer || exit 1
sed -i '/^hlsVariant:/d;/^hlsSegmentDuration:/d;/^hlsSegmentCount:/d;/^hlsPartDuration:/d;/^hlsAlwaysRemux:/d' mediamtx.yml
sed -i '/^hlsAddress: :8888$/a hlsVariant: mpegts\nhlsSegmentDuration: 1s\nhlsSegmentCount: 5\nhlsPartDuration: 200ms\nhlsAlwaysRemux: false' mediamtx.yml
grep -nE '^hls' mediamtx.yml
pkill -9 -f 'vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
pkill -9 -f 'vhs-streamer/bin/mediamtx' 2>/dev/null || true
sleep 2
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 45
echo "--- hls ---"
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
try:
    body = urllib.request.urlopen("http://127.0.0.1:8888/1_s1/index.m3u8", timeout=10).read().decode("utf-8", "ignore")
    print(body[:400])
except Exception as error:
    print("ERR", error)
PY
