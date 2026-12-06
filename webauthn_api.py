"""WebAuthn (FIDO2): аппаратные ключи как второй фактор."""
from __future__ import annotations

import base64
import json
import sqlite3
from pathlib import Path

from flask import Blueprint, jsonify, render_template, request, session
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import PublicKeyCredentialDescriptor, UserVerificationRequirement

import auth as auth_mod

webauthn_bp = Blueprint("webauthn", __name__)
DB_PATH = Path(__file__).resolve().parent / "webauthn.db"


def _db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute(
        "CREATE TABLE IF NOT EXISTS credentials ("
        "username TEXT NOT NULL, credential_id TEXT NOT NULL UNIQUE, "
        "public_key TEXT NOT NULL, sign_count INTEGER NOT NULL DEFAULT 0, "
        "transports TEXT NOT NULL DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
    )
    return connection


def _credentials(username: str) -> list[dict]:
    with _db() as db:
        rows = db.execute("SELECT * FROM credentials WHERE username=?", (username,)).fetchall()
    return [dict(row) for row in rows]


def _rp(request_obj) -> tuple[str, str]:
    host = (request_obj.host or "").split(":")[0]
    scheme = "https" if request_obj.is_secure else request_obj.headers.get("X-Forwarded-Proto", "http")
    return host, f"{scheme}://{request_obj.host}"


def _current_username() -> str:
    return (session.get("user") or {}).get("username", "")


@webauthn_bp.get("/settings/webauthn")
def webauthn_page():
    username = _current_username()
    if not username:
        return render_template("webauthn.html", logged_in=False, credentials=[])
    return render_template(
        "webauthn.html", logged_in=True, username=username, credentials=_credentials(username)
    )


@webauthn_bp.post("/settings/webauthn/options")
def webauthn_register_options():
    username = _current_username()
    if not username:
        return jsonify({"error": "login required"}), 401
    rp_id, _ = _rp(request)
    existing = [
        PublicKeyCredentialDescriptor(id=base64url_to_bytes(item["credential_id"]))
        for item in _credentials(username)
    ]
    options = generate_registration_options(
        rp_id=rp_id,
        rp_name="VHS-Streamer",
        user_id=username.encode("utf-8"),
        user_name=username,
        exclude_credentials=existing,
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    session["wa_challenge"] = bytes_to_base64url(options.challenge)
    return options_to_json(options), 200, {"Content-Type": "application/json"}


@webauthn_bp.post("/settings/webauthn/verify")
def webauthn_register_verify():
    username = _current_username()
    if not username:
        return jsonify({"error": "login required"}), 401
    challenge = session.pop("wa_challenge", "")
    if not challenge:
        return jsonify({"error": "challenge expired"}), 400
    rp_id, origin = _rp(request)
    try:
        verification = verify_registration_response(
            credential=request.get_json(),
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            require_user_verification=False,
        )
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 400
    with _db() as db:
        db.execute(
            "INSERT OR REPLACE INTO credentials (username, credential_id, public_key, sign_count, transports) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                username,
                bytes_to_base64url(verification.credential_id),
                bytes_to_base64url(verification.credential_public_key),
                verification.sign_count,
                "",
            ),
        )
    return jsonify({"ok": True})


@webauthn_bp.post("/login/webauthn/options")
def webauthn_login_options():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username") or "").strip()
    items = _credentials(username)
    if not items:
        return jsonify({"error": "no keys"}), 404
    rp_id, _ = _rp(request)
    options = generate_authentication_options(
        rp_id=rp_id,
        allow_credentials=[
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(item["credential_id"]))
            for item in items
        ],
        user_verification=UserVerificationRequirement.PREFERRED,
    )
    session["wa_login_challenge"] = bytes_to_base64url(options.challenge)
    session["wa_login_user"] = username
    return options_to_json(options), 200, {"Content-Type": "application/json"}


@webauthn_bp.post("/login/webauthn/verify")
def webauthn_login_verify():
    challenge = session.pop("wa_login_challenge", "")
    username = session.pop("wa_login_user", "")
    if not challenge or not username:
        return jsonify({"error": "challenge expired"}), 400
    payload = request.get_json(silent=True) or {}
    credential_id = payload.get("id", "")
    items = {item["credential_id"]: item for item in _credentials(username)}
    item = items.get(credential_id)
    if not item:
        return jsonify({"error": "unknown key"}), 404
    rp_id, origin = _rp(request)
    try:
        verification = verify_authentication_response(
            credential=payload,
            expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=rp_id,
            expected_origin=origin,
            credential_public_key=base64url_to_bytes(item["public_key"]),
            credential_current_sign_count=item["sign_count"],
            require_user_verification=False,
        )
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)[:200]}), 400
    with _db() as db:
        db.execute(
            "UPDATE credentials SET sign_count=? WHERE credential_id=?",
            (verification.new_sign_count, credential_id),
        )
    record = {}
    for user in ((auth_mod.current_app.config.get("APP_CONFIG", {}).get("security") or {}).get("users") or []):
        if user.get("username") == username:
            record = user
            break
    auth_mod.login_session({
        "username": username,
        "role": record.get("role", "viewer"),
        "cameras": record.get("cameras"),
    })
    return jsonify({"ok": True, "next": "/cameras"})
