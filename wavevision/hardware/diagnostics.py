"""Diagnóstico del móvil en lenguaje llano. Solo informa de lo que comprueba en ese momento."""

from __future__ import annotations

import os
import platform
import sys
import time
from pathlib import Path

from .. import __version__, truth
from ..acquisition.sources import ProcWirelessSource, SourceError, TermuxSource, pick_source, timed_read
from ..acquisition.stream import ReceiverStream, percentile
from ..signal.dsp import spectral_support
from . import device

OK, WARN, FAIL, INFO = "ok", "aviso", "fallo", "info"


def _prop(name):
    return device.run(["getprop", name]) or None


def _check(cid, title, status, detail, fix=None):
    return {"id": cid, "title": title, "status": status, "detail": detail, "fix": fix}


def measure(source, seconds: float, progress=lambda f, m: None) -> ReceiverStream:
    """Consulta tan rápido como el móvil permita, para separar «consultas» de «actualizaciones»."""
    stream = ReceiverStream("diagnostico", 0.5)
    start = time.monotonic()
    while (elapsed := time.monotonic() - start) < seconds:
        try:
            reading, latency = timed_read(source)
            stream.add(reading, time.monotonic(), time.time(), source.name, latency)
        except SourceError as exc:
            stream.error(str(exc))
            if stream.counts["errors"] >= 3 and not stream.counts["total"]:
                break
        progress(elapsed / seconds, "Midiendo la señal real")
        time.sleep(0.2)
    return stream


def capabilities(refresh_hz, measured: bool) -> list[dict]:
    """Qué puede y qué no puede hacer este hardware, con el motivo."""
    spectral = spectral_support(refresh_hz)
    return [
        {"name": "Leer la intensidad WiFi real", "status": truth.VERIFIED if measured else truth.UNVALIDATED,
         "why": "Medida durante el diagnóstico de este móvil." if measured else "Ejecuta el diagnóstico en el Xiaomi para comprobarlo."},
        {"name": "Detectar perturbaciones", "status": truth.UNVALIDATED, "why": "Necesita que grabes antes la habitación vacía."},
        {"name": "Movimiento probable", "status": truth.EXPERIMENTAL, "why": "Se activa solo si supera tu prueba ciega."},
        {"name": "Zona o puerta", "status": truth.EXPERIMENTAL, "why": "Un único enlace da poca información espacial. Se decide con tus datos."},
        {"name": "Persona quieta", "status": truth.PENDING, "why": "Apenas altera un RSSI redondeado a 1 dBm."},
        {"name": "Contar o separar personas", "status": truth.INCOMPATIBLE, "why": "Un solo valor de intensidad mezcla el efecto de todas."},
        {"name": "Doppler, velocidad y respiración", "why": spectral["reason"],
         "status": truth.NO_DATA if refresh_hz is None else truth.EXPERIMENTAL if spectral["allowed"] else truth.INCOMPATIBLE},
        {"name": "CSI (canal por subportadora)", "status": truth.INCOMPATIBLE,
         "why": "Android no ofrece CSI a las aplicaciones y las herramientas conocidas requieren root, otro chip o cambiar el firmware."},
        {"name": "Postura o esqueleto corporal", "status": truth.INCOMPATIBLE, "why": "Los trabajos publicados usan CSI con varias antenas."},
    ]


