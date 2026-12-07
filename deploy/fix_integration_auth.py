from pathlib import Path
import re

# --- stage/integrations.py: авторизация по X-VHS-Key ---
p = Path("deploy/stage/integrations.py")
t = p.read_text(encoding="utf-8")

helper = '''

def _integration_key_ok() -> bool:
    import hmac

    expected = str(
        ((current_app.config.get("APP_CONFIG") or {}).get("integration") or {}).get("api_key") or ""
    ).strip()
    supplied = (
        request.headers.get("X-VHS-Key") or request.headers.get("X-API-Token") or ""
    ).strip()
    return bool(expected) and hmac.compare_digest(expected, supplied)

'''
if "_integration_key_ok" not in t:
    t = t.replace("integration_bp = Blueprint", helper + "\nintegration_bp = Blueprint", 1)

t = t.replace('''@integration_bp.get("/api/integration/streams")
@auth_mod.login_required
def stream_urls():''', '''@integration_bp.get("/api/integration/streams")
def stream_urls():
    if not _integration_key_ok() and not auth_mod.current_user():
        return jsonify({"error": "unauthorized"}), 401''')

p.write_text(t, encoding="utf-8")
print("integrations auth patched:", "_integration_key_ok" in t)

# --- stage/app.py: убрать дублирующие маршруты ---
a = Path("deploy/stage/app.py")
at = a.read_text(encoding="utf-8")
start = at.find('@app.get("/api/integration/info")')
if start != -1:
    end = at.find("\nif __name__", start)
    at = at[:start] + at[end:]
    a.write_text(at, encoding="utf-8")
    print("duplicate routes removed")
else:
    print("no duplicate routes")
