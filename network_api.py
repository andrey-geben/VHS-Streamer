# -*- coding: utf-8 -*-
"""Управление сетью Jetson из веб-интерфейса VHS-Streamer.

Позволяет посмотреть интерфейсы, переключить DHCP/статический IP и включить
аварийный link-local адрес (169.254.10.10/16), если DHCP не отвечает.

Привилегированные операции выполняет root-хелпер /usr/local/sbin/vhs-netctl
(разрешение через /etc/sudoers.d/vhs-netctl, только для пользователя admin).
"""
from __future__ import print_function

import ipaddress
import re
import shutil
import socket
import subprocess

from flask import Blueprint, jsonify, render_template, request

import auth as auth_mod

network_bp = Blueprint("network", __name__)

HELPER = "/usr/local/sbin/vhs-netctl"
FALLBACK_IP = "169.254.10.10"


def _run(cmd, timeout=15):
    try:
        output = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            timeout=timeout, universal_newlines=True,
        )
        return output.returncode, (output.stdout or "").strip(), (output.stderr or "").strip()
    except Exception as exc:
        return 1, "", str(exc)


def _nmcli_available():
    return bool(shutil.which("nmcli"))


def _connections():
    if not _nmcli_available():
        return []
    code, out, _ = _run(["nmcli", "-t", "-f", "NAME,DEVICE,TYPE,STATE", "con", "show"])
    if code != 0:
        return []
    items = []
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) < 4:
            continue
        name, device, kind, state = parts[0], parts[1], parts[2], parts[3]
        if kind not in ("802-3-ethernet", "802-11-wireless"):
            continue
        items.append({"name": name, "device": device, "type": kind, "state": state})
    return items


def _connection_method(connection):
    code, out, _ = _run([
        "nmcli", "-t", "-f", "ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns",
        "con", "show", connection,
    ])
    data = {"method": "", "addresses": "", "gateway": "", "dns": ""}
    if code != 0:
        return data
    for line in out.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        if key == "ipv4.method":
            data["method"] = value
        elif key == "ipv4.addresses":
            data["addresses"] = value
        elif key == "ipv4.gateway":
            data["gateway"] = value
        elif key == "ipv4.dns":
            data["dns"] = value
    return data


def _addresses():
    code, out, _ = _run(["ip", "-o", "-4", "addr", "show"])
    result = {}
    if code != 0:
        return result
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        device = parts[1]
        try:
            address = parts[3]
        except IndexError:
            continue
        result.setdefault(device, []).append(address)
    return result


def _default_route():
    code, out, _ = _run(["ip", "route", "show", "default"])
    if code == 0 and out:
        match = re.search(r"via\s+([0-9.]+)\s+dev\s+(\S+)", out)
        if match:
            return {"gateway": match.group(1), "device": match.group(2)}
    return {}


def _fallback_enabled():
    code, out, _ = _run(["ip", "-4", "addr", "show", "dev", "eth0"])
    return FALLBACK_IP in out


def _interfaces_payload():
    addresses = _addresses()
    default = _default_route()
    connections = _connections()
    by_device = {}
    for connection in connections:
        by_device.setdefault(connection["device"], connection)
    interfaces = []
    for device, addrs in sorted(addresses.items()):
        if device.startswith(("lo", "docker", "veth", "br-")):
            continue
        connection = by_device.get(device) or {}
        method = _connection_method(connection["name"]) if connection.get("name") else {}
        interfaces.append({
            "device": device,
            "connection": connection.get("name", ""),
            "state": connection.get("state", ""),
            "addresses": addrs,
            "dhcp": method.get("method", "") == "auto",
            "method": method.get("method", ""),
            "configured_addresses": method.get("addresses", ""),
            "gateway": method.get("gateway", "") or (default.get("gateway") if default.get("device") == device else ""),
            "dns": method.get("dns", ""),
        })
    hostname = socket.gethostname()
    return {
        "ok": True,
        "hostname": hostname,
        "mdns": hostname + ".local",
        "nmcli": _nmcli_available(),
        "fallback": {"ip": FALLBACK_IP, "enabled": _fallback_enabled()},
        "default": default,
        "connections": connections,
        "interfaces": interfaces,
        "helper": shutil.which(HELPER) or "",
    }


