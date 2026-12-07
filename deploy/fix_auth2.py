import re
from pathlib import Path

p = Path("deploy/stage/integrations.py")
t = p.read_text(encoding="utf-8")

# убираем login_required только у stream_urls
t = re.sub(r"@integration_bp\.get\(\"/api/integration/streams\"\)\s*\n@auth_mod\.login_required\s*\n",
           "@integration_bp.get(\"/api/integration/streams\")\n", t)

# вставляем проверку ключа сразу после def stream_urls():
needle = "def stream_urls():\n"
check = ("def stream_urls():\n"
         "    if not _integration_key_ok():\n"
         "        return jsonify({\"error\": \"unauthorized\"}), 401\n")
if "if not _integration_key_ok():" not in t:
    t = t.replace(needle, check, 1)

p.write_text(t, encoding="utf-8")
print("decorator removed:", "@auth_mod.login_required\ndef stream_urls" not in t)
print("key check:", "if not _integration_key_ok():" in t)
