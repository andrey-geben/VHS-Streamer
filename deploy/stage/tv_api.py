"""Android TV groups, TV-device invites and device API for VHS-Streamer."""
import hashlib
import json
import secrets
import sqlite3
import string
import time
from pathlib import Path
from urllib.parse import urlparse

from flask import (
    Blueprint, Response, current_app, jsonify, redirect, render_template, request,
    send_file, stream_with_context, url_for,
)

import auth as auth_mod
from events_manager import EVENTS_DB_PATH
from helper import app_dir
from typing import List, Optional, Set, Union

tv_bp = Blueprint("tv", __name__)
TV_DB_PATH = Path(app_dir()) / "tv.db"
TV_APK_PATH = Path(app_dir()) / "VHS-TV.apk"

SCHEMA = """
CREATE TABLE IF NOT EXISTS tv_invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    floor INTEGER NOT NULL DEFAULT 1,
    apartment TEXT NOT NULL DEFAULT '',
    max_devices INTEGER NOT NULL DEFAULT 1,
    devices_used INTEGER NOT NULL DEFAULT 0,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    expires_at REAL
);
CREATE TABLE IF NOT EXISTS tv_devices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    apartment TEXT NOT NULL DEFAULT '',
    floor INTEGER NOT NULL DEFAULT 1,
    invite_id INTEGER REFERENCES tv_invites(id) ON DELETE SET NULL,
    selection_json TEXT NOT NULL DEFAULT '[]',
    capability_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    last_seen REAL,
    revoked INTEGER NOT NULL DEFAULT 0
);
"""


GROUPS_SCHEMA = """
CREATE TABLE IF NOT EXISTS tv_groups (
    floor INTEGER PRIMARY KEY,
    name TEXT NOT NULL DEFAULT '',
    networks TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS tv_group_streams (
    floor INTEGER NOT NULL,
    path TEXT NOT NULL,
    PRIMARY KEY (floor, path)
);
"""

LOCATIONS_SCHEMA = """
CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'other',
    note TEXT NOT NULL DEFAULT ''
);
"""

_MAX_CAMERAS = 16


