#!/bin/bash
ps -eo pid,etime,cmd | grep -E 'python.*app\.py' | grep -v grep
ss -ltnp 2>/dev/null | grep 8100
tail -5 /tmp/vhs-streamer.log | tr -d '\000'
