# Funciones compartidas. No se ejecuta directamente.
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
en_termux() { case "${PREFIX:-}" in *com.termux*) return 0 ;; *) return 1 ;; esac; }
PY="$(command -v python3 || command -v python || true)"
exigir_python() {
  if [ -z "$PY" ]; then
    echo "Falta Python. Ejecuta primero: ./install.sh"
    exit 1
  fi
}
