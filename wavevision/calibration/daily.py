"""Aprendizaje durante la vida diaria.

El sistema no sabe por sí mismo qué ha pasado, así que nunca se inventa la respuesta: guarda un
fragmento corto de señal cuando nota algo (y, de vez en cuando, uno al azar en calma) y espera a que
una persona diga qué era. Sin respuesta, el fragmento se borra y no se aprende nada de él.

Los fragmentos al azar son necesarios: si solo se preguntara por los avisos, jamás se descubrirían
los movimientos que el detector no ve.
"""

from __future__ import annotations

import random

from ..detection.states import ACTIVE_STATES

EXERCISE = "Vida diaria"
MAX_EVENT_S = 60.0
MIN_GAP_S = 60.0
CONTROL_EVERY_S = (20 * 60.0, 40 * 60.0)
KEEP_S = 48 * 3600
MAX_PENDING = 30
LIMIT_S = 12 * 3600  # la sesión se apaga sola: no es un sistema para dejar siempre encendido
TRAIN_EVERY = 10
EMPTY_FIRST_S = 120.0  # primera muestra de vacía
EMPTY_GRACE_S = 60.0  # margen para salir: ese movimiento no cancela el aviso
EMPTY_EVERY_S = 600.0
EMPTY_MAX = 10

ANSWERS = {
    "entro": {"movimiento": "movimiento", "direccion": "entrada"},
    "salio": {"movimiento": "movimiento", "direccion": "salida"},
    "caminaba": {"movimiento": "movimiento"},
    "sento": {"movimiento": "movimiento", "actividad": "sentarse_levantarse"},
    "puerta": {"movimiento": "reposo"},  # abrir sin cruzar: igual que en el protocolo, no es una persona moviéndose dentro
    "nadie": {"movimiento": "reposo"},
    "vacia": {"movimiento": "reposo", "estacionaria": "vacia"},
    "quieto": {"movimiento": "reposo", "estacionaria": "persona_quieta"},
}
CROSSING = ("entro", "salio")
MOVED = ("entro", "salio", "caminaba", "sento")


def labels_for(kind: str, answer: str, door=None) -> dict:
    # Un momento con la señal alterada no puede servir de referencia de calma, aunque alguien lo recuerde así.
    if answer not in ANSWERS or (kind == "evento" and answer in ("vacia", "quieto")):
        raise ValueError("Respuesta desconocida")
    labels = dict(ANSWERS[answer])
    if door is not None:
        if isinstance(door, bool) or door not in (1, 2, 3) or answer not in CROSSING:
            raise ValueError("Puerta no válida")
        labels["zona"] = f"puerta_{door}"
    return labels


def verdict_for(kind: str, answer: str) -> str:
    """Compara lo que hizo el detector con lo que responde la persona."""
    moved = ANSWERS[answer]["movimiento"] == "movimiento"
    if kind == "evento":
        return "acierto" if moved else "falsa_alarma"
    return "fallo" if moved else "calma_correcta"


class Watcher:
    """Decide qué fragmentos merece la pena guardar. Devuelve (tipo, inicio, fin) o None."""

    def __init__(self, now: float, window_s: float, rng=random):
        self.window_s = window_s
        self.rng = rng
        self.start = None
        self.saved = False
        self.last_active = now
        self.last_saved = float("-inf")
        self.next_control = now + rng.uniform(*CONTROL_EVERY_S)
        self.empty_next = None
        self.empty_count = 0
        self.empty_grace = now

    def declare_empty(self, now: float) -> None:
        """La persona avisa de que la habitación queda vacía. Termina solo en cuanto la señal cambie."""
        self.empty_next, self.empty_count, self.empty_grace = now + EMPTY_FIRST_S, 0, now + EMPTY_GRACE_S

    def end_empty(self) -> None:
        self.empty_next = None

    def step(self, now: float, state: str):
        if state in ACTIVE_STATES:
            if self.empty_next is not None and now > self.empty_grace:
                self.end_empty()  # puede que alguien haya vuelto: ya no se da por vacía
            if self.start is None:
                self.start, self.saved = now, False
            self.last_active = now
            if not self.saved and now - self.start >= MAX_EVENT_S:
                return self._event(now)
            return None
        if self.start is not None:
            clip = None if self.saved else self._event(now)
            self.start = None
            return clip
        if self.empty_next is not None and now >= self.empty_next and now - self.last_active > 90:
            self.empty_count += 1
            self.empty_next = now + EMPTY_EVERY_S if self.empty_count < EMPTY_MAX else None
            self.next_control = max(self.next_control, now + CONTROL_EVERY_S[0])
            return "vacia", now - 60, now
        if self.empty_next is None and now >= self.next_control and now - self.last_active > 90:
            self.next_control = now + self.rng.uniform(*CONTROL_EVERY_S)
            return "control", now - self.window_s - 15, now
        return None

    def _event(self, now: float):
        self.saved = True
        if now - self.last_saved < MIN_GAP_S:
            return None  # demasiado seguidos: nadie quiere responder a cada paso
        self.last_saved = now
        # El aviso llega cuando la ventana ya se ha llenado: el movimiento empezó antes.
        return "evento", self.start - self.window_s / 2, now
