"""Защита веб-сервера: заголовки, проверка источника POST и лимит попыток входа."""
from __future__ import annotations

import ipaddress
import logging
import time
from collections import defaultdict, deque
from urllib.parse import urlparse

from flask import Response, redirect, request

log = logging.getLogger("security")

FAIL_WINDOW = 900          # окно, секунд
FAIL_LIMIT = 10            # попыток входа с одного IP
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
API_PREFIXES = ("/api/",)  # у API своя аутентификация по токену

_failures: dict[str, deque[float]] = defaultdict(deque)


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or ""


def is_local_client() -> bool:
    """True для частных/локальных адресов — для сопряжения ТВ."""
    try:
        address = ipaddress.ip_address(_client_ip())
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


def too_many_failures() -> bool:
    ip = _client_ip()
    now = time.time()
    attempts = _failures[ip]
    while attempts and attempts[0] < now - FAIL_WINDOW:
        attempts.popleft()
    blocked = len(attempts) >= FAIL_LIMIT
    if blocked and len(attempts) == FAIL_LIMIT:
        log.warning("SECURITY lockout ip=%s (%s попыток)", ip, FAIL_LIMIT)
    return blocked


def note_failure(username: str = "") -> None:
    ip = _client_ip()
    _failures[ip].append(time.time())
    log.warning("SECURITY login failed ip=%s user=%s", ip, username or "-")


def note_success(username: str) -> None:
    ip = _client_ip()
    _failures.pop(ip, None)
    log.info("SECURITY login ok ip=%s user=%s", ip, username)


def install(app, mode: str = "lan") -> None:
    """Подключить заголовки безопасности, CSRF и правила режима сети."""

    @app.before_request
    def _enforce_https():
        if mode != "internet":
            return None
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store, max-age=0"
        if request.is_secure:
            return None
        if request.headers.get("X-Forwarded-Proto", "").lower() == "https":
            return None
        host = (request.host or "").split(":")[0]
        port = app.config.get("HTTPS_PORT") or 8443
        return redirect(f"https://{host}:{port}{request.full_path}".rstrip("?"), code=301)

    @app.before_request
    def _check_origin():
        if request.method in SAFE_METHODS:
            return None
        if any(request.path.startswith(prefix) for prefix in API_PREFIXES):
            return None
        origin = request.headers.get("Origin") or request.headers.get("Referer") or ""
        if not origin:
            return None
        source_host = urlparse(origin).hostname or ""
        target_host = (request.host or "").split(":")[0]
        if source_host and target_host and source_host != target_host:
            log.warning(
                "SECURITY cross-origin blocked %s %s origin=%s",
                request.method, request.path, source_host,
            )
            return Response("Cross-origin request blocked", status=403)
        return None

    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store, max-age=0"
        if request.is_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response
