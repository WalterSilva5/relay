# Prints para os READMEs

Este diretório contém as capturas atuais do app (shell Tauri/Electron + web UI
React). As imagens antigas da GUI Qt continuam em
`local-client/docs/screenshots/` apenas como referência histórica — não
representam mais a UI principal.

## Estado atual (22/12/2026)

- Os **8 prints** foram recapturados do app rodando com o workspace
  **Exemplo** / projeto **Portal do Cliente (DEMO)**, em **1440×900** e tema
  **dark** (Polymarket Desk). **Nenhum dado do workspace GAV aparece nas
  imagens** — os TODOs, tarefas, pessoas, reuniões e reviews são fictícios.
- O workspace Exemplo foi populado com TODOs de demonstração (abertos, um
  fechado hoje, um fechado há 12 dias para o filtro de antigos e um atrasado de
  ontem), com prioridade numérica, códigos `RTD-XXXXXX` e detalhes.
- Antes de capturar, o briefing do dia do projeto DEMO foi marcado como visto
  e os endpoints de notificação/lembretes (`/api/todos/pending`,
  `/api/reminders/due`, `/api/coach/*`) foram interceptados com lista vazia
  para os cards flutuantes não cobrirem as telas.
- O tema dark foi forçado no DOM da página de captura; o workspace ativo foi
  restaurado para GAV e o app reiniciado ao final.

## Padrão de captura

| Item | Valor |
|---|---|
| Resolução | **1440×900** (sem barras do sistema) |
| Tema | **dark** (Polymarket Desk) |
| Formato | PNG, mesmo nome do arquivo da tabela abaixo |
| Conteúdo | **workspace Exemplo**, projeto **Portal do Cliente (DEMO)**; dados fictícios, **nunca GAV** |
| Onde salvar | `docs/prints/` (este diretório) |

## Prints atuais

| # | Arquivo | Tela / rota | O que mostra |
|---|---|---|---|
| 1 | `dashboard.png` | `/dashboard` | Abas Visão geral / Métricas do workspace, KPIs, digest, bullet list, relatórios do dia, uso de IA e projetos. |
| 2 | `board.png` | `/board/1` | Board do Portal do Cliente (DEMO), sprint ativa, colunas populadas e cards densos. |
| 3 | `roadmap.png` | `/board/1` (aba Roadmap) | Mapa mental/fluxograma SVG: projeto → Módulos, Fases, Marcos e Próximos. |
| 4 | `todos.png` | `/todos` | Objetivo do dia em texto simples, métricas (fechados/em aberto/atrasados/total), tabela com códigos, prioridade colorida, detalhes, data+hora de entrega e filtro de fechados antigos. |
| 5 | `para-hoje.png` | `/todos?tab=hoje` | Itens de hoje com horário, prioridade, detalhes e pendências anteriores. |
| 6 | `metricas.png` | `/dashboard?tab=metricas` | Métricas do workspace: throughput semanal, por tipo/prioridade e por projeto. |
| 7 | `reviews-pr.png` | `/reviews?tab=pr` | Aba de Reviews de PR (tela Reviews de código com abas Reviews de PR/Code Review), com review fictício e pasta de destino. |
| 8 | `reunioes.png` | `/reunioes` | Reuniões fictícias com resumo/seções e fluxo de gravação. |

## Checklist antes de publicar

- [x] Os 8 arquivos existem em `docs/prints/` com os nomes da tabela.
- [x] Nenhum dado do workspace GAV (ou real) visível — workspace Exemplo / DEMO.
- [x] Janela em 1440×900, tema dark, sem notificações ou overlays flutuantes.
- [x] READMEs (PT/EN) atualizados com as imagens novas e a data 22/12/2026.
- [ ] Imagens antigas da GUI Qt removidas de `local-client/docs/screenshots/` (mantidas por histórico).

## Dados de demonstração

O workspace **Exemplo** (fora do repositório, em `~/.relay/workspaces/exemplo`)
tem o projeto **Portal do Cliente** (`DEMO`) com 26 tarefas fictícias, duas
sprints, labels, quatro pessoas, duas reuniões e um review de PR. Em 22/12/2026
foram adicionados 8 TODOs de demonstração (4 abertos hoje, 1 fechado hoje, 1
fechado há 12 dias, 1 futuro e 1 atrasado de ontem). Nenhum dado real do
workspace GAV entra nos prints.

## Como recapturar

```bash
# 1. build da web UI e sincronização com o pacote
cd local-client/webui && npm run build && cd ../..
./electron/sync-webui.sh

# 2. app com CDP em 1440×900 (tema dark; workspace Exemplo ativo)
RELAY_ELECTRON_ARGS="--remote-debugging-port=9222" ./electron/relay-electron.sh
python3 local-client/webui/scripts/ui-shot.py \
  /dashboard,/board/1,/todos,/todos?tab=hoje,/dashboard?tab=metricas,/reviews?tab=pr,/reunioes \
  /tmp/ui-prints 1440 6

# roadmap exige clique na aba (o ui-shot só navega por rota)
# capturar /board/1 + clicar em "Roadmap" via CDP e salvar como roadmap.png

cp /tmp/ui-prints/1440/*.png docs/prints/
# restaurar o workspace ativo para GAV e reiniciar o app
```

Antes de capturar: marque o briefing do dia como visto
(`POST /api/today/briefing/seen` com `{"projectId":1}`) e intercepte/oculte os
cards flutuantes (`/api/todos/pending`, `/api/reminders/due`, `/api/coach/*`)
para não aparecerem nos prints. Ao terminar, volte o workspace ativo para GAV
(`POST /api/workspaces/active` com `{"id":"gav"}`) e reinicie o app.