def _valid_dns(value):
    parts = [item.strip() for item in (value or "").replace(";", ",").split(",") if item.strip()]
    for item in parts:
        ipaddress.ip_address(item)
    return ",".join(parts)


@network_bp.route("/system/network")
@auth_mod.admin_required
def network_page():
    return render_template("network.html", hostname=socket.gethostname())


@network_bp.get("/api/system/network")
@auth_mod.admin_required
def api_network_status():
    return jsonify(_interfaces_payload())


@network_bp.post("/api/system/network/apply")
@auth_mod.admin_required
def api_network_apply():
    data = request.get_json(silent=True) or {}
    connection = str(data.get("connection") or "").strip()
    mode = str(data.get("mode") or "dhcp").strip().lower()
    if mode not in ("dhcp", "static"):
        return jsonify({"ok": False, "error": "режим: dhcp или static"}), 400
    if not connection:
        return jsonify({"ok": False, "error": "не выбрано подключение"}), 400
    names = [item["name"] for item in _connections()]
    if connection not in names:
        return jsonify({"ok": False, "error": "неизвестное подключение"}), 400
    if not shutil.which(HELPER):
        return jsonify({"ok": False, "error": "хелпер %s не установлен" % HELPER}), 503

    args = [HELPER, "set", connection, mode]
    if mode == "static":
        address = str(data.get("address") or "").strip()
        try:
            ipaddress.ip_address(address)
        except ValueError:
            return jsonify({"ok": False, "error": "некорректный IP-адрес"}), 400
        try:
            prefix = int(data.get("prefix") or 24)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "некорректная маска"}), 400
        if prefix < 8 or prefix > 32:
            return jsonify({"ok": False, "error": "маска должна быть 8..32"}), 400
        gateway = str(data.get("gateway") or "").strip()
        if gateway:
            try:
                ipaddress.ip_address(gateway)
            except ValueError:
                return jsonify({"ok": False, "error": "некорректный шлюз"}), 400
        dns = str(data.get("dns") or "").strip()
        try:
            dns = _valid_dns(dns)
        except ValueError:
            return jsonify({"ok": False, "error": "некорректный DNS"}), 400
        args += ["%s/%d" % (address, prefix), gateway or "", dns or ""]

    code, out, err = _run(["sudo", "-n", HELPER] + args[1:], timeout=45)
    payload = {"ok": code == 0, "message": (out or err)[-800:],
               "warning": "Если вы меняете IP этого устройства — текущая сессия может прерваться."}
    return jsonify(payload), (200 if code == 0 else 500)


@network_bp.post("/api/system/network/fallback")
@auth_mod.admin_required
def api_network_fallback():
    data = request.get_json(silent=True) or {}
    enabled = bool(data.get("enabled"))
    if not shutil.which(HELPER):
        return jsonify({"ok": False, "error": "хелпер не установлен"}), 503
    code, out, err = _run(["sudo", "-n", HELPER, "fallback", "on" if enabled else "off"], timeout=20)
    return jsonify({"ok": code == 0, "message": (out or err)[-500:],
                    "enabled": _fallback_enabled()}), (200 if code == 0 else 500)

@network_bp.post("/api/system/network/confirm")
@auth_mod.admin_required
def api_network_confirm():
    """Подтвердить настройки: отменяет автоматический откат через 3 минуты."""
    if not shutil.which(HELPER):
        return jsonify({"ok": False, "error": "хелпер не установлен"}), 503
    code, out, err = _run(["sudo", "-n", HELPER, "confirm"], timeout=15)
    return jsonify({"ok": code == 0, "message": (out or err)[-300:]}), (200 if code == 0 else 500)
