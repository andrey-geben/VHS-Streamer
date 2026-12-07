#!/bin/bash
cd /opt/vhs-streamer || exit 1
.venv/bin/python - <<'PY'
import yaml
cfg = yaml.safe_load(open("config.yaml", encoding="utf-8")) or {}
sec = cfg.setdefault("security", {})
sec["sso_secret"] = "yr3c2sgap1ziflke569vn7wdjqu40xhm"
sec["url"] = "http://192.168.1.102:8300"
yaml.safe_dump(cfg, open("config.yaml", "w", encoding="utf-8"), allow_unicode=True, sort_keys=False)
print("streamer sso configured")
PY