def _db():
    conn = sqlite3.connect(str(TV_DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _init():
    with _db() as db:
        db.executescript(SCHEMA)
        db.executescript(GROUPS_SCHEMA)
        db.executescript(LOCATIONS_SCHEMA)
        count = db.execute("SELECT COUNT(*) AS c FROM locations").fetchone()["c"]
        if not count:
            for name, kind in (("Подъезд", "entrance"), ("Двор", "yard"), ("Паркинг", "parking"), ("Техпомещение", "utility"), ("КПП", "checkpoint")):
                db.execute("INSERT OR IGNORE INTO locations (name, kind) VALUES (?, ?)", (name, kind))
        columns = [row["name"] for row in db.execute("PRAGMA table_info(tv_devices)")]
        group_columns = [row["name"] for row in db.execute("PRAGMA table_info(tv_groups)")]
        if "location" not in group_columns:
            db.execute("ALTER TABLE tv_groups ADD COLUMN location TEXT NOT NULL DEFAULT ''")
        if "ip" not in columns:
            db.execute("ALTER TABLE tv_devices ADD COLUMN ip TEXT NOT NULL DEFAULT ''")
        if "section" not in columns:
            db.execute("ALTER TABLE tv_devices ADD COLUMN section TEXT NOT NULL DEFAULT ''")
        invite_columns = [row["name"] for row in db.execute("PRAGMA table_info(tv_invites)")]
        if "section" not in invite_columns:
            db.execute("ALTER TABLE tv_invites ADD COLUMN section TEXT NOT NULL DEFAULT ''")


_init()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _new_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{raw[:3]}-{raw[3:]}"


def _cfg() -> dict:
    return current_app.config.get("APP_CONFIG", {}) or {}


def _mask_source(source: str) -> str:
    """Скрыть логин/пароль в RTSP-адресе для интерфейса."""
    import re as _re

    value = str(source or "")
    return _re.sub(r"(?<=//)[^/@:]+:[^/@]+@", "***:***@", value)



def _camera_allowed(camera: dict, floor: int, section: str = "") -> bool:
    """Трёхслойная видимость: 1 — весь объект, 2 — уровень, 3 — уровень + группа."""
    if camera.get("enabled") is False:
        return False
    if str(camera.get("location") or "indoor").lower() == "outdoor":
        return True
    scope = camera.get("scope")
    if scope is None:
        scope = 1 if camera.get("shared") else 2
    try:
        scope = int(scope)
    except (TypeError, ValueError):
        scope = 2
    if scope <= 1:
        return True
    try:
        same_level = int(camera.get("floor") or 0) == int(floor)
    except (TypeError, ValueError):
        same_level = False
    if not same_level:
        return False
    if scope == 2:
        return True
    return str(camera.get("level3") or "").strip().lower() == str(section or "").strip().lower()


def _group_streams(floor: int) -> Set[str]:
    with _db() as db:
        rows = db.execute("SELECT path FROM tv_group_streams WHERE floor=?", (floor,)).fetchall()
    return {str(row["path"]).strip("/") for row in rows}


def _allowed_cameras(floor: int, section: str = "") -> List[dict]:
    cfg = _cfg()
    streams = {}
    for stream in cfg.get("streams", []) or []:
        if stream.get("enabled", True) and stream.get("camera_id"):
            streams.setdefault(str(stream["camera_id"]), []).append(stream)
    mapped = _group_streams(floor)
    group_location = ""
    with _db() as db:
        row = db.execute("SELECT location FROM tv_groups WHERE floor=?", (floor,)).fetchone()
        if row:
            group_location = str(row["location"] or "")
    result = []
    for camera in cfg.get("cameras", []) or []:
        camera_id = str(camera.get("id") or "")
        if not camera_id:
            continue
        paths = {str(s.get("path") or "").strip("/") for s in streams.get(camera_id, [])}
        allowed = _camera_allowed(camera, floor, section)
        if not allowed and group_location and str(camera.get("location") or "") == group_location:
            allowed = True
        if not allowed and mapped and (paths & mapped):
            allowed = True
        if not allowed:
            continue
        stream = (streams.get(camera_id) or [None])[0]
        result.append({
            "id": camera_id,
            "name": (stream or {}).get("title") or camera.get("name") or camera_id,
            "floor": int((stream or {}).get("floor") or camera.get("floor") or 0),
            "location": (stream or {}).get("location") or camera.get("location") or "indoor",
            "has_stream": bool(stream),
            "stream_id": stream.get("id") if stream else None,
            "path": stream.get("path") if stream else None,
        })
    return result


def _stream_urls(stream: Optional[dict]) -> dict:
    if not stream:
        return {"webrtc_url": "", "hls_url": ""}
    host = (request.host or "127.0.0.1").split(":")[0]
    raw_path = str(stream.get("path") or "").strip().strip("/")
    path = f"/{raw_path}" if raw_path else ""
    # WHEP/WebRTC for LAN/legacy clients; Caddy will replace host+port later.
    token = auth_mod.create_mtx_token("admin")
    auth = f"admin:{token}@"
    return {
        "webrtc_url": f"http://{auth}{host}:8889{path}/",
        "hls_url": f"http://{host}:8888{path}/index.m3u8",
        "hls_path": f"/media/hls{path}/index.m3u8",
        "path": path,
    }




def _group_networks(floor: int) -> list:
    import ipaddress

    with _db() as db:
        row = db.execute("SELECT networks FROM tv_groups WHERE floor=?", (floor,)).fetchone()
    raw = (row["networks"] if row else "") or ""
    result = []
    for part in raw.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            result.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue
    return result


def _group_allows_ip(floor: int, ip_value: str) -> bool:
    import ipaddress

    networks = _group_networks(floor)
    if not networks:
        return True
    try:
        address = ipaddress.ip_address(ip_value or "")
    except ValueError:
        return False
    return any(address in network for network in networks)

def _device_from_request():
    token = ""
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    token = token or request.headers.get("X-TV-Token", "").strip()
    token = token or (request.args.get("token") or "").strip()
    if not token:
        return None
    with _db() as db:
        row = db.execute(
            "SELECT * FROM tv_devices WHERE token_hash=? AND revoked=0",
            (_hash_token(token),),
        ).fetchone()
        if not row:
            return None
        db.execute("UPDATE tv_devices SET last_seen=? WHERE id=?", (time.time(), row["id"]))
        device = dict(row)
    return device


def _selected_ids(device: dict) -> List[str]:
    try:
        value = json.loads(device.get("selection_json") or "[]")
    except ValueError:
        return []
    return [str(v) for v in value if str(v)]


def _profile_payload(device: dict) -> dict:
    if not _group_allows_ip(int(device.get("floor") or 1), request.remote_addr or ""):
        return {"error": "network not allowed for this group", "cameras": []}
    floor_value = device.get("floor")
    floor = int(floor_value if floor_value is not None else 1)
    selected = _selected_ids(device)
    cameras = []
    for camera in _allowed_cameras(floor, str(device.get("section") or "")):
        if not camera["has_stream"]:
            continue
        streams = _cfg().get("streams", []) or []
        stream = next(
            (s for s in streams if str(s.get("id")) == str(camera["stream_id"])),
            None,
        )
        item = dict(camera)
        item.update(_stream_urls(stream))
        item["selected"] = camera["id"] in selected
        cameras.append(item)
    return {
        "device_id": device["id"],
        "name": device.get("name") or "",
        "apartment": device.get("apartment") or "",
        "floor": floor,
        "device_name": device.get("apartment") or "",
        "group": floor,
        "selected": selected,
        "max_streams": _MAX_CAMERAS,
        "cameras": cameras,
        "event_endpoint": "/api/tv/events",
        "event_stream_endpoint": "/api/tv/events/stream",
    }


def _event_rows(since_ts: float, allowed_ids: Set[str], limit: int = 100):
    if not EVENTS_DB_PATH.exists():
        return []
    try:
        conn = sqlite3.connect(str(EVENTS_DB_PATH), timeout=3)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT camera_id, ts, topic, topic_short, severity, is_active "
            "FROM events WHERE ts > ? ORDER BY ts ASC LIMIT ?",
            (float(since_ts or 0), int(limit)),
        ).fetchall()
        conn.close()
    except Exception:
        return []
    result = []
    for row in rows:
        camera_id = str(row["camera_id"] or "")
        if allowed_ids and camera_id not in allowed_ids:
            continue
        result.append({
            "camera_id": camera_id,
            "ts": row["ts"],
            "topic": row["topic"],
            "title": row["topic_short"],
            "severity": row["severity"],
            "active": bool(row["is_active"]),
        })
    return result


@tv_bp.get("/tv/help")
def tv_help_page():
    # Инструкция должна быть доступна жильцу до входа в админку.
    return render_template("tv_help.html")


@tv_bp.get("/tv/download")
def tv_download():
    if not TV_APK_PATH.exists():
        return render_template("tv_download.html")
    return send_file(
        TV_APK_PATH,
        as_attachment=True,
        download_name="VHS-TV.apk",
        mimetype="application/vnd.android.package-archive",
    )


@tv_bp.get("/tv")
@auth_mod.admin_required
def tv_admin_page():
    with _db() as db:
        db.execute("UPDATE tv_devices SET invite_id=NULL WHERE invite_id IN (SELECT id FROM tv_invites WHERE revoked=1)")
        db.execute("DELETE FROM tv_invites WHERE revoked=1")
        db.execute("DELETE FROM tv_devices WHERE revoked=1")
        now = time.time()
        db.execute("DELETE FROM tv_invites WHERE expires_at IS NOT NULL AND expires_at < ? AND devices_used=0", (now,))
        db.execute("DELETE FROM tv_devices WHERE last_seen IS NOT NULL AND last_seen < ?", (now - 90 * 86400,))
        invites = [dict(r) for r in db.execute(
            "SELECT * FROM tv_invites ORDER BY id DESC"
        ).fetchall()]
        devices = [dict(r) for r in db.execute(
            "SELECT * FROM tv_devices ORDER BY id DESC"
        ).fetchall()]
    cameras = []
    stream_counts = {}
    for stream in _cfg().get("streams", []) or []:
        if stream.get("enabled", True):
            cam_id = str(stream.get("camera_id") or "")
            stream_counts[cam_id] = stream_counts.get(cam_id, 0) + 1
    for camera in _cfg().get("cameras", []) or []:
        item = dict(camera)
        item["source"] = _mask_source(camera.get("source") or "")
        item["streams_count"] = stream_counts.get(str(camera.get("id") or ""), 0)
        item["tv_streams"] = [
            str(stream.get("path") or "") for stream in (_cfg().get("streams") or [])
            if str(stream.get("camera_id") or "") == str(camera.get("id") or "")
            and stream.get("enabled", True)
        ]
        cameras.append(item)
    with _db() as db:
        groups = [dict(r) for r in db.execute("SELECT * FROM tv_groups ORDER BY floor").fetchall()]
        mappings = {}
        for row in db.execute("SELECT floor, path FROM tv_group_streams").fetchall():
            mappings.setdefault(int(row["floor"]), []).append(str(row["path"]))
    group_streams = mappings
    all_streams = [
        s for s in (_cfg().get("streams") or []) if s.get("enabled", True)
    ]

    known_levels = {str(item.get("value")) for item in _hierarchy().get("level2") or []}
    orphans = []
    for camera in cameras:
        floor_value = str(camera.get("floor"))
        if known_levels and floor_value not in known_levels:
            orphans.append(camera)
    for device in devices:
        seen = device.get("last_seen")
        if seen:
            device["last_seen_text"] = time.strftime("%d.%m.%Y %H:%M", time.localtime(float(seen)))
            device["stale"] = (time.time() - float(seen)) > 30 * 86400
        else:
            device["last_seen_text"] = "не была в сети"
            device["stale"] = True
    return render_template(
        "tv_admin.html",
        hierarchy=_hierarchy(),
        orphans=orphans,
        groups=groups,
        group_streams=group_streams,
        all_streams=all_streams,
        locations=_locations(),
        cameras=cameras,
        invites=invites,
        devices=devices,
        now=time.time(),
        message=request.args.get("message", ""),
    )






@tv_bp.post("/tv/streams/meta")
@auth_mod.admin_required
def tv_save_stream_meta():
    import yaml

    path_value = (request.form.get("path") or "").strip()
    title = (request.form.get("title") or "").strip()[:80]
    location = (request.form.get("location") or "").strip()[:40]
    floor_value = (request.form.get("floor") or "").strip()
    cfg = _cfg()
    streams = cfg.get("streams") or []
    for stream in streams:
        if str(stream.get("path") or "").strip("/") == path_value.strip("/"):
            stream["title"] = title
            stream["location"] = location
            if floor_value:
                try:
                    stream["floor"] = int(floor_value)
                except ValueError:
                    pass
    with open(current_app.config.get("CONFIG_PATH") or (app_dir() / "config.yaml"), "w", encoding="utf-8") as handle:
        yaml.safe_dump(cfg, handle, allow_unicode=True, sort_keys=False)
    current_app.config["APP_CONFIG"] = cfg
    return redirect(url_for("tv.tv_admin_page"))



@tv_bp.post("/tv/cameras/meta")
@auth_mod.admin_required
def tv_save_camera_meta():
    import yaml

    camera_id = (request.form.get("id") or "").strip()
    config_data = _cfg()
    for camera in config_data.get("cameras") or []:
        if str(camera.get("id") or "") != camera_id:
            continue
        camera["name"] = (request.form.get("name") or camera.get("name") or camera_id).strip()[:80]
        camera["location"] = (request.form.get("location") or "").strip()[:40]
        try:
            if request.form.get("scope_all"):
                camera["scope"] = 1
            else:
                camera["scope"] = 3 if (request.form.get("level3") or "").strip() else 2
        except (TypeError, ValueError):
            camera["scope"] = 2
        camera["level3"] = (request.form.get("level3") or "").strip()
        camera["shared"] = camera["scope"] == 1
        home_preset = (request.form.get("home_preset") or "").strip()
        camera["ptz_home_preset"] = home_preset
        presets = [x.strip() for x in (request.form.get("cruise_presets") or "").split(",") if x.strip()]
        dwell_raw = (request.form.get("cruise_dwell") or "20").strip()
        try:
            dwell = max(5, int(dwell_raw))
        except ValueError:
            dwell = 20
        camera["ptz_cruise"] = {
            "enabled": bool(presets),
            "presets": presets,
            "dwell_seconds": dwell,
        }
        floor_value = (request.form.get("floor") or "").strip()
        if floor_value:
            try:
                camera["floor"] = int(floor_value)
            except ValueError:
                pass
        break
    with open(app_dir() / "config.yaml", "w", encoding="utf-8") as handle:
        yaml.safe_dump(config_data, handle, allow_unicode=True, sort_keys=False)
    current_app.config["APP_CONFIG"] = config_data
    return redirect(url_for("tv.tv_admin_page"))



def _locations() -> List[dict]:
    with _db() as db:
        return [dict(r) for r in db.execute("SELECT * FROM locations ORDER BY name").fetchall()]


@tv_bp.post("/tv/locations")
@auth_mod.admin_required
def tv_save_location():
    name = (request.form.get("name") or "").strip()[:60]
    kind = (request.form.get("kind") or "other").strip()[:20]
    note = (request.form.get("note") or "").strip()[:200]
    if name:
        with _db() as db:
            db.execute(
                "INSERT INTO locations (name, kind, note) VALUES (?, ?, ?) "
                "ON CONFLICT(name) DO UPDATE SET kind=excluded.kind, note=excluded.note",
                (name, kind, note),
            )
    return redirect(url_for("tv.tv_admin_page"))


@tv_bp.post("/tv/locations/<int:location_id>/delete")
@auth_mod.admin_required
def tv_delete_location(location_id: int):
    with _db() as db:
        db.execute("DELETE FROM locations WHERE id=?", (location_id,))
    return redirect(url_for("tv.tv_admin_page"))



@tv_bp.post("/tv/locations/<int:location_id>/rename")
@auth_mod.admin_required
def tv_rename_location(location_id: int):
    import yaml

    new_name = (request.form.get("name") or "").strip()[:60]
    if not new_name:
        return redirect(url_for("tv.tv_admin_page"))
    with _db() as db:
        row = db.execute("SELECT name FROM locations WHERE id=?", (location_id,)).fetchone()
        if not row:
            return redirect(url_for("tv.tv_admin_page"))
        old_name = str(row["name"])
        db.execute("UPDATE locations SET name=? WHERE id=?", (new_name, location_id))
        db.execute("UPDATE tv_groups SET location=? WHERE location=?", (new_name, old_name))
    config_data = _cfg()
    changed = False
    for camera in config_data.get("cameras") or []:
        if str(camera.get("location") or "") == old_name:
            camera["location"] = new_name
            changed = True
    for stream in config_data.get("streams") or []:
        if str(stream.get("location") or "") == old_name:
            stream["location"] = new_name
            changed = True
    if changed:
        with open(app_dir() / "config.yaml", "w", encoding="utf-8") as handle:
            yaml.safe_dump(config_data, handle, allow_unicode=True, sort_keys=False)
        current_app.config["APP_CONFIG"] = config_data
    return redirect(url_for("tv.tv_admin_page"))



@tv_bp.get("/tv/player")
def tv_player():
    """Мини-плеер WHEP для Android TV (открывается в WebView)."""
    from security import is_local_client

    if not is_local_client():
        return "forbidden", 403
    stream_path = str(request.args.get("path") or "").strip()
    host = (request.host or "").split(":")[0]
    return render_template("tv_player.html", path=stream_path, host=host,
                           audio=str(request.args.get("audio") or "") == "1")



@tv_bp.post("/api/tv/crash")
def tv_crash_report():
    data = request.get_json(silent=True) or {}
    stack = str(data.get("stack") or "")[:8000]
    token = str(data.get("token") or "")
    log_path = app_dir() / "logs" / "tv_crashes.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(
            "\n=== %s ip=%s token=%s ===\n%s\n"
            % (time.strftime("%Y-%m-%d %H:%M:%S"), request.remote_addr, token[:12], stack)
        )
    return jsonify({"ok": True})



