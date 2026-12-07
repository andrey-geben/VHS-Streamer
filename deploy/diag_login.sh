#!/bin/bash
echo "== login error =="
grep -n "Exception on /login" -A 25 /opt/vhs-streamer/logs/vhs-streamer.log | tail -30
echo "== 1_s1 status =="
grep -nE "1_s1|transcode|Восстановлен|Raw-поток" /opt/vhs-streamer/logs/vhs-streamer.log | tail -10
