from pathlib import Path

sec = Path("deploy/stage/security.py")
t = sec.read_text(encoding="utf-8")
t = t.replace("_failures: Dict[str, deque[float]] = defaultdict(deque)",
              "_failures: Dict[str, deque] = defaultdict(deque)")
sec.write_text(t, encoding="utf-8")

cam = Path("deploy/stage/camera.py")
c = cam.read_text(encoding="utf-8")
old = """        params += [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms]
        params += [cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms]"""
new = """        if hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
            params += [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms]
        if hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
            params += [cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms]"""
if old in c:
    c = c.replace(old, new, 1)
    cam.write_text(c, encoding="utf-8")
    print("camera patched")
else:
    print("camera pattern not found")
print("security patched")
