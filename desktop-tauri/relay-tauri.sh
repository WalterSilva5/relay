#!/usr/bin/env bash
# Relay Desktop — launcher Tauri (spike/paralelo).
# Prefere o binário release, depois debug; não substitui o Electron ainda.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for BIN in "$DIR/src-tauri/target/release/relay" "$DIR/src-tauri/target/debug/relay"; do
  if [ -x "$BIN" ]; then
    exec "$BIN" "$@"
  fi
done
ELECTRON="$DIR/../electron/relay-electron.sh"
if [ -x "$ELECTRON" ]; then
  echo "relay-tauri: binário Tauri ausente; usando fallback Electron" >&2
  exec "$ELECTRON" "$@"
fi
echo "relay-tauri: binário não encontrado. Rode: cd desktop-tauri && npm install && npx tauri build --debug --no-bundle --features tray" >&2
exit 1