def _save_cfg(config_data: dict) -> None:
    import yaml

    with open(app_dir() / "config.yaml", "w", encoding="utf-8") as handle:
        yaml.safe_dump(config_data, handle, allow_unicode=True, sort_keys=False)
    current_app.config["APP_CONFIG"] = config_data


def _hierarchy() -> dict:
    data = _cfg().get("hierarchy") or {}
    return {
        "level2": list(data.get("level2") or []),
        "level3": list(data.get("level3") or []),
    }


@tv_bp.post("/tv/hierarchy/add")
@auth_mod.admin_required
def tv_hierarchy_add():
    level = (request.form.get("level") or "").strip()
    value = (request.form.get("value") or "").strip()
    label = (request.form.get("label") or "").strip() or value
    parent = (request.form.get("parent") or "").strip()
    if level not in ("level2", "level3") or not value:
        return redirect(url_for("tv.tv_admin_page"))
    config_data = _cfg()
    hierarchy = config_data.setdefault("hierarchy", {})
    items = hierarchy.setdefault(level, [])
    if not any(str(item.get("value")) == value for item in items):
        entry = {"value": value, "label": label}
        if level == "level3":
            entry["level2"] = parent
        items.append(entry)
        _save_cfg(config_data)
        if level == "level2":
            try:
                floor_number = int(value)
            except ValueError:
                floor_number = None
            if floor_number is not None:
                with _db() as db:
                    row = db.execute("SELECT floor FROM tv_groups WHERE floor=?", (floor_number,)).fetchone()
                    if row:
                        db.execute("UPDATE tv_groups SET name=? WHERE floor=?", (label, floor_number))
                    else:
                        db.execute("INSERT INTO tv_groups (floor, name, location) VALUES (?, ?, '')",
                                   (floor_number, label))
    return redirect(url_for("tv.tv_admin_page"))


