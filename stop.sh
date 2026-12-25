#!/usr/bin/env bash
# Detiene el servidor y todos sus procesos.
. "$(dirname "$0")/scripts/_common.sh"
exigir_python
"$PY" -m wavevision stop
codigo=$?
if en_termux; then
  command -v termux-notification-remove >/dev/null && termux-notification-remove wavevision
  command -v termux-wake-unlock >/dev/null && termux-wake-unlock
fi
exit $codigo
