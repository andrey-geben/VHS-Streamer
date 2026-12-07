import re
from pathlib import Path

p = Path("deploy/stage/integrations.py")
t = p.read_text(encoding="utf-8")

start = t.index("def _integration_key_ok()")
end = t.index("integration_bp = Blueprint", start)
helper = '''def _integration_key_ok() -> bool:
    import hmac

    import yaml

    from helper import app_dir

    try:
        config = yaml.safe_load(open(str(app_dir() / "config.yaml"), encoding="utf-8")) or {}
    except Exception:
        config = {}
    expected = str((config.get("integration") or {}).get("api_key") or "").strip()
    supplied = (
        request.headers.get("X-VHS-Key") or request.headers.get("X-API-Token") or ""
    ).strip()
    return bool(expected) and hmac.compare_digest(expected, supplied)


'''
t = t[:start] + helper + t[end:]

# убираем возможный дублирующий чек
t = t.replace("    if not _integration_key_ok() and not auth_mod.get_current_user():\n        return jsonify({\"error\": \"unauthorized\"}), 401\n", "")

p.write_text(t, encoding="utf-8")
print("helper rewritten")
