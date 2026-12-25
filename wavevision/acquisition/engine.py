"""Motor de adquisición: consulta la fuente local y admite receptores externos.

Solo funciona mientras una persona lo ha iniciado. Al detenerse, termina sus hilos.
"""

from __future__ import annotations

import re
import threading
import time

from .sources import SourceError, pick_source, ping_once, timed_read
from .stream import ReceiverStream

PRIMARY = "xiaomi"
MAX_RECEIVERS = 8
_ID = re.compile(r"^[a-z0-9_-]{1,24}$")


class AcquisitionEngine:
    def __init__(self, config, on_sample=None, source_factory=pick_source, clock=time.monotonic):
        self.config = config
        self.on_sample = on_sample
        self.source_factory = source_factory
        self.clock = clock
        self.lock = threading.RLock()
        self.streams: dict[str, ReceiverStream] = {}
        self.active = False
        self.paused = False
        self.source_name: str | None = None
        self.problem: str | None = None
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._last_push = float("-inf")
        self._rtt: tuple[float, float] | None = None

    # -- control ---------------------------------------------------------
    def start(self) -> None:
        with self.lock:
            if self.active:
                return
            self.streams = {PRIMARY: ReceiverStream(PRIMARY, 1.0 / self.config["poll_hz"])}
            self.problem = None
            self._rtt = None
            self._last_push = float("-inf")
            source = self.source_factory(self.config["source"])
            self.source_name = source.name if source else None
            if source is None:
                self.problem = (
                    "No hay ninguna fuente WiFi local. Instala Termux:API o usa la app WaveVision Sensor."
                )
            self.active, self.paused = True, False
            stop = self._stop = threading.Event()
            self._threads = []
            if source is not None:
                self._spawn(self._poll_loop, source, stop)
            if self.config["link_probe"] and self.config["router_ip"]:
                self._spawn(self._probe_loop, stop)

    def _spawn(self, target, *args):
        thread = threading.Thread(target=target, args=args, daemon=True, name=target.__name__)
        self._threads.append(thread)
        thread.start()

    def stop(self) -> None:
        with self.lock:
            self.active = self.paused = False
            self._stop.set()
            threads, self._threads = self._threads, []
        for thread in threads:
            if thread is not threading.current_thread():
                thread.join(timeout=1.0)  # una consulta tardía se descarta en _accept
        with self.lock:
            if not self.active:
                self.streams = {}

    # -- bucles ----------------------------------------------------------
    def _poll_loop(self, source, stop) -> None:
        failures = 0
        while not stop.is_set():
            started = self.clock()
            period = 1.0 / self.config["poll_hz"]
            # Si la app Android ya envía datos del mismo móvil, no se duplica la consulta.
            if not self.paused and started - self._last_push > 5.0:
                try:
                    reading, latency = timed_read(source)
                    self._accept(PRIMARY, reading, source.name, latency, stop)
                    failures = 0
                except SourceError as exc:
                    failures += 1
                    with self.lock:
                        stream = self.streams.get(PRIMARY)
                        if stream and not stop.is_set():
                            stream.error(str(exc))
            # Tras varios fallos seguidos se consulta menos, para no malgastar batería.
            stop.wait(max(0.05, period - (self.clock() - started)) if failures < 3 else 5.0)

    def _probe_loop(self, stop) -> None:
        while not stop.is_set():
            if not self.paused:
                rtt = ping_once(self.config["router_ip"])
                if rtt is not None:
                    self._rtt = (self.clock(), rtt)
            stop.wait(0.5)

    def _accept(self, receiver, reading, source, latency, stop=None):
        now = self.clock()
        with self.lock:
            if not self.active or self.paused or (stop is not None and stop.is_set()):
                return None
            stream = self.streams.get(receiver)
            if stream is None:
                if len(self.streams) >= MAX_RECEIVERS:
                    raise ValueError("Demasiados receptores")
                stream = self.streams[receiver] = ReceiverStream(receiver, 1.0)
            if receiver == PRIMARY and self._rtt and now - self._rtt[0] < 3 and "rtt_ms" not in reading:
                reading = {**reading, "rtt_ms": self._rtt[1]}
            sample = stream.add(reading, now, time.time(), source, latency)
        if self.on_sample:
            self.on_sample(sample)
        return sample

    def push(self, receiver: str, reading: dict, source: str):
        """Entrada de receptores externos: app Android, Atajos de iPhone o ESP32 futuro."""
        if not _ID.match(receiver or ""):
            raise ValueError("Identificador de receptor no válido")
        clean = {}
        for key, low, high in (("rssi", -127, 0), ("freq", 2000, 7200), ("link_mbps", 0, 10000), ("rx_mbps", 0, 10000)):
            value = reading.get(key)
            if value is None or value == "":
                continue
            try:
                number = int(float(value))
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"{key} no es un número") from exc
            if not low <= number <= high:
                raise ValueError(f"{key} está fuera de rango")
            clean[key] = number
        if "rssi" not in clean:
            raise ValueError("Falta rssi")
        clean["connected"] = clean["rssi"] > -127 and reading.get("connected") is not False
        if receiver == PRIMARY:
            self._last_push = self.clock()
        return self._accept(receiver, clean, source, None)

    # -- consulta --------------------------------------------------------
    def windows(self, seconds: float) -> dict:
        now = self.clock()
        with self.lock:
            return {name: stream.segment(now - seconds) for name, stream in self.streams.items()}

    def recent(self, receiver: str, seconds: float) -> list:
        now = self.clock()
        with self.lock:
            stream = self.streams.get(receiver)
            return stream.since(now - seconds) if stream else []

    def summary(self) -> dict:
        now = self.clock()
        with self.lock:
            return {
                "active": self.active, "paused": self.paused, "source": self.source_name,
                "app_feeding": now - self._last_push < 5.0,
                "problem": self.problem if now - self._last_push > 5.0 else None,
                "receivers": {name: stream.summary(now) for name, stream in self.streams.items()},
            }
