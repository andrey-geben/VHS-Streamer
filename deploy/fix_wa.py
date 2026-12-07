from pathlib import Path
p = Path("deploy/stage/app.py")
t = p.read_text(encoding="utf-8")
old = """    logger.warning("WebAuthn не подключён: %s", _wa_exc)"""
new = """    logger.warning("WebAuthn не подключён: %s", _wa_exc)
    try:
        from flask import Blueprint

        webauthn_stub = Blueprint("webauthn", __name__)

        @webauthn_stub.get("/settings/webauthn")
        def webauthn_page():
            return ("<p>WebAuthn недоступен на этом сервере: требуется Python 3.7+. "
                    "Используйте TOTP-аутентификацию.</p>")

        app.register_blueprint(webauthn_stub)
    except Exception as _stub_exc:  # noqa: BLE001
        logger.warning("Заглушка WebAuthn не подключена: %s", _stub_exc)"""
if old in t:
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("webauthn stub added")
else:
    print("pattern not found")
