#!/bin/bash
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import yaml
from helper import app_dir

path = app_dir() / "config.yaml"
print("path exists:", path.exists(), path)
config = yaml.safe_load(open(str(path), encoding="utf-8")) or {}
key = str((config.get("integration") or {}).get("api_key") or "").strip()
print("config key len:", len(key))
print("integration block:", {k: (v if k != "api_key" else f"<{len(str(v))}>") for k, v in (config.get("integration") or {}).items()})
PY
