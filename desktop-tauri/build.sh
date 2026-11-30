#!/usr/bin/env bash
# Prepara a UI/sidecar e empacota o shell Tauri.
# Uso: ./build.sh [--no-bundle]
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/.." && pwd)"
ARGS=(--features tray)
[ "${1:-}" = "--no-bundle" ] && ARGS+=(--no-bundle)

echo "==> web UI"
(cd "$ROOT/local-client/webui" && npm run build)

echo "==> sincronizando webui-dist"
"$ROOT/electron/sync-webui.sh"

if [ ! -x "$ROOT/local-client/dist-sidecar/relay-server" ]; then
  echo "==> sidecar Python (primeira vez)"
  (cd "$ROOT/local-client" && ./build-sidecar.sh)
fi

echo "==> CLI Tauri"
(cd "$DIR" && npm install --no-audit --no-fund --silent)
echo "==> build Tauri"
(cd "$DIR" && npx tauri build "${ARGS[@]}")
echo "OK: $DIR/src-tauri/target/release/bundle/"
