# Métricas — regra "em teste" no % Finalizado (e estágio "testado")

Documento de referência da regra aplicada no commit `7d2a51a` e da auditoria de
consistência feita depois dela. Vale para a API, a GUI PySide e a webui.

> Nota (dez/2026): o rótulo visível do estágio mudou de **"Entregue"** para
> **"Em teste"** (o card ali ainda está em teste/validação, não entregue de
> fato). Chaves de API (`deliveredTasks`, `done`), `delivered_ids` e nomes de
> teste foram mantidos — só os textos visíveis mudaram. As tabelas históricas
> abaixo usam o termo da época ("entregue").

## As regras

**Em teste = coluna de conclusão formal (`is_done`) + estágios de teste/aceite.**

Um card que já passou pelo desenvolvimento e entrou em teste conta no
`% Finalizado`, mesmo que o aceite final (`Done`) ainda não tenha acontecido.
O ponto de verdade é `relay/dimensions.py::delivered_ids` (e o agregado por
projeto `delivered_ids_by_project`).

**Testado = Verified em diante** (verificação + aceite + conclusão formal).

Terceiro estágio da métrica: o card que já passou pelo In Test. Subconjunto
do em teste — In Test conta como em teste, mas ainda não como testado.
O ponto de verdade é `relay/dimensions.py::tested_ids` (e o agregado
`tested_ids_by_project`).

### Colunas que contam

| Origem | Em teste | Testado |
|---|---|---|
| Conclusão formal (`is_done = true`, ex. `Done`/`Feito`) | sim | sim |
| `Dev Box` | — (só desenvolvimento concluído) | — |
| Teste (`In Test`, `Em teste`, ...) | sim | — |
| Verificação (`Verified`, ...) | sim | sim |
| Aceite (`Accepted`, ...) | sim | sim |
| `Rework` | — (voltou do teste) | — |

O nome é normalizado (minúsculas, sem acento, sem espaços/pontuação), então
`In Test`, `in test` e `EM TESTE` são a mesma coisa. **`Rework` não conta**:
é card que voltou do teste.

Há duas leituras de progresso, sempre separadas:

- **`developed`** — card em `Dev Box` ou em qualquer coluna depois dela
  (desenvolvimento concluído). Sem `Dev Box` no board, cai na coluna de
  conclusão formal.
- **`done`** — em teste pela regra acima (`Done` + teste/aceite).

## Antes × depois no workspace real

Coleta em **25/11/2026** pela API local (`http://127.0.0.1:9777`), workspace
**`gav`**, projeto **`MIG` — VAR 3.0 - Migração GX** (`projectId = 1`).

### Board do MIG

| Coluna | Cards | Conta como |
|---|---:|---|
| To do | 50 | — |
| Approved | 0 | — |
| Refinement | 0 | — |
| Ready for Dev | 10 | — |
| Doing | 1 | — |
| Dev Review | 2 | — |
| Dev Box | 25 (1 lembrete local) | desenvolvimento concluído |
| In Test | 45 | **entregue** |
| Rework | 0 | não |
| Verified | 4 | **entregue** |
| Accepted | 0 | **entregue** |
| Done | 82 | **entregue** |

Escopo das métricas: **218 cards** (sem o lembrete local). O endpoint
`GET /api/projects/metrics` mostra 220 porque inclui 1 lembrete local e 1 card
arquivado fora de `Done` (não exibido no board); `GET /api/projects/1/metrics/dimensions`
mostra 218.

### Resumo do projeto

| Indicador | Antes (só `Done`) | Depois (entregue) |
|---|---:|---:|
| Cards no escopo | 218 | 218 |
| Cards finalizados | 82 | **131** |
| % Finalizado | 38% | **60%** |
| Desenvolvimento concluído (`developed`) | 155 (71%) | 155 (71%) |

No endpoint `GET /api/projects/metrics` (que inclui 1 lembrete local e 1 card
arquivado fora de `Done`):

