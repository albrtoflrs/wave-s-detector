#!/usr/bin/env bash
# Comprueba el móvil, los permisos y la señal real.
. "$(dirname "$0")/scripts/_common.sh"
exigir_python
"$PY" -m wavevision diagnose "$@"
