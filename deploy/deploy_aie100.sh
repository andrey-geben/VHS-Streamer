#!/bin/bash
set -e
STAMP=$(date +%Y%m%d-%H%M)
BACKUP="/opt/vhs-streamer/backup-$STAMP"
mkdir -p "$BACKUP"
cd /opt/vhs-streamer
for item in config.yaml tv.db twofa.db webauthn.db app.py __version__.py; do
  [ -e "$item" ] && cp -a "$item" "$BACKUP"/ || true
done
[ -d templates ] && cp -a templates "$BACKUP"/templates-old || true
echo "backup: $BACKUP"
ls -1 "$BACKUP"
tar xzf /tmp/stage_py36.tar.gz -C /opt/vhs-streamer
echo "code extracted"
ls -1 tv_api.py ptz_api.py ptz_autohome.py
/opt/vhs-streamer/.venv/bin/python /tmp/migrate_config.py
