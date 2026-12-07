"""Сопряжение VHS-Streamer с VHS-Viewer и VHS-Security."""

from __future__ import annotations

import os
from urllib.parse import quote

import requests
from flask import Blueprint, current_app, jsonify, render_template, request

import auth as auth_mod
from __version__ import __version__
from preview import raw_path_name



def _integration_key_ok() -> bool:
    import hmac

    import yaml

    from helper import app_dir

    try:
        config = yaml.safe_load(open(str(app_dir() / "config.yaml"), encoding="utf-8")) or {}
    except Exception:
        config = {}
    keys = [
        str((config.get("integration") or {}).get("api_key") or "").strip(),
        str((config.get("security") or {}).get("api_token") or "").strip(),
    ]
    supplied = (
        request.headers.get("X-VHS-Key") or request.headers.get("X-API-Token") or ""
    ).strip()
    return any(bool(k) and hmac.compare_digest(k.encode("utf-8"), supplied.encode("utf-8")) for k in keys)

    expected = str(
        ((current_app.config.get("APP_CONFIG") or {}).get("integration") or {}).get("api_key") or ""
    ).strip()
    supplied = (
        request.headers.get("X-VHS-Key") or request.headers.get("X-API-Token") or ""
    ).strip()
    return bool(expected) and hmac.compare_digest(str(expected).encode("utf-8"), str(supplied).encode("utf-8"))


integration_bp = Blueprint("integrations", __name__)

PARTNERS = [
    ("Viewer", "Аналитика, ALPR и события", os.environ.get("VHS_VIEWER_URL", "")),
    ("Security", "Карта объекта и тревоги", os.environ.get("VHS_SECURITY_URL", "")),
]


def _local_request() -> bool:
    """Запрос пришёл с самой машины Streamer (localhost или её LAN-IP)."""
    addr = (request.remote_addr or "").split("%", 1)[0]
    host = (request.host or "").split(":")[0]
    if addr in ("127.0.0.1", "::1"):
        return True
    # Security может обращаться к Streamer по LAN-IP этой же машины.
    return bool(addr and host and addr == host)


@integration_bp.get("/api/integration/info")
def info():
    return jsonify({
        "app": "VHS-Streamer",
        "version": __version__,
        "role": "video",
        "auth": {"header": "X-VHS-Key", "aliases": ["X-API-Token"]},
        "capabilities": ["rtsp", "archive", "onvif_events", "ptz", "motion"],
        "endpoints": {
            "streams": "/api/integration/streams",
            "cameras": "/api/integration/cameras",
            "info": "/api/integration/info",
        },
    })


@integration_bp.get("/api/integration/partners")
@auth_mod.login_required
def partners():
    result = []
    for name, purpose, url in PARTNERS:
        ok = None
        if url:
            try:
                response = requests.get(url.rstrip("/") + "/api/integration/info", timeout=2)
                ok = response.ok
            except requests.RequestException:
                ok = False
        result.append({"name": name, "purpose": purpose, "url": url, "online": ok})
    return jsonify({"app": "VHS-Streamer", "partners": result})




@integration_bp.get("/api/integration/streams")
def stream_urls():
    if not _integration_key_ok():
        return jsonify({"error": "unauthorized"}), 401
    """Авторизованные WebRTC-URL потоков для доверенных модулей (Security)."""
    cfg = current_app.config.get("APP_CONFIG", {}) or {}
    host = (request.host or "127.0.0.1").split(":")[0]
    # Свежий web-токен вместо read_password: не зависит от того, успел ли
    # MediaMTX синхронизировать пароль потока.
    token = auth_mod.create_mtx_token("admin")
    auth = f"admin:{quote(token)}@"
    local = _local_request()
    url_host = "127.0.0.1" if local else host
    url_auth = "" if local else auth
    camera_names = {c.get("id"): c.get("name") for c in cfg.get("cameras", [])}
    result = []
    for stream in cfg.get("streams", []):
        if not stream.get("enabled", True):
            continue
        sid = str(stream.get("id") or "")
        path = str(stream.get("path") or "")
        result.append({
            "id": sid,
            "camera_id": stream.get("camera_id"),
            "camera_name": camera_names.get(stream.get("camera_id"), stream.get("camera_id")),
            "path": path,
            "requires_auth": not local,
            "local": local,
            "webrtc_url": f"http://{url_auth}{url_host}:8889{path}/",
        })
    return jsonify({"streams": result, "host": host, "local": local})


@integration_bp.get("/api/integration/cameras")
@auth_mod.login_required
def camera_streams():
    """Камеры Streamer с готовыми WebRTC-URL (raw-путь MediaMTX)."""
    cfg = current_app.config.get("APP_CONFIG", {}) or {}
    host = (request.host or "127.0.0.1").split(":")[0]
    token = auth_mod.create_mtx_token("admin")
    auth = f"admin:{quote(token)}@"
    local = _local_request()
    url_host = "127.0.0.1" if local else host
    url_auth = "" if local else auth
    result = []
    for cam in cfg.get("cameras", []):
        if cam.get("enabled") is False:
            continue
        cam_id = str(cam.get("id") or "").strip()
        if not cam_id:
            continue
        path = raw_path_name(cam_id)
        result.append({
            "camera_id": cam_id,
            "name": cam.get("name") or cam_id,
            "type": cam.get("type") or "ip",
            "source": cam.get("source") or "",
            "path": path,
            "requires_auth": not local,
            "local": local,
            "webrtc_url": f"http://{url_auth}{url_host}:8889/{path}/",
        })
    return jsonify({"cameras": result, "host": host, "local": local})


@integration_bp.get("/system")
@auth_mod.login_required
def system_page():
    statuses = []
    for name, purpose, url in PARTNERS:
        online = False
        if url:
            try:
                online = requests.get(url.rstrip("/") + "/api/integration/info", timeout=2).ok
            except requests.RequestException:
                online = False
        statuses.append((name, purpose, url, online))
    return render_template("system.html", partners=statuses)
