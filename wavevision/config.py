"""Configuración local. Se guarda fuera del repositorio para no subir nunca datos personales."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path


def data_dir() -> Path:
    root = os.environ.get("WAVEVISION_HOME")
    path = Path(root) if root else Path.home() / ".wavevision"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


# clave: (valor por defecto, tipo, mínimo, máximo, opciones)
SCHEMA = {
    "port": (8080, int, 1024, 65535, None),
    "poll_hz": (1.0, float, 0.2, 5.0, None),
    "source": ("auto", str, None, None, ("auto", "termux", "proc", "app")),
    "window_s": (15.0, float, 6.0, 30.0, None),
    "sensitivity": (0.5, float, 0.0, 1.0, None),
    "viewer_timeout_min": (10, int, 0, 240, None),  # 0 = no apagar nunca
    "save_history": (False, bool, None, None, None),
    "learn": (False, bool, None, None, None),
    "max_temp_c": (45.0, float, 35.0, 60.0, None),
    "min_battery_pct": (15, int, 0, 90, None),
    "link_probe": (False, bool, None, None, None),
    "router_ip": ("", str, None, None, None),
    "active_profile": (0, int, 0, 10**9, None),
}


class ConfigError(ValueError):
    pass


def _coerce(key, value):
    if key not in SCHEMA:
        raise ConfigError(f"Opción desconocida: {key}")
    _, kind, low, high, options = SCHEMA[key]
    if kind is bool:
        if not isinstance(value, bool):
            raise ConfigError(f"{key} debe ser verdadero o falso")
        return value
    if kind in (int, float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"{key} debe ser un número")
        value = kind(value)
        if not low <= value <= high:  # también rechaza NaN
            raise ConfigError(f"{key} debe estar entre {low} y {high}")
        return value
    if not isinstance(value, str) or len(value) > 64:
        raise ConfigError(f"{key} debe ser un texto corto")
    if options and value not in options:
        raise ConfigError(f"{key} debe ser una de: {', '.join(options)}")
    if key == "router_ip" and value:
        import ipaddress

        try:
            address = ipaddress.ip_address(value)
        except ValueError as exc:
            raise ConfigError("router_ip no es una dirección válida") from exc
        if not address.is_private:
            raise ConfigError("router_ip debe ser una dirección de tu red local")
    return value


class Config:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "config.json"
        self._lock = threading.Lock()
        self._values = {key: spec[0] for key, spec in SCHEMA.items()}
        try:
            stored = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            for key, value in stored.items():
                try:
                    self._values[key] = _coerce(key, value)
                except ConfigError:
                    continue  # un valor corrupto no debe impedir arrancar

    def __getitem__(self, key):
        with self._lock:
            return self._values[key]

    def as_dict(self) -> dict:
        with self._lock:
            return dict(self._values)

    def update(self, changes: dict) -> dict:
        if not isinstance(changes, dict):
            raise ConfigError("Formato de configuración no válido")
        clean = {key: _coerce(key, value) for key, value in changes.items()}
        with self._lock:
            self._values.update(clean)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._values, indent=2, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
            return dict(self._values)