| Campo | Valor |
|---|---|
| `summary.totalTasks` (workspace `gav`) | 330 |
| `summary.doneTasks` (formal) | 152 |
| `summary.deliveredTasks` | 233 |
| `summary.deliveredPct` | 71% |
| `perProject[MIG].totalTasks` | 220 |
| `perProject[MIG].doneTasks` (formal, preservado) | 82 |
| `perProject[MIG].deliveredTasks` (regra nova) | **131** |
| `perProject[MIG]` entregue calculado (131/220) | **60%** |

### Por módulo (dimensões do MIG)

| Módulo | Total | `Done` formal | Entregue | % antes | % depois |
|---|---:|---:|---:|---:|---:|
| cashier | 34 | 4 | 5 | 12% | 15% |
| config | 26 | 4 | 25 | 15% | **96%** |
| financeiro | 20 | 0 | 0 | 0% | 0% |
| troca | 20 | 1 | 1 | 5% | 5% |
| cliente | 16 | 4 | 14 | 25% | **88%** |
| auth | 13 | 6 | 13 | 46% | **100%** |
| venda | 11 | 1 | 1 | 9% | 9% |
| acordo, batch, estatisticas, monitor, nfce, voucher | 1 cada | 1 cada | 1 cada | 100% | 100% |

A soma dos módulos (146) não fecha com os 218 cards por dois motivos: 79
cards não têm label de módulo e 7 cards aparecem em mais de um módulo (146
atribuições para 139 cards com módulo). É a mesma semântica de
`aggregate_dimensions`.

### Por responsável (MIG)

`GET /api/projects/1/members` considera somente cards não arquivados. Como o
auto-arquivo move os cards de `Done` depois de 3 dias, a leitura "só Done"
fica zerada para quem já teve os cards arquivados — é justamente o caso em que
a regra de entregue devolve um número útil.

| Responsável | Total | `Done` formal (não arquivados) | Entregue | % antes | % depois |
|---|---:|---:|---:|---:|---:|
| Walter Pereira da Silva Lira | 32 | 0 | 30 | 0% | **94%** |
| Moises de Oliveira Santos Junior | 29 | 0 | 12 | 0% | **41%** |
| Jeferson de Oliveira Guimarães | 19 | 0 | 6 | 0% | **32%** |
| **Total atribuído** | **80** | **0** | **48** | **0%** | **60%** |

O MIG não tem goals cadastrados (`GET /api/projects/1/goals` → `[]`), então a
paridade de goals foi validada pelo teste automatizado, não por número real.

## O que continua usando somente `Done`

Estes caminhos são de **fluxo**, não de progresso/entrega, e foram mantidos:

| Caminho | Por quê |
|---|---|
| Lead time, cycle time, throughput 7d/30d e buckets semanais (`/api/projects/metrics`, `/api/metrics/detail`, `metrics_view`) | medem quando o card concluiu de fato |
| Auto-arquivo (`POST /api/projects/{id}/board` e `POST /api/tasks/{code}/archive`) e `done_at` | o marco de conclusão formal é que dispara o arquivamento |
| Sprint: `progress`, `doneCount`, fechamento (`/sprints/{id}/complete`) e retrospectiva | sprint fecha com `Done`, não com "em teste" |
| Changelog (`GET /api/projects/{id}/changelog`) — `completedInPeriod` | histórico do que concluiu no período |
| Relatório diário e digest/standup (`Concluídas hoje`, `_digest_context`) | eventos de conclusão do dia |
| Estágios (`/api/projects/{id}/metrics/stages`) e `isDone` de coluna | o estágio `Done` é um marco do fluxo |
| Vencidas / cards parados (`coach`, dashboard, PDF) | usam o corte de **dev** (`Dev Box`), não o de entrega |
| Board: cards arquivados em `Done` continuam aparecendo na coluna | preserva o contador histórico do Done |

Nos endpoints onde a leitura formal também é útil, ela foi preservada:
`/api/projects/metrics` continua devolvendo `doneTasks` e ganhou
`deliveredTasks`/`deliveredPct`; `/api/metrics/detail` mantém `last7d`,
`last30d`, `avgLeadHours` e `weeklyThroughput` no `Done` formal e passou a
usar entregue no `summary.done` e nos cortes por tipo/prioridade/projeto.

