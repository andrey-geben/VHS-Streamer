"""Автовозврат камеры в домашний пресет после прекращения движения."""
import logging
import sqlite3
import threading
import time

from events_manager import EVENTS_DB_PATH
from typing import Dict, List, Optional, Set, Tuple, Union

log = logging.getLogger("ptz_autohome")
_last_manual: Dict[str, float] = {}
_last_sent: Dict[str, float] = {}


def touch(camera_id: str) -> None:
    """Отметить ручную команду оператора — автовозврат подождёт."""
    _last_manual[str(camera_id)] = time.time()


def _last_motion(camera_id: str) -> Tuple[float, bool]:
    try:
        connection = sqlite3.connect(str(EVENTS_DB_PATH), timeout=5)
        row = connection.execute(
            "SELECT ts, is_active FROM events WHERE camera_id=? "
            "AND topic LIKE '%MotionDetector%' ORDER BY ts DESC LIMIT 1",
            (str(camera_id),),
        ).fetchone()
        connection.close()
        if row:
            return float(row[0]), bool(row[1])
    except Exception as error:  # noqa: BLE001
        log.debug("events read failed: %s", error)
    return 0.0, False


def _watch(config_getter) -> None:
    import onvif_client as onvif

    while True:
        time.sleep(5)
        config_data = config_getter() or {}
        by_id = {str(c.get("id")): c for c in config_data.get("cameras") or []}
        for camera_id, camera in by_id.items():
            settings = camera.get("ptz_auto_home") or {}
            if not settings.get("enabled"):
                continue
            idle_seconds = max(10, int(settings.get("idle_seconds") or 30))
            preset = str(settings.get("preset") or camera.get("ptz_home_preset") or "").strip()
            if not preset:
                continue
            last_motion, active = _last_motion(camera_id)
            now = time.time()
            if active:
                continue
            if not last_motion or now - last_motion < idle_seconds:
                continue
            if now - last_motion > 30 * 60:
                continue
            if now - _last_manual.get(camera_id, 0) < idle_seconds:
                continue
            if now - _last_sent.get(camera_id, 0) < 20:
                continue

            ptz = camera.get("ptz") or {}
            endpoint = "http://%s:%s/onvif/device_service" % (
                ptz.get("ip") or "127.0.0.1", ptz.get("port") or 80,
            )
            try:
                info = onvif.get_ptz_info(endpoint, ptz.get("user") or "", ptz.get("password") or "")
                profile = info.get("profile_token") or ""
                if profile and onvif.ptz_goto_preset(
                    endpoint, ptz.get("user") or "", ptz.get("password") or "", profile, preset
                ):
                    _last_sent[camera_id] = now
                    log.info("автовозврат: камера %s -> пресет %s (простой %s с)", camera_id, preset, int(now - last_motion))
            except Exception as error:  # noqa: BLE001
                log.warning("автовозврат не удался: %s", error)


def start(config_getter) -> None:
    threading.Thread(target=_watch, args=(config_getter,), daemon=True, name="ptz-autohome").start()
    log.info("автовозврат PTZ запущен")
