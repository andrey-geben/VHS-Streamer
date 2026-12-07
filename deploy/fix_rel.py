from pathlib import Path
p = Path("deploy/stage/proc_tree.py")
t = p.read_text(encoding="utf-8")
old = "    return Path(exe).resolve().is_relative_to(folder.resolve())"
new = """    resolved = Path(exe).resolve()
    try:
        resolved.relative_to(folder.resolve())
        return True
    except ValueError:
        return False"""
if old in t:
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("proc_tree patched")
else:
    print("pattern not found")
