# Prints para os READMEs

Este diretório contém as capturas atuais do app (shell Tauri/Electron + web UI
React). As imagens antigas da GUI Qt continuam em
`local-client/docs/screenshots/` apenas como referência histórica — não
representam mais a UI principal.

## Estado atual (25/12/2026)

- Os **10 prints** foram recapturados do app rodando com o workspace
  **Exemplo** / projeto **Portal do Cliente (DEMO)**, em **1440×900** e tema
  **dark** (Polymarket Desk), já com o novo shell (rail Hoje/Trabalho/Código/
  Gestão/Conhecimento + topbar de contexto + central de notificações no sino,
  sem cards flutuantes). **Nenhum dado do workspace GAV aparece nas imagens** —
  os TODOs, tarefas, pessoas, reuniões e reviews são fictícios.
- Novos prints: `hoje.png` (cockpit diário em `/hoje`, rota inicial) e
  `gestao.png` (hub `/gestao` com Reviews, 1:1 e Time).
- O workspace Exemplo tem TODOs de demonstração (abertos, um fechado hoje, um
  fechado há 12 dias para o filtro de antigos e um atrasado de ontem), com
  prioridade numérica, códigos `RTD-XXXXXX` e detalhes.
- Antes de capturar, o briefing do dia (`/api/today/briefing`) e o coach
  (`/api/coach/*`) foram interceptados para não abrirem modal/dica; como o
  fechamento do dia não abre mais sozinho e os cards flutuantes foram
  removidos, não há overlay cobrindo as telas.
- O tema dark foi forçado no DOM da página de captura; o workspace ativo foi
  restaurado para GAV ao final.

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
| 1 | `hoje.png` | `/hoje` | Cockpit diário: objetivo do dia, métricas, foco/captura rápida, agenda/lembretes, reuniões, código e cards em andamento. |
| 2 | `dashboard.png` | `/dashboard` | Visão secundária com abas Visão geral / Métricas do workspace, KPIs, digest, bullet list, relatórios do dia, uso de IA e projetos. |
| 3 | `board.png` | `/board/1` | Trabalho/Board do Portal do Cliente (DEMO): topbar com workspace/projeto/sprint, abas Board/Métricas/Roadmap/Goals/Daily/Planejamento e cards. |
| 4 | `roadmap.png` | `/board/1?view=roadmap` | Mapa mental/fluxograma SVG: projeto → Módulos, Fases, Marcos e Próximos. |
| 5 | `todos.png` | `/todos` | TODOs com objetivo do dia, métricas, tabela com códigos, prioridade colorida, detalhes, data+hora de entrega e filtro de fechados antigos (agora em inspector lateral). |
| 6 | `para-hoje.png` | `/todos?tab=hoje` | Itens de hoje com horário, prioridade, detalhes e pendências anteriores. |
| 7 | `metricas.png` | `/dashboard?tab=metricas` | Métricas do workspace: throughput semanal, por tipo/prioridade e por projeto. |
| 8 | `reviews-pr.png` | `/reviews?tab=pr` | Código/Reviews de código: aba de Reviews de PR, com review fictício e pasta de destino. |
| 9 | `reunioes.png` | `/reunioes` | Reuniões fictícias com resumo/seções e fluxo de gravação. |
| 10 | `gestao.png` | `/gestao` | Hub de Gestão com abas Reviews por pessoa, 1:1 e Time. |

## Checklist antes de publicar

- [x] Os 10 arquivos existem em `docs/prints/` com os nomes da tabela.
- [x] Nenhum dado do workspace GAV (ou real) visível — workspace Exemplo / DEMO.
- [x] Janela em 1440×900, tema dark, sem notificações ou overlays flutuantes.
- [x] READMEs (PT/EN) atualizados com as imagens novas e a data 25/12/2026.
- [ ] Imagens antigas da GUI Qt removidas de `local-client/docs/screenshots/` (mantidas por histórico).

## Dados de demonstração

O workspace **Exemplo** (fora do repositório, em `~/.relay/workspaces/exemplo`)
tem o projeto **Portal do Cliente** (`DEMO`) com 26 tarefas fictícias, duas
sprints, labels, quatro pessoas, duas reuniões e um review de PR. Foram
adicionados 8 TODOs de demonstração (4 abertos hoje, 1 fechado hoje, 1 fechado
há 12 dias, 1 futuro e 1 atrasado de ontem). Nenhum dado real do workspace GAV
entra nos prints.

## Como recapturar

```bash
# 1. build da web UI e sincronização com o pacote
cd local-client/webui && npm run build && cd ../..
./electron/sync-webui.sh

# 2. app com CDP em 1440×900 (tema dark; workspace Exemplo ativo)
RELAY_ELECTRON_ARGS="--remote-debugging-port=9222" ./electron/relay-electron.sh
```

Rotas capturadas (workspace Exemplo e projeto DEMO ativo; use
`localStorage.setItem('relay.activeProjectByWs', JSON.stringify({exemplo:'1'}))`):
`/hoje`, `/board/1`, `/board/1?view=roadmap`, `/todos`, `/todos?tab=hoje`,
`/dashboard`, `/dashboard?tab=metricas`, `/reviews?tab=pr`, `/reunioes`,
`/gestao`.

Antes de capturar, intercepte `/api/today/briefing` (`{"shouldAsk": false}`) e
`/api/coach/*` para não abrirem modal/dica; o antigo workflow de ocultar cards
flutuantes não é mais necessário (a central fica no sino). Ao terminar, volte o
workspace ativo para GAV (`POST /api/workspaces/active` com `{"id":"gav"}`) e
reinicie o app se necessário.
