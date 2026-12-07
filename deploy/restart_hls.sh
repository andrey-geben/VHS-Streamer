#!/bin/bash
cd /opt/vhs-streamer || exit 1
sed -i 's/^hls: false$/hls: true/' mediamtx.yml
grep -q '^hlsAddress:' mediamtx.yml || sed -i '/^hls: true$/a hlsAddress: :8888' mediamtx.yml
grep -nE '^hls:|^hlsAddress:' mediamtx.yml
tar xzf /tmp/stage_py36.tar.gz -C /opt/vhs-streamer
pkill -9 -f '/opt/vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
sleep 2
nohup /opt/vhs-streamer/.venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 45
echo "--- ports ---"
ss -ltn 2>/dev/null | grep -E '8100|8888|8889|8554'
echo "--- checks ---"
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import http.cookiejar
import urllib.parse
import urllib.request

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
try:
    response = opener.open("http://127.0.0.1:8100/login",
                           data=urllib.parse.urlencode({"username": "admin", "password": "VhsServer!2026"}).encode(),
                           timeout=10)
    print("login:", response.getcode())
    html = opener.open("http://127.0.0.1:8100/tv", timeout=10).read().decode("utf-8", "ignore")
    print("tv length:", len(html))
    for marker in ("Справочник: уровни", "Группировка перетаскиванием", "Коды доступа", "Приложение"):
        print(marker, marker in html)
except Exception as error:
    print("login ERR", error)

for name, url in (("hls", "http://127.0.0.1:8888/1_s1/index.m3u8"),
                  ("version", "http://127.0.0.1:8100/api/tv/app/version")):
    try:
        body = urllib.request.urlopen(url, timeout=10).read()
        print(name, "200", len(body))
    except Exception as error:
        print(name, "ERR", error)
PY
echo "--- errors ---"
grep -iE 'traceback|ERROR' /tmp/vhs-streamer.log | tail -6