@tv_bp.post("/tv/hierarchy/delete")
@auth_mod.admin_required
def tv_hierarchy_delete():
    level = (request.form.get("level") or "").strip()
    value = (request.form.get("value") or "").strip()
    config_data = _cfg()
    hierarchy = config_data.get("hierarchy") or {}
    items = hierarchy.get(level) or []
    hierarchy[level] = [item for item in items if str(item.get("value")) != value]
    config_data["hierarchy"] = hierarchy
    _save_cfg(config_data)
    if level == "level2":
        try:
            floor_number = int(value)
        except ValueError:
            floor_number = None
        if floor_number is not None:
            with _db() as db:
                db.execute("DELETE FROM tv_group_streams WHERE floor=?", (floor_number,))
                db.execute("DELETE FROM tv_groups WHERE floor=?", (floor_number,))
    return redirect(url_for("tv.tv_admin_page"))


@tv_bp.post("/tv/cameras/bulk")
@auth_mod.admin_required
def tv_cameras_bulk():
    ids = [item.strip() for item in (request.form.get("ids") or "").split(",") if item.strip()]
    scope_all = bool(request.form.get("scope_all"))
    floor_raw = (request.form.get("floor") or "").strip()
    level3 = (request.form.get("level3") or "").strip()
    config_data = _cfg()
    changed = False
    for camera in config_data.get("cameras") or []:
        if str(camera.get("id") or "") not in ids:
            continue
        if scope_all:
            camera["scope"] = 1
            camera["shared"] = True
        else:
            if floor_raw:
                try:
                    camera["floor"] = int(floor_raw)
                except ValueError:
                    pass
            camera["level3"] = level3
            camera["scope"] = 3 if level3 else 2
            camera["shared"] = False
        changed = True
    if changed:
        _save_cfg(config_data)
    return redirect(url_for("tv.tv_admin_page"))


