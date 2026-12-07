from pathlib import Path
p = Path("deploy/stage/integrations.py")
t = p.read_text(encoding="utf-8")
t = t.replace('    return bool(expected) and hmac.compare_digest(expected, supplied)',
'''    ok = bool(expected) and hmac.compare_digest(expected, supplied)
    if not ok:
        import logging

        logging.getLogger("integrations").warning(
            "key check failed: expected_len=%s supplied_len=%s header=%r",
            len(expected), len(supplied), supplied[:4],
        )
    return ok''')
p.write_text(t, encoding="utf-8")
print("debug added")
