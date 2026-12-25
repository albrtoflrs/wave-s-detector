#!/usr/bin/env bash
# Instala WaveVision 3D en Termux. Se puede repetir sin perder datos.
set -u
. "$(dirname "$0")/scripts/_common.sh"

if en_termux; then
  echo "1/3 Instalando paquetes de Termux..."
  # Hay que actualizar TODO antes de instalar nada: si no, los paquetes nuevos buscan bibliotecas
  # que Termux todavía no tiene («CANNOT LINK EXECUTABLE ... libcrypto.so»).
  apt-get update || echo "Aviso: no se pudo actualizar la lista de paquetes."
  apt-get dist-upgrade -y -o Dpkg::Options::=--force-confold || { echo "No se pudo actualizar Termux. Ejecuta: pkg upgrade -y"; exit 1; }
  pkg install -y python termux-api git iproute2 || { echo "No se pudieron instalar los paquetes. Revisa la conexión y repite."; exit 1; }
  pkg install -y libqrencode || echo "Aviso: sin código QR. Escribirás la dirección a mano."
else
  echo "Aviso: esto no es Termux. El programa funcionará, pero aquí no hay señal WiFi de Android."
fi
PY="$(command -v python3 || command -v python || true)"
exigir_python

echo "2/3 Comprobando Python..."
"$PY" - <<'PYEOF' || exit 1
import sys
if sys.version_info < (3, 10):
    sys.exit("Hace falta Python 3.10 o posterior. Ejecuta: pkg upgrade python")
import sqlite3, ssl, zlib  # noqa: F401
PYEOF
"$PY" -c "import wavevision.core, wavevision.server.app" || { echo "La descarga parece incompleta. Ejecuta ./update.sh"; exit 1; }
chmod +x ./*.sh

echo "3/3 Comprobando la app Termux:API..."
if en_termux; then
  if timeout 10 termux-wifi-connectioninfo >/dev/null 2>&1; then
    echo "Termux:API responde."
  else
    echo "Termux:API no responde todavía. Haz esto en el Xiaomi:"
    echo "  - Instala la app «Termux:API» desde F-Droid, el mismo sitio que Termux."
    echo "  - Ábrela una vez y concede el permiso de ubicación si lo pide."
    echo "  - Vuelve a ejecutar ./install.sh"
  fi
fi
echo
echo "Listo. Siguiente paso: ./diagnose.sh y después ./start.sh"