@tv_bp.post("/tv/hierarchy/generate")
@auth_mod.admin_required
def tv_hierarchy_generate():
    try:
        floors = max(1, min(100, int(request.form.get("floors") or 14)))
    except ValueError:
        floors = 14
    try:
        sections = max(0, min(10, int(request.form.get("sections") or 0)))
    except ValueError:
        sections = 0
    letters = [chr(ord("A") + index) for index in range(sections)]
    config_data = _cfg()
    hierarchy = config_data.setdefault("hierarchy", {})
    level2 = [{"value": str(floor), "label": f"{floor} этаж"} for floor in range(1, floors + 1)]
    level3 = [
        {"value": letter, "label": f"Секция {letter}", "level2": str(floor)}
        for floor in range(1, floors + 1)
        for letter in letters
    ]
    hierarchy["level2"] = level2
    hierarchy["level3"] = level3
    _save_cfg(config_data)
    with _db() as db:
        for floor in range(1, floors + 1):
            row = db.execute("SELECT floor FROM tv_groups WHERE floor=?", (floor,)).fetchone()
            if row:
                db.execute("UPDATE tv_groups SET name=? WHERE floor=?", (f"{floor} этаж", floor))
            else:
                db.execute("INSERT INTO tv_groups (floor, name, networks, note, location) VALUES (?,?,?,?,?)",
                           (floor, f"{floor} этаж", "", "", ""))
    return redirect(url_for("tv.tv_admin_page", message=f"Создано уровней: {floors}, групп: {len(level3)}"))



