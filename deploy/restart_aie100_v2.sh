#!/bin/bash
cd /opt/vhs-streamer || exit 1
tar xzf /tmp/stage_py36.tar.gz -C /opt/vhs-streamer
echo "extracted"
pkill -9 -f 'python3 app.py' 2>/dev/null || true
pkill -9 -f '/opt/vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
sleep 2
nohup /opt/vhs-streamer/.venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 6
echo "--- process ---"
pgrep -af 'app.py' | head -3
echo "--- http ---"
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
for name, url in (("root", "http://127.0.0.1:8100/"),
                  ("tv", "http://127.0.0.1:8100/tv"),
                  ("hls", "http://127.0.0.1:8888/1_s1/index.m3u8")):
    try:
        code = urllib.request.urlopen(url, timeout=8).getcode()
        print(name, code)
    except Exception as error:
        print(name, "ERR", error)
PY
echo "--- log ---"
tail -n 30 /tmp/vhs-streamer.log
