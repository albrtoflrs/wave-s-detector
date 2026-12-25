"""Modelo de una medición. Solo contiene métricas que el dispositivo ha entregado de verdad."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

# Marcas de calidad
INVALID = "invalida"
DISCONNECTED = "desconectado"
MISSING = "ausente"
BAND_CHANGE = "cambio_banda"
CHANNEL_CHANGE = "cambio_canal"
RECONNECT = "reconexion"
GAP = "hueco"
FROZEN = "congelada"

RSSI_MIN, RSSI_MAX = -100, -10


def band_of(freq_mhz) -> str | None:
    if freq_mhz is None:
        return None
    if 2400 <= freq_mhz <= 2500:
        return "2.4"
    if 4900 <= freq_mhz <= 5900:
        return "5"
    if 5925 <= freq_mhz <= 7125:
        return "6"
    return None


@dataclass
class Sample:
    t: float  # reloj monotónico del receptor de datos (segundos)
    wall: float  # hora del sistema (epoch)
    receiver: str
    source: str
    rssi: int | None = None
    freq: int | None = None
    link_mbps: int | None = None
    rx_mbps: int | None = None
    rtt_ms: float | None = None
    connected: bool = False
    latency_ms: float | None = None  # cuánto tardó la consulta, no la señal
    repeated: bool = False  # igual que la lectura anterior: puede ser caché
    flags: list = field(default_factory=list)

    @property
    def band(self):
        return band_of(self.freq)

    @property
    def usable(self) -> bool:
        return self.rssi is not None and INVALID not in self.flags and DISCONNECTED not in self.flags

    def to_dict(self) -> dict:
        data = asdict(self)
        data["band"] = self.band
        return data