## Onde a regra faltava (corrigido nesta auditoria)

| Arquivo | O que usava `is_done`/`done_ids` | Correção |
|---|---|---|
| `relay/team_report.py` | `doneTotal`, `resumo.done` e `resumo.pct` do report semanal | passaram a usar `delivered_ids`; "em aberto" virou o complemento de entregue e `doneInWeek` (via `done_at`) continua formal |
| `relay/meeting_context.py` | "concluídos", `%` e "em aberto" do contexto de reunião | passaram a usar `delivered_ids`; "concluídos nos últimos 7 dias" continua via `done_at` |
| `relay/api/ext_insights.py` | `/metrics/detail` (`done`, por tipo/prioridade/projeto) e `/dashboard/projects` (barra de progresso) | passaram a usar entregue; `/dashboard/summary.done7d` continua formal |
| `relay/gui/views/metrics_view.py` | "concluídas", por tipo, por prioridade e por projeto | passaram a usar entregue; lead/throughput/7d/30d continuam formais |
| `relay/gui/views/dashboard_view.py` | barra de progresso dos projetos | passou a usar entregue; `Concluídas 7d` continua formal |
| `relay/gui/views/projects_view.py` | progresso do card de projeto | passou a usar entregue |
| `relay/gui/views/goals_view.py` e `relay/gui/views/board_view.py` | `_progresso`/`_goal_progress` de goals e pizza "Por épico" | passaram a usar entregue |
| `relay/api/ext_misc.py` | `GET /api/goals/{id}/progress` | passou a usar entregue (parity com `app._goal_progress`) |
| `relay/ai/tools.py` | `get_project_metrics` (ferramenta do agente) | passou a reportar entregues |
| `webui/src/pages/Dashboard.jsx` | card "Concluídas" lia `doneTasks` | passou a ler `deliveredTasks` (fallback `doneTasks`) |

Novo helper em `relay/dimensions.py`: `delivered_ids_by_project(columns)`,
usado pelas telas que agregam vários projetos (webui/API/GUI).

## Contrato único de métricas — `GET /metrics/summary` (dez/2026)

Um só endpoint responde "como está o projeto" com os mesmos números da UI,
do PDF, do roadmap e da rotina automática:

```
GET /api/projects/{id}/metrics/summary?exclude=<ids>&excludeDeprioritized=true
```

- `overall` — totais de primeiro nível (`total`, `done`/`pct`, `tested`/`testedPct`,
  `developed`/`developedPct`, `open`, `local`, `modules`, `modulesDone`);
- `modules` / `sprints` / `milestones` / `next` — o mesmo conteúdo do roadmap,
  calculado com os **mesmos filtros** (paridade UI vs roadmap vs PDF);
- `flags` — o que foi aplicado (`excluded`, `excludeDeprioritized`,
  `developmentColumn`), para a UI mostrar "X fora do cálculo";
- `columnKinds` — `{coluna_id: stage_kind}` (ver tabela abaixo), para o
  frontend não inferir estágio por nome.

Ponto de verdade server-side: `relay/metrics_summary.py`
(`project_task_pool` + `apply_metric_filters` + `build_metrics_summary`).
`dimensions`, `stages`, `roadmap`, `collect_metrics` (PDF) e a rotina usam a
mesma filtragem. Endpoints antigos mantidos por compatibilidade.

Filtros:

| Filtro | Efeito | Padrão UI | Rotina PDF |
|---|---|---|---|
| `exclude=<ids>` | colunas fora do cálculo (checkboxes em "Posição no fluxo") | — | — |
| `excludeDeprioritized=true` | despriorizados ainda no backlog ficam fora | **ligado** | **ligado** |

A rotina automática (`daily_routine._executar("pdf")`) usa
`exclude_deprioritized=True` — o PDF agendado mostra os mesmos números da tela.

### `stage_kind` explícito por coluna

