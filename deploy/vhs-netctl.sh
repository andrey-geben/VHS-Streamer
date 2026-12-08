#!/bin/bash
# VHS-NetCtl — привилегированные сетевые операции для веб-интерфейса Streamer.
# Устанавливается root'ом, вызывается через sudo -n только пользователем admin.
set -e

ACTION="${1:-}"

case "$ACTION" in
  schedule_rollback() {
    local conn="$1"
    local prev_file="/run/vhs-net-rollback.prev"
    local pid_file="/run/vhs-net-rollback.pid"
    nmcli -t -f ipv4.method,ipv4.addresses,ipv4.gateway,ipv4.dns con show "$conn" > "$prev_file" 2>/dev/null || true
    if [ -f "$pid_file" ]; then
        kill "$(cat "$pid_file")" 2>/dev/null || true
    fi
    nohup bash -c '
        sleep 180
        conn="$1"; prev_file="$2"
        [ -f "$prev_file" ] || exit 0
        method=$(sed -n "s/^ipv4.method://p" "$prev_file")
        addresses=$(sed -n "s/^ipv4.addresses://p" "$prev_file")
        gateway=$(sed -n "s/^ipv4.gateway://p" "$prev_file")
        dns=$(sed -n "s/^ipv4.dns://p" "$prev_file")
        nmcli con mod "$conn" ipv4.method "${method:-auto}"
        nmcli con mod "$conn" ipv4.addresses "$addresses"
        nmcli con mod "$conn" ipv4.gateway "$gateway"
        nmcli con mod "$conn" ipv4.dns "$dns"
        nmcli con up "$conn" || true
        rm -f "$prev_file" /run/vhs-net-rollback.pid
    ' _ "$conn" "$prev_file" >/dev/null 2>&1 &
    echo $! > "$pid_file"
}

set)
    CONN="${2:-}"
    MODE="${3:-dhcp}"
    [ -n "$CONN" ] || { echo "connection required"; exit 2; }
    nmcli -t -f NAME con show | grep -qx "$CONN" || { echo "unknown connection"; exit 2; }
    schedule_rollback "$CONN"
    if [ "$MODE" = "dhcp" ]; then
      nmcli con mod "$CONN" ipv4.method auto
      nmcli con mod "$CONN" ipv4.addresses ""
      nmcli con mod "$CONN" ipv4.gateway ""
      nmcli con mod "$CONN" ipv4.dns ""
    elif [ "$MODE" = "static" ]; then
      CIDR="${4:-}"
      GW="${5:-}"
      DNS="${6:-}"
      echo "$CIDR" | grep -Eq '^([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}$' || { echo "bad cidr"; exit 2; }
      nmcli con mod "$CONN" ipv4.method manual
      nmcli con mod "$CONN" ipv4.addresses "$CIDR"
      if [ -n "$GW" ]; then
        nmcli con mod "$CONN" ipv4.gateway "$GW"
      else
        nmcli con mod "$CONN" ipv4.gateway ""
      fi
      if [ -n "$DNS" ]; then
        nmcli con mod "$CONN" ipv4.dns "$DNS"
      else
        nmcli con mod "$CONN" ipv4.dns ""
      fi
    else
      echo "mode must be dhcp or static"; exit 2
    fi
    nmcli con up "$CONN"
    echo "applied: $CONN $MODE (откат через 180 с без подтверждения)"
    ;;
  fallback)
    ON="${2:-off}"
    if [ "$ON" = "on" ]; then
      ip addr add 169.254.10.10/16 dev eth0 2>/dev/null || true
      echo "fallback 169.254.10.10 on"
    else
      ip addr del 169.254.10.10/16 dev eth0 2>/dev/null || true
      echo "fallback off"
    fi
    ;;
  confirm)
    if [ -f /run/vhs-net-rollback.pid ]; then
      kill "$(cat /run/vhs-net-rollback.pid)" 2>/dev/null || true
      rm -f /run/vhs-net-rollback.pid /run/vhs-net-rollback.prev
    fi
    echo "confirmed"
    ;;
  status)
    ip -4 addr show
    ip route show default
    ;;
  *)
    echo "usage: vhs-netctl set <conn> dhcp|static [cidr gw dns] | fallback on|off | status"
    exit 2
    ;;
esac
