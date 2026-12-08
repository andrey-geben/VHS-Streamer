#!/bin/bash
# VHS-NetCtl — привилегированные сетевые операции для веб-интерфейса Streamer.
# Устанавливается root'ом, вызывается через sudo -n только пользователем admin.
set -e

ACTION="${1:-}"

case "$ACTION" in
  set)
    CONN="${2:-}"
    MODE="${3:-dhcp}"
    [ -n "$CONN" ] || { echo "connection required"; exit 2; }
    nmcli -t -f NAME con show | grep -qx "$CONN" || { echo "unknown connection"; exit 2; }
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
    echo "applied: $CONN $MODE"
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
  status)
    ip -4 addr show
    ip route show default
    ;;
  *)
    echo "usage: vhs-netctl set <conn> dhcp|static [cidr gw dns] | fallback on|off | status"
    exit 2
    ;;
esac
