#!/bin/bash
echo "== mtx errors =="
grep -a 'mediamtx' /tmp/vhs-streamer.log | tail -15
echo "== hls fetch =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
import urllib.error
for path in ("/1_s1/index.m3u8", "/1_s1/main_stream.m3u8"):
    url = "http://127.0.0.1:8888" + path
    try:
        data = urllib.request.urlopen(url, timeout=8).read()
        print(path, "200", len(data), data[:80])
    except urllib.error.HTTPError as error:
        body = error.read(300).decode("utf-8", "ignore")
        print(path, "HTTP", error.code, body)
    except Exception as error:
        print(path, "ERR", error)
PY
echo "== config =="
grep -nE '^hls|^webrtc|^auth' /opt/vhs-streamer/mediamtx.yml | head
