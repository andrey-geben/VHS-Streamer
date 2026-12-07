#!/bin/bash
echo "== procs =="
ps -eo user,pid,ppid,cmd | grep -E 'app\.py|mediamtx' | grep -v grep
echo "== docker =="
docker ps 2>&1 | head -5
echo "== units =="
systemctl list-units --all 2>/dev/null | grep -iE 'vhs|streamer|mediamtx' || true
echo "== unit files =="
ls /etc/systemd/system | grep -iE 'vhs|streamer' || true
echo "== /app =="
ls -d /app 2>/dev/null && ls /app | head -5
