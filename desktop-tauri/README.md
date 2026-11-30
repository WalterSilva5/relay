# Relay Desktop — Tauri v2 (spike em paralelo)

Shell **Tauri v2** sobre a mesma web UI React e o mesmo sidecar Python. É o
**padrão atual** do menu/autostart; o Electron fica como fallback até a paridade
de hotkey de gravação, notificações e auto-update.

## Arquitetura

```
desktop-tauri (Rust/Tauri)
  └─ sobe/reaproveita local-client/dist-sidecar/relay-server --port 9777
       └─ abre http://127.0.0.1:9777 (web UI React + FastAPI + SQLite)
```

- O binário do sidecar é o mesmo do pacote Electron; em dev ele usa
  `local-client/dist-sidecar/relay-server`, no pacote o resource `sidecar/`.
- Fallback de dev: `local-client/.venv/bin/python -m relay.webmain --port 9777`.
- Log do sidecar: `~/.config/Relay/tauri-sidecar.log`.
- A janela usa fundo `#070b12` para evitar flash claro no boot.

## Rodar

```bash
# 1. sidecar + web UI atuais
cd local-client/webui && npm run build && cd ../..
./electron/sync-webui.sh
./local-client/build-sidecar.sh        # se o binário estiver velho

# 2. shell Tauri (primeira vez baixa/compila o Rust)
cd desktop-tauri
npm install
npx tauri build --debug --no-bundle --features tray
./relay-tauri.sh
```

Ou use o script que builda UI + sidecar + Tauri:

```bash
./build.sh              # release + bundle
./build.sh --no-bundle  # só o binário
```

Ou em modo dev (Tauri compila e abre):

```bash
cd desktop-tauri && npm run dev
```

## Status de paridade

| Recurso | Electron | Tauri |
|---|---|---|
| Janela + WebView + sidecar | sim | sim |
| Instância única | sim | sim |
| Tray | sim | sim (release com `--features tray`, fecha para a bandeja) |
| `relay://` / rota inicial | sim | sim (single-instance navega) |
| Hotkey global de gravação | sim | pendente |
| Notificações nativas | sim | pendente |
| Auto-update | sim | pendente |
| Empacotamento AppImage/deb | sim | AppImage 270 MB gerado; deb pendente |

O menu, o `relay://` e o autostart já apontam para o Tauri:

```bash
./desktop-tauri/install-desktop.sh
# fallback explícito para o Electron:
RELAY_INSTALL_ELECTRON=1 ./electron/install-desktop.sh
```
