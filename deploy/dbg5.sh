#!/bin/bash
echo "== remote route =="
sed -n '88,104p' /opt/vhs-streamer/integrations.py
echo "== decorators count =="
grep -c 'login_required' /opt/vhs-streamer/integrations.py
echo "== pyc =="
ls -l /opt/vhs-streamer/__pycache__/integrations*.pyc 2>/dev/null
