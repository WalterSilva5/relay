# ADR-0003 — Modelo do dia: vault canônico, DB cache, derivados explícitos

Data: 2026-12-15 · Status: **vigente**

## Contexto

O Relay representa "o dia" em seis lugares diferentes, com nomes diferentes
para a mesma coisa dependendo da tela:

| # | Representação | Onde vive | Nome(s) na UI |
|---|---|---|---|
| 1 | Nota pessoal do dia | `daily_notes` (Meu Dia) | Meu Dia |
| 2 | Registro do dia por projeto | `project_daily` / `ProjectDailyEntry` | Daily, Daily do projeto |
| 3 | Doc do dia no vault | `DD-MM-YYYY - Daily - <tema>.md` (+ `generated-daily-…`) | docs de daily, Resumo do dia, Avanço (ontem → hoje) |
| 4 | Resumo gerado ontem→hoje | `daily_advance` (lê o vault, cache de 3 min) | Avanço (ontem → hoje), Resumo do dia |
| 5 | Resumo de ontem + acompanhamento | `project_daily_briefings`, `project_followups` | Relatórios do dia, Acompanhamento geral, Briefing |
| 6 | Relatório semanal + bullet list | `team_report`, `bullet_list` (derivados sob demanda) | Relatório semanal, Bullet list do dia |

Sem regra explícita, cada tela inventava seu rótulo ("Daily", "Briefing",
"Avanço") e cada módulo filtrava o dia do seu jeito (`utcnow()` vs dia
local), o que deslocava entregas da noite para o dia seguinte. (Nota de
escopo: nenhum rótulo "Abrangência" foi encontrado no código — a
padronização abaixo cobre os rótulos existentes.)

## Decisão

1. **Vault é a fonte canônica do dia; o DB é cache/import.**
   O doc `DD-MM-YYYY - Daily - <tema>.md` é o registro que vale. `DailyNote`,
   `ProjectDailyEntry` e os arquivos `generated-daily-*` são cache operacional
   ou importação: podem ser regenerados a partir do vault e nunca o
   contradizem — em divergência, vale o vault.
2. **Derivados são explícitos e efêmeros.**
   Resumo do dia (briefing de ontem, avanço ontem→hoje, resumo por dia),
   acompanhamento (geral do dia, semanal da equipe) e bullet list são leituras
   geradas a partir do vault + board, com `engine` declarado (`llm` |
   `heuristic` | `empty`). Cache curto (`daily_advance`: 3 min) ou de um dia
   (`project_followups`); regenerar é sempre seguro.
3. **Taxonomia única de nomes (PT/EN) para a UI:**

   | Conceito | PT (UI) | EN (UI) | Exemplos atuais renomeados |
   |---|---|---|---|
   | Doc do dia | Doc do dia | Daily doc | "Resumo do dia" (acordeão por dia), "ver Daily" |
   | Resumo do dia | Resumo do dia | Daily summary | "Avanço (ontem → hoje)", "Briefing", "Relatórios do dia" (seção) |
   | Acompanhamento | Acompanhamento (geral/semanal) | Follow-up (overall/weekly) | já usado; sem mudança |

   "Doc do dia" = o documento (vault); "Resumo do dia" = o derivado gerado
   sobre ele; "Acompanhamento" = a leitura de gestão (geral do dia, semanal
   da equipe). Rótulos antigos permanecem no catálogo i18n como aliases até
   a próxima limpeza, para não quebrar a UI em inglês no meio da migração.
4. **Convenção de tempo** (`relay/timeutil.py`):
   banco em UTC naive; janela de dia local sempre via
   `limites_utc`/`day_bounds`; exibição e agrupamento por dia sempre via
   `data_local`; "hoje" de calendário sempre via `hoje_local()`. Janelas
   relativas ("últimos N dias") comparam UTC com UTC e não convertem.
   Exceção justificada: `ai_usage.at` é hora **local** naive — a análise é
   por horário de trabalho (cadência), não por instante absoluto.

## Consequências

- **Ganho:** um dia tem um nome só em cada contexto; filtros de dia param de
  deslocar entregas da noite; novos derivados reaproveitam `day_bounds` /
  `data_local` em vez de reinventar a janela.
- **Custo:** renomear rótulos PT (chaves do catálogo i18n) exige atualizar
  `Board.jsx` + os dois catálogos (`relay/i18n_catalog.py`,
  `webui/src/i18n_catalog.js`) juntos; esquecer um deles deixa a string em PT
  na UI em inglês (fallback silencioso).
- **Risco:** `generated-daily-*` e os briefings/followups salvos continuam
  existindo como cache — quem lê direto do banco precisa saber que pode
  estar vendo dado regenerável, não fonte.
- **Fora de escopo (follow-ups conhecidos):** `ext_insights.py` ainda usa
  `utcnow().date()` para o corte de vencidas (deveria ser `hoje_local()`);
  `metrics_pdf.py` trunca o corte de "paradas" na meia-noite UTC em vez de
  `utcnow() - 3d` como `coach`/`followup`. Não incluídos para manter este
  ADR cirúrgico; registrar como débito.

## Referências

- `relay/timeutil.py` — `local`, `data_local`, `hoje_local`, `limites_utc`, `day_bounds`
- `relay/daily_advance.py`, `relay/daily_briefing.py`, `relay/followup.py`
- `relay/bullet_list.py`, `relay/team_report.py`, `relay/meeting_context.py`
- `local-client/CLAUDE.md` — seção "Modelo do dia"
