#!/bin/bash
cd /opt/vhs-streamer || exit 1
.venv/bin/python - <<'PY'
import yaml
path = "config.yaml"
cfg = yaml.safe_load(open(path, encoding="utf-8")) or {}
token = str((cfg.get("security") or {}).get("api_token") or "").strip()
cfg.setdefault("integration", {})["api_key"] = token
yaml.safe_dump(cfg, open(path, "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print("integration key set, len:", len(token))
PY
pkill -9 -f 'venv/bin/python' 2>/dev/null || true
sleep 3
nohup .venv/bin/python app.py >/tmp/vhs-streamer.log 2>&1 &
sleep 45
ss -ltn 2>/dev/null | grep -E '8100|8888'
