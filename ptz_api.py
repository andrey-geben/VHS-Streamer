"""PTZ для оператора: права, аудит и возврат «домой»."""
from __future__ import annotations

import logging
from urllib.parse import urlparse

from flask import Blueprint, jsonify, request

import auth as auth_mod
import onvif_client as onvif

ptz_bp = Blueprint("ptz", __name__)
log = logging.getLogger("security")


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
    user = ptz.get("user") or ""
    password = ptz.get("password") or ""
    if not user:
        source = urlparse(str(camera.get("source") or ""))
        user = source.username or ""
        password = source.password or ""
    return user, password


def _user_allowed(camera: dict) -> bool:
    user = auth_mod.get_current_user() or {}
    role = user.get("role", "viewer")
    if role == "admin":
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


def _guard(camera_id: str):
    camera = _camera(camera_id)
    if not camera:
        return None, (jsonify({"error": "camera not found"}), 404)
    if not (camera.get("ptz") or {}).get("enabled"):
        return None, (jsonify({"error": "PTZ disabled"}), 400)
    if not _user_allowed(camera):
        return None, (jsonify({"error": "forbidden"}), 403)
    return camera, None


@ptz_bp.post("/api/ptz/<camera_id>/move")
def ptz_move(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    payload = request.get_json(silent=True) or {}
    endpoint = _endpoint(camera)
    user, password = _creds(camera)
    try:
        onvif.ptz_move(
            endpoint, user, password,
            x=float(payload.get("x") or 0),
            y=float(payload.get("y") or 0),
            zoom=float(payload.get("zoom") or 0),
        )
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    log.info("PTZ move camera=%s user=%s x=%s y=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"), payload.get("x"), payload.get("y"))
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/stop")
def ptz_stop(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        onvif.ptz_stop(_endpoint(camera), user, password)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/home")
def ptz_home(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        onvif.ptz_home(_endpoint(camera), user, password)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    log.info("PTZ home camera=%s user=%s", camera_id, (auth_mod.get_current_user() or {}).get("username"))
    return jsonify({"ok": True})


@ptz_bp.get("/api/ptz/<camera_id>/presets")
def ptz_presets(camera_id):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        info = onvif.get_ptz_info(_endpoint(camera), user, password)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify(info)


@ptz_bp.post("/api/ptz/<camera_id>/preset/<int:preset>")
def ptz_preset(camera_id, preset):
    camera, error = _guard(camera_id)
    if error:
        return error
    user, password = _creds(camera)
    try:
        onvif.ptz_goto_preset(_endpoint(camera), user, password, preset)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})


@ptz_bp.post("/api/ptz/<camera_id>/preset/<int:preset>/set")
def ptz_set_preset(camera_id, preset):
    camera, error = _guard(camera_id)
    if error:
        return error
    name = (request.get_json(silent=True) or {}).get("name") or f"Preset {preset}"
    user, password = _creds(camera)
    try:
        onvif.ptz_set_preset(_endpoint(camera), user, password, preset, name)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 502
    return jsonify({"ok": True})
