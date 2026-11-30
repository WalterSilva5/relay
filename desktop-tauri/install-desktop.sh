#!/usr/bin/env bash
# Instala o Relay Desktop (Tauri) no menu, no handler relay:// e no autostart.
#
# Uso:
#   ./install-desktop.sh                # menu + relay:// + autostart
#   ./install-desktop.sh --no-autostart # só menu/URL
#   ./install-desktop.sh --uninstall    # remove as entradas deste repo
set -eu

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
LAUNCHER="$SCRIPT_DIR/relay-tauri.sh"
OPEN_SCRIPT="$ROOT_DIR/local-client/relay-open.sh"
ICON="$ROOT_DIR/electron/assets/icon.png"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
MAIN_DESKTOP="$APPS_DIR/relay.desktop"
URL_DESKTOP="$APPS_DIR/relay-url.desktop"
LEGACY_WEB="$APPS_DIR/relay-web.desktop"
AUTOSTART_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
AUTOSTART_FILE="$AUTOSTART_DIR/relay.desktop"
BACKUP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/relay-desktop-backup"
INSTALL_AUTOSTART=1
DO_UNINSTALL=0

case "${1:-}" in
  --uninstall) DO_UNINSTALL=1 ;;
  --no-autostart) INSTALL_AUTOSTART=0 ;;
  "") ;;
  *)
    echo "Opção desconhecida: $1" >&2
    echo "Uso: $0 [--uninstall|--no-autostart]" >&2
    exit 2
    ;;
esac

[ -x "$LAUNCHER" ] || { echo "Erro: $LAUNCHER não é executável." >&2; exit 1; }
[ -x "$OPEN_SCRIPT" ] || { echo "Erro: $OPEN_SCRIPT não é executável." >&2; exit 1; }

refresh_menu() {
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
  fi
}

backup_existing() {
  local file="$1"
  [ -f "$file" ] || return 0
  mkdir -p "$BACKUP_DIR"
  cp -f "$file" "$BACKUP_DIR/$(basename "$file").$(date '+%Y%m%d-%H%M%S')" 2>/dev/null || true
}

remove_if_ours() {
  local file="$1"
  [ -f "$file" ] || return 0
  if grep -qF "$ROOT_DIR" "$file" 2>/dev/null; then
    rm -f "$file"
    echo "removido: $file"
  fi
}

if [ "$DO_UNINSTALL" = "1" ]; then
  remove_if_ours "$MAIN_DESKTOP"
  remove_if_ours "$URL_DESKTOP"
  remove_if_ours "$LEGACY_WEB"
  remove_if_ours "$AUTOSTART_FILE"
  refresh_menu
  echo ""
  echo "Atalhos/autostart removidos. Backup em: $BACKUP_DIR"
  exit 0
fi

mkdir -p "$APPS_DIR"
backup_existing "$MAIN_DESKTOP"
backup_existing "$URL_DESKTOP"
backup_existing "$AUTOSTART_FILE"

cat >"$MAIN_DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Relay
Comment=Relay Desktop (Tauri) — tarefas, reuniões e memória local
Exec=$LAUNCHER
Path=$ROOT_DIR
Icon=$ICON
Terminal=false
Categories=Development;
StartupWMClass=relay
EOF
chmod 644 "$MAIN_DESKTOP"

cat >"$URL_DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=Relay (abrir tela)
Comment=Abre o Relay Desktop numa tela específica via links relay://
Exec=$OPEN_SCRIPT %u
Path=$ROOT_DIR
Icon=$ICON
Terminal=false
Categories=Development;
MimeType=x-scheme-handler/relay;
NoDisplay=true
EOF
chmod 644 "$URL_DESKTOP"

if [ "$INSTALL_AUTOSTART" = "1" ]; then
  mkdir -p "$AUTOSTART_DIR"
  backup_existing "$AUTOSTART_FILE"
  cat >"$AUTOSTART_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Relay
Comment=Relay Desktop (Tauri) — inicia junto com a sessão
Exec=bash -lc "sleep 6; exec '$LAUNCHER'"
Terminal=false
X-GNOME-Autostart-enabled=true
Hidden=false
EOF
  chmod 644 "$AUTOSTART_FILE"
fi

remove_if_ours "$LEGACY_WEB"
refresh_menu
if command -v xdg-mime >/dev/null 2>&1; then
  xdg-mime default relay-url.desktop x-scheme-handler/relay >/dev/null 2>&1 || true
fi

echo "Instalado (Tauri):"
echo "  $MAIN_DESKTOP"
echo "  $URL_DESKTOP"
if [ "$INSTALL_AUTOSTART" = "1" ]; then
  echo "  $AUTOSTART_FILE (login)"
else
  echo "  autostart não alterado (--no-autostart)"
fi
echo "Launcher: $LAUNCHER"
echo "Links:    relay://reunioes  relay://board/12  relay://reviews  relay://vault"
