#!/bin/bash
echo "== service unit =="
systemctl cat vhs-streamer 2>/dev/null | head -20
echo "== security log =="
ls -l /opt/vhs-streamer/logs/security.log 2>/dev/null
tail -3 /opt/vhs-streamer/logs/security.log 2>/dev/null
echo "== 2fa page =="
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import http.cookiejar
import urllib.parse
import urllib.request

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
opener.open("http://127.0.0.1:8100/login",
            data=urllib.parse.urlencode({"username": "admin", "password": "VhsServer!2026"}).encode(),
            timeout=10)
for path in ("/settings/2fa", "/streams/diagnostics", "/api/integration/events"):
    try:
        response = opener.open("http://127.0.0.1:8100" + path, timeout=10)
        print(path, response.getcode(), len(response.read()))
    except Exception as error:
        print(path, "ERR", error)
PY
echo "== load =="
uptime
free -m | head -2
