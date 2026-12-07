#!/bin/bash
cd /opt/vhs-streamer || exit 1
find / -name 'integrations.py' -not -path '*/site-packages/*' 2>/dev/null | head
/opt/vhs-streamer/.venv/bin/python - <<'PY'
import integrations
print("module:", integrations.__file__)
app_module = __import__("app")
url_map = app_module.app.url_map
for rule in url_map.iter_rules():
    if "integration" in rule.rule:
        print(rule.rule, "->", rule.endpoint)
PY
