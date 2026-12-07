#!/bin/bash
cd /opt/vhs-streamer || exit 1
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import yaml
from helper import app_dir

path = app_dir() / "config.yaml"
print("path:", path, "exists:", path.exists())
config = yaml.safe_load(open(str(path), encoding="utf-8")) or {}
key = str((config.get("integration") or {}).get("api_key") or "").strip()
print("key len:", len(key))
print("keys:", list((config.get("integration") or {}).keys()))
PY
