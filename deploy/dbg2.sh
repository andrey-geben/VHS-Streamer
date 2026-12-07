#!/bin/bash
grep -a 'key check failed' /tmp/vhs-streamer.log | tail -3
grep -a -n 'integration/streams' /tmp/vhs-streamer.log | tail -3
