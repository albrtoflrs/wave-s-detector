#!/usr/bin/env bash
# Inicia el servidor local. La detección queda apagada hasta que pulses INICIAR.
. "$(dirname "$0")/scripts/_common.sh"
exigir_python
if en_termux; then
  command -v termux-wake-lock >/dev/null && termux-wake-lock
  trap 'command -v termux-wake-unlock >/dev/null && termux-wake-unlock' EXIT
fi
"$PY" -m wavevision serve "$@"
