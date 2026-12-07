#!/bin/bash
echo "== process =="
ps -eo pid,etime,cmd | grep 'vhs-streamer/.venv/bin/python' | grep -v grep
echo "== service =="
systemctl is-active vhs-streamer; systemctl is-enabled vhs-streamer
echo "== load =="
uptime
free -m | head -2
df -h / | tail -1
echo "== version =="
grep -E 'version|author' /opt/vhs-streamer/__version__.py
echo "== backup =="
ls -d /opt/vhs-streamer/backup-* 2>/dev/null
echo "== files count =="
ls /opt/vhs-streamer/tv_api.py /opt/vhs-streamer/ptz_api.py /opt/vhs-streamer/ptz_autohome.py /opt/vhs-streamer/VHS-TV.apk 2>&1
