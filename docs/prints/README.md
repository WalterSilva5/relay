# Prints para os READMEs

Este diretório contém as capturas atuais do app **Electron** (shell + web UI
React). As imagens antigas da GUI Qt continuam em
`local-client/docs/screenshots/` apenas como referência histórica — não
representam mais a UI principal.

## Estado atual (30/11/2026)

- Os 5 prints essenciais foram recapturados do app Electron empacotado
  (1440×900, **tema desk dark**, **workspace Exemplo / projeto Portal do Cliente — DEMO**)
  e já são usados em `README.md` e `README.en.md`.
- A captura reflete o **tema Polymarket Desk**: dark navy, verde de ação, números
  mono, rótulos uppercase e painéis densos. O menu mantém **Board primeiro**.
- O Electron limpa o cache da UI a cada boot; se uma janela antiga continuar
  aberta, feche pela bandeja (**Sair**) e abra de novo antes de capturar.

## Padrão de captura

| Item | Valor |
|---|---|
| Resolução | **1440×900** (janela do app nesse tamanho; sem barras do sistema) |
| Tema | **dark** (padrão do desk); claro opcional com sufixo `-light` |
| Formato | PNG otimizado, mesmo nome do arquivo da tabela abaixo |
| Conteúdo | **workspace Exemplo**, projeto **Portal do Cliente (DEMO)**; tarefas, pessoas, reunião e review fictícios, sem dados reais/sensíveis |
| Onde salvar | `docs/prints/` (este diretório) |

Como abrir o app para capturar:

```bash
# caminho principal (Electron) — use o build local atualizado
RELAY_ELECTRON_ARGS="--remote-debugging-port=9222" ./electron/relay-electron.sh

# alternativa no navegador (mesma API/web UI)
cd local-client && ./run-web.sh   # http://127.0.0.1:9777/

# shell Tauri (mesma UI; ainda em migração)
cd desktop-tauri && ./relay-tauri.sh
```

## Os 5 prints essenciais

| # | Arquivo | Tela / rota | Estado que deve exibir |
|---|---|---|---|
| 1 | `dashboard.png` | `/dashboard` | Workspace Exemplo com KPIs em mono (26 tarefas, 7 entregues, lead/cycle de 144h), digest, atividade recente e projeto Portal do Cliente. Tema desk dark, título com marcador verde. |
| 2 | `board.png` | `/board/<projectId>` | Board do projeto Portal do Cliente (DEMO) no tema desk: sprint 12 ativa, colunas populadas, cards densos com prioridade, labels, avatar, sprint e responsável; botão primário verde. |
| 3 | `metricas.png` | `/metricas` | KPIs do workspace Exemplo em mono, throughput semanal e distribuição por tipo/prioridade, no tema desk dark. |
| 4 | `reviews-pr.png` | `/reviews-pr` | Review fictício do PR #128 (`portal/web`, autoria Ana Souza), com veredito “Aprovar com sugestões” e status Rascunho, além dos cards de pasta de destino e novo review. |
| 5 | `reunioes.png` | `/reunioes` | Duas reuniões fictícias: “Daily de produto — 25/11” (contexto do projeto, com resumo/seções) e “Workshop: descoberta de melhorias”, no tema desk dark. |

## Checklist antes de publicar

- [x] Os 5 arquivos existem em `docs/prints/` com os nomes da tabela.
- [x] Nenhum dado sensível visível (projeto/workspace de demonstração).
- [x] Janela em 1440×900, tema desk dark, sem notificações ou overlays do sistema.
- [x] READMEs atualizados para exibir as imagens atuais e remover a nota de “capturas pendentes”.
- [ ] Imagens antigas da GUI Qt removidas de `local-client/docs/screenshots/` (mantidas por histórico).

## Dados de demonstração

Os prints usam o workspace **Exemplo** (criado localmente fora do repositório) e o
projeto **Portal do Cliente** (`DEMO`). Ele contém 26 tarefas fictícias em 12
colunas, duas sprints, labels, quatro pessoas, duas reuniões e um review de PR.
Nenhum dado real do workspace GAV entra nos prints.

Ao terminar a captura, volte o workspace ativo para **GAV** (`POST
/api/workspaces/active` com `{"id":"gav"}`) e reinicie o app. O workspace Exemplo
permanece disponível para recapturas futuras.

## Como recapturar

```bash
# 1. build da web UI e sincronização com o pacote Electron
cd local-client/webui && npm run build && cd ../..
./electron/sync-webui.sh

# 2. app com CDP, prints em 1440×900
RELAY_ELECTRON_ARGS="--remote-debugging-port=9222" ./electron/relay-electron.sh
python3 local-client/webui/scripts/ui-shot.py \
  /dashboard,/board,/metricas,/reunioes,/reviews-pr /tmp/ui-prints 1440 6
cp /tmp/ui-prints/1440/*.png docs/prints/
```

O script usa CDP (`Page.captureScreenshot`) após navegar para cada rota. Em
janela oculta, finalize as transições CSS com
`document.getAnimations().forEach(a => a.finish())` antes do print. Se o app
estiver empacotado, rode `./electron/sync-webui.sh` antes de abrir; o Electron
também limpa o cache HTTP/service worker no boot. O Tauri usa o mesmo
`webui-dist` e o mesmo sidecar; valide o tema nele antes de trocar o padrão.
