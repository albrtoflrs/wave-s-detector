#!/usr/bin/env bash
# Muestra si está en marcha y el código de vinculación actual.
. "$(dirname "$0")/scripts/_common.sh"
exigir_python
"$PY" -m wavevision status
