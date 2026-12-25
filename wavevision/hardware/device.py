"""Acceso opcional a funciones de Android mediante Termux:API. Si faltan, el sistema sigue funcionando."""

from __future__ import annotations

import ipaddress
import json
import shutil
import socket
import subprocess

NOTIFICATION_ID = "wavevision"


def run(args, timeout=6.0) -> str | None:
    """Salida estándar del comando, o None si no existe, falla o tarda demasiado."""
    if shutil.which(args[0]) is None:
        return None
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def battery() -> dict | None:
    out = run(["termux-battery-status"])
    try:
        data = json.loads(out) if out else None
    except ValueError:
        return None
    if not isinstance(data, dict) or "percentage" not in data:
        return None
    return {"percent": data.get("percentage"), "temp_c": data.get("temperature"),
            "charging": data.get("status") in ("CHARGING", "FULL") or data.get("plugged") not in (None, "UNPLUGGED")}


def notify_active(active: bool) -> None:
    """Aviso permanente en Android mientras se leen señales: no hay detección oculta."""
    if active:
        run(["termux-wake-lock"])
        run(["termux-notification", "--id", NOTIFICATION_ID, "--ongoing", "--alert-once",
             "--title", "WaveVision 3D: detección activa",
             "--content", "Se están leyendo señales WiFi en esta habitación."])
    else:
        run(["termux-notification-remove", NOTIFICATION_ID])
        run(["termux-wake-unlock"])


def local_addresses() -> list[str]:
    """Direcciones IPv4 privadas del móvil. No envía ningún paquete."""
    found = []
    for probe in ("192.168.1.1", "192.168.0.1", "10.0.0.1", "172.16.0.1"):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            try:
                s.connect((probe, 9))  # UDP: solo elige interfaz de salida
                found.append(s.getsockname()[0])
            except OSError:
                continue
    out = run(["ip", "-4", "-o", "addr", "show"]) or ""
    for line in out.splitlines():
        parts = line.split()
        if "inet" in parts:
            found.append(parts[parts.index("inet") + 1].split("/")[0])
    clean = []
    for item in found:
        address = ipaddress.ip_address(item)
        if address.is_private and not address.is_loopback and item not in clean:
            clean.append(item)
    return sorted(clean, key=lambda a: not a.startswith("192.168."))
