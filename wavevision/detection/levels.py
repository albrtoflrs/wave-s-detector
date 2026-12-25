"""Niveles 0–8 de representación visual. El servidor decide el máximo permitido; la interfaz obedece."""

from __future__ import annotations

from . import states as st

LEVELS = [
    (0, "Sin datos", "No se muestran personas ni actividad."),
    (1, "Señal real", "Gráficos y ondas ilustrativas."),
    (2, "Perturbaciones", "Alteraciones visuales vinculadas a la señal."),
    (3, "Movimiento probable validado", "Indicador de actividad."),
    (4, "Zona estimada validada", "Se ilumina la zona."),
    (5, "Localización aproximada validada", "Avatar representativo con área de incertidumbre."),
    (6, "Trayectoria aproximada validada", "Desplazamientos ilustrativos entre posiciones medidas."),
    (7, "Varias personas diferenciadas", "Requiere distinguirlas de forma comprobada."),
    (8, "Reconstrucción corporal", "Requiere CSI y validación específica."),
]

# RSSI de un único enlace no contiene información para esto: no se puede desbloquear entrenando.
HARD_LIMIT = 5


def allowed_level(has_signal: bool, has_baseline: bool, gates: dict) -> int:
    if not has_signal:
        return 0
    if not has_baseline:
        return 1
    if not gates.get("movimiento", {}).get("passed"):
        return 2
    zone = gates.get("zona", {})
    if not zone.get("passed"):
        return 3
    return 5 if zone.get("strict") else 4


def current_level(state: str, allowed: int) -> int:
    if state in (st.OFF, st.NO_SIGNAL, st.STARTING, st.PAUSED, st.CALIBRATING):
        return 0
    if state in (st.STABLE, st.UNSTABLE, st.INDETERMINATE):
        return min(1, allowed)
    if state == st.PERTURBATION:
        return min(2, allowed)
    if state == st.ZONE:
        return min(HARD_LIMIT, allowed)
    return min(3, allowed)
