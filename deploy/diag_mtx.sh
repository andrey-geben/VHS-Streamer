#!/bin/bash
echo "== mediamtx lines =="
grep -iE 'mediamtx|HLS|error' /tmp/vhs-streamer.log | tail -20
echo "== version =="
/opt/vhs-streamer/bin/mediamtx --version 2>&1
