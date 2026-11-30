# ADR-0002 — Tema Polymarket Desk + shell Tauri v2 (migração paralela)

Data: 2026-11-30 · Status: **Tauri é o padrão desde 30/11/2026**; Electron fica como fallback até a paridade total

## Contexto

O guia `estilo-polymarket-desk-guia.pdf` define uma linguagem de terminal
financeiro: dark navy, verde de ação, números mono, rótulos em caixa alta,
painéis densos e hierarquia por borda. O Relay hoje usa Electron (ADR-0001),
com bundle ~200 MB e shell Node/Chromium; a UI React e o sidecar Python já são
independentes do shell.

O projeto de origem do guia (`wsi-invest-ai`) usa **Tauri v2** com WebView do
sistema e sidecar próprio, e serve de referência para janela, instância única,
tray opcional e ciclo de vida do sidecar.

## Decisão

1. **Adotar o visual Polymarket Desk** na web UI React:
   - tema **dark como padrão** (`data-theme="dark"`), claro acessível pelo toggle;
   - accent verde `#22c55e`, superfícies `#070b12`/`#0e1622`, borda `#223047`;
   - números mono/tabulares, rótulos uppercase, cards com gradiente sutil;
   - sidebar 264px, item ativo verde preenchido, título com marcador verde.
2. **Criar o shell Tauri v2** em `desktop-tauri/` **em paralelo**, reutilizando
   a mesma UI e o mesmo sidecar Python (`relay-server --port 9777`).
3. **Tauri é o padrão** de menu/autostart/`relay://` desde 30/11/2026; o
   Electron fica instalado como fallback e pode ser reativado com
   `RELAY_INSTALL_ELECTRON=1 ./electron/install-desktop.sh`.

## Arquitetura

```
Tauri (Rust, WebView do sistema)
  └─ sobe/reaproveita local-client/dist-sidecar/relay-server --port 9777
       └─ http://127.0.0.1:9777 (React + FastAPI + SQLite)
```

- O banco, o agente, o Whisper e o sync Obsidian continuam no Python.
- O Tauri não acessa SQLite nem reimplementa produto.
- O binário do sidecar é o mesmo do Electron; no pacote vira resource `sidecar/`.

## Consequências

- **Ganho:** shell release de **6,4 MB** (contra ~200 MB do Electron), usa
  WebKitGTK do sistema e mantém a UI idêntica.
- **Custo:** exige Rust/Tauri no build; tray/hotkey/notificações/deep-link/
  auto-update precisam de plugins e validação no Wayland.
- **Risco:** dois shells temporariamente; o Electron não pode ser removido antes
  da paridade de gravação por atalho global, tray e links `relay://`.
- **Rollback:** `electron/relay-electron.sh` e o autostart atual continuam
  intactos; o Tauri é opt-in por `desktop-tauri/relay-tauri.sh`.

## Paridade (primeira entrega)

| Recurso | Electron | Tauri |
|---|---|---|
| Janela/WebView + sidecar | sim | sim |
| Instância única | sim | sim |
| Rota inicial | sim | básica |
| Tray | sim | sim (release com tray) |
| Hotkey global de gravação | sim | pendente |
| Notificações | sim | pendente |
| `relay://` | sim | sim (rota na instância única) |
| Auto-update | sim | pendente |
| AppImage/deb | sim | alvo configurado; falta validar bundle |

## Alternativas descartadas

- **PWA/navegador:** perde tray, hotkey global e integração desktop.
- **Manter só Electron:** não atende ao pedido de shell mais leve.
- **Reescrever o backend em Rust/Node:** descartaria LangGraph/Whisper e os
  testes Python sem ganho.

## Referências

- `docs/tauri-migration.md` — build, evidências e próximos passos.
- `desktop-tauri/README.md` — comandos e limites do spike.
- `docs/ui-migration-guide.md` — tokens do tema desk.
