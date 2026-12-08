#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Однокомандный деплой VHS-Streamer на Jetson (AIE100).

Пример:
    python deploy/deploy_arm_oneclick.py --host 192.168.1.183 --user admin --password '...'

Что делает:
  1. собирает stage из текущего репозитория (без venv/logs/data/config);
  2. прогоняет downgrade_for_py36.py и deploy/fix_py36_runtime.py;
  3. упаковывает tar.gz;
  4. заливает на устройство, делает backup, распаковывает;
  5. прогоняет py36-fixer, перезапускает systemd-сервис и проверяет порты.

--dry-run — только собрать архив, ничего не заливать.
"""
from __future__ import print_function

import argparse
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCLUDE_DIRS = {".git", ".venv", "logs", "data", "backups", "__pycache__", "bin", "dist", "deploy/_stage"}
EXCLUDE_FILES = {".env"}
EXCLUDE_EXT = {".db", ".log", ".pyc", ".gz", ".zip"}
SERVICE = "vhs-streamer"


def build_stage(stage_dir):
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True)
    for item in ROOT.iterdir():
        name = item.name
        if name in EXCLUDE_DIRS or name in EXCLUDE_FILES or name.startswith(("backup-", "vhs-stage-")):
            continue
        if item.is_dir():
            target = stage_dir / name
            shutil.copytree(item, target, ignore=shutil.ignore_patterns(*EXCLUDE_DIRS))
        else:
            if item.suffix in EXCLUDE_EXT:
                continue
            shutil.copy2(item, stage_dir / name)
    # fixer должен быть на устройстве
    deploy_dir = stage_dir / "deploy"
    deploy_dir.mkdir(exist_ok=True)
    fixer = ROOT / "deploy" / "fix_py36_runtime.py"
    if fixer.exists():
        shutil.copy2(fixer, deploy_dir / "fix_py36_runtime.py")
    print("stage:", stage_dir)
    return stage_dir


def run_downgrade(stage_dir):
    script = ROOT / "downgrade_for_py36.py"
    if script.exists():
        subprocess.run([sys.executable, str(script), str(stage_dir)], check=False)
    fixer = ROOT / "deploy" / "fix_py36_runtime.py"
    if fixer.exists():
        subprocess.run([sys.executable, str(fixer.parent.parent / "deploy" / "fix_py36_runtime.py")],
                       cwd=str(stage_dir), check=False)


def make_archive(stage_dir, archive_path):
    if archive_path.exists():
        archive_path.unlink()
    with tarfile.open(archive_path, "w:gz") as tar:
        for item in stage_dir.iterdir():
            tar.add(item, arcname=item.name)
    print("archive:", archive_path, round(archive_path.stat().st_size / 1024 / 1024, 1), "MB")
    return archive_path


def deploy(archive, host, user, password):
    import paramiko

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, username=user, password=password, timeout=15)
    sftp = client.open_sftp()
    remote_archive = "/tmp/vhs-streamer-deploy.tar.gz"
    sftp.put(str(archive), remote_archive)
    sftp.close()

    remote_script = r'''#!/bin/bash
set -e
STAMP=$(date +%Y%m%d-%H%M)
BACKUP="/opt/vhs-streamer/backup-$STAMP"
mkdir -p "$BACKUP"
cd /opt/vhs-streamer
for item in app.py onvif_server.py onvif_client.py ptz_api.py motion_detector.py tv_api.py diagnostics.py network_api.py templates static; do
  if [ -e "$item" ]; then cp -a "$item" "$BACKUP"/; fi
done
echo "backup: $BACKUP"
systemctl stop vhs-streamer || true
tar xzf /tmp/vhs-streamer-deploy.tar.gz -C /opt/vhs-streamer
cd /opt/vhs-streamer
.venv/bin/python deploy/fix_py36_runtime.py
.venv/bin/python -m py_compile app.py network_api.py onvif_server.py onvif_client.py ptz_api.py motion_detector.py
systemctl start vhs-streamer
sleep 20
systemctl is-active vhs-streamer
ss -ltnp | grep -E '8100|8081|8554|8889' || true
'''
    sftp = client.open_sftp()
    with sftp.open("/tmp/vhs_deploy_remote.sh", "w") as handle:
        handle.write(remote_script)
    sftp.close()

    stdin, stdout, stderr = client.exec_command("sudo -S -p '' bash /tmp/vhs_deploy_remote.sh", timeout=600, get_pty=True)
    stdin.write(password + "\n")
    stdin.flush()
    output = stdout.read().decode("utf-8", "replace") + stderr.read().decode("utf-8", "replace")
    client.close()
    return output


def main():
    parser = argparse.ArgumentParser(description="Деплой VHS-Streamer на Jetson одной командой")
    parser.add_argument("--host", default="192.168.1.183")
    parser.add_argument("--user", default="admin")
    parser.add_argument("--password", default=os.environ.get("VHS_ARM_PASSWORD", ""))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    stage = Path(tempfile.mkdtemp(prefix="vhs-stage-", dir=str(ROOT.parent)))
    try:
        build_stage(stage)
        # fixer внутри stage
        fixer = ROOT / "deploy" / "fix_py36_runtime.py"
        if fixer.exists():
            shutil.copy2(fixer, stage / "fix_py36_runtime.py")
        archive = ROOT / "deploy" / "vhs-streamer-deploy.tar.gz"
        make_archive(stage, archive)
        if args.dry_run:
            print("dry-run: архив готов, деплой пропущен")
            return 0
        if not args.password:
            print("нужен --password или VHS_ARM_PASSWORD")
            return 2
        output = deploy(archive, args.host, args.user, args.password)
        print(output)
        return 0
    finally:
        shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
