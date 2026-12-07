from pathlib import Path
p = Path("deploy/stage/integrations.py")
t = p.read_text(encoding="utf-8")
t = t.replace('''    if not _integration_key_ok():
        return jsonify({"error": "unauthorized"}), 401''',
'''    if not _integration_key_ok():
        return jsonify({
            "error": "unauthorized",
            "has_header": bool(request.headers.get("X-VHS-Key")),
            "header_len": len(request.headers.get("X-VHS-Key") or ""),
        }), 401''')
p.write_text(t, encoding="utf-8")
print("diagnostic return added")
