"""Ejecución de órdenes externas sin dejar procesos huérfanos.

Las órdenes de Termux:API son scripts que lanzan otro proceso. Si la app no responde, matar solo el
script dejaría al hijo colgado; al repetirse la consulta se acumularían y Android cerraría Termux.
"""

from __future__ import annotations

import os
import signal
import subprocess


def run(args, timeout: float) -> tuple[int, str, str]:
    process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True, errors="replace", start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout)
        return process.returncode, out, err
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.communicate()
        raise
