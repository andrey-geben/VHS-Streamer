"""Parent-side provisioning for standalone VHS-Streamer nodes.

A parent is any already installed VHS-Streamer. A new node registers with a
short-lived enrollment code, waits for admin approval, and receives the public
SSH key plus a one-time install token. The child remains fully standalone.
"""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import subprocess
import time
from pathlib import Path

from flask import (
    Blueprint, current_app, jsonify, redirect, render_template, request, send_file,
    url_for,
)

import auth as auth_mod
from helper import app_dir

provisioning_bp = Blueprint("provisioning", __name__)
DB_PATH = Path(app_dir()) / "provisioning.db"
KEY_PATH = Path(app_dir()) / "vhs_fleet_ed25519"
BUNDLE_PATH = Path(app_dir()) / "provisioning_bundle.tar.gz"

SCHEMA = """
CREATE TABLE IF NOT EXISTS provision_invites (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    max_devices INTEGER NOT NULL DEFAULT 1,
    uses INTEGER NOT NULL DEFAULT 0,
    revoked INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS provision_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invite_id INTEGER REFERENCES provision_invites(id) ON DELETE SET NULL,
    serial TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT '',
    hostname TEXT NOT NULL DEFAULT '',
    ip TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    poll_hash TEXT NOT NULL,
    install_hash TEXT,
    created_at REAL NOT NULL,
    approved_at REAL,
    installed_at REAL
);
"""


def _db():
    conn = sqlite3.connect(str(DB_PATH), timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def _init():
    with _db() as db:
        db.executescript(SCHEMA)
        # clean up expired pending requests after a week
        db.execute(
            "DELETE FROM provision_requests WHERE status='pending' AND created_at < ?",
            (time.time() - 7 * 86400,),
        )


_init()


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _new_code() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"{raw[:3]}-{raw[3:]}"


def fleet_public_key() -> str:
    """Create (once) the parent fleet key and return its public part."""
    if not KEY_PATH.exists():
        KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-N", "", "-C",
             "vhs-fleet-parent", "-f", str(KEY_PATH)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            KEY_PATH.chmod(0o600)
        except OSError:
            pass
    public_path = Path(str(KEY_PATH) + ".pub")
    return public_path.read_text(encoding="utf-8").strip() if public_path.exists() else ""


def _invite_dict(row) -> dict:
    item = dict(row)
    item["active"] = (
        not item["revoked"]
        and item["uses"] < item["max_devices"]
        and float(item["expires_at"] or 0) > time.time()
    )
    return item


@provisioning_bp.get("/provisioning")
@auth_mod.admin_required
def provisioning_page():
    with _db() as db:
        invites = [_invite_dict(r) for r in db.execute(
            "SELECT * FROM provision_invites ORDER BY id DESC"
        ).fetchall()]
        requests_data = [dict(r) for r in db.execute(
            "SELECT * FROM provision_requests ORDER BY id DESC"
        ).fetchall()]
    return render_template(
        "provisioning.html",
        invites=invites,
        requests_data=requests_data,
        public_key=fleet_public_key(),
        now=time.time(),
        message=request.args.get("message", ""),
    )


@provisioning_bp.post("/provisioning/invites")
@auth_mod.admin_required
def provisioning_create_invite():
    name = (request.form.get("name") or "AIE100").strip()
    try:
        max_devices = max(1, min(100, int(request.form.get("max_devices") or 1)))
    except (TypeError, ValueError):
        max_devices = 1
    try:
        minutes = max(5, min(1440, int(request.form.get("minutes") or 30)))
    except (TypeError, ValueError):
        minutes = 30
    code = (request.form.get("code") or "").strip().upper() or _new_code()
    with _db() as db:
        try:
            db.execute(
                "INSERT INTO provision_invites "
                "(code, name, max_devices, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                (code, name, max_devices, time.time(), time.time() + minutes * 60),
            )
        except sqlite3.IntegrityError:
            return redirect(url_for("provisioning.provisioning_page",
                                    message=f"Код {code} уже существует."))
    return redirect(url_for("provisioning.provisioning_page",
                            message=f"Код создан: {code}"))


@provisioning_bp.post("/provisioning/invites/<int:invite_id>/revoke")
@auth_mod.admin_required
def provisioning_revoke_invite(invite_id: int):
    with _db() as db:
        db.execute("UPDATE provision_invites SET revoked=1 WHERE id=?", (invite_id,))
    return jsonify({"ok": True})


@provisioning_bp.post("/provisioning/requests/<int:request_id>/approve")
@auth_mod.admin_required
def provisioning_approve(request_id: int):
    token = secrets.token_urlsafe(32)
    with _db() as db:
        row = db.execute(
            "SELECT * FROM provision_requests WHERE id=?", (request_id,)
        ).fetchone()
        if not row:
            return jsonify({"error": "request not found"}), 404
        if row["status"] != "pending":
            return jsonify({"error": "request already processed"}), 409
        db.execute(
            "UPDATE provision_requests SET status='approved', approved_at=?, install_hash=? "
            "WHERE id=?",
            (time.time(), _hash(token), request_id),
        )
    return jsonify({"ok": True, "install_token": token})


@provisioning_bp.post("/provisioning/requests/<int:request_id>/reject")
@auth_mod.admin_required
def provisioning_reject(request_id: int):
    with _db() as db:
        db.execute(
            "UPDATE provision_requests SET status='rejected' WHERE id=? AND status='pending'",
            (request_id,),
        )
    return jsonify({"ok": True})


@provisioning_bp.post("/api/provision/register")
def provisioning_register():
    """Called by the setup wizard on a new node."""
    data = request.get_json(silent=True) or {}
    code = str(data.get("code") or "").strip().upper()
    serial = str(data.get("serial") or "").strip()[:160]
    if not code or not serial:
        return jsonify({"error": "code and serial required"}), 400
    with _db() as db:
        invite = db.execute(
            "SELECT * FROM provision_invites WHERE code=? AND revoked=0", (code,)
        ).fetchone()
        if not invite:
            return jsonify({"error": "invalid code"}), 404
        if float(invite["expires_at"] or 0) < time.time():
            return jsonify({"error": "code expired"}), 410
        if invite["uses"] >= invite["max_devices"]:
            return jsonify({"error": "code already used"}), 409
        poll_token = secrets.token_urlsafe(32)
        cursor = db.execute(
            "INSERT INTO provision_requests "
            "(invite_id, serial, model, hostname, ip, poll_hash, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                invite["id"], serial,
                str(data.get("model") or "")[:120],
                str(data.get("hostname") or "")[:120],
                str(data.get("ip") or "")[:80],
                _hash(poll_token), time.time(),
            ),
        )
        db.execute(
            "UPDATE provision_invites SET uses=uses+1 WHERE id=?", (invite["id"],)
        )
        request_id = cursor.lastrowid
    return jsonify({
        "ok": True,
        "request_id": request_id,
        "poll_token": poll_token,
        "status": "pending",
        "poll_after": 5,
    })


