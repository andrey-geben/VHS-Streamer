#!/bin/bash
grep -c 'has_header' /opt/vhs-streamer/integrations.py
pkill -9 -f 'vhs-streamer/.venv/bin/python app.py' 2>/dev/null || true
pkill -9 -f 'vhs-streamer/.venv/bin/python -B app.py' 2>/dev/null || true
sleep 2
cd /opt/vhs-streamer || exit 1
find . -name '__pycache__' -maxdepth 2 -type d -exec rm -rf {} + 2>/dev/null || true
nohup .venv/bin/python -B app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 40
ss -ltn 2>/dev/null | grep -E '8100|8888'