@tv_bp.get("/tv/hierarchy/export")
@auth_mod.admin_required
def tv_hierarchy_export():
    import json

    response = current_app.response_class(
        json.dumps(_hierarchy(), ensure_ascii=False, indent=2),
        mimetype="application/json",
    )
    response.headers["Content-Disposition"] = "attachment; filename=hierarchy.json"
    return response


@tv_bp.post("/tv/hierarchy/import")
@auth_mod.admin_required
def tv_hierarchy_import():
    import json

    payload = (request.form.get("payload") or "").strip()
    try:
        data = json.loads(payload)
    except ValueError:
        return redirect(url_for("tv.tv_admin_page"))
    added = 0
    skipped = 0
    if isinstance(data, dict):
        config_data = _cfg()
        hierarchy = config_data.setdefault("hierarchy", {})
        for level in ("level2", "level3"):
            incoming = data.get(level)
            if not isinstance(incoming, list):
                continue
            items = hierarchy.setdefault(level, [])
            known = {str(item.get("value")) for item in items}
            for entry in incoming:
                if not isinstance(entry, dict) or not str(entry.get("value") or "").strip():
                    skipped += 1
                    continue
                value = str(entry.get("value")).strip()
                if value in known:
                    skipped += 1
                    continue
                item = {"value": value, "label": str(entry.get("label") or value)}
                if level == "level3":
                    item["level2"] = str(entry.get("level2") or "")
                items.append(item)
                known.add(value)
                added += 1
        _save_cfg(config_data)
    return redirect(url_for("tv.tv_admin_page", message=f"Импорт: добавлено {added}, пропущено дублей {skipped}"))



@tv_bp.post("/tv/cameras/assign")
@auth_mod.admin_required
def tv_assign_camera():
    import yaml

    camera_id = (request.form.get("id") or "").strip()
    floor_raw = (request.form.get("floor") or "").strip()
    if not camera_id or not floor_raw:
        return redirect(url_for("tv.tv_admin_page"))
    try:
        floor = int(floor_raw)
    except ValueError:
        return redirect(url_for("tv.tv_admin_page"))
    config_data = _cfg()
    changed = False
    for camera in config_data.get("cameras") or []:
        if str(camera.get("id") or "") == camera_id:
            camera["floor"] = floor
            camera["shared"] = False
            changed = True
            break
    if changed:
        with open(app_dir() / "config.yaml", "w", encoding="utf-8") as handle:
            yaml.safe_dump(config_data, handle, allow_unicode=True, sort_keys=False)
        current_app.config["APP_CONFIG"] = config_data
    return redirect(url_for("tv.tv_admin_page"))

@tv_bp.post("/tv/groups")
@auth_mod.admin_required
def tv_save_group():
    floor = max(0, int(request.form.get("floor") or 1))
    name = (request.form.get("name") or f"Группа {floor}").strip()[:80]
    networks = (request.form.get("networks") or "").strip()[:300]
    note = (request.form.get("note") or "").strip()[:300]
    location = (request.form.get("location") or "").strip()[:60]
    with _db() as db:
        db.execute(
            "INSERT INTO tv_groups (floor, name, networks, note, location) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(floor) DO UPDATE SET name=excluded.name, networks=excluded.networks, "
            "note=excluded.note, location=excluded.location",
            (floor, name, networks, note, location),
        )
    return redirect(url_for("tv.tv_admin_page"))


