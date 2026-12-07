from pathlib import Path
p = Path("deploy/stage/proc_tree.py")
t = p.read_text(encoding="utf-8")
start = t.index("def _exe_under(")
end = t.index("def kill_tree(")
new = '''def _exe_under(proc: psutil.Process, folder: Path) -> bool:
    try:
        exe = proc.exe() or ""
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
    if not exe:
        return False
    try:
        Path(exe).resolve().relative_to(folder.resolve())
        return True
    except (ValueError, OSError):
        return str(Path(exe)).lower().startswith(str(folder).lower())


'''
t = t[:start] + new + t[end:]
p.write_text(t, encoding="utf-8")
print("function rewritten")