def run_diagnostics(config, seconds=45.0, progress=lambda f, m: None, source_factory=pick_source) -> dict:
    checks = []
    in_termux = "com.termux" in os.environ.get("PREFIX", "")
    model, android = _prop("ro.product.model"), _prop("ro.build.version.release")
    name = _prop("ro.product.marketname") or model
    info = {
        "model": name, "model_code": model, "device": _prop("ro.product.device"), "android": android,
        "sdk": _prop("ro.build.version.sdk"), "miui": _prop("ro.miui.ui.version.name"),
        "soc": _prop("ro.board.platform") or _prop("ro.hardware"),
        "arch": platform.machine(), "python": platform.python_version(), "cores": os.cpu_count(),
        "wavevision": __version__,
    }
    if model:
        checks.append(_check("movil", "Móvil", OK, f"{name or model}, Android {android or '¿?'}, {info['arch']}"))
        if "11S" not in (name or "") and not (info["device"] or "").startswith(("fleur", "miel")):
            checks.append(_check("modelo", "Modelo esperado", INFO, "No parece un Redmi Note 11S. El sistema mide igual, pero la documentación describe ese modelo."))
    else:
        checks.append(_check("movil", "Móvil", WARN, "Este equipo no es un Android: aquí no se puede medir WiFi.", "Ejecuta el diagnóstico en el Xiaomi."))
    checks.append(_check("python", "Python", OK if sys.version_info >= (3, 10) else FAIL, info["python"], None if sys.version_info >= (3, 10) else "pkg upgrade python"))
    checks.append(_check("termux", "Termux", OK if in_termux else WARN, "Detectado" if in_termux else "No se está ejecutando dentro de Termux"))
    api = TermuxSource.available()
    checks.append(_check("api", "Comandos Termux:API", OK if api else FAIL, "Instalados" if api else "No encontrados",
                         None if api else "Ejecuta «pkg install termux-api» e instala también la app Termux:API desde F-Droid."))
    proc = ProcWirelessSource.available()
    checks.append(_check("proc", "Lectura directa del controlador", OK if proc else INFO,
                         "/proc/net/wireless accesible" if proc else "Android la bloquea, como es habitual. No hace falta."))
    iw = device.run(["iw", "dev"])
    checks.append(_check("csi", "CSI", INFO, "No hay ninguna interfaz pública de CSI en este móvil." + (" «iw» responde, pero no entrega CSI." if iw else "")))

    source = source_factory(config["source"])
    signal = None
    if source is None:
        checks.append(_check("senal", "Señal WiFi", FAIL, "No hay ninguna fuente de medición disponible.",
                             "Instala Termux:API o usa la app WaveVision Sensor."))
    else:
        stream = measure(source, seconds, progress)
        usable = [s for s in stream.samples if s.usable]
        if not usable:
            detail = stream.last_error or "El móvil responde, pero no está conectado a una red WiFi."
            checks.append(_check("senal", "Señal WiFi", FAIL, detail,
                                 "Conecta el Xiaomi a tu WiFi, abre una vez la app Termux:API y concede el permiso de ubicación si lo pide."))
        else:
            summary = stream.summary(time.monotonic())
            refresh, last = summary["refresh"], usable[-1]
            latencies = [s.latency_ms for s in usable if s.latency_ms is not None]
            rssi = [s.rssi for s in usable]
            signal = {
                "source": source.name, "rssi": last.rssi, "rssi_min": min(rssi), "rssi_max": max(rssi),
                "freq": last.freq, "band": last.band, "link_mbps": last.link_mbps, "samples": len(usable),
                "seconds": round(seconds), "query_hz": round(len(usable) / seconds, 2),
                "latency_ms": round(percentile(latencies, 50)) if latencies else None,
                "refresh": refresh, "repeat_ratio": refresh["repeat_ratio"],
                "update_hz": round(1 / refresh["period_s"], 2) if refresh["period_s"] else None,
            }
            band = f"banda de {last.band.replace('.', ',')} GHz" if last.band else "banda desconocida"
            checks.append(_check("senal", "Señal WiFi", OK, f"{last.rssi} dBm, {band}, enlace de {last.link_mbps or '¿?'} Mbps"))
            if refresh["period_s"]:
                slow = refresh["period_s"] > 2
                checks.append(_check(
                    "ritmo", "Ritmo real de la señal", WARN if slow else OK,
                    f"Se hicieron {signal['query_hz']} consultas por segundo, pero el dato cambia como máximo cada {refresh['period_s']:.1f} s.",
                    "Es una limitación de Android. Obliga a usar ventanas largas y retrasa la detección." if slow else None))
            else:
                checks.append(_check("ritmo", "Ritmo real de la señal", INFO,
                                     "La señal apenas cambió durante la prueba y no se puede calcular. Repite el diagnóstico caminando cerca del móvil."))
            errors = stream.counts["errors"]
            checks.append(_check("estabilidad", "Estabilidad", OK if summary["usable_ratio"] > 0.95 and not errors else WARN,
                                 f"{summary['usable_ratio'] * 100:.0f} % de lecturas válidas, {errors} errores"))

    power = device.battery()
    if power:
        checks.append(_check("bateria", "Batería", OK, f"{power['percent']} %, {power['temp_c']} °C, {'cargando' if power['charging'] else 'sin cargar'}"))
    addresses = device.local_addresses()
    checks.append(_check("red", "Dirección para el iPhone", OK if addresses else FAIL,
                         ", ".join(f"http://{a}:{config['port']}" for a in addresses) or "Sin dirección en la red local",
                         None if addresses else "Conecta el Xiaomi a tu WiFi."))
    progress(1.0, "Terminado")
    update_hz = signal["update_hz"] if signal else None
    return {"created": time.time(), "info": info, "checks": checks, "signal": signal, "battery": power,
            # Solo cuenta como comprobación física si se ha hecho en un Android de verdad.
            "capabilities": capabilities(update_hz, signal is not None and model is not None)}


def as_text(report: dict) -> str:
    marks = {OK: "[ OK ]", WARN: "[AVISO]", FAIL: "[FALLO]", INFO: "[INFO]"}
    lines = ["", "WAVEVISION 3D - DIAGNÓSTICO DEL MÓVIL", "=" * 40]
    for c in report["checks"]:
        lines.append(f"{marks[c['status']]} {c['title']}: {c['detail']}")
        if c["fix"]:
            lines.append(f"        -> {c['fix']}")
    lines += ["", "QUÉ PUEDE Y QUÉ NO PUEDE HACER", "-" * 40]
    for c in report["capabilities"]:
        lines += [f"* {c['name']}: {c['status']}", f"    {c['why']}"]
    return "\n".join(lines) + "\n"


def save_report(report: dict, folder: Path) -> Path:
    path = folder / "diagnostico.txt"
    path.write_text(as_text(report), "utf-8")
    return path
