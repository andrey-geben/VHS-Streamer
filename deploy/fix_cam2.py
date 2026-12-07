from pathlib import Path
p = Path("deploy/stage/camera.py")
t = p.read_text(encoding="utf-8")
t = t.replace("""        if self.open_timeout_ms:
            params += [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms]
        if self.read_timeout_ms:
            params += [cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms]""",
"""        if self.open_timeout_ms and hasattr(cv2, "CAP_PROP_OPEN_TIMEOUT_MSEC"):
            params += [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, self.open_timeout_ms]
        if self.read_timeout_ms and hasattr(cv2, "CAP_PROP_READ_TIMEOUT_MSEC"):
            params += [cv2.CAP_PROP_READ_TIMEOUT_MSEC, self.read_timeout_ms]""")
p.write_text(t, encoding="utf-8")
print("guards:", t.count("hasattr(cv2"))
