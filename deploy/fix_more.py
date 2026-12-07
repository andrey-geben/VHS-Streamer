from pathlib import Path

def patch(name, old, new):
    p = Path("deploy/stage") / name
    t = p.read_text(encoding="utf-8")
    if old in t:
        p.write_text(t.replace(old, new, 1), encoding="utf-8")
        print("patched", name)
    else:
        print("skip", name)

patch("twofa_store.py", "sqlite3.connect(DB_PATH, timeout=10)", "sqlite3.connect(str(DB_PATH), timeout=10)")
patch("webauthn_api.py", "sqlite3.connect(DB_PATH, timeout=10)", "sqlite3.connect(str(DB_PATH), timeout=10)")
patch("ptz_autohome.py", "sqlite3.connect(EVENTS_DB_PATH, timeout=5)", "sqlite3.connect(str(EVENTS_DB_PATH), timeout=5)")
patch("streams_api.py", '"hls": False,', '"hls": True,\n            "hlsAddress": ":8888",')