`relay/dimensions.py::stage_kind_for_column(col)` é o ponto único da
inferência por nome (precedência: conclusão formal > testado > em teste >
Dev Box > fluxo). O frontend espelha em `webui/src/metricsStages.js` só para
o cálculo local imediato — quando o summary chega, vale `columnKinds`.

| `stage_kind` | Colunas | Conta como |
|---|---|---|
| `done` | `is_done` (ex. `Done`) | em teste + testado |
| `tested` | `Verified`, `Accepted` (+ variações PT) | em teste + testado |
| `delivered` | `In Test`, `Em teste` (+ variações) | em teste (ainda não testado) |
| `development` | `Dev Box` | dev concluído |
| `flow` | resto (inclui `Rework`) | — |

### Sprint 100% mas status PLANEJADA

Duas leituras diferentes, lado a lado — não é bug, é o que cada uma mede:

- roadmap/summary `pct`/`done` = **entregue** (In Test em diante);
- board `progress`/`doneCount` (e sprint `complete`/retrospectiva) = **conclusão
  formal** (só `Done`) — sprint fecha com `Done`, não com "em teste".

Por isso a fase do roadmap traz os dois (`pct` + `formalPct`/`formalDone`) e
o campo `attention`:

| `attention` | Significado |
|---|---|
| `ready_to_close` | 100% entregue mas sprint ainda aberta (PLANEJADA/ATIVA) — hora de concluir |
| `closed_incomplete` | sprint CONCLUIDA sem tudo entregue |
| `null` | sem divergência |

A UI mostra o selo "pronta p/ concluir" / "fechada incompleta" na aba Roadmap.

## Glossário (vale para UI, PDF, roadmap e agentes)

| Termo | Significado | Ponto de verdade |
|---|---|---|
| **em teste** (`done`, `% Finalizado`) | conclusão formal + In Test/Verified/Accepted | `delivered_ids` |
| **testado** (`tested`) | Verified em diante (já passou pelo In Test) | `tested_ids` |
| **dev concluído** (`developed`) | Dev Box ou depois (sem Dev Box: conclusão formal) | `dev_done_column` |
| **conclusão formal** (`done_at`, sprint `progress`, lead time, `completedInWeek`) | só a coluna de conclusão (`is_done`) | `column.is_done` |

## Testes

`local-client/tests/test_entregue_consistencia.py` monta um board completo pela
API (`To do`, `Dev Box`, `In Test`, `Verified`, `Accepted`, `Rework`, `Done`),
com um card em cada coluna, e confere ponta a ponta:

- `/api/projects/{id}/metrics/dimensions` — `done` = 4 entregues
  (In Test + Verified + Accepted + Done),
  `developed` = 6 (Dev Box em diante), `Rework` fora do `done`;
- `/api/projects/metrics` — `doneTasks` = 1 (formal), `deliveredTasks` = 4,
  `deliveredPct` = 57%;
- `/api/projects/{id}/goals` e `/api/goals/{id}/progress` — `done` = 4;
- `/api/projects/{id}/members` — `done` = 4, `developed` = 6;
- `/api/projects/{id}/team/weekly` — progresso `4/7 (57%)`, "em aberto" = 3
  (To do + Dev Box + Rework), enquanto `doneInWeek` (fluxo via `done_at`) continua separado;
- um card extra em `Rework` não muda o entregue (4), mas sobe o total e o
  `developed`.

Comando executado:

```bash
cd local-client
QT_QPA_PLATFORM=offscreen \
PYTHONPATH="$PWD:$PWD/.venv/lib/python3.14/site-packages" \
/usr/bin/python3 -m pytest \
  tests/test_entregue_consistencia.py tests/test_dimensions.py \
  tests/test_metrics_pdf.py tests/test_membros.py -q
```

Resultado: **106 passed** (`test_entregue_consistencia`, `test_dimensions`,
`test_metrics_pdf`, `test_membros`, `test_stages`, `test_local_tasks`,
`test_calendar`, `test_i18n_catalog`, `test_skills_sync`).
