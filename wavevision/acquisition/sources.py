"""Fuentes de medición reales.

Aquí no existe ninguna fuente simulada: los datos sintéticos viven únicamente en tests/.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from pathlib import Path


class SourceError(RuntimeError):
    """La fuente no ha podido entregar una medición."""


def _int(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def parse_termux(payload: str) -> dict:
    """Convierte la salida de termux-wifi-connectioninfo. Descarta SSID, BSSID, IP y MAC."""
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise SourceError("Termux:API devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, dict):
        raise SourceError("Termux:API devolvió un formato inesperado")
    if "API_ERROR" in data or "error" in data:
        raise SourceError(str(data.get("API_ERROR") or data.get("error"))[:200])
    rssi = _int(data.get("rssi"))
    freq = _int(data.get("frequency_mhz"))
    link = _int(data.get("link_speed_mbps"))
    supplicant = data.get("supplicant_state")
    # Android usa -127 dBm y -1 Mbps/MHz para «sin conexión».
    connected = rssi is not None and rssi > -127 and supplicant in (None, "COMPLETED")
    return {
        "rssi": rssi,
        "freq": freq if freq and freq > 0 else None,
        "link_mbps": link if link and link > 0 else None,
        "connected": connected,
    }


class TermuxSource:
    name = "termux"
    command = "termux-wifi-connectioninfo"

    def __init__(self, timeout: float = 6.0):
        self.timeout = timeout

    @classmethod
    def available(cls) -> bool:
        return shutil.which(cls.command) is not None

    def read(self) -> dict:
        try:
            done = subprocess.run(
                [self.command], capture_output=True, text=True, timeout=self.timeout, check=False
            )
        except FileNotFoundError as exc:
            raise SourceError("termux-wifi-connectioninfo no está instalado") from exc
        except subprocess.TimeoutExpired as exc:
            raise SourceError(
                "Termux:API no responde. Comprueba que la app Termux:API está instalada y abierta una vez"
            ) from exc
        if done.returncode != 0 or not done.stdout.strip():
            raise SourceError((done.stderr.strip() or "Termux:API no devolvió datos")[:200])
        return parse_termux(done.stdout)


_PROC_LINE = re.compile(r"^\s*(\w+):\s+\S+\s+(-?\d+)\.?\s+(-?\d+)\.?\s+(-?\d+)")


def parse_proc_wireless(text: str) -> dict:
    for line in text.splitlines():
        match = _PROC_LINE.match(line)
        if match:
            level = int(match.group(3))
            if level > 0:  # algunos controladores usan un byte sin signo
                level -= 256
            return {"rssi": level, "freq": None, "link_mbps": None, "connected": level > -127}
    raise SourceError("/proc/net/wireless no contiene ninguna interfaz activa")


class ProcWirelessSource:
    """Lectura directa del controlador. Android moderno suele bloquearla; se comprueba, no se supone."""

    name = "proc"
    path = Path("/proc/net/wireless")

    @classmethod
    def available(cls) -> bool:
        try:
            parse_proc_wireless(cls.path.read_text("utf-8", "replace"))
        except (OSError, SourceError):
            return False
        return True

    def read(self) -> dict:
        try:
            return parse_proc_wireless(self.path.read_text("utf-8", "replace"))
        except OSError as exc:
            raise SourceError("Android no permite leer /proc/net/wireless") from exc


def pick_source(preference: str = "auto"):
    """Devuelve una fuente local, o None si solo pueden llegar datos por la app Android."""
    if preference == "app":
        return None
    if preference in ("auto", "termux") and TermuxSource.available():
        return TermuxSource()
    if preference in ("auto", "proc") and ProcWirelessSource.available():
        return ProcWirelessSource()
    return None


_RTT = re.compile(r"time[=<]([\d.]+)\s*ms")


def ping_once(address: str, timeout_s: int = 1) -> float | None:
    """Tiempo de ida y vuelta al router. Métrica auxiliar: mide el enlace, no a las personas."""
    binary = shutil.which("ping")
    if not binary or not address:
        return None
    try:
        done = subprocess.run(
            [binary, "-n", "-c", "1", "-W", str(timeout_s), address],
            capture_output=True, text=True, timeout=timeout_s + 1.5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = _RTT.search(done.stdout)
    return float(match.group(1)) if match else None


def timed_read(source) -> tuple[dict, float]:
    start = time.monotonic()
    reading = source.read()
    return reading, (time.monotonic() - start) * 1000.0
