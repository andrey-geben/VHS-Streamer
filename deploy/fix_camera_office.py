# -*- coding: utf-8 -*-
import yaml

PATH = "/opt/vhs-streamer/config.yaml"
with open(PATH, "r", encoding="utf-8") as handle:
    config = yaml.safe_load(handle) or {}

for camera in config.get("cameras") or []:
    if str(camera.get("id")) == "1":
        camera["floor"] = 1
        camera["scope"] = 1
        camera["shared"] = True
        camera["name"] = "Офис"
        camera["location"] = "Офис"

with open(PATH, "w", encoding="utf-8") as handle:
    yaml.safe_dump(config, handle, allow_unicode=True, sort_keys=False)
print("camera updated")
