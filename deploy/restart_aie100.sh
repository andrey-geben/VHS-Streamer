#!/bin/bash
PIDS=$(pgrep -f '/opt/vhs-streamer/.venv/bin/python app.py|python3 app.py' || true)
echo "old pids: $PIDS"
for pid in $PIDS; do
  kill "$pid" 2>/dev/null || true
done
sleep 3
if sudo -n true 2>/dev/null; then
  echo "sudo: yes"
  sudo -n systemctl enable vhs-streamer >/dev/null 2>&1 || true
  sudo -n systemctl restart vhs-streamer
  sleep 4
  systemctl is-active vhs-streamer
else
  echo "sudo: no, manual start"
  cd /opt/vhs-streamer
  nohup /opt/vhs-streamer/.venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
  sleep 4
  pgrep -af 'app.py' | head -3
fi
echo "--- port ---"
ss -ltnp 2>/dev/null | grep 8100 || echo "8100 down"
echo "--- http ---"
curl -s -o /dev/null -w "root=%{http_code}\n" http://127.0.0.1:8100/
curl -s -o /dev/null -w "tv=%{http_code}\n" http://127.0.0.1:8100/tv
curl -s -o /dev/null -w "hls=%{http_code}\n" http://127.0.0.1:8888/1_s1/index.m3u8
echo "--- log tail ---"
tail -n 25 /tmp/vhs-streamer.log 2>/dev/null || journalctl -u vhs-streamer -n 20 --no-pager
