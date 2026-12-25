"""Vinculación local: código de un solo uso, tokens aleatorios revocables y límite de intentos."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading
import time

MAX_ATTEMPTS = 5
LOCK_S = 60.0
MAX_TOKENS = 12


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    """Solo se guarda la huella de cada token, nunca el token."""

    def __init__(self, store, on_code=None, clock=time.monotonic):
        self.store = store
        self.on_code = on_code
        self.clock = clock
        self.lock = threading.Lock()
        self.tokens: dict[str, dict] = store.get("tokens", {})
        self.failures = 0
        self.locked_until = float("-inf")
        self.code = self._new_code()

    @staticmethod
    def _new_code() -> str:
        return f"{secrets.randbelow(10**6):06d}"

    def _renew(self) -> None:
        self.code = self._new_code()
        self.failures = 0
        if self.on_code:
            self.on_code(self.code)

    def pair(self, code, label="iPhone") -> str | None:
        with self.lock:
            if self.clock() < self.locked_until:
                raise PermissionError("Demasiados intentos. Espera un minuto.")
            if not isinstance(code, str) or not hmac.compare_digest(code.strip().encode(), self.code.encode()):
                self.failures += 1
                if self.failures >= MAX_ATTEMPTS:
                    self.locked_until = self.clock() + LOCK_S
                    self._renew()
                return None
            token = self._issue(label, "visor")
            self._renew()  # cada código sirve para un único dispositivo
            return token

    def _issue(self, label, role) -> str:
        token = secrets.token_urlsafe(32)
        while len(self.tokens) >= MAX_TOKENS:
            del self.tokens[min(self.tokens, key=lambda k: self.tokens[k]["created"])]
        self.tokens[_digest(token)] = {"label": str(label)[:40], "role": role, "created": time.time()}
        self.store.put("tokens", self.tokens)
        return token

    def issue_receiver(self, label) -> str:
        """Token para un receptor: solo permite enviar mediciones, no ver ni controlar nada."""
        with self.lock:
            return self._issue(label, "receptor")

    def role(self, token) -> str | None:
        if not token or len(token) > 100:
            return None
        with self.lock:
            entry = self.tokens.get(_digest(token))
            return entry["role"] if entry else None

    def devices(self) -> list[dict]:
        with self.lock:
            return [{"id": key[:12], **value} for key, value in self.tokens.items()]

    def revoke(self, short_id=None) -> int:
        with self.lock:
            gone = [k for k in self.tokens if short_id is None or k.startswith(short_id)]
            for key in gone:
                del self.tokens[key]
            self.store.put("tokens", self.tokens)
            self._renew()
            return len(gone)