@tv_bp.post("/tv/groups/<int:floor>/streams")
@auth_mod.admin_required
def tv_save_group_streams(floor: int):
    paths = [p.strip("/") for p in request.form.getlist("path") if p.strip()]
    with _db() as db:
        db.execute("DELETE FROM tv_group_streams WHERE floor=?", (floor,))
        for path in paths:
            db.execute("INSERT OR IGNORE INTO tv_group_streams (floor, path) VALUES (?, ?)", (floor, path))
    return redirect(url_for("tv.tv_admin_page"))

@tv_bp.post("/tv/invites")
@auth_mod.admin_required
def tv_create_invite():
    floor = max(0, int(request.form.get("floor") or request.form.get("group") or 1))
    apartment = (request.form.get("apartment") or request.form.get("device_name") or "").strip()
    try:
        max_devices = max(1, min(10, int(request.form.get("max_devices") or 1)))
    except (TypeError, ValueError):
        max_devices = 1
    try:
        days = max(1, min(365, int(request.form.get("days") or 30)))
    except (TypeError, ValueError):
        days = 30
    code = (request.form.get("code") or "").strip().upper() or _new_code()
    with _db() as db:
        try:
            db.execute(
                "INSERT INTO tv_invites (code, floor, apartment, max_devices, created_at, expires_at, section) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (code, floor, apartment, max_devices, time.time(), time.time() + days * 86400,
                 (request.form.get("section") or "").strip()),
            )
        except sqlite3.IntegrityError:
            return redirect(url_for("tv.tv_admin_page", message=f"Код {code} уже существует."))
    if request.is_json:
        return jsonify({
            "ok": True, "code": code, "floor": floor, "apartment": apartment,
            "group": floor, "device_name": apartment,
        })
    return redirect(url_for("tv.tv_admin_page", message=f"Код создан: {code}"))


@tv_bp.post("/api/tv/invites")
@auth_mod.admin_required
def tv_create_invite_api():
    data = request.get_json(silent=True) or {}
    try:
        floor = max(0, min(100, int(data.get("floor", data.get("group", 1)))))
    except (TypeError, ValueError):
        floor = 1
    apartment = str(data.get("apartment") or data.get("device_name") or "").strip()
    try:
        max_devices = max(1, min(10, int(data.get("max_devices") or 1)))
    except (TypeError, ValueError):
        max_devices = 1
    try:
        days = max(1, min(365, int(data.get("days") or 30)))
    except (TypeError, ValueError):
        days = 30
    code = str(data.get("code") or "").strip().upper() or _new_code()
    with _db() as db:
        try:
            db.execute(
                "INSERT INTO tv_invites (code, floor, apartment, max_devices, created_at, expires_at, section) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (code, floor, apartment, max_devices, time.time(), time.time() + days * 86400,
                 (request.form.get("section") or "").strip()),
            )
        except sqlite3.IntegrityError:
            return jsonify({"error": "code already exists"}), 409
    return jsonify({
        "ok": True, "code": code, "floor": floor, "apartment": apartment,
        "group": floor, "device_name": apartment,
    })


@tv_bp.post("/tv/invites/<int:invite_id>/revoke")
@auth_mod.admin_required
def tv_revoke_invite(invite_id: int):
    with _db() as db:
        db.execute("UPDATE tv_invites SET revoked=1 WHERE id=?", (invite_id,))
    return jsonify({"ok": True})
@tv_bp.post("/tv/devices/<int:device_id>/revoke")
@auth_mod.admin_required
def tv_revoke_device(device_id: int):
    with _db() as db:
        db.execute("UPDATE tv_devices SET revoked=1 WHERE id=?", (device_id,))
    return jsonify({"ok": True})


@tv_bp.post("/api/tv/pair")
def tv_pair():
    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "").strip().upper()
    device_name = str(data.get("device_name") or "Android TV").strip()[:120]
    from security import is_local_client

    if not is_local_client():
        return jsonify({"error": "pairing allowed from local network only"}), 403
    if not code:
        return jsonify({"error": "code required"}), 400
    with _db() as db:
        invite = db.execute(
            "SELECT * FROM tv_invites WHERE code=? AND revoked=0", (code,)
        ).fetchone()
        if not invite:
            return jsonify({"error": "invalid code"}), 404
        if invite["expires_at"] and invite["expires_at"] < time.time():
            return jsonify({"error": "code expired"}), 410
        if invite["devices_used"] >= invite["max_devices"]:
            return jsonify({"error": "code already used"}), 409
        if not _group_allows_ip(int(invite["floor"]), request.remote_addr or ""):
            return jsonify({"error": "network not allowed for this group"}), 403
        token = secrets.token_urlsafe(32)
        db.execute(
            "INSERT INTO tv_devices (token_hash, name, apartment, floor, invite_id, created_at, ip, section) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (_hash_token(token), device_name, invite["apartment"] or "",
             int(invite["floor"]), invite["id"], time.time(), request.remote_addr or "",
             (invite["section"] if "section" in invite.keys() else "") or ""),
        )
        db.execute(
            "UPDATE tv_invites SET devices_used=devices_used+1 WHERE id=?",
            (invite["id"],),
        )
        device_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
        device = db.execute("SELECT * FROM tv_devices WHERE id=?", (device_id,)).fetchone()
    return jsonify({
        "ok": True,
        "token": token,
        "device": {
            "id": device["id"],
            "name": device["name"],
            "floor": device["floor"],
            "apartment": device["apartment"],
        },
    })


