#!/bin/bash
echo "== app.py routes =="
grep -n 'api/integration' /opt/vhs-streamer/app.py | head -10
echo "== integrations helper =="
sed -n '1,40p' /opt/vhs-streamer/integrations.py
echo "== debug log =="
grep -a 'key check failed' /tmp/vhs-streamer.log | tail -3
echo "== config keys =="
grep -n -A2 '^integration:' /opt/vhs-streamer/config.yaml
grep -c 'api_key' /opt/vhs-streamer/config.yaml
