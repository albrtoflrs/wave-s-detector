"""Máquina de estados. Cada estado declara qué se puede afirmar y qué no."""

from __future__ import annotations

OFF = "apagado"
STARTING = "iniciando"
CALIBRATING = "calibrando"
PAUSED = "pausado"
NO_SIGNAL = "sin_senal"
UNSTABLE = "inestable"
STABLE = "estable"
PERTURBATION = "perturbacion"
MOTION = "movimiento_probable"
INDETERMINATE = "indeterminada"
ZONE = "zona_estimada"
ENTRY = "entrada_probable"
EXIT = "salida_probable"
UNKNOWN_POSITION = "posicion_desconocida"

INFO = {
    OFF: ("Sistema apagado", "No se está leyendo ninguna señal."),
    STARTING: ("Iniciando", "Reuniendo suficientes mediciones reales."),
    CALIBRATING: ("Calibrando", "Se está grabando un ejercicio. No hay detección."),
    PAUSED: ("En pausa", "La lectura está detenida temporalmente."),
    NO_SIGNAL: ("Sin señal", "El Xiaomi no entrega mediciones WiFi válidas."),
    UNSTABLE: ("Señal inestable", "La señal es irregular. No se puede interpretar."),
    STABLE: ("Señal estable", "Sin variaciones destacables. Esto no demuestra que la habitación esté vacía."),
    PERTURBATION: ("Perturbación detectada", "La señal varía más que con la habitación vacía. La causa puede no ser una persona."),
    MOTION: ("Movimiento probable", "Patrón compatible con movimiento, según las pruebas hechas en esta habitación."),
    INDETERMINATE: ("Actividad indeterminada", "El nivel de señal ha cambiado y se mantiene. Puede ser una puerta, un objeto, el router o alguien quieto."),
    ZONE: ("Zona estimada", "Estimación por zonas validada con pruebas propias. No es una coordenada."),
    ENTRY: ("Entrada probable", "Patrón parecido a las entradas grabadas."),
    EXIT: ("Salida probable", "Patrón parecido a las salidas grabadas."),
    UNKNOWN_POSITION: ("Posición desconocida", "Hay movimiento probable, pero no se puede situar."),
}

MOTION_STATES = {MOTION, ZONE, ENTRY, EXIT, UNKNOWN_POSITION}
ACTIVE_STATES = MOTION_STATES | {PERTURBATION}


class Hysteresis:
    """Activación con confirmación, umbral doble, duración mínima y enfriamiento."""

    def __init__(self, on: float, off: float, confirm_s=1.0, hold_s=6.0, cooldown_s=4.0):
        self.on, self.off = on, off
        self.confirm_s, self.hold_s, self.cooldown_s = confirm_s, hold_s, cooldown_s
        self.active = False
        self._above_since = None
        self._last_above = None
        self._ended_at = float("-inf")

    def step(self, t: float, value: float) -> bool:
        if self.active:
            if value >= self.off:
                self._last_above = t
            elif t - self._last_above >= self.hold_s:
                self.active, self._ended_at, self._above_since = False, t, None
        elif value >= self.on and t - self._ended_at >= self.cooldown_s:
            if self._above_since is None:
                self._above_since = t
            if t - self._above_since >= self.confirm_s:
                self.active, self._last_above = True, t
        else:
            self._above_since = None
        return self.active


def threshold_for(sensitivity: float) -> float:
    """Sensibilidad 0..1 → umbral de activación 1.8..0.9 veces el límite de habitación vacía."""
    return 1.8 - 0.9 * sensitivity
