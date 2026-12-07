from pathlib import Path
p = Path("deploy/stage/camera.py")
t = p.read_text(encoding="utf-8")
old = "        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)"
new = """        try:
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG, params)
        except TypeError:
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)"""
if old in t:
    t = t.replace(old, new, 1)
    p.write_text(t, encoding="utf-8")
    print("fallback added")
else:
    print("pattern not found")