@tv_bp.get("/api/tv/profile")
def tv_profile():
    device = _device_from_request()
    if not device:
        return jsonify({"error": "unauthorized"}), 401
    return jsonify(_profile_payload(device))


@tv_bp.get("/api/tv/catalog")
def tv_catalog():
    device = _device_from_request()
    if not device:
        return jsonify({"error": "unauthorized"}), 401
    return jsonify(_profile_payload(device))


@tv_bp.post("/api/tv/selection")
def tv_selection():
    device = _device_from_request()
    if not device:
        return jsonify({"error": "unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    allowed = {c["id"] for c in _allowed_cameras(int(device["floor"]), str(device.get("section") or "")) if c["has_stream"]}
    raw = data.get("camera_ids") or []
    selected = [str(v) for v in raw if str(v) in allowed]
    selected = list(dict.fromkeys(selected))[:_MAX_CAMERAS]
    with _db() as db:
        db.execute(
            "UPDATE tv_devices SET selection_json=? WHERE id=?",
            (json.dumps(selected), device["id"]),
        )
    return jsonify({"ok": True, "selected": selected})


@tv_bp.get("/api/tv/events")
def tv_events():
    device = _device_from_request()
    if not device:
        return jsonify({"error": "unauthorized"}), 401
    allowed = {c["id"] for c in _allowed_cameras(int(device["floor"]), str(device.get("section") or ""))}
    since = request.args.get("since_ts", 0, type=float) or 0
    return jsonify({"events": _event_rows(since, allowed)})


@tv_bp.get("/api/tv/events/stream")
def tv_events_stream():
    device = _device_from_request()
    if not device:
        return jsonify({"error": "unauthorized"}), 401
    allowed = {c["id"] for c in _allowed_cameras(int(device["floor"]), str(device.get("section") or ""))}
    since = request.args.get("since_ts", 0, type=float) or 0

    @stream_with_context
    def generate():
        last = since
        while True:
            rows = _event_rows(last, allowed)
            for event in rows:
                last = max(last, float(event["ts"]))
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            yield ": keepalive\n\n"
            time.sleep(2)

    return Response(generate(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


@tv_bp.get("/api/tv/media-auth")
def tv_media_auth():
    """Caddy forward_auth hook: allow only cameras belonging to this device."""
    device = _device_from_request()
    if not device:
        return "", 401
    original = (
        request.headers.get("X-Original-URI")
        or request.headers.get("X-Forwarded-Uri")
        or request.args.get("path", "")
    )
    path = urlparse(original).path if original else ""
    if path.startswith("/media/hls"):
        path = path[len("/media/hls"):]
    allowed_paths = {
        str(c.get("path") or "").rstrip("/")
        for c in _allowed_cameras(int(device["floor"]), str(device.get("section") or ""))
        if c.get("path")
    }
    if any(path.startswith(p + "/") or path == p for p in allowed_paths):
        return "", 200
    return "", 403


@tv_bp.get("/api/tv/app/version")
def tv_app_version():
    """Версия ТВ-приложения и ссылка на APK для автообновления."""
    from pathlib import Path

    version = "0.1.12"
    cfg = _cfg().get("tv") or {}
    if isinstance(cfg, dict) and cfg.get("app_version"):
        version = str(cfg["app_version"])
    apk_path = Path(app_dir()) / "VHS-TV.apk"
    has_apk = apk_path.exists()
    digest = ""
    if has_apk:
        import hashlib
        digest = hashlib.sha256(apk_path.read_bytes()).hexdigest()
    return jsonify({
        "version": version,
        "url": url_for("tv.tv_download", _external=True),
        "size": apk_path.stat().st_size if has_apk else 0,
        "sha256": digest,
        "available": has_apk,
    })


@tv_bp.get("/media/hls/<path:subpath>")
def tv_hls_proxy(subpath):
    """Прокси HLS через порт веб-сервера — ТВ нужен только 8100."""
    import requests as _requests

    url = "http://127.0.0.1:8888/" + subpath
    if request.query_string:
        url += "?" + request.query_string.decode("utf-8", "ignore")
    try:
        upstream = _requests.get(url, stream=True, timeout=(5, 30))
    except _requests.RequestException:
        return Response("upstream unavailable", status=502)

    headers = {}
    for name in ("Content-Type", "Content-Length", "Cache-Control", "Accept-Ranges"):
        if name in upstream.headers:
            headers[name] = upstream.headers[name]
    return Response(
        stream_with_context(upstream.iter_content(chunk_size=65536)),
        status=upstream.status_code,
        headers=headers,
    )
