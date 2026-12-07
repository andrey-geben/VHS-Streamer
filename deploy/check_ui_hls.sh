#!/bin/bash
echo "== ports =="
ss -ltn 2>/dev/null | grep -E '8888|8889|8554|9997|8100'
echo "== mediamtx hls =="
grep -nE '^(hlsAddress|hls|webrtcAddress|apiAddress)' /opt/vhs-streamer/mediamtx.yml | head -10
echo "== login + tv =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import http.cookiejar
import urllib.parse
import urllib.request

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
data = urllib.parse.urlencode({"username": "admin", "password": "VhsServer!2026"}).encode()
response = opener.open("http://127.0.0.1:8100/login", data=data, timeout=10)
print("login:", response.getcode())
html = opener.open("http://127.0.0.1:8100/tv", timeout=10).read().decode("utf-8", "ignore")
print("tv length:", len(html))
for marker in ("Справочник: уровни", "Группировка перетаскиванием", "Коды доступа", "Приложения"):
    print(marker, marker in html)
PY
echo "== 1_s1 =="
tail -n 15 /tmp/vhs-streamer.log | grep -E '1_s1|transcode|Raw|поток' || true
