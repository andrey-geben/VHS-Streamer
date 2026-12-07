#!/bin/bash
sleep 20
echo "== processes =="
pgrep -af 'app.py|mediamtx|ffmpeg' | head -5
echo "== paths =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import json
import urllib.request
try:
    data = json.loads(urllib.request.urlopen("http://127.0.0.1:9997/v3/paths/list", timeout=5).read())
    for item in data.get("items", []):
        print(item.get("name"), "ready=", item.get("ready"), "readers=", item.get("readerCount"))
except Exception as error:
    print("paths ERR", error)
PY
echo "== http =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
for name, url in (("root", "http://127.0.0.1:8100/"),
                  ("tv", "http://127.0.0.1:8100/tv"),
                  ("version", "http://127.0.0.1:8100/api/tv/app/version"),
                  ("hls", "http://127.0.0.1:8888/1_s1/index.m3u8")):
    try:
        body = urllib.request.urlopen(url, timeout=8).read()
        print(name, "200", len(body))
    except Exception as error:
        print(name, "ERR", error)
PY
echo "== new ui marker =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import urllib.request
html = urllib.request.urlopen("http://127.0.0.1:8100/tv", timeout=8).read().decode("utf-8", "ignore")
for marker in ("Справочник: уровни", "Группировка перетаскиванием", "Коды доступа"):
    print(marker, marker in html)
PY
echo "== log errors =="
grep -iE 'error|traceback' /tmp/vhs-streamer.log | tail -5
