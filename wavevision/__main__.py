"""Órdenes de terminal: servidor, diagnóstico, parada y estado."""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .config import Config, data_dir


def _pidfile() -> Path:
    return data_dir() / "servidor.pid"


def running_pid() -> int | None:
    """PID del servidor en marcha. Comprueba que el proceso sea realmente nuestro."""
    try:
        pid = int(_pidfile().read_text())
        command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
    except (OSError, ValueError):
        return None
    return pid if b"wavevision" in command and b"serve" in command else None


def _qr(url: str) -> None:
    if shutil.which("qrencode"):
        done = subprocess.run(["qrencode", "-t", "ANSIUTF8", "-m", "1", url], capture_output=True, text=True, check=False)
        print(done.stdout)


def _banner(addresses, port, code) -> None:
    print("\n  WAVEVISION 3D", __version__, "\n  " + "-" * 34)
    print("  La detección está APAGADA. Se enciende desde el iPhone.\n")
    if not addresses:
        print("  No hay conexión a la red local. Conecta el Xiaomi al WiFi y reinicia.\n")
        return
    print("  En Safari abre:   " + "\n                    ".join(f"http://{a}:{port}" for a in addresses))
    print(f"  Código:           {code[:3]} {code[3:]}\n")
    _qr(f"http://{addresses[0]}:{port}/#c={code}")
    print("  Para apagar: Ctrl+C o ./stop.sh\n", flush=True)


def serve(args) -> int:
    from .core import Core
    from .hardware.device import local_addresses
    from .server.app import make_server, serve_until_stopped

    if (pid := running_pid()) and pid != os.getpid():
        print(f"WaveVision ya está en marcha (proceso {pid}). Usa ./stop.sh para detenerlo.")
        return 1
    addresses = local_addresses()
    port = args.port or Config()["port"]
    codefile = data_dir() / "codigo.txt"

    def show(code):
        codefile.write_text(code + "\n")
        os.chmod(codefile, 0o600)
        print(f"  Nuevo código de vinculación: {code[:3]} {code[3:]}", flush=True)

    core = Core(on_code=show)
    try:
        server = make_server(core, port=port)
    except OSError as exc:
        print(f"No se puede usar el puerto {port}: {exc.strerror}. Prueba con: ./start.sh --port {port + 1}")
        core.close()
        return 1
    _pidfile().write_text(str(os.getpid()))
    codefile.write_text(core.auth.code + "\n")
    os.chmod(codefile, 0o600)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: core.shutdown_requested.set())
    _banner(addresses, port, core.auth.code)
    try:
        serve_until_stopped(core, server)
    finally:
        _pidfile().unlink(missing_ok=True)
        codefile.unlink(missing_ok=True)
    print("  WaveVision apagado.")
    return 0


def stop(_args) -> int:
    pid = running_pid()
    if pid is None:
        _pidfile().unlink(missing_ok=True)
        print("WaveVision no está en marcha.")
        return 0
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        time.sleep(0.25)
        if running_pid() is None:
            print("WaveVision detenido.")
            return 0
    print(f"El proceso {pid} no responde. Cierra la sesión de Termux para forzar el cierre.")
    return 1


def status(_args) -> int:
    pid = running_pid()
    print(f"En marcha (proceso {pid})." if pid else "Apagado.")
    code = data_dir() / "codigo.txt"
    if pid and code.exists():
        print(f"Código de vinculación actual: {code.read_text().strip()}")
    return 0


def diagnose(args) -> int:
    from .hardware.diagnostics import as_text, run_diagnostics, save_report

    print(f"Midiendo durante {args.seconds:.0f} segundos. Camina cerca del Xiaomi para que la señal varíe...")
    report = run_diagnostics(Config(), args.seconds)
    print(as_text(report))
    print("Informe guardado en", save_report(report, data_dir()))
    return 1 if any(c["status"] == "fallo" for c in report["checks"]) else 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="wavevision", description="WaveVision 3D")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("serve", help="inicia el servidor con la detección apagada")
    p.add_argument("--port", type=int)
    p.set_defaults(run=serve)
    sub.add_parser("stop", help="detiene el servidor").set_defaults(run=stop)
    sub.add_parser("status", help="estado y código de vinculación").set_defaults(run=status)
    p = sub.add_parser("diagnose", help="comprueba el móvil y la señal")
    p.add_argument("--seconds", type=float, default=45.0)
    p.set_defaults(run=diagnose)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
