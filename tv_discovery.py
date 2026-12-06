"""Автообнаружение VHS-Streamer в локальной сети для ТВ-приставок."""
from __future__ import annotations

import json
import logging
import socket
import threading
import time

DISCOVERY_PORT = 45888
DISCOVERY_MAGIC = b"VHS-TV-DISCOVER"
BEACON_INTERVAL = 5.0

log = logging.getLogger("tv_discovery")
_started = False


def _payload(port: int) -> bytes:
    return json.dumps(
        {
            "service": "vhs-streamer",
            "name": socket.gethostname(),
            "port": port,
            "version": "1.1.2",
        },
        ensure_ascii=False,
    ).encode("utf-8")


def _serve(web_port: int) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    try:
        sock.bind(("", DISCOVERY_PORT))
    except OSError as exc:  # порт занят другим экземпляром
        log.warning("TV discovery: не удалось занять UDP %s: %s", DISCOVERY_PORT, exc)
        return

    sock.settimeout(1.0)
    data = _payload(web_port)
    log.info("TV discovery запущен на UDP %s (веб-порт %s)", DISCOVERY_PORT, web_port)
    last_beacon = 0.0

    while True:
        try:
            packet, addr = sock.recvfrom(1024)
            if packet.strip() == DISCOVERY_MAGIC:
                sock.sendto(data, addr)
        except socket.timeout:
            pass
        except OSError:
            break

        now = time.monotonic()
        if now - last_beacon >= BEACON_INTERVAL:
            last_beacon = now
            try:
                sock.sendto(data, ("255.255.255.255", DISCOVERY_PORT))
            except OSError:
                pass


def start(web_port: int) -> None:
    """Запустить фоновый ответчик (идемпотентно)."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_serve, args=(web_port,), daemon=True, name="tv-discovery").start()
