# Migração para Tauri v2 + tema desk

Data: 2026-11-30 · Status: **shell Tauri em paralelo; Electron é o padrão**

## O que já está pronto

- **Tema desk** na web UI: dark navy, verde de ação, números mono, rótulos
  uppercase, cards densos, sidebar com item ativo verde e título com marcador.
- **Shell Tauri v2** em `desktop-tauri/`:
  - janela 1400×900 com fundo `#070b12`;
  - instância única (`tauri-plugin-single-instance`);
  - sobe ou reaproveita o `relay-server` na 9777;
  - rota inicial por `--route=/...` ou `relay://...`;
  - tray opcional por feature `tray`;
  - release Linux do **shell** de **6,4 MB** (WebView do sistema); o AppImage
  empacotado fica em ~270 MB porque carrega o sidecar Python (~170 MB) e as
  bibliotecas WebKit exigidas no bundle.
- **Evidência de execução:** binário `desktop-tauri/src-tauri/target/release/relay`
  abriu a janela “Relay”, reutilizou o sidecar existente e `/api/health`
  respondeu `{"status":"ok"}`. O AppImage `Relay_0.1.0_amd64.AppImage`
  (270 MB) também foi gerado em `src-tauri/target/release/bundle/appimage/`.

## Build

```bash
# UI + sidecar atuais
cd local-client/webui && npm run build && cd ../..
./electron/sync-webui.sh
./local-client/build-sidecar.sh        # quando relay/ mudar

# shell Tauri
cd desktop-tauri
npm install
npx tauri build --debug --no-bundle    # desenvolvimento
npx tauri build --no-bundle            # release
./relay-tauri.sh
```

- Sidecar em dev: `local-client/dist-sidecar/relay-server`.
- Sidecar no pacote: resource `sidecar/relay-server`.
- Fallback de dev: `local-client/.venv/bin/python -m relay.webmain --port 9777`.
- Log: `~/.config/Relay/tauri-sidecar.log`.

## O que falta para trocar o padrão

1. **Hotkey global de gravação** (`Ctrl+Shift+R`) via
   `tauri-plugin-global-shortcut`, chamando `/api/recordings/live/start|stop`.
2. **Notificações nativas** (`tauri-plugin-notification`) para gravação/erros.
3. **Tray completo** (abrir, gravar/parar, recarregar, sair) e validar
   `libayatana-appindicator` no ambiente.
4. **Deep links `relay://`** (`tauri-plugin-deep-link` + single-instance).
5. **Auto-update** e assinatura dos artefatos.
6. **Bundle AppImage/deb** do Tauri com o sidecar e smoke test em máquina limpa.
7. **Autostart** e `.desktop` apontando para o binário Tauri **só depois** de
   1–6 verdes.

Até lá:

- autostart/menu/`relay://` continuam no Electron;
- `desktop-tauri/relay-tauri.sh` é opt-in para validação;
- rollback é simples: não instalar/executar o Tauri.

## Riscos

- **Wayland:** hotkeys/portal e tray variam por desktop; validar em KDE e GNOME.
- **WebKitGTK:** comportamento de inputs/scroll/portal pode diferir do Chromium;
  a UI desk precisa de uma passada visual no Tauri.
- **Dois shells:** qualquer mudança de sidecar/API vale para ambos; não duplicar
  lógica de produto no Rust.
