#!/usr/bin/env bash
# Actualiza el programa. Tus datos están en ~/.wavevision y no se tocan.
set -u
. "$(dirname "$0")/scripts/_common.sh"
exigir_python
"$PY" -m wavevision stop
datos="${WAVEVISION_HOME:-$HOME/.wavevision}"
if [ -f "$datos/wavevision.db" ]; then
  cp "$datos/wavevision.db" "$datos/copia-antes-de-actualizar.db" && echo "Copia de seguridad de tus datos creada."
fi
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "Hay archivos del programa modificados en este móvil. No se actualiza para no perderlos:"
  git status --short --untracked-files=no
  exit 1
fi
git pull --ff-only || { echo "No se pudo actualizar. Revisa la conexión y repite."; exit 1; }
./install.sh
