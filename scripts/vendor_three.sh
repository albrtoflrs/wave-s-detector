#!/usr/bin/env bash
# Regenera el paquete local de Three.js. Solo para desarrollo: el móvil no lo necesita.
set -euo pipefail
VERSION="${1:-0.188.0}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
cp "$ROOT/scripts/three-entry.js" "$WORK/entry.js"
cd "$WORK"
npm init -y >/dev/null
npm install --silent --no-audit --no-fund "three@$VERSION" esbuild@0.28.2
npx esbuild entry.js --bundle --minify --format=esm --target=safari15 --legal-comments=eof \
  --outfile="$ROOT/wavevision/web/vendor/three.js"
cp node_modules/three/LICENSE "$ROOT/wavevision/web/vendor/three.LICENSE.txt"
echo "Three.js $VERSION empaquetado"
