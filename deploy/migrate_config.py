# -*- coding: utf-8 -*-
"""Миграция config.yaml AIE100 под текущую версию (Python 3.6)."""
import secrets
import sys

import yaml

PATH = "/opt/vhs-streamer/config.yaml"

with open(PATH, "r", encoding="utf-8") as handle:
    config = yaml.safe_load(handle) or {}

changed = []

integration = config.setdefault("integration", {})
if not integration.get("api_key"):
    integration["api_key"] = secrets.token_urlsafe(32)
    changed.append("integration.api_key")

server = config.setdefault("server", {})
if "mode" not in server:
    server["mode"] = "lan"
    changed.append("server.mode")

cameras = config.get("cameras") or []
for camera in cameras:
    if "scope" not in camera:
        camera["scope"] = 1 if camera.get("shared") else 2
        changed.append("camera %s scope" % camera.get("id"))
    camera.setdefault("level3", "")
    if "ptz_auto_home" not in camera:
        camera["ptz_auto_home"] = {
            "enabled": bool(camera.get("ptz")),
            "idle_seconds": 10,
            "preset": str(camera.get("ptz_home_preset") or "1"),
        }
        changed.append("camera %s ptz_auto_home" % camera.get("id"))

hierarchy = config.setdefault("hierarchy", {})
if not hierarchy.get("level2"):
    floors = sorted({int(c.get("floor") or 0) for c in cameras if str(c.get("floor") or "").strip()})
    hierarchy["level2"] = [{"value": str(f), "label": "%d этаж" % f} for f in floors if f]
    hierarchy.setdefault("level3", [])
    changed.append("hierarchy")

welcome = config.setdefault("welcome", {})
if not welcome.get("object_name"):
    welcome["object_name"] = "VHS-Streamer"
    changed.append("welcome.object_name")

with open(PATH, "w", encoding="utf-8") as handle:
    yaml.safe_dump(config, handle, allow_unicode=True, sort_keys=False)

print("migrated:", ", ".join(changed) if changed else "no changes")
print("cameras:", len(cameras))
