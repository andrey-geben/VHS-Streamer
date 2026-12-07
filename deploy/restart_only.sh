#!/bin/bash
pkill -9 -f 'vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
sleep 2
cd /opt/vhs-streamer || exit 1
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 40
ss -ltn 2>/dev/null | grep -E '8100|8888'
grep -n 'scope\|floor' config.yaml | head -4
