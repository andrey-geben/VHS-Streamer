"""PTZ для оператора: права, аудит, возврат «домой» и пресеты."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from flask import Blueprint, jsonify, request

import auth as auth_mod
import onvif_client as onvif
import ptz_autohome

ptz_bp = Blueprint("ptz", __name__)
log = logging.getLogger("security")
_profile_cache: dict[str, tuple[str, dict]] = {}
_cruises: dict[str, object] = {}


def _cfg():
    return auth_mod.current_app.config.get("APP_CONFIG", {}) or {}


def _camera(camera_id: str):
    for camera in _cfg().get("cameras") or []:
        if str(camera.get("id")) == str(camera_id):
            return camera
    return None


def _endpoint(camera: dict) -> str:
    ptz = camera.get("ptz") or {}
    host = ptz.get("ip") or ""
    port = int(ptz.get("port") or 80)
    if not host:
        source = urlparse(str(camera.get("source") or ""))
        host = source.hostname or ""
        port = source.port or 80
    return f"http://{host}:{port}/onvif/device_service"


def _creds(camera: dict) -> tuple[str, str]:
    ptz = camera.get("ptz") or {}
    if ptz.get("user"):
        return ptz["user"], ptz.get("password") or ""
    source = urlparse(str(camera.get("source") or ""))
    return source.username or "", source.password or ""


def _info(camera: dict) -> dict:
    endpoint = _endpoint(camera)
    user, password = _creds(camera)
    cached = _profile_cache.get(endpoint)
    if cached and cached[1]:
        return cached[1]
    info = onvif.get_ptz_info(endpoint, user, password) or {}
    _profile_cache[endpoint] = (endpoint, info)
    return info


def _profile(camera: dict) -> str:
    info = _info(camera)
    profiles = info.get("profiles") or []
    if profiles:
        return str(profiles[0].get("token") or profiles[0].get("profile_token") or "")
    return str(info.get("profile_token") or "")


def _user_allowed(camera: dict) -> bool:
    user = auth_mod.get_current_user() or {}
    if user.get("role") == "admin":
        return True
    for record in ((_cfg().get("security") or {}).get("users") or []):
        if record.get("username") == user.get("username"):
            if not record.get("ptz"):
                return False
            allowed = record.get("cameras")
            if allowed is None or "*" in allowed:
                return True
            return str(camera.get("id")) in [str(x) for x in allowed]
    return False


def _guard(camera_id):
    camera = _camera(camera_id)
    if not camera:
        return None, (jsonify({"error": "camera not found"}), 404)
    if not (camera.get("ptz") or {}).get("enabled"):
        return None, (jsonify({"error": "PTZ disabled"}), 400)
    if not _user_allowed(camera):
        return None, (jsonify({"error": "forbidden"}), 403)
    return camera, None



def _go_home(camera: dict) -> bool:
    """Вернуть камеру в исходное положение: пресет, если задан, иначе GotoHomePosition."""
    user, password = _creds(camera)
    endpoint = _endpoint(camera)
    profile = _profile(camera)
    preset = str(camera.get("ptz_home_preset") or "").strip()
    if preset:
        return bool(onvif.ptz_goto_preset(endpoint, user, password, profile, preset))
    return bool(onvif.ptz_home(endpoint, user, password, profile))


@ptz_bp.post("/api/ptz/<camera_id>/move")
def ptz_move(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    ptz_autohome.touch(camera_id)
    payload = request.get_json(silent=True) or {}
    user, password = _creds(camera)
    try:
        if not _profile(camera):
            return jsonify({"error": "камера не поддерживает PTZ (нет профиля ONVIF)"}), 501
        result = onvif.ptz_move(
            _endpoint(camera), user, password, _profile(camera),
            pan=float(payload.get("x") or 0),
            tilt=float(payload.get("y") or 0),
            zoom=float(payload.get("zoom") or 0),
            duration=float(payload.get("duration") or 0.5),
        )
        if not result:
            return jsonify({"error": "камера отклонила команду PTZ"}), 502
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    log.info("PTZ move camera=%s user=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"))
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/stop")
def ptz_stop(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        onvif.ptz_stop(_endpoint(camera), user, password, _profile(camera))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/home/set")
def ptz_set_home(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    if not _profile(camera):
        return jsonify({"error": "камера не поддерживает PTZ"}), 501
    user, password = _creds(camera)
    if not onvif.ptz_set_home(_endpoint(camera), user, password, _profile(camera)):
        return jsonify({"error": "камера отклонила SetHomePosition"}), 502
    log.info("PTZ set home camera=%s user=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"))
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/home")
def ptz_home(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        if not _profile(camera):
            return jsonify({"error": "камера не поддерживает PTZ"}), 501
        if not _go_home(camera):
            return jsonify({"error": "камера отклонила команду"}), 502
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    log.info("PTZ home camera=%s user=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"))
    return jsonify({"ok": True})


@ptz_bp.get("/api/ptz/<camera_id>/presets")
def ptz_presets(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    try:
        info = _info(camera)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"presets": info.get("presets") or [], "profile": _profile(camera)})


@ptz_bp.post("/api/ptz/<camera_id>/preset/<preset>")
def ptz_preset(camera_id, preset):
    camera, error = _guard(camera_id)
    if error:
        return error
    ptz_autohome.touch(camera_id)
    user, password = _creds(camera)
    try:
        onvif.ptz_goto_preset(_endpoint(camera), user, password, _profile(camera), str(preset))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/preset/<preset>/set")
def ptz_set_preset(camera_id, preset):
    camera, error = _guard(camera_id)
    if error:
        return error
    name = (request.get_json(silent=True) or {}).get("name") or f"Preset {preset}"
    user, password = _creds(camera)
    try:
        onvif.ptz_set_preset(_endpoint(camera), user, password, _profile(camera), str(preset), name)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/cruise/start")
def ptz_cruise_start(camera_id):
    import threading
    import time as _time

    camera, error = _guard(camera_id)
    if error:
        return error
    config = camera.get("ptz_cruise") or {}
    presets = [str(x) for x in (config.get("presets") or [])]
    dwell = max(5, int(config.get("dwell_seconds") or 20))
    if not presets:
        return jsonify({"error": "круиз не настроен (нет пресетов)"}), 400
    if camera_id in _cruises:
        return jsonify({"ok": True, "already": True})
    user, password = _creds(camera)
    endpoint = _endpoint(camera)
    profile = _profile(camera)
    stop_event = threading.Event()

    def _loop():
        index = 0
        while not stop_event.is_set():
            preset = presets[index % len(presets)]
            try:
                onvif.ptz_goto_preset(endpoint, user, password, profile, preset)
            except Exception:  # noqa: BLE001
                pass
            index += 1
            stop_event.wait(dwell)
        try:
            _go_home(camera)
        except Exception:  # noqa: BLE001
            pass

    thread = threading.Thread(target=_loop, daemon=True, name=f"cruise-{camera_id}")
    _cruises[camera_id] = stop_event
    thread.start()
    log.info("PTZ cruise start camera=%s user=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"))
    return jsonify({"ok": True, "presets": presets, "dwell": dwell})


@ptz_bp.post("/api/ptz/<camera_id>/cruise/stop")
def ptz_cruise_stop(camera_id):
    event = _cruises.pop(camera_id, None)
    if event:
        event.set()
    return jsonify({"ok": True})


def _imaging_route(camera_id, focus=False, iris=False):
    camera, error = _guard(camera_id)
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    try:
        direction = float(payload.get("direction") or 0)
        speed = max(0.1, min(1.0, abs(float(payload.get("speed") or 0.5))))
    except (TypeError, ValueError):
        direction, speed = 0.0, 0.5
    user, password = _creds(camera)
    token = _profile(camera)
    if not token:
        return jsonify({"error": "камера не поддерживает управление объективом"}), 501
    try:
        if direction == 0:
            result = onvif.imaging_stop(_endpoint(camera), user, password, token)
        else:
            sign = 1.0 if direction > 0 else -1.0
            result = onvif.imaging_move(
                _endpoint(camera), user, password, token,
                focus_speed=sign * speed if focus else None,
                iris_speed=sign * speed if iris else None,
            )
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    if not result:
        return jsonify({"error": "камера не поддерживает Imaging (фокус/диафрагма)"}), 501
    log.info("PTZ imaging %s camera=%s user=%s direction=%s",
             "focus" if focus else "iris", camera_id,
             (auth_mod.get_current_user() or {}).get("username"), direction)
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/focus")
def ptz_focus(camera_id):
    return _imaging_route(camera_id, focus=True)


@ptz_bp.post("/api/ptz/<camera_id>/iris")
def ptz_iris(camera_id):
    return _imaging_route(camera_id, iris=True)