@provisioning_bp.get("/api/provision/status")
def provisioning_status():
    request_id = request.args.get("request_id", type=int)
    poll_token = (request.args.get("poll_token") or "").strip()
    if not request_id or not poll_token:
        return jsonify({"error": "request_id and poll_token required"}), 400
    with _db() as db:
        row = db.execute(
            "SELECT * FROM provision_requests WHERE id=? AND poll_hash=?",
            (request_id, _hash(poll_token)),
        ).fetchone()
        if not row:
            return jsonify({"error": "not found"}), 404
        status = row["status"]
        result = {"status": status}
        if status == "approved":
            # The admin sees the install token once in the UI; the child gets
            # a fresh short-lived bootstrap command through the parent.
            install_token = secrets.token_urlsafe(32)
            db.execute(
                "UPDATE provision_requests SET install_hash=? WHERE id=?",
                (_hash(install_token), request_id),
            )
            result["install_token"] = install_token
            result["ssh_public_key"] = fleet_public_key()
            result["server_url"] = request.host_url.rstrip("/")
            result["bundle_url"] = (
                f"{request.host_url.rstrip('/')}/api/provision/bundle"
                f"?request_id={request_id}&install_token={install_token}"
            )
            if BUNDLE_PATH.exists():
                result["bundle_sha256"] = hashlib.sha256(
                    BUNDLE_PATH.read_bytes()
                ).hexdigest()
            else:
                result["bundle_url"] = ""
        return jsonify(result)


@provisioning_bp.get("/api/provision/bundle")
def provisioning_bundle():
    if not BUNDLE_PATH.exists():
        return jsonify({"error": "install bundle not published"}), 404
    request_id = request.args.get("request_id", type=int)
    install_token = (request.args.get("install_token") or "").strip()
    if not request_id or not install_token:
        return jsonify({"error": "request_id and install_token required"}), 400
    with _db() as db:
        row = db.execute(
            "SELECT * FROM provision_requests WHERE id=? AND install_hash=?",
            (request_id, _hash(install_token)),
        ).fetchone()
        if not row or row["status"] not in ("approved", "installed"):
            return jsonify({"error": "not authorized"}), 403
    return send_file(
        BUNDLE_PATH,
        as_attachment=True,
        download_name="vhs-streamer-jetson-bundle.tar.gz",
        mimetype="application/gzip",
    )


@provisioning_bp.post("/api/provision/installed")
def provisioning_installed():
    data = request.get_json(silent=True) or {}
    request_id = data.get("request_id")
    poll_token = str(data.get("poll_token") or "")
    if not request_id or not poll_token:
        return jsonify({"error": "request_id and poll_token required"}), 400
    with _db() as db:
        row = db.execute(
            "SELECT * FROM provision_requests WHERE id=? AND poll_hash=?",
            (request_id, _hash(poll_token)),
        ).fetchone()
        if not row:
            return jsonify({"error": "not found"}), 404
        db.execute(
            "UPDATE provision_requests SET status='installed', installed_at=? WHERE id=?",
            (time.time(), request_id),
        )
    return jsonify({"ok": True, "status": "installed"})
